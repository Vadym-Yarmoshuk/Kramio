"""Store domains (plan U3.12): adding a domain, DNS checks and the host to store lookup.

A merchant adds a name such as shop.example.com. The panel shows two DNS records:

- TXT `_kramio.<name>` with the domain's token: proves that the merchant controls the name;
- CNAME (or A/AAAA for a bare domain) to the platform's storefront host.

A background task (and the "Check now" button) reads DNS. When both records are right the
domain becomes `verified`: the storefront answers on it, Caddy may get a certificate for
it, and every storefront link (emails, payments, sitemap) uses it. An active domain is
checked again every few hours; when it stops pointing at the platform several times in a
row it goes back to `pending`, so the old storefront address works again.
"""

from __future__ import annotations

import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from backend.apps.domains import dns
from backend.apps.domains.models import StoreDomain
from backend.apps.events.services import record_event

TXT_PREFIX = "_kramio"
CACHE_SECONDS = 60
# A pending domain is checked automatically for this long, then the merchant checks it.
RETRY_PERIOD = timedelta(days=7)
# An active domain is checked again after this time ...
RECHECK_ACTIVE = timedelta(hours=6)
# ... and goes back to pending after this many failed checks in a row.
LOST_AFTER = 3

LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
HOSTNAME = re.compile(rf"^{LABEL}(\.{LABEL})+$")
LOCAL_SUFFIX = ".localhost"


class DomainError(Exception):
    """The name cannot be used; the message is for the merchant."""


def _host_key(hostname: str) -> str:
    return f"domains:host:{hostname}"


def _store_key(store_id) -> str:
    return f"domains:store:{store_id}"


def forget(hostname: str, store_id) -> None:
    """Drop the cached lookups after a change (every process reads the shared cache)."""
    cache.delete_many([_host_key(hostname), _store_key(store_id)])


def platform_names() -> list[str]:
    """Host names of the platform itself: never a store domain."""
    names = {host.lstrip(".") for host in settings.PLATFORM_HOSTS if host not in ("*", "")}
    for base_url in (settings.APP_BASE_URL, settings.STOREFRONT_BASE_URL):
        if host := urlsplit(base_url).hostname:
            names.add(host)
    return sorted(names)


def is_local(hostname: str) -> bool:
    return hostname.endswith(LOCAL_SUFFIX)


def normalize(value: str) -> str:
    """The name in lower-case ASCII, or DomainError with the reason."""
    host = value.strip().lower().rstrip(".")
    if not host or any(character in host for character in "/:@?#\\ "):
        raise DomainError("Enter only the domain name, for example shop.example.com.")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise DomainError("This is not a valid domain name.") from exc
    if len(host) > 253 or not HOSTNAME.match(host):
        raise DomainError("This is not a valid domain name.")
    if host.rsplit(".", 1)[-1].isdigit():
        raise DomainError("Enter a domain name, not an IP address.")
    if is_local(host) and not settings.DEBUG:
        raise DomainError("This is not a public domain name.")
    for name in platform_names():
        # "localhost" has no dot: only the name itself is the platform's.
        if host == name or ("." in name and host.endswith(f".{name}")):
            raise DomainError("This name belongs to the platform.")
    return host


def target_host() -> str:
    """The name that store domains point at (the CNAME target)."""
    return settings.CUSTOM_DOMAIN_TARGET or urlsplit(settings.STOREFRONT_BASE_URL).hostname or ""


def origin(hostname: str) -> str:
    """https://<hostname> (scheme and port as on the platform's storefront host)."""
    base = urlsplit(settings.STOREFRONT_BASE_URL)
    port = f":{base.port}" if base.port else ""
    return f"{base.scheme}://{hostname}{port}"


def verified_hostname(store_id) -> str | None:
    """The store's active domain, or None. Cached for a minute."""
    key = _store_key(store_id)
    cached = cache.get(key)
    if cached is None:
        cached = (
            StoreDomain.objects.filter(store_id=store_id, status=StoreDomain.Status.VERIFIED)
            .values_list("hostname", flat=True)
            .first()
        ) or ""
        cache.set(key, cached, CACHE_SECONDS)
    return cached or None


def store_for_host(hostname: str) -> str | None:
    """ID of the store whose active domain this is, or None. Cached for a minute, unknown
    names too, so random host names do not reach the database each time. (A draft or
    suspended store answers "not found" on its domain, as on the platform address.)"""
    key = _host_key(hostname)
    cached = cache.get(key)
    if cached is None:
        store_id = (
            StoreDomain.objects.filter(hostname=hostname, status=StoreDomain.Status.VERIFIED)
            .values_list("store_id", flat=True)
            .first()
        )
        cached = str(store_id) if store_id else ""
        cache.set(key, cached, CACHE_SECONDS)
    return cached or None


def site_origin(store_id) -> str:
    """Scheme and host the store's pages are on: its active domain or the platform's
    storefront host."""
    if hostname := verified_hostname(store_id):
        return origin(hostname)
    return settings.STOREFRONT_BASE_URL


def store_base_url(store_id) -> str:
    """The storefront's home address, ending with "/": the store's active domain, or
    /store/<id>/ on the platform's storefront host."""
    if hostname := verified_hostname(store_id):
        return f"{origin(hostname)}/"
    return f"{settings.STOREFRONT_BASE_URL}/store/{store_id}/"


def set_domain(store, value: str) -> StoreDomain:
    """Add the store's domain, or replace it (a new name starts the checks again)."""
    hostname = normalize(value)
    previous = None
    with transaction.atomic():
        current = StoreDomain.objects.select_for_update().filter(store=store).first()
        if current is not None and current.hostname == hostname:
            return current
        taken = StoreDomain.objects.filter(
            hostname=hostname, status=StoreDomain.Status.VERIFIED
        ).exclude(store=store)
        if taken.exists():
            raise DomainError("Another store already uses this domain.")
        if current is not None:
            previous = current.hostname
            current.delete()
        domain = StoreDomain.objects.create(
            organization_id=store.organization_id,
            store=store,
            hostname=hostname,
            token=secrets.token_urlsafe(24),
            pending_since=timezone.now(),
        )
    if previous:
        forget(previous, store.id)
    forget(hostname, store.id)
    return domain


def remove_domain(store) -> bool:
    domain = StoreDomain.objects.filter(store=store).first()
    if domain is None:
        return False
    domain.delete()
    forget(domain.hostname, store.id)
    return True


def dns_problem(domain: StoreDomain) -> str:
    """What is wrong in DNS now ("" when nothing). An active domain only has to keep
    pointing at the platform; the TXT record may be removed after the first check."""
    if settings.DEBUG and is_local(domain.hostname):
        return ""  # development: *.localhost already reaches this computer
    try:
        if domain.status != StoreDomain.Status.VERIFIED:
            values = dns.txt_values(f"{TXT_PREFIX}.{domain.hostname}")
            if domain.token not in values:
                return StoreDomain.Problem.TXT_MISSING
        expected = dns.addresses(target_host())
        if not expected or not dns.addresses(domain.hostname) & expected:
            return StoreDomain.Problem.NOT_POINTING
    except dns.LookupFailed:
        return StoreDomain.Problem.DNS_ERROR
    return ""


def _event(domain: StoreDomain, event_type: str) -> None:
    record_event(
        event_type=event_type,
        aggregate_type="store_domain",
        aggregate_id=domain.id,
        organization_id=domain.organization_id,
        store_id=domain.store_id,
        payload={"hostname": domain.hostname, "problem": domain.problem},
    )


def check(domain: StoreDomain, *, manual: bool = False) -> StoreDomain:
    """Read DNS now and update the status. `manual` (the panel button) starts the
    automatic checks again for a domain whose checks stopped."""
    problem = dns_problem(domain)  # no lock while DNS answers
    now = timezone.now()
    try:
        with transaction.atomic():
            domain = StoreDomain.objects.select_for_update().get(pk=domain.pk)
            domain.last_checked_at = now
            if manual and domain.status == StoreDomain.Status.FAILED:
                domain.status = StoreDomain.Status.PENDING
                domain.pending_since = now
            if not problem and domain.status != StoreDomain.Status.VERIFIED:
                taken = StoreDomain.objects.filter(
                    hostname=domain.hostname, status=StoreDomain.Status.VERIFIED
                ).exclude(pk=domain.pk)
                problem = StoreDomain.Problem.TAKEN if taken.exists() else ""
            _apply(domain, problem, now)
            domain.save()
    except IntegrityError:
        # Another store's domain with this name became active at the same moment.
        StoreDomain.objects.filter(pk=domain.pk).update(
            problem=StoreDomain.Problem.TAKEN, last_checked_at=now
        )
        domain.refresh_from_db()
    forget(domain.hostname, domain.store_id)
    return domain


def _apply(domain: StoreDomain, problem: str, now) -> None:
    domain.problem = problem
    if not problem:
        domain.failures = 0
        if domain.status != StoreDomain.Status.VERIFIED:
            domain.status = StoreDomain.Status.VERIFIED
            domain.verified_at = now
            _event(domain, "domain.verified")
        return
    if domain.status == StoreDomain.Status.VERIFIED:
        domain.failures += 1
        if domain.failures >= LOST_AFTER:
            # The storefront moves back to the platform address until DNS is fixed.
            domain.status = StoreDomain.Status.PENDING
            domain.pending_since = now
            domain.failures = 0
            _event(domain, "domain.lost")
    elif domain.status == StoreDomain.Status.PENDING and now - domain.pending_since > RETRY_PERIOD:
        domain.status = StoreDomain.Status.FAILED
        _event(domain, "domain.failed")


def due_for_check(now=None):
    """Pending domains, and active ones not checked for RECHECK_ACTIVE."""
    now = now or timezone.now()
    return StoreDomain.objects.filter(
        Q(status=StoreDomain.Status.PENDING)
        | Q(
            status=StoreDomain.Status.VERIFIED,
            last_checked_at__lt=now - RECHECK_ACTIVE,
        )
        | Q(status=StoreDomain.Status.VERIFIED, last_checked_at__isnull=True)
    ).order_by("last_checked_at")


def check_due(limit: int = 200) -> int:
    """The beat task: check the domains that are due. Returns how many were checked."""
    checked = 0
    for domain in due_for_check()[:limit]:
        check(domain)
        checked += 1
    return checked

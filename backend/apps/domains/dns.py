"""DNS lookups for store domains (dnspython, ISC licence). Separate, so tests replace them."""

from __future__ import annotations

TIMEOUT_SECONDS = 5.0


class LookupFailed(Exception):
    """DNS did not answer (time-out, no name servers): try again later."""


def _resolve(name: str, record_type: str) -> list:
    import dns.exception
    import dns.resolver

    resolver = dns.resolver.Resolver()
    resolver.lifetime = TIMEOUT_SECONDS
    try:
        return list(resolver.resolve(name, record_type))
    except dns.resolver.NXDOMAIN, dns.resolver.NoAnswer:
        return []  # the record does not exist: an answer, not a failure
    except dns.exception.DNSException as exc:
        raise LookupFailed(type(exc).__name__) from exc


def txt_values(name: str) -> set[str]:
    """The TXT values of the name (each record's strings joined)."""
    return {b"".join(record.strings).decode("utf-8", "replace") for record in _resolve(name, "TXT")}


def addresses(name: str) -> set[str]:
    """IPv4 and IPv6 addresses of the name, after any CNAME."""
    if not name:
        return set()
    return {record.to_text() for kind in ("A", "AAAA") for record in _resolve(name, kind)}

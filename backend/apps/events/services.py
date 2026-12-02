import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from backend.apps.events.models import EventDelivery, OutboxEvent
from backend.apps.events.registry import get_handler, handlers_for
from backend.apps.observability.tracing import context_carrier, outbox_span

logger = logging.getLogger(__name__)

MAX_BACKOFF_SECONDS = 15 * 60


def backoff_seconds(attempt):
    """Exponential backoff: 10 s, 20 s, 40 s ... capped at 15 minutes."""
    return min(10 * 2 ** max(attempt - 1, 0), MAX_BACKOFF_SECONDS)


def record_event(
    *,
    event_type,
    aggregate_type,
    aggregate_id,
    payload=None,
    sensitive_payload=None,
    organization_id=None,
    store_id=None,
    correlation_id=None,
):
    """Save an event in the caller's transaction, so it exists only if the change commits."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError(
            "record_event() must run inside transaction.atomic() with the business change."
        )
    event = OutboxEvent.objects.create(
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload or {},
        sensitive_payload=sensitive_payload,
        organization_id=organization_id,
        store_id=store_id,
        correlation_id=correlation_id,
        trace_context=context_carrier(),
    )
    transaction.on_commit(request_dispatch)
    return event


def request_dispatch():
    """Ask a worker to dispatch now. The periodic dispatcher is the fallback, so a broker
    failure here must never fail the request that already committed its data."""
    if not settings.OUTBOX_DISPATCH_ON_COMMIT:
        return
    from backend.apps.events.tasks import dispatch_outbox

    try:
        dispatch_outbox.apply_async(retry=False)
    except Exception:  # noqa: BLE001 - any broker error is recoverable by the beat schedule
        logger.warning("Could not request outbox dispatch; the periodic run will retry.")


def _enqueue_with_celery(event, handler):
    from backend.apps.events.tasks import handle_event

    handle_event.apply_async(args=(str(event.id), handler.name), queue=handler.queue, retry=False)


def dispatch_pending(*, batch_size=100, enqueue=None):
    """Hand due events to their handlers' queues. Returns the number of published events.

    Delivery is at-least-once: a crash after enqueueing can enqueue a handler again, and
    EventDelivery makes the repeat a no-op.
    """
    enqueue = enqueue or _enqueue_with_celery
    now = timezone.now()
    published = 0
    with transaction.atomic():
        events = list(
            OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(published_at__isnull=True, next_attempt_at__lte=now)
            .order_by("created_at")[:batch_size]
        )
        for event in events:
            event.attempts += 1
            try:
                for handler in handlers_for(event.event_type):
                    enqueue(event, handler)
            except Exception as exc:  # noqa: BLE001 - recorded and retried with backoff
                event.last_error = repr(exc)[:2000]
                event.next_attempt_at = now + timedelta(seconds=backoff_seconds(event.attempts))
                event.save(update_fields=("attempts", "last_error", "next_attempt_at"))
                logger.warning("Outbox event %s could not be dispatched: %r", event.id, exc)
                continue
            event.published_at = now
            event.last_error = ""
            event.save(update_fields=("attempts", "published_at", "last_error"))
            published += 1
    return published


def process_delivery(event_id, handler_name, *, final_attempt=False):
    """Run one handler for one event exactly once from the application's point of view.

    Returns "processed", "duplicate" or "missing". Re-raises the handler's error after
    recording it, so the caller can schedule a retry.
    """
    handler = get_handler(handler_name)
    event = OutboxEvent.objects.filter(pk=event_id).first()
    if event is None:
        return "missing"

    error = None
    with transaction.atomic():
        delivery, _ = EventDelivery.objects.select_for_update().get_or_create(
            event=event, handler=handler_name
        )
        if delivery.status != EventDelivery.Status.PENDING:
            return "duplicate"
        try:
            with transaction.atomic(), outbox_span(event, handler_name):
                handler.func(event)
        except Exception as exc:  # noqa: BLE001 - recorded below, then re-raised
            error = exc
        delivery.attempts += 1
        if error is None:
            delivery.status = EventDelivery.Status.PROCESSED
            delivery.last_error = ""
        else:
            delivery.status = (
                EventDelivery.Status.FAILED if final_attempt else EventDelivery.Status.PENDING
            )
            delivery.last_error = repr(error)[:2000]
        delivery.save(update_fields=("attempts", "status", "last_error", "updated_at"))
        if delivery.status != EventDelivery.Status.PENDING:
            _clear_secrets_when_finished(event)
    if error is not None:
        raise error
    return "processed"


def _clear_secrets_when_finished(event):
    if event.sensitive_payload is None:
        return
    expected = {handler.name for handler in handlers_for(event.event_type)}
    finished = set(
        EventDelivery.objects.filter(event=event)
        .exclude(status=EventDelivery.Status.PENDING)
        .values_list("handler", flat=True)
    )
    if expected <= finished:
        OutboxEvent.objects.filter(pk=event.pk).update(sensitive_payload=None)


def purge_outbox(*, now=None):
    """Remove secrets that outlived their use and old events that were fully processed."""
    now = now or timezone.now()
    cleared = OutboxEvent.objects.filter(
        sensitive_payload__isnull=False,
        created_at__lt=now - timedelta(days=settings.OUTBOX_SENSITIVE_RETENTION_DAYS),
    ).update(sensitive_payload=None)
    deleted, _ = (
        OutboxEvent.objects.filter(
            published_at__lt=now - timedelta(days=settings.OUTBOX_RETENTION_DAYS),
        )
        .exclude(deliveries__status__in=(EventDelivery.Status.PENDING, EventDelivery.Status.FAILED))
        .delete()
    )
    return cleared, deleted

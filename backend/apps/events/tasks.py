import logging

from celery import shared_task

from backend.apps.events import services

logger = logging.getLogger(__name__)

HANDLER_MAX_RETRIES = 6


@shared_task(name="events.dispatch_outbox", ignore_result=True)
def dispatch_outbox():
    return services.dispatch_pending()


@shared_task(
    bind=True,
    name="events.handle_event",
    acks_late=True,
    max_retries=HANDLER_MAX_RETRIES,
    ignore_result=True,
)
def handle_event(self, event_id, handler_name):
    final_attempt = self.request.retries >= self.max_retries
    try:
        return services.process_delivery(event_id, handler_name, final_attempt=final_attempt)
    except Exception as exc:
        if final_attempt:
            # The failure is stored as EventDelivery.status=failed (dead letter) for review.
            logger.error("Handler %s failed for event %s: %r", handler_name, event_id, exc)
            return "failed"
        raise self.retry(
            exc=exc, countdown=services.backoff_seconds(self.request.retries + 1)
        ) from exc


@shared_task(name="events.purge_outbox", ignore_result=True)
def purge_outbox():
    return services.purge_outbox()

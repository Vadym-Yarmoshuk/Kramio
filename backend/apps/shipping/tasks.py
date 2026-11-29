from celery import shared_task

from backend.apps.shipping.services import refresh_open_shipments


@shared_task(name="shipping.refresh_shipments", ignore_result=True)
def refresh_shipments_task():
    """Beat task (CELERY_BEAT_SCHEDULE): tracking of open shipments."""
    return refresh_open_shipments()

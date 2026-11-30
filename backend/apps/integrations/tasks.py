from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from backend.apps.integrations import webhooks
from backend.apps.integrations.models import WebhookDelivery


@shared_task(name="integrations.send_webhook", ignore_result=True)
def send_webhook(delivery_id):
    webhooks.send(delivery_id)


@shared_task(name="integrations.retry_webhooks", ignore_result=True)
def retry_webhooks():
    """Send the deliveries whose next attempt is due (and any that could not be queued)."""
    for delivery_id in webhooks.due_deliveries():
        send_webhook.apply_async((str(delivery_id),))


@shared_task(name="integrations.purge_webhook_deliveries", ignore_result=True)
def purge_webhook_deliveries():
    cutoff = timezone.now() - timedelta(days=settings.WEBHOOK_DELIVERY_RETENTION_DAYS)
    WebhookDelivery.objects.filter(created_at__lt=cutoff).exclude(
        status=WebhookDelivery.Status.PENDING
    ).delete()

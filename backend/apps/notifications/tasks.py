from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from backend.apps.notifications.models import Notification


@shared_task(name="notifications.purge", ignore_result=True)
def purge():
    cutoff = timezone.now() - timedelta(days=settings.NOTIFICATION_RETENTION_DAYS)
    Notification.objects.filter(created_at__lt=cutoff).delete()

from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from backend.apps.activity.models import ActivityEntry


@shared_task(name="activity.purge", ignore_result=True)
def purge_activity():
    """Delete entries older than ACTIVITY_RETENTION_DAYS (they hold personal data too)."""
    cutoff = timezone.now() - timedelta(days=settings.ACTIVITY_RETENTION_DAYS)
    ActivityEntry.objects.filter(created_at__lt=cutoff).delete()

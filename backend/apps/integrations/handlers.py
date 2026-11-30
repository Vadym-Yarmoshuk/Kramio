"""Outgoing webhooks listen to the business events. Safe to run more than once."""

from django.conf import settings

from backend.apps.events.registry import subscribe
from backend.apps.integrations.webhooks import EVENT_TYPES, fan_out

for _event_type in EVENT_TYPES:
    subscribe(
        _event_type,
        name=f"integrations.webhooks.{_event_type}",
        queue=settings.CELERY_TASK_DEFAULT_QUEUE,
    )(fan_out)

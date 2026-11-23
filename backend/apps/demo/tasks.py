from celery import shared_task

from backend.apps.demo.services import reset_demo


@shared_task(name="demo.reset")
def reset_demo_data():
    """Nightly in DEMO_MODE (CELERY_BEAT_SCHEDULE): fresh data and demo password."""
    reset_demo()

from celery import shared_task

from backend.apps.privacy.services import anonymize_inactive_customers, clear_download_details


@shared_task(name="privacy.apply_retention", ignore_result=True)
def apply_retention():
    """Nightly: erase inactive customers (organizations that chose it) and old download
    details."""
    anonymize_inactive_customers()
    clear_download_details()

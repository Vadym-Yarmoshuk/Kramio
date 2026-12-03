from celery import shared_task

from backend.apps.domains.services import check_due


@shared_task(name="domains.check_due", ignore_result=True)
def check_due_task():
    """Plan U3.12: read DNS for pending store domains and, now and then, active ones."""
    return check_due()

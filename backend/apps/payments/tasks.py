from celery import shared_task

from backend.apps.payments.services import expire_unpaid_orders


@shared_task(name="payments.expire_unpaid_orders", ignore_result=True)
def expire_unpaid_orders_task():
    """Cancel checkout orders whose payment deadline passed (runs hourly, see settings)."""
    return expire_unpaid_orders()

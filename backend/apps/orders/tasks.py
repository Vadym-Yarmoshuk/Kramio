from celery import shared_task

from backend.apps.orders.services import expire_panel_orders


@shared_task(name="orders.expire_panel_orders", ignore_result=True)
def expire_panel_orders_task():
    """Plan U3.6: panel orders whose reservation period passed release their stock."""
    return expire_panel_orders()

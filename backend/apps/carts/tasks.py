from celery import shared_task

from backend.apps.carts.services import purge_carts


@shared_task(name="carts.purge")
def purge_carts_task():
    return purge_carts()

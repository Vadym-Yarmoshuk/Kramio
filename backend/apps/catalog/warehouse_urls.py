from django.urls import path

from backend.apps.catalog.inventory_api import warehouses

urlpatterns = [
    path("", warehouses, name="warehouse-list-create"),
]

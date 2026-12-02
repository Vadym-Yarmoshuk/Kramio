from django.urls import path

from backend.apps.catalog.inventory_api import warehouse_detail, warehouses

urlpatterns = [
    path("", warehouses, name="warehouse-list-create"),
    path("<uuid:warehouse_id>/", warehouse_detail, name="warehouse-detail"),
]

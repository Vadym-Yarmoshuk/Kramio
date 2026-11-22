from django.urls import path

from backend.apps.catalog.inventory_api import (
    adjust_stock,
    inventory,
    inventory_movements,
    inventory_variants,
)

urlpatterns = [
    path("items/", inventory, name="inventory-list"),
    path("movements/", inventory_movements, name="inventory-movements"),
    path("adjustments/", adjust_stock, name="inventory-adjustment"),
    path("variants/", inventory_variants, name="inventory-variants"),
]

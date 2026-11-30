from django.urls import path

from backend.apps.exchange import api

urlpatterns = [
    path("products/export/", api.export_products, name="exchange-products-export"),
    path("products/import/", api.import_products, name="exchange-products-import"),
    path("stock/export/", api.export_stock, name="exchange-stock-export"),
    path("stock/import/", api.import_stock, name="exchange-stock-import"),
    path("orders/export/", api.export_orders, name="exchange-orders-export"),
    path("history/", api.history, name="exchange-history"),
]

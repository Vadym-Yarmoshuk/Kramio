from django.urls import path

from backend.apps.reports.api import export, payments, periods, products

urlpatterns = [
    path("sales/periods/", periods, name="report-periods"),
    path("sales/products/", products, name="report-products"),
    path("sales/payments/", payments, name="report-payments"),
    path("sales/export/", export, name="report-export"),
]

from django.urls import path

from backend.apps.invoices.api import guest_invoice_pdf, order_invoice, order_invoice_pdf

# Mounted under /api/v1/orders/
order_urlpatterns = [
    path("<uuid:order_id>/invoice/", order_invoice, name="order-invoice"),
    path("<uuid:order_id>/invoice/pdf/", order_invoice_pdf, name="order-invoice-pdf"),
]

# Mounted under /api/v1/storefront/
storefront_urlpatterns = [
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/invoice/",
        guest_invoice_pdf,
        name="guest-invoice-pdf",
    ),
]

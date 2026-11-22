from django.urls import path

from backend.apps.payments.api import order_refunds, provider_webhook

# Mounted under /api/v1/payments/ (public: providers call it; signatures guard access)
webhook_urlpatterns = [
    path("webhooks/<slug:provider_code>/", provider_webhook, name="payment-webhook"),
]

# Mounted under /api/v1/orders/ (merchant panel)
staff_urlpatterns = [
    path("<uuid:order_id>/refunds/", order_refunds, name="order-refunds"),
]

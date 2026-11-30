from django.urls import path

from backend.apps.integrations import api, webhook_api

urlpatterns = [
    path("api-keys/", api.api_keys, name="integration-api-keys"),
    path("api-keys/<uuid:key_id>/", api.api_key_detail, name="integration-api-key-detail"),
    path("webhook-events/", webhook_api.webhook_events, name="integration-webhook-events"),
    path("webhooks/", webhook_api.webhook_endpoints, name="integration-webhooks"),
    path(
        "webhooks/<uuid:endpoint_id>/",
        webhook_api.webhook_endpoint_detail,
        name="integration-webhook-detail",
    ),
    path(
        "webhooks/<uuid:endpoint_id>/rotate-secret/",
        webhook_api.webhook_rotate_secret,
        name="integration-webhook-rotate-secret",
    ),
    path(
        "webhooks/<uuid:endpoint_id>/test/",
        webhook_api.webhook_test,
        name="integration-webhook-test",
    ),
    path(
        "webhooks/<uuid:endpoint_id>/deliveries/",
        webhook_api.webhook_deliveries,
        name="integration-webhook-deliveries",
    ),
    path(
        "webhook-deliveries/<uuid:webhook_delivery_id>/retry/",
        webhook_api.webhook_delivery_retry,
        name="integration-webhook-delivery-retry",
    ),
]

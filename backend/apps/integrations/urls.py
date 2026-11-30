from django.urls import path

from backend.apps.integrations import api

urlpatterns = [
    path("api-keys/", api.api_keys, name="integration-api-keys"),
    path("api-keys/<uuid:key_id>/", api.api_key_detail, name="integration-api-key-detail"),
]

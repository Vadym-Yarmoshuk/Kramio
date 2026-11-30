from django.urls import path

from backend.apps.privacy import api

urlpatterns = [
    path("settings/", api.privacy_settings, name="privacy-settings"),
    path(
        "customers/<uuid:customer_id>/export/",
        api.export_customer,
        name="privacy-customer-export",
    ),
    path(
        "customers/<uuid:customer_id>/anonymize/",
        api.anonymize_customer,
        name="privacy-customer-anonymize",
    ),
]

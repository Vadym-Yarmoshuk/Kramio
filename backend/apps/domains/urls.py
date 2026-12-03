from django.urls import path

from backend.apps.domains.api import store_domain, store_domain_check

# Mounted under /api/v1/stores/
urlpatterns = [
    path("<uuid:store_id>/domain/", store_domain, name="store-domain"),
    path("<uuid:store_id>/domain/check/", store_domain_check, name="store-domain-check"),
]

from django.urls import path

from backend.apps.savedfilters.api import saved_filter_detail, saved_filters

urlpatterns = [
    path("", saved_filters, name="saved-filter-list-create"),
    path("<uuid:filter_id>/", saved_filter_detail, name="saved-filter-detail"),
]

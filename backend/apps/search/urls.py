from django.urls import path

from backend.apps.search.api import global_search

urlpatterns = [
    path("", global_search, name="global-search"),
]

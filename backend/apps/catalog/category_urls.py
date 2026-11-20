from django.urls import path

from backend.apps.catalog.category_api import categories, category_detail

urlpatterns = [
    path("", categories, name="category-list-create"),
    path("<uuid:category_id>/", category_detail, name="category-detail"),
]

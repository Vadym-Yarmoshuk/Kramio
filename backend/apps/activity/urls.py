from django.urls import path

from backend.apps.activity import api

urlpatterns = [
    path("", api.activity, name="activity-list"),
    path("object-types/", api.activity_object_types, name="activity-object-types"),
]

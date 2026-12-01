from django.urls import path

from backend.apps.notifications.api import mark_read, notification_settings, notifications

urlpatterns = [
    path("", notifications, name="notification-list"),
    path("read/", mark_read, name="notification-read"),
    path("settings/", notification_settings, name="notification-settings"),
]

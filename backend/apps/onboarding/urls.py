from django.urls import path

from backend.apps.onboarding.api import dismiss, onboarding_checklist

urlpatterns = [
    path("", onboarding_checklist, name="onboarding-checklist"),
    path("dismiss/", dismiss, name="onboarding-dismiss"),
]

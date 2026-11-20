from django.urls import path
from mozilla_django_oidc.views import OIDCAuthenticationCallbackView

from backend.apps.identity.api import (
    available_organizations,
    csrf_token,
    current_user,
    logout_view,
    select_organization,
)
from backend.apps.identity.views import KeycloakLoginView

urlpatterns = [
    path("auth/login/", KeycloakLoginView.as_view(), name="oidc_authentication_init"),
    path(
        "auth/oidc/callback/",
        OIDCAuthenticationCallbackView.as_view(),
        name="oidc_authentication_callback",
    ),
    path("auth/me/", current_user, name="identity_current_user"),
    path("auth/organizations/", available_organizations, name="identity_organizations"),
    path(
        "auth/organizations/select/",
        select_organization,
        name="identity_select_organization",
    ),
    path("auth/csrf/", csrf_token, name="identity_csrf"),
    path("auth/logout/", logout_view, name="identity_logout"),
]

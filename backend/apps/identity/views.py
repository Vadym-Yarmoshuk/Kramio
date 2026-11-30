from django.http import HttpResponseBadRequest
from mozilla_django_oidc.views import OIDCAuthenticationRequestView

from backend.apps.identity.two_factor import SETUP_ACTIONS

SESSION_HINTS = "oidc_login_hints"


class KeycloakLoginView(OIDCAuthenticationRequestView):
    """Panel sign-in through Keycloak.

    Query parameters (all optional):
    - `provider=google|microsoft`: go straight to that identity provider;
    - `setup=otp|webauthn`: set up an authenticator app, or a security key or passkey
      (Keycloak application-initiated action; plan U2.14);
    - `reauth=1`: ask for the password (and the second factor) again, even with a
      Keycloak single sign-on session, so the new sign-in can use two-step verification.
    """

    allowed_providers = {"google", "microsoft"}

    def get(self, request):
        provider = request.GET.get("provider") or ""
        if provider and provider not in self.allowed_providers:
            return HttpResponseBadRequest("Unsupported identity provider")
        setup = request.GET.get("setup") or ""
        if setup and setup not in SETUP_ACTIONS:
            return HttpResponseBadRequest("Unsupported setup action")
        request.session[SESSION_HINTS] = {
            "provider": provider,
            "setup": setup,
            "reauth": request.GET.get("reauth") == "1",
        }
        return super().get(request)

    def get_extra_params(self, request):
        hints = request.session.pop(SESSION_HINTS, None) or {}
        params = {}
        if hints.get("provider"):
            params["kc_idp_hint"] = hints["provider"]
        if hints.get("setup"):
            params["kc_action"] = SETUP_ACTIONS[hints["setup"]]
        if hints.get("reauth"):
            params["prompt"] = "login"
        return params

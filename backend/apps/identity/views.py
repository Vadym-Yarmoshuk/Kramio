from django.http import HttpResponseBadRequest
from mozilla_django_oidc.views import OIDCAuthenticationRequestView


class KeycloakLoginView(OIDCAuthenticationRequestView):
    allowed_providers = {"google", "microsoft"}

    def get(self, request):
        provider = request.GET.get("provider")
        if provider and provider not in self.allowed_providers:
            return HttpResponseBadRequest("Unsupported identity provider")
        request.session["oidc_provider_hint"] = provider or ""
        return super().get(request)

    def get_extra_params(self, request):
        provider = request.session.pop("oidc_provider_hint", "")
        if provider:
            return {"kc_idp_hint": provider}
        return {}

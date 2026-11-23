from urllib.parse import parse_qs, urlsplit

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User


@override_settings(
    KEYCLOAK_ISSUER="https://shop.example.com/auth/realms/kramio",
    APP_BASE_URL="https://shop.example.com",
    OIDC_RP_CLIENT_ID="kramio-bff",
)
class LogoutTests(TestCase):
    def test_logout_ends_the_session_and_returns_the_keycloak_logout_url(self):
        user = User.objects.create_user(email="user@example.com", password="x")
        client = APIClient(enforce_csrf_checks=False)
        client.force_login(user)
        session = client.session
        session["oidc_id_token"] = "id-token-123"
        session.save()

        response = client.post("/api/v1/identity/auth/logout/")

        self.assertEqual(response.status_code, 200)
        url = urlsplit(response.json()["logout_url"])
        self.assertEqual(
            f"{url.scheme}://{url.netloc}{url.path}",
            "https://shop.example.com/auth/realms/kramio/protocol/openid-connect/logout",
        )
        query = parse_qs(url.query)
        self.assertEqual(query["id_token_hint"], ["id-token-123"])
        self.assertEqual(query["post_logout_redirect_uri"], ["https://shop.example.com/sign-in"])
        self.assertEqual(query["client_id"], ["kramio-bff"])
        # The Django session is gone.
        self.assertEqual(client.get("/api/v1/identity/auth/me/").status_code, 403)

    def test_anonymous_logout_is_refused(self):
        self.assertEqual(APIClient().post("/api/v1/identity/auth/logout/").status_code, 403)

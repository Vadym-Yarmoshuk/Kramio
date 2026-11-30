"""Two-step verification required by the organization (plan U2.14)."""

import base64
import json
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity.models import ActivityEntry
from backend.apps.identity import two_factor
from backend.apps.integrations.keys import create_key
from backend.apps.organizations.models import Membership, Organization


def id_token(**claims):
    """An ID token as the session keeps it after a verified sign-in (signature unused)."""
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"header.{payload}.signature"


class FakeRequest:
    def __init__(self, token):
        self.session = {} if token is None else {"oidc_id_token": token}


class SignInMethodsTests(TestCase):
    def test_a_second_factor_is_an_app_code_or_a_key(self):
        for amr, expected in (
            (["pwd", "otp"], True),
            (["pwd", "hwk"], True),
            (["pwd"], False),
            ([], False),
        ):
            with self.subTest(amr=amr):
                request = FakeRequest(id_token(sub="x", amr=amr))
                self.assertIs(two_factor.used_second_factor(request), expected)

    def test_missing_or_broken_tokens_count_as_no_second_factor(self):
        for token in (None, 42, "no-dots", "a.!!!.c", id_token(amr="otp"), id_token(amr=[1])):
            with self.subTest(token=token):
                self.assertFalse(two_factor.used_second_factor(FakeRequest(token)))


class PolicyTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.viewer = User.objects.create_user(email="viewer@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.other = Organization.objects.create(name="Other", slug="other", status="active")
        for org, user, role in (
            (self.org, self.owner, Membership.Role.OWNER),
            (self.org, self.viewer, Membership.Role.VIEWER),
            (self.other, self.owner, Membership.Role.OWNER),
        ):
            Membership.objects.create(organization=org, user=user, role=role, status="active")

    def client_for(self, user, org=None, amr=("pwd",)):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["oidc_id_token"] = id_token(sub=str(user.pk), amr=list(amr))
        session["active_organization_id"] = str((org or self.org).id)
        session.save()
        return client

    def require(self, on=True):
        Organization.objects.filter(pk=self.org.pk).update(require_two_factor=on)


class GateTests(PolicyTestCase):
    def test_without_the_rule_a_password_is_enough(self):
        response = self.client_for(self.owner).get("/api/v1/stores/")

        self.assertEqual(response.status_code, 200)

    def test_the_rule_blocks_a_password_only_session_with_a_clear_code(self):
        self.require()

        response = self.client_for(self.owner).get("/api/v1/stores/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "two_factor_required")

    def test_an_app_code_or_a_key_opens_the_organization(self):
        self.require()
        for amr in (("pwd", "otp"), ("pwd", "hwk")):
            with self.subTest(amr=amr):
                response = self.client_for(self.owner, amr=amr).get("/api/v1/stores/")
                self.assertEqual(response.status_code, 200)

    def test_the_members_endpoints_with_the_organization_in_the_url_are_guarded_too(self):
        self.require()
        client = self.client_for(self.owner, self.other)
        for path in ("members/", "invitations/"):
            with self.subTest(path=path):
                response = client.get(f"/api/v1/organizations/{self.org.id}/{path}")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["code"], "two_factor_required")

    def test_the_users_other_organizations_still_work(self):
        self.require()

        response = self.client_for(self.owner, self.other).get("/api/v1/stores/")

        self.assertEqual(response.status_code, 200)

    def test_the_session_endpoints_tell_the_panel_what_is_missing(self):
        self.require()
        client = self.client_for(self.owner)

        me = client.get("/api/v1/identity/auth/me/").json()
        organizations = client.get("/api/v1/identity/auth/organizations/").json()

        self.assertIs(me["two_factor"], False)
        flags = {o["slug"]: o["requires_two_factor"] for o in organizations["organizations"]}
        self.assertEqual(flags, {"acme": True, "other": False})

    def test_api_keys_are_not_people_and_keep_working(self):
        self.require()
        _, token = create_key(
            self.org, name="ERP", role="viewer", expires_at=None, created_by=self.owner
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertEqual(client.get("/api/v1/stores/").status_code, 200)


class SettingTests(PolicyTestCase):
    url = "/api/v1/organizations/security/"

    def test_an_owner_with_a_second_factor_turns_the_rule_on_and_it_is_logged(self):
        client = self.client_for(self.owner, amr=("pwd", "otp"))

        response = client.patch(self.url, {"require_two_factor": True}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"require_two_factor": True, "session_two_factor": True})
        self.org.refresh_from_db()
        self.assertTrue(self.org.require_two_factor)
        entry = ActivityEntry.objects.get(organization=self.org)
        self.assertEqual(entry.changes, {"require_two_factor": [False, True]})
        self.assertEqual(entry.actor, self.owner)

    def test_turning_it_on_without_a_second_factor_is_refused(self):
        client = self.client_for(self.owner)

        response = client.patch(self.url, {"require_two_factor": True}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("require_two_factor", response.json())
        self.org.refresh_from_db()
        self.assertFalse(self.org.require_two_factor)

    def test_turning_it_off_needs_a_second_factor_session_as_well(self):
        self.require()

        refused = self.client_for(self.owner).patch(
            self.url, {"require_two_factor": False}, format="json"
        )
        allowed = self.client_for(self.owner, amr=("pwd", "hwk")).patch(
            self.url, {"require_two_factor": False}, format="json"
        )

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(allowed.status_code, 200)
        self.org.refresh_from_db()
        self.assertFalse(self.org.require_two_factor)

    def test_only_owners_and_admins_change_it_but_every_member_can_read_it(self):
        client = self.client_for(self.viewer, amr=("pwd", "otp"))

        self.assertEqual(client.get(self.url).json()["require_two_factor"], False)
        response = client.patch(self.url, {"require_two_factor": True}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_an_unchanged_value_writes_no_log_entry(self):
        client = self.client_for(self.owner, amr=("pwd", "otp"))

        client.patch(self.url, {"require_two_factor": False}, format="json")

        self.assertFalse(ActivityEntry.objects.exists())


class SignInLinkTests(TestCase):
    def start(self, query):
        response = self.client.get(f"/api/v1/identity/auth/login/{query}")
        if response.status_code != 302:
            return response.status_code, {}
        return 302, parse_qs(urlsplit(response["Location"]).query)

    def test_setup_links_ask_keycloak_for_the_matching_action(self):
        for setup, action in (("otp", "CONFIGURE_TOTP"), ("webauthn", "webauthn-register")):
            with self.subTest(setup=setup):
                status, query = self.start(f"?setup={setup}")
                self.assertEqual(status, 302)
                self.assertEqual(query["kc_action"], [action])
                self.assertNotIn("prompt", query)

    def test_reauth_asks_for_a_fresh_sign_in(self):
        status, query = self.start("?reauth=1")

        self.assertEqual(query["prompt"], ["login"])
        self.assertNotIn("kc_action", query)

    def test_a_plain_sign_in_has_no_extra_parameters(self):
        status, query = self.start("")

        self.assertEqual(status, 302)
        self.assertFalse({"kc_action", "prompt", "kc_idp_hint"} & set(query))

    def test_unknown_values_are_refused(self):
        for bad in ("?setup=delete_account", "?provider=evil"):
            with self.subTest(query=bad):
                self.assertEqual(self.start(bad)[0], 400)

    def test_the_provider_hint_still_works(self):
        self.assertEqual(self.start("?provider=google")[1]["kc_idp_hint"], ["google"])

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.organizations.models import Invitation, Membership, Organization


class InvitationLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role="owner", status="active"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        self.url = f"/api/v1/organizations/{self.org.id}/invitations/"

    def invite(self, number):
        return self.client.post(
            self.url, {"email": f"person{number}@example.com", "role": "sales"}, format="json"
        )

    @override_settings(INVITATIONS_PER_DAY=2)
    def test_an_organization_can_send_only_a_daily_number_of_invitations(self):
        self.assertEqual(self.invite(1).status_code, 201)
        self.assertEqual(self.invite(2).status_code, 201)

        refused = self.invite(3)

        self.assertEqual(refused.status_code, 429)
        self.assertEqual(Invitation.objects.count(), 2)

    @override_settings(
        RATE_LIMITS={"sensitive": "2/min", "storefront_write": "120/min", "checkout": "10/min"}
    )
    def test_invitation_requests_are_rate_limited(self):
        codes = [self.invite(number).status_code for number in range(3)]
        self.assertEqual(codes, [201, 201, 429])

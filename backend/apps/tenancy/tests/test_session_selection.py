from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.organizations.models import Membership, Organization

ORGANIZATIONS_URL = "/api/v1/identity/auth/organizations/"


class SessionOrganizationSelectionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="member@example.com", password="x")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def join(self, name, status=Membership.Status.ACTIVE):
        organization = Organization.objects.create(name=name, slug=name.lower(), status="active")
        Membership.objects.create(
            organization=organization, user=self.user, role=Membership.Role.OWNER, status=status
        )
        return organization

    def test_a_returning_user_continues_in_their_first_organization(self):
        self.join("Zeta")
        alpha = self.join("Alpha")

        response = self.client.get(ORGANIZATIONS_URL)

        self.assertEqual(response.data["selected_organization_id"], str(alpha.id))
        self.assertEqual(self.client.session["active_organization_id"], str(alpha.id))
        self.assertEqual(self.client.get("/api/v1/stores/").status_code, 200)

    def test_an_explicit_choice_is_kept(self):
        self.join("Alpha")
        zeta = self.join("Zeta")
        self.client.post(
            "/api/v1/identity/auth/organizations/select/",
            {"organization_id": str(zeta.id)},
            format="json",
        )

        response = self.client.get(ORGANIZATIONS_URL)

        self.assertEqual(response.data["selected_organization_id"], str(zeta.id))

    def test_a_user_without_active_memberships_gets_no_selection(self):
        self.join("Suspended", status=Membership.Status.SUSPENDED)

        response = self.client.get(ORGANIZATIONS_URL)

        self.assertIsNone(response.data["selected_organization_id"])
        self.assertNotIn("active_organization_id", self.client.session)

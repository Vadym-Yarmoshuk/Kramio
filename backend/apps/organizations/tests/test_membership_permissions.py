import hashlib
from datetime import timedelta
from urllib.parse import unquote

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.organizations.models import Invitation, Membership, Organization
from backend.apps.stores.models import Store

Role = Membership.Role


class TenantFixtureMixin:
    """Two active organizations with one member per tenant role in the first one."""

    def setUp(self):
        self.org = Organization.objects.create(
            name="Acme", slug="acme", status=Organization.Status.ACTIVE
        )
        self.other_org = Organization.objects.create(
            name="Other", slug="other", status=Organization.Status.ACTIVE
        )
        self.members = {}
        for role in Role.values:
            user = User.objects.create_user(
                email=f"{role}@acme.example", password="test-pass", email_verified=True
            )
            self.members[role] = Membership.objects.create(
                organization=self.org,
                user=user,
                role=role,
                status=Membership.Status.ACTIVE,
                joined_at=timezone.now(),
            )
        self.other_owner = User.objects.create_user(
            email="owner@other.example", password="test-pass", email_verified=True
        )
        Membership.objects.create(
            organization=self.other_org,
            user=self.other_owner,
            role=Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.store = Store.objects.create(
            organization=self.org, name="Acme Store", slug="acme-store", status="active"
        )
        self.other_store = Store.objects.create(
            organization=self.other_org, name="Other Store", slug="other-store", status="active"
        )
        self.client = APIClient()

    def user(self, role):
        return self.members[role].user

    def login(self, user, organization=None):
        self.client.force_authenticate(user=user)
        session = self.client.session
        if organization is None:
            session.pop("active_organization_id", None)
        else:
            session["active_organization_id"] = str(organization.id)
        session.save()


class OrganizationSelectionTests(TenantFixtureMixin, TestCase):
    def test_lists_only_organizations_with_an_active_membership(self):
        suspended = Organization.objects.create(
            name="Suspended Co", slug="suspended-co", status=Organization.Status.ACTIVE
        )
        Membership.objects.create(
            organization=suspended,
            user=self.user(Role.VIEWER),
            role=Role.ADMIN,
            status=Membership.Status.SUSPENDED,
        )
        self.login(self.user(Role.VIEWER))

        response = self.client.get("/api/v1/organizations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["slug"] for item in response.data], ["acme"])

    def test_cannot_select_an_organization_without_active_membership(self):
        self.login(self.user(Role.OWNER))
        url = "/api/v1/identity/auth/organizations/select/"

        response = self.client.post(url, {"organization_id": str(self.other_org.id)})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("active_organization_id", self.client.session)

        self.members[Role.OWNER].status = Membership.Status.SUSPENDED
        self.members[Role.OWNER].save()
        response = self.client.post(url, {"organization_id": str(self.org.id)})
        self.assertEqual(response.status_code, 403)

    def test_stale_session_organization_is_ignored_after_suspension(self):
        self.login(self.user(Role.MANAGER), self.org)
        self.assertEqual(self.client.get("/api/v1/stores/").status_code, 200)

        self.members[Role.MANAGER].status = Membership.Status.SUSPENDED
        self.members[Role.MANAGER].save()

        self.assertEqual(self.client.get("/api/v1/stores/").status_code, 400)
        response = self.client.get("/api/v1/identity/auth/organizations/")
        self.assertIsNone(response.data["selected_organization_id"])

    def test_forged_session_organization_does_not_grant_access(self):
        # A session pointing at a foreign tenant must not expose that tenant's data.
        self.login(self.user(Role.OWNER), self.other_org)

        self.assertEqual(self.client.get("/api/v1/stores/").status_code, 400)
        response = self.client.get(f"/api/v1/stores/{self.other_store.id}/")
        self.assertIn(response.status_code, (400, 404))


class TenantIsolationTests(TenantFixtureMixin, TestCase):
    def test_store_and_product_reads_are_scoped_to_the_selected_organization(self):
        Product.objects.create(
            organization=self.other_org,
            store=self.other_store,
            name="Secret",
            slug="secret",
            created_by=self.other_owner,
        )
        self.login(self.user(Role.OWNER), self.org)

        stores = self.client.get("/api/v1/stores/")
        self.assertEqual([item["id"] for item in stores.data], [str(self.store.id)])
        self.assertEqual(self.client.get(f"/api/v1/stores/{self.other_store.id}/").status_code, 404)
        products = self.client.get(f"/api/v1/products/?store_id={self.other_store.id}")
        self.assertNotIn("Secret", str(products.data))

    def test_member_management_rejects_another_organizations_ids(self):
        self.login(self.user(Role.OWNER), self.org)
        foreign_membership = Membership.objects.get(user=self.other_owner)

        self.assertEqual(
            self.client.get(f"/api/v1/organizations/{self.other_org.id}/members/").status_code,
            403,
        )
        response = self.client.patch(
            f"/api/v1/organizations/{self.org.id}/members/{foreign_membership.id}/",
            {"status": "suspended"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        foreign_membership.refresh_from_db()
        self.assertEqual(foreign_membership.status, Membership.Status.ACTIVE)

    def test_stock_adjustment_cannot_target_another_organizations_variant(self):
        product = Product.objects.create(
            organization=self.other_org,
            store=self.other_store,
            name="Foreign",
            slug="foreign",
            created_by=self.other_owner,
        )
        variant = ProductVariant.objects.create(
            organization=self.other_org, product=product, sku="FOREIGN-1"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.login(self.user(Role.OWNER), self.org)

        response = self.client.post(
            "/api/v1/inventory/adjustments/",
            {
                "warehouse_id": str(warehouse.id),
                "variant_id": str(variant.id),
                "delta": 5,
                "reason": "Test",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 404)


class RolePermissionTests(TenantFixtureMixin, TestCase):
    def assert_roles(self, allowed, request):
        for role in Role.values:
            with self.subTest(role=role):
                self.login(self.user(role), self.org)
                response = request(role)
                if role in allowed:
                    self.assertNotEqual(response.status_code, 403, response.data)
                else:
                    self.assertEqual(response.status_code, 403, response.data)

    def test_store_creation_is_limited_to_owner_admin_and_manager(self):
        self.assert_roles(
            {Role.OWNER, Role.ADMIN, Role.MANAGER},
            lambda role: self.client.post(
                "/api/v1/stores/", {"name": f"Store {role}"}, format="json"
            ),
        )

    def test_order_creation_also_allows_sales(self):
        self.assert_roles(
            {Role.OWNER, Role.ADMIN, Role.MANAGER, Role.SALES},
            lambda role: self.client.post("/api/v1/orders/", {}, format="json"),
        )

    def test_stock_adjustment_also_allows_warehouse(self):
        self.assert_roles(
            {Role.OWNER, Role.ADMIN, Role.MANAGER, Role.WAREHOUSE},
            lambda role: self.client.post("/api/v1/inventory/adjustments/", {}, format="json"),
        )

    def test_member_list_and_invitations_are_limited_to_owner_and_admin(self):
        self.assert_roles(
            {Role.OWNER, Role.ADMIN},
            lambda role: self.client.get(f"/api/v1/organizations/{self.org.id}/members/"),
        )
        self.assert_roles(
            {Role.OWNER, Role.ADMIN},
            lambda role: self.client.get(f"/api/v1/organizations/{self.org.id}/invitations/"),
        )

    def member_url(self, role):
        return f"/api/v1/organizations/{self.org.id}/members/{self.members[role].id}/"

    def test_admin_cannot_promote_to_admin_or_change_another_admin(self):
        second_admin = User.objects.create_user(email="admin2@acme.example", password="x")
        second_admin_membership = Membership.objects.create(
            organization=self.org,
            user=second_admin,
            role=Role.ADMIN,
            status=Membership.Status.ACTIVE,
        )
        self.login(self.user(Role.ADMIN), self.org)

        response = self.client.patch(self.member_url(Role.VIEWER), {"role": "admin"}, format="json")
        self.assertEqual(response.status_code, 403)
        response = self.client.patch(
            f"/api/v1/organizations/{self.org.id}/members/{second_admin_membership.id}/",
            {"status": "suspended"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.patch(self.member_url(Role.VIEWER), {"role": "sales"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_owner_is_protected_and_nobody_can_promote_to_owner(self):
        self.login(self.user(Role.ADMIN), self.org)
        response = self.client.patch(
            self.member_url(Role.OWNER), {"status": "suspended"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

        self.login(self.user(Role.OWNER), self.org)
        response = self.client.patch(self.member_url(Role.VIEWER), {"role": "owner"}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.patch(self.member_url(Role.OWNER), {"role": "admin"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_owner_can_suspend_member_and_suspension_removes_access(self):
        self.login(self.user(Role.OWNER), self.org)
        response = self.client.patch(
            self.member_url(Role.MANAGER), {"status": "suspended"}, format="json"
        )
        self.assertEqual(response.status_code, 200)

        self.login(self.user(Role.MANAGER), self.org)
        self.assertEqual(self.client.get("/api/v1/stores/").status_code, 400)


class InvitationTests(TenantFixtureMixin, TestCase):
    def invite(self, email, role):
        return self.client.post(
            f"/api/v1/organizations/{self.org.id}/invitations/",
            {"email": email, "role": role},
            format="json",
        )

    def token_from(self, response):
        return unquote(response.data["invitation_url"].split("#invite=", 1)[1])

    def test_only_owner_can_invite_admins_and_owner_role_is_not_invitable(self):
        self.login(self.user(Role.ADMIN), self.org)
        self.assertEqual(self.invite("new@example.com", "admin").status_code, 403)
        self.assertEqual(self.invite("new@example.com", "owner").status_code, 400)

        self.login(self.user(Role.OWNER), self.org)
        response = self.invite("new@example.com", "admin")
        self.assertEqual(response.status_code, 201)
        stored = Invitation.objects.get(id=response.data["id"])
        token = self.token_from(response)
        self.assertNotEqual(stored.token_hash, token)
        self.assertEqual(stored.token_hash, hashlib.sha256(token.encode()).hexdigest())

    def test_invitation_requires_matching_verified_email_and_is_single_use(self):
        self.login(self.user(Role.OWNER), self.org)
        token = self.token_from(self.invite("Invitee@Example.com", "sales"))
        accept_url = "/api/v1/organizations/invitations/accept/"

        wrong_user = User.objects.create_user(
            email="someone@example.com", password="x", email_verified=True
        )
        self.login(wrong_user)
        self.assertEqual(self.client.post(accept_url, {"token": token}).status_code, 403)

        unverified = User.objects.create_user(
            email="invitee@example.com", password="x", email_verified=False
        )
        self.login(unverified)
        self.assertEqual(self.client.post(accept_url, {"token": token}).status_code, 403)

        unverified.email_verified = True
        unverified.save()
        response = self.client.post(accept_url, {"token": token})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["role"], "sales")
        self.assertEqual(self.client.session["active_organization_id"], str(self.org.id))
        self.assertEqual(self.client.post(accept_url, {"token": token}).status_code, 410)

    def test_expired_invitation_is_rejected(self):
        self.login(self.user(Role.OWNER), self.org)
        response = self.invite("late@example.com", "viewer")
        Invitation.objects.filter(id=response.data["id"]).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        late = User.objects.create_user(email="late@example.com", password="x", email_verified=True)
        self.login(late)

        response = self.client.post(
            "/api/v1/organizations/invitations/accept/", {"token": self.token_from(response)}
        )

        self.assertEqual(response.status_code, 410)
        self.assertFalse(Membership.objects.filter(user=late).exists())

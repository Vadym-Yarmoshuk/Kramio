from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import (
    capability_table,
    register_capability,
    role_allows,
    roles_for,
)
from backend.apps.tenancy.limits import (
    LimitExceeded,
    Resource,
    register_limit_checker,
    unregister_limit_checker,
)
from backend.apps.tenancy.permissions import allows

# The frontend mirrors this table in frontend/src/session/permissions.ts
# (tested in permissions.test.ts). Change both together.
EXPECTED_CORE_CAPABILITIES = {
    "adjust_stock": ["admin", "manager", "owner", "warehouse"],
    "manage_catalog": ["admin", "manager", "owner"],
    "manage_customers": ["admin", "manager", "owner", "sales"],
    "manage_members": ["admin", "owner"],
    "manage_orders": ["admin", "manager", "owner", "sales"],
    "manage_stores": ["admin", "manager", "owner"],
    "manage_warehouses": ["admin", "manager", "owner"],
    "record_payments": ["accountant", "admin", "manager", "owner"],
}


class CapabilityTests(SimpleTestCase):
    def test_core_table_matches_the_documented_roles(self):
        table = capability_table()
        self.assertEqual(
            {name: table[name] for name in EXPECTED_CORE_CAPABILITIES}, EXPECTED_CORE_CAPABILITIES
        )

    def test_viewer_has_no_capability(self):
        for name in capability_table():
            self.assertFalse(role_allows("viewer", name), name)

    def test_modules_can_register_capabilities(self):
        register_capability("test.export", {"owner", "accountant"})
        self.assertEqual(roles_for("test.export"), frozenset({"owner", "accountant"}))
        register_capability("test.export", {"accountant", "owner"})  # same roles: no-op

    def test_conflicting_or_invalid_registrations_are_rejected(self):
        register_capability("test.conflict", {"owner"})
        with self.assertRaisesMessage(ValueError, "already registered"):
            register_capability("test.conflict", {"owner", "admin"})
        with self.assertRaisesMessage(ValueError, "Unknown organization roles"):
            register_capability("test.bad-role", {"superhero"})

    def test_a_typo_in_a_capability_fails_at_import_time(self):
        with self.assertRaises(LookupError):
            allows("manage_catalgo")


class LimitTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.user = User.objects.create_user(email="owner@example.com", password="x")
        Membership.objects.create(
            organization=self.org, user=self.user, role=Membership.Role.OWNER, status="active"
        )
        Store.objects.create(organization=self.org, name="First", slug="first")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def one_store_plan(self, organization, resource):
        if resource == Resource.STORES and organization.stores.count() >= 1:
            raise LimitExceeded(resource, limit=1)

    def test_without_a_checker_the_core_has_no_limits(self):
        response = self.client.post("/api/v1/stores/", {"name": "Second"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_a_registered_checker_blocks_creation_with_a_structured_error(self):
        register_limit_checker(self.one_store_plan)
        self.addCleanup(unregister_limit_checker, self.one_store_plan)

        response = self.client.post("/api/v1/stores/", {"name": "Second"}, format="json")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "plan_limit_reached")
        self.assertEqual(response.data["resource"], "stores")
        self.assertEqual(response.data["limit"], 1)
        self.assertEqual(Store.objects.filter(organization=self.org).count(), 1)

    def test_limits_apply_to_products_and_member_invitations_too(self):
        calls = []

        def record(organization, resource):
            calls.append(resource)

        register_limit_checker(record)
        self.addCleanup(unregister_limit_checker, record)
        store = Store.objects.get(slug="first")
        self.client.post(
            "/api/v1/products/", {"store_id": str(store.id), "name": "Mug"}, format="json"
        )
        self.client.post(
            f"/api/v1/organizations/{self.org.id}/invitations/",
            {"email": "new@example.com", "role": "viewer"},
            format="json",
        )
        self.assertEqual(calls, [Resource.PRODUCTS, Resource.MEMBERS])

    def test_bringing_back_archived_products_and_suspended_members_is_limited(self):
        def no_more(organization, resource):
            raise LimitExceeded(resource, limit=0)

        store = Store.objects.get(slug="first")
        product = Product.objects.create(
            organization=self.org,
            store=store,
            name="Old",
            slug="old",
            status=Product.Status.ARCHIVED,
            created_by=self.user,
        )
        other = User.objects.create_user(email="other@example.com", password="x")
        member = Membership.objects.create(
            organization=self.org, user=other, role=Membership.Role.SALES, status="suspended"
        )
        register_limit_checker(no_more)
        self.addCleanup(unregister_limit_checker, no_more)

        unarchive = self.client.patch(
            f"/api/v1/products/{product.id}/", {"status": "active"}, format="json"
        )
        restore = self.client.patch(
            f"/api/v1/organizations/{self.org.id}/members/{member.id}/",
            {"status": "active"},
            format="json",
        )
        rename = self.client.patch(
            f"/api/v1/products/{product.id}/", {"name": "Still archived"}, format="json"
        )

        self.assertEqual((unarchive.status_code, restore.status_code), (403, 403))
        self.assertEqual(rename.status_code, 200)  # editing an archived product is fine
        product.refresh_from_db()
        member.refresh_from_db()
        self.assertEqual((product.status, member.status), ("archived", "suspended"))

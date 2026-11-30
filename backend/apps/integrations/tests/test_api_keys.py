"""Organization API keys: created once, act with their role, never reach administration."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockMovement, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.integrations.models import ApiKey
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class ApiKeyTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.org = self.organization("acme", self.owner)
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.panel = self.session_client(self.owner, self.org)

    def organization(self, slug, owner):
        org = Organization.objects.create(name=slug.title(), slug=slug, status="active")
        Membership.objects.create(
            organization=org, user=owner, role=Membership.Role.OWNER, status="active"
        )
        return org

    def session_client(self, user, org):
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str(org.id)
        session.save()
        return client

    def create_key(self, role="manager", **extra):
        response = self.panel.post(
            "/api/v1/integrations/api-keys/", {"name": "ERP", "role": role, **extra}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def key_client(self, token):
        # CSRF checks on: a key needs no CSRF token (it is not a cookie).
        client = APIClient(enforce_csrf_checks=True)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client


class ManagementTests(ApiKeyTestCase):
    def test_the_key_is_shown_once_and_only_its_hash_is_stored(self):
        created = self.create_key()

        token = created["token"]
        self.assertTrue(token.startswith(f"kramio_{created['prefix']}_"))
        listed = self.panel.get("/api/v1/integrations/api-keys/").json()
        self.assertNotIn("token", listed[0])
        key = ApiKey.objects.get()
        self.assertNotIn(token.split("_", 2)[2], key.key_hash)
        self.assertEqual((listed[0]["role"], listed[0]["status"]), ("manager", "active"))

    def test_keys_are_not_members_and_cannot_be_promoted(self):
        self.create_key()
        key = ApiKey.objects.get()

        members = self.panel.get(f"/api/v1/organizations/{self.org.id}/members/").json()
        response = self.panel.patch(
            f"/api/v1/organizations/{self.org.id}/members/{key.membership_id}/",
            {"role": "admin"},
            format="json",
        )

        self.assertEqual([m["email"] for m in members], ["owner@example.com"])
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Membership.objects.get(pk=key.membership_id).role, "manager")

    def test_owner_and_admin_roles_cannot_be_given(self):
        for role in ("owner", "admin"):
            response = self.panel.post(
                "/api/v1/integrations/api-keys/", {"name": "x", "role": role}, format="json"
            )
            self.assertEqual(response.status_code, 400)

    def test_only_owners_and_admins_manage_keys(self):
        manager = User.objects.create_user(email="manager@example.com")
        Membership.objects.create(
            organization=self.org, user=manager, role="manager", status="active"
        )
        client = self.session_client(manager, self.org)

        self.assertEqual(client.get("/api/v1/integrations/api-keys/").status_code, 403)


class UseTests(ApiKeyTestCase):
    def setUp(self):
        super().setUp()
        self.product = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=self.owner
        )

    def test_a_key_reads_and_writes_with_its_role_without_csrf(self):
        client = self.key_client(self.create_key("manager")["token"])

        listed = client.get("/api/v1/products/")
        created = client.post(
            "/api/v1/products/", {"store_id": str(self.store.id), "name": "Plate"}, format="json"
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual([p["name"] for p in listed.json()["results"]], ["Mug"])
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(
            User.objects.get(id=Product.objects.get(name="Plate").created_by_id).is_service_account
        )
        self.assertIsNotNone(ApiKey.objects.get().last_used_at)

    def test_the_role_limits_the_key(self):
        variant = ProductVariant.objects.create(
            organization=self.org, product=self.product, sku="M"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        client = self.key_client(self.create_key("warehouse")["token"])

        product = client.post(
            "/api/v1/products/", {"store_id": str(self.store.id), "name": "X"}, format="json"
        )
        stock = client.post(
            "/api/v1/inventory/adjustments/",
            {
                "warehouse_id": str(warehouse.id),
                "variant_id": str(variant.id),
                "delta": 5,
                "reason": "delivery",
            },
            format="json",
        )

        self.assertEqual(product.status_code, 403)
        self.assertEqual(stock.status_code, 201, stock.data)
        self.assertEqual(
            StockMovement.objects.get().created_by.email.split("@")[1], "api-keys.invalid"
        )

    def test_a_key_never_sees_another_organization(self):
        other_owner = User.objects.create_user(email="other@example.com")
        other = self.organization("other", other_owner)
        other_store = Store.objects.create(organization=other, name="O", slug="o")
        foreign = Product.objects.create(
            organization=other,
            store=other_store,
            name="Secret",
            slug="secret",
            created_by=other_owner,
        )
        client = self.key_client(self.create_key()["token"])

        self.assertEqual(client.get(f"/api/v1/products/{foreign.id}/").status_code, 404)
        self.assertNotIn("Secret", client.get("/api/v1/products/").content.decode())

    def test_administration_is_out_of_reach(self):
        client = self.key_client(self.create_key()["token"])

        for method, path in (
            ("post", "/api/v1/organizations/"),
            ("get", f"/api/v1/organizations/{self.org.id}/members/"),
            ("post", "/api/v1/integrations/api-keys/"),
            ("get", "/api/v1/identity/auth/me/"),
        ):
            with self.subTest(path=path):
                response = getattr(client, method)(
                    path, {"name": "x", "role": "manager"}, format="json"
                )
                self.assertEqual(response.status_code, 403, response.content[:200])
        self.assertEqual(Organization.objects.count(), 1)
        self.assertEqual(ApiKey.objects.count(), 1)

    def test_revoked_expired_and_wrong_keys_are_refused(self):
        revoked = self.create_key()
        self.panel.delete(f"/api/v1/integrations/api-keys/{revoked['id']}/")
        expired = self.create_key(expires_at=(timezone.now() + timedelta(days=1)).isoformat())
        ApiKey.objects.filter(id=expired["id"]).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        valid = self.create_key()["token"]
        wrong_secret = valid[:-4] + ("aaaa" if not valid.endswith("aaaa") else "bbbb")

        for token in (revoked["token"], expired["token"], wrong_secret, "kramio_nothing"):
            with self.subTest(token=token[:20]):
                response = self.key_client(token).get("/api/v1/products/")
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.key_client(valid).get("/api/v1/products/").status_code, 200)
        statuses = {
            k["id"]: k["status"] for k in self.panel.get("/api/v1/integrations/api-keys/").json()
        }
        self.assertEqual((statuses[revoked["id"]], statuses[expired["id"]]), ("revoked", "expired"))

    def test_a_suspended_organization_stops_its_keys(self):
        token = self.create_key()["token"]
        Organization.objects.filter(pk=self.org.pk).update(status="suspended")

        self.assertEqual(self.key_client(token).get("/api/v1/products/").status_code, 401)

    def test_each_guard_alone_stops_the_key(self):
        # Revoking sets the date and suspends the membership; either one is enough.
        for change in (
            lambda key: ApiKey.objects.filter(pk=key.pk).update(revoked_at=timezone.now()),
            lambda key: Membership.objects.filter(pk=key.membership_id).update(status="suspended"),
        ):
            token = self.create_key()["token"]
            key = ApiKey.objects.get(prefix=token.split("_")[1])
            change(key)
            with self.subTest(key=key.prefix):
                self.assertEqual(self.key_client(token).get("/api/v1/products/").status_code, 401)

"""Activity log: automatic entries for panel changes, masking, scope and access."""

from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.activity.tasks import purge_activity
from backend.apps.catalog.models import Product
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class ActivityTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role="owner", status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.panel = self.client_for(self.owner)

    def client_for(self, user, org=None):
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str((org or self.org).id)
        session.save()
        return client

    def create_product(self, client=None, name="Mug"):
        response = (client or self.panel).post(
            "/api/v1/products/", {"store_id": str(self.store.id), "name": name}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]


class CaptureTests(ActivityTestCase):
    def test_a_created_product_is_recorded_with_its_author_and_fields(self):
        product_id = self.create_product()

        entry = ActivityEntry.objects.get(object_type="catalog.product")
        self.assertEqual(
            (entry.action, entry.actor, entry.actor_label, entry.object_id),
            ("created", self.owner, "owner@example.com", product_id),
        )
        self.assertEqual(entry.changes["name"], [None, "Mug"])
        self.assertEqual((entry.method, entry.path), ("POST", "/api/v1/products/"))

    def test_an_update_records_only_the_changed_fields(self):
        product_id = self.create_product()
        url = f"/api/v1/products/{product_id}/"

        self.panel.patch(url, {"name": "Big mug"}, format="json")
        self.panel.patch(url, {"name": "Big mug"}, format="json")  # no change, no entry

        updates = ActivityEntry.objects.filter(action="updated")
        self.assertEqual(updates.count(), 1)
        # The slug follows the name.
        self.assertEqual(
            updates.get().changes, {"name": ["Mug", "Big mug"], "slug": ["mug", "big-mug"]}
        )

    def test_a_deletion_is_recorded(self):
        created = self.panel.post(
            "/api/v1/integrations/api-keys/", {"name": "ERP", "role": "viewer"}, format="json"
        ).data
        endpoint = self.panel.post(
            "/api/v1/integrations/webhooks/",
            {"url": "https://8.8.8.8/hooks", "events": ["order.paid"]},
            format="json",
        ).data

        self.panel.delete(f"/api/v1/integrations/webhooks/{endpoint['id']}/")

        self.assertTrue(
            ActivityEntry.objects.filter(
                action="deleted", object_type="integrations.webhookendpoint"
            ).exists()
        )
        key_entry = ActivityEntry.objects.get(object_type="integrations.apikey")
        self.assertEqual(key_entry.object_id, created["id"])

    def test_secrets_are_masked(self):
        self.panel.post(
            "/api/v1/integrations/webhooks/",
            {"url": "https://8.8.8.8/hooks", "events": ["order.paid"]},
            format="json",
        )
        self.panel.post(
            "/api/v1/integrations/api-keys/", {"name": "ERP", "role": "viewer"}, format="json"
        )

        webhook = ActivityEntry.objects.get(object_type="integrations.webhookendpoint")
        key = ActivityEntry.objects.get(object_type="integrations.apikey")
        self.assertEqual(webhook.changes["secret"], [None, "***"])
        self.assertEqual(key.changes["key_hash"], [None, "***"])
        self.assertNotIn("whsec_", str(webhook.changes))

    def test_an_api_key_is_named_as_the_actor(self):
        token = self.panel.post(
            "/api/v1/integrations/api-keys/", {"name": "ERP", "role": "manager"}, format="json"
        ).data["token"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        client.post(
            "/api/v1/products/", {"store_id": str(self.store.id), "name": "Plate"}, format="json"
        )

        entry = ActivityEntry.objects.get(object_type="catalog.product")
        self.assertEqual((entry.actor_type, entry.actor_label), ("api_key", "API key: ERP"))

    def test_changes_outside_the_panel_are_not_recorded(self):
        # A background job or a shell: no request, so no entry.
        Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Quiet",
            slug="quiet",
            created_by=self.owner,
        )
        # A storefront request (a buyer's cart) is not a panel change either.
        APIClient().post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/", {}, format="json"
        )

        self.assertFalse(ActivityEntry.objects.exists())

    def test_only_write_requests_to_the_panel_api_are_tracked(self):
        seen = []

        def view(request):
            seen.append(capture._active() is not None)
            return HttpResponse()

        middleware = capture.ActivityMiddleware(view)
        factory = RequestFactory()
        for method, path in (
            ("get", "/api/v1/products/"),
            ("post", f"/api/v1/storefront/stores/{self.store.id}/cart/items/"),
            ("post", "/admin/login/"),
            ("patch", "/api/v1/products/x/"),
        ):
            middleware(getattr(factory, method)(path))

        self.assertEqual(seen, [False, False, False, True])

    def test_a_rolled_back_change_leaves_no_entry(self):
        upload = SimpleUploadedFile("p.csv", b"sku,product_name\nA-1,Checked only\n")

        response = self.panel.post(
            "/api/v1/exchange/products/import/",
            {"store_id": str(self.store.id), "file": upload, "dry_run": True},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ActivityEntry.objects.filter(object_type="catalog.product").exists())


class ApiTests(ActivityTestCase):
    def test_owners_see_their_organization_only_with_filters(self):
        self.create_product()
        other_owner = User.objects.create_user(email="other@example.com")
        other = Organization.objects.create(name="Other", slug="other", status="active")
        Membership.objects.create(
            organization=other, user=other_owner, role="owner", status="active"
        )
        other_store = Store.objects.create(organization=other, name="O", slug="o")
        self.client_for(other_owner, other).post(
            "/api/v1/products/", {"store_id": str(other_store.id), "name": "Secret"}, format="json"
        )

        listed = self.panel.get("/api/v1/activity/", {"object_type": "catalog.product"}).json()
        types = self.panel.get("/api/v1/activity/object-types/").json()

        self.assertEqual([e["object_repr"][:3] for e in listed["results"]], ["Mug"])
        self.assertNotIn("Secret", str(listed))
        self.assertIn("catalog.product", types)

    def test_managers_and_api_keys_cannot_read_it(self):
        manager = User.objects.create_user(email="manager@example.com")
        Membership.objects.create(
            organization=self.org, user=manager, role="manager", status="active"
        )
        token = self.panel.post(
            "/api/v1/integrations/api-keys/", {"name": "ERP", "role": "manager"}, format="json"
        ).data["token"]
        keyed = APIClient()
        keyed.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertEqual(self.client_for(manager).get("/api/v1/activity/").status_code, 403)
        self.assertEqual(keyed.get("/api/v1/activity/").status_code, 403)

    def test_old_entries_are_purged(self):
        self.create_product()
        ActivityEntry.objects.update(created_at=timezone.now() - timedelta(days=366))
        self.create_product(name="Fresh")

        purge_activity()

        self.assertEqual(
            list(ActivityEntry.objects.values_list("object_repr", flat=True)),
            ["Fresh (Shop (Acme))"],
        )

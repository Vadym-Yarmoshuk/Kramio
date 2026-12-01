"""Saved filters of the panel lists (plan U3.14b)."""

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.organizations.models import Membership, Organization
from backend.apps.savedfilters.models import SavedFilter

URL = "/api/v1/saved-filters/"


class SavedFilterTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.seller = self.member("seller@example.com", Membership.Role.SALES)

    def member(self, email, role):
        user = User.objects.create_user(email=email, display_name=email.split("@")[0].title())
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def save(self, user, **data):
        body = {"list": "orders", "name": "Paid", "query": {"payment_status": "paid"}, **data}
        return self.client_for(user).post(URL, body, format="json")

    def test_a_member_saves_only_the_lists_filter_keys(self):
        response = self.save(
            self.seller,
            query={"status": "confirmed", "search": " kowal ", "page": "3", "store_id": "x"},
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["query"], {"status": "confirmed", "search": "kowal"})
        self.assertTrue(response.json()["mine"])
        self.assertFalse(response.json()["shared"])

    def test_invalid_values_and_duplicate_names_are_refused(self):
        self.assertEqual(self.save(self.seller, query={"status": "lost"}).status_code, 400)
        self.assertEqual(self.save(self.seller, name="   ").status_code, 400)
        self.assertEqual(self.save(self.seller).status_code, 201)
        self.assertEqual(self.save(self.seller, name=" Paid ").status_code, 409)
        # The same name is fine for another member or another list.
        self.assertEqual(self.save(self.owner).status_code, 201)
        self.assertEqual(self.save(self.seller, list="products", query={}).status_code, 201)

    def test_members_see_their_own_and_shared_filters_only(self):
        self.save(self.owner, name="Team: paid", shared=True)
        self.save(self.owner, name="Owner's private")
        self.save(self.seller, name="Mine")

        names = [
            item["name"]
            for item in self.client_for(self.seller).get(URL, {"list": "orders"}).json()
        ]
        products = self.client_for(self.seller).get(URL, {"list": "products"}).json()

        self.assertEqual(names, ["Mine", "Team: paid"])
        self.assertEqual(products, [])

    def test_only_owners_and_admins_share(self):
        response = self.save(self.seller, shared=True)

        self.assertEqual(response.status_code, 400)
        self.assertIn("shared", response.json())

    def test_only_the_author_changes_a_filter(self):
        shared = self.save(self.owner, shared=True).json()
        url = f"{URL}{shared['id']}/"

        refused = self.client_for(self.seller).patch(url, {"name": "Hijacked"}, format="json")
        renamed = self.client_for(self.owner).patch(url, {"name": "Paid orders"}, format="json")

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(renamed.json()["name"], "Paid orders")

    def test_private_filters_of_others_are_invisible(self):
        private = self.save(self.owner).json()

        response = self.client_for(self.seller).delete(f"{URL}{private['id']}/")

        self.assertEqual(response.status_code, 404)
        self.assertTrue(SavedFilter.objects.filter(pk=private["id"]).exists())

    def test_owners_and_admins_can_remove_a_shared_filter_of_someone_else(self):
        admin = self.member("admin@example.com", Membership.Role.ADMIN)
        shared = self.save(self.owner, shared=True).json()

        seller = self.client_for(self.seller).delete(f"{URL}{shared['id']}/")
        by_admin = self.client_for(admin).delete(f"{URL}{shared['id']}/")

        self.assertEqual(seller.status_code, 403)
        self.assertEqual(by_admin.status_code, 204)
        self.assertFalse(SavedFilter.objects.exists())

    def test_a_viewer_saves_and_deletes_own_filters(self):
        viewer = self.member("viewer@example.com", Membership.Role.VIEWER)
        created = self.save(viewer)

        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            self.client_for(viewer).delete(f"{URL}{created.json()['id']}/").status_code, 204
        )

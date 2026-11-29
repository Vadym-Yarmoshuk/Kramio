"""Saved addresses and the cart kept on the account (plan U3.9b)."""

from django.test import Client

from backend.apps.buyers.models import BuyerAccount, BuyerAddress
from backend.apps.buyers.tests import test_buyers
from backend.apps.carts.models import Cart
from backend.apps.checkout.tests.test_checkout import ADDRESS
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store

NEW_ADDRESS = {**ADDRESS, "line1": "ul. Nowa 5", "phone": "+48 600 111 222"}


class AddressTests(test_buyers.BuyerTestCase):
    def url(self, address_id=None, store=None):
        base = f"/api/v1/storefront/stores/{(store or self.store).id}/account/addresses/"
        return f"{base}{address_id}/" if address_id else base

    def csrf_for(self, client=None):
        return {"HTTP_X_CSRFTOKEN": (client or self.client).cookies["csrftoken"].value}

    def post(self, data, client=None):
        return (client or self.client).post(
            self.url(), data, content_type="application/json", **self.csrf_for(client)
        )

    def test_buyers_save_list_change_and_delete_addresses(self):
        self.sign_in()

        first = self.post(ADDRESS).json()
        second = self.post({**NEW_ADDRESS, "is_default": True}).json()
        changed = self.client.patch(
            self.url(first["id"]),
            {"line2": "m. 4", "is_default": True},
            content_type="application/json",
            **self.csrf_for(),
        ).json()
        listed = self.client.get(self.url()).json()

        self.assertTrue(second["is_default"])
        self.assertEqual(changed["line2"], "m. 4")
        self.assertEqual([row["id"] for row in listed], [first["id"], second["id"]])
        self.assertEqual([row["is_default"] for row in listed], [True, False])
        deleted = self.client.delete(self.url(first["id"]), **self.csrf_for())
        self.assertEqual(deleted.status_code, 204)
        self.assertTrue(BuyerAddress.objects.get(pk=second["id"]).is_default)

    def test_the_same_address_is_saved_once(self):
        self.sign_in()

        self.post(ADDRESS)
        self.post({**ADDRESS, "city": "warszawa "})

        self.assertEqual(BuyerAddress.objects.count(), 1)

    def test_addresses_need_a_buyer_and_stay_in_their_organization(self):
        self.assertEqual(self.client.get(self.url()).status_code, 401)
        self.sign_in()
        address = self.post(ADDRESS).json()
        other_org = Organization.objects.create(name="Other", slug="other-org", status="active")
        other = Store.objects.create(
            organization=other_org, name="Other", slug="other", status=Store.Status.ACTIVE
        )

        self.assertEqual(self.client.get(self.url(store=other)).json(), [])
        response = self.client.delete(self.url(address["id"], store=other), **self.csrf_for())
        self.assertEqual(response.status_code, 404)

    def test_another_buyer_cannot_touch_my_address(self):
        self.sign_in()
        address = self.post(ADDRESS).json()
        stranger = Client(enforce_csrf_checks=True)
        stranger.get(f"{self.base}/cart/")
        self.keycloak.claims.update(sub="buyer-2", email="ben@example.com")
        self.sign_in(stranger)

        response = stranger.patch(
            self.url(address["id"]),
            {"line1": "x"},
            content_type="application/json",
            **self.csrf_for(stranger),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(stranger.get(self.url()).json(), [])

    def test_checkout_can_save_the_delivery_address(self):
        self.sign_in()
        self.add(self.variant)

        response = self.place(shipping_address=NEW_ADDRESS, save_address=True)

        self.assertEqual(response.status_code, 201, response.content)
        saved = BuyerAddress.objects.get()
        self.assertEqual((saved.line1, saved.organization_id), ("ul. Nowa 5", self.org.id))
        self.assertTrue(saved.is_default)

    def test_guests_never_save_addresses(self):
        self.add(self.variant)
        self.place(save_address=True)
        self.assertFalse(BuyerAddress.objects.exists())


class AccountCartTests(test_buyers.BuyerTestCase):
    def cart(self, client=None):
        return (client or self.client).get(f"{self.base}/cart/").json()

    def test_guest_cart_moves_to_the_account_at_sign_in(self):
        self.add(self.variant)

        self.sign_in()

        self.assertEqual(self.cart()["items"][0]["quantity"], 1)
        self.assertEqual(Cart.objects.get(status="active").buyer_account.subject, "buyer-1")

    def test_account_cart_follows_the_buyer_to_another_device(self):
        self.sign_in()
        self.add(self.variant, quantity=2)
        laptop = Client(enforce_csrf_checks=True)
        laptop.get(f"{self.base}/cart/")

        self.sign_in(laptop)

        self.assertEqual(self.cart(laptop)["items"][0]["quantity"], 2)

    def test_guest_lines_join_the_existing_account_cart(self):
        self.sign_in()
        self.add(self.variant, quantity=2)
        laptop = Client(enforce_csrf_checks=True)
        laptop.get(f"{self.base}/cart/")
        csrf = {"HTTP_X_CSRFTOKEN": laptop.cookies["csrftoken"].value}
        laptop.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            content_type="application/json",
            **csrf,
        )

        self.sign_in(laptop)

        self.assertEqual(self.cart(laptop)["items"][0]["quantity"], 3)
        self.assertEqual(Cart.objects.filter(status="active").count(), 1)

    def test_after_sign_out_the_browser_does_not_show_the_account_cart(self):
        self.sign_in()
        self.add(self.variant, quantity=2)
        csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

        self.client.post(f"{self.base}/account/logout/", **csrf)

        self.assertEqual(self.cart()["items"], [])
        self.assertEqual(
            Cart.objects.get(buyer_account=BuyerAccount.objects.get()).items.count(), 1
        )

    def test_signed_in_checkout_uses_and_converts_the_account_cart(self):
        self.sign_in()
        self.add(self.variant)

        response = self.place()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Cart.objects.get(buyer_account__isnull=False).status, "converted")

    def test_next_buyer_on_the_same_browser_does_not_get_the_previous_cart(self):
        self.sign_in()
        self.add(self.variant, quantity=2)
        csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}
        self.client.post(f"{self.base}/account/logout/", **csrf)
        self.keycloak.claims.update(sub="buyer-2", email="ben@example.com")
        # The second buyer already has a cart on the account (another device).
        laptop = Client(enforce_csrf_checks=True)
        laptop.get(f"{self.base}/cart/")
        self.sign_in(laptop)
        laptop.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(self.ebook.id), "quantity": 1},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=laptop.cookies["csrftoken"].value,
        )

        self.sign_in()

        self.assertEqual([line["sku"] for line in self.cart()["items"]], ["EBOOK-1"])
        first = Cart.objects.get(buyer_account__subject="buyer-1")
        self.assertEqual((first.status, first.items.get().quantity), ("active", 2))

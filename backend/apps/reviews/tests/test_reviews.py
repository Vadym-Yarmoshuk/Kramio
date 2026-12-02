"""Product reviews (plan U3.11)."""

import uuid

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.buyers import oidc
from backend.apps.buyers.models import BuyerAccount
from backend.apps.buyers.services import delete_account, export_account
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.events.models import OutboxEvent
from backend.apps.notifications import handlers
from backend.apps.notifications.models import Notification
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.reviews.models import Review
from backend.apps.seo.services import page_meta
from backend.apps.stores.models import Store

REVIEW = {"rating": 4, "title": "Solid mug", "body": "Keeps coffee hot."}


@override_settings(BUYER_ACCOUNTS_ENABLED=True)
class ReviewTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Mug",
            slug="mug",
            product_type=Product.Type.DIGITAL,
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=self.product, sku="MUG-1"
        )
        Price.objects.create(
            organization=self.org, variant=self.variant, amount="10.00", currency="PLN"
        )
        self.buyer = BuyerAccount.objects.create(
            subject="buyer-1", email="ewa@example.com", first_name="Ewa", last_name="Kowalska"
        )
        self.url = f"/api/v1/storefront/stores/{self.store.id}/products/{self.product.id}/reviews/"

    def member(self, email, role):
        user = User.objects.create_user(email=email)
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return user

    def panel(self, user):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def shop(self, buyer=None):
        client = Client()
        if buyer is not None:
            session = client.session
            session[oidc.SESSION_BUYER] = str(buyer.id)
            session.save()
        return client

    def purchase(self, status=Order.Status.SHIPPED, buyer=None, product=None):
        customer, _ = Customer.objects.get_or_create(organization=self.org, email="ewa@example.com")
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            status=status,
            buyer_account=buyer or self.buyer,
        )
        variant = self.variant if product is None else product.variants.first()
        OrderItem.objects.create(
            order=order,
            variant=variant,
            product_name="Mug",
            sku=variant.sku,
            quantity=1,
            unit_price="10.00",
        )
        return order

    def write(self, buyer=None, data=None):
        return self.shop(buyer or self.buyer).post(
            self.url, data or REVIEW, content_type="application/json"
        )


class WritingTests(ReviewTestCase):
    def test_a_buyer_who_received_the_product_writes_a_review(self):
        order = self.purchase()

        response = self.write()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "pending")
        review = Review.objects.get()
        self.assertEqual(
            (review.author_name, review.order, review.store), ("Ewa K.", order, self.store)
        )
        event = OutboxEvent.objects.get(event_type="review.submitted")
        self.assertEqual(event.aggregate_id, review.id)

    def test_who_cannot_write(self):
        self.assertEqual(
            self.shop().post(self.url, REVIEW, content_type="application/json").status_code, 401
        )
        self.assertEqual(self.write().status_code, 403)  # no order
        self.purchase(status=Order.Status.CONFIRMED)
        self.assertEqual(self.write().status_code, 403)  # not received yet
        other = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Cup",
            slug="cup",
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        ProductVariant.objects.create(organization=self.org, product=other, sku="CUP-1")
        self.purchase(product=other)
        self.assertEqual(self.write().status_code, 403)  # bought another product
        stranger = BuyerAccount.objects.create(subject="buyer-2", email="x@example.com")
        self.purchase(buyer=stranger)
        self.assertEqual(self.write().status_code, 403)  # someone else's order
        self.assertFalse(Review.objects.exists())

    def test_one_review_per_buyer_but_a_rejected_one_can_be_sent_again(self):
        self.purchase(status=Order.Status.COMPLETED)
        self.write()
        self.assertEqual(self.write().status_code, 409)

        review = Review.objects.get()
        review.status, review.rejection_reason = Review.Status.REJECTED, "Insults"
        review.save()
        response = self.write(data={**REVIEW, "title": "Better words"})

        self.assertEqual(response.status_code, 201)
        review.refresh_from_db()
        self.assertEqual(
            (review.status, review.rejection_reason, review.title), ("pending", "", "Better words")
        )

    def test_input_is_checked(self):
        self.purchase()
        self.assertEqual(self.write(data={**REVIEW, "rating": 6}).status_code, 400)
        self.assertEqual(self.write(data={**REVIEW, "body": "x" * 2001}).status_code, 400)
        missing = f"/api/v1/storefront/stores/{self.store.id}/products/{uuid.uuid4()}/reviews/"
        self.assertEqual(self.shop(self.buyer).get(missing).status_code, 404)


class PublicTests(ReviewTestCase):
    def review(self, rating, status=Review.Status.APPROVED, n=0):
        buyer = BuyerAccount.objects.create(subject=f"b-{rating}-{n}-{status}", email=f"{n}@x.test")
        return Review.objects.create(
            organization=self.org,
            store=self.store,
            product=self.product,
            buyer=buyer,
            rating=rating,
            title=f"T{rating}",
            body="B",
            status=status,
        )

    def test_only_published_reviews_count_and_show(self):
        self.review(5)
        self.review(4, n=1)
        self.review(4, n=2)
        self.review(1, status=Review.Status.PENDING)
        self.review(1, status=Review.Status.REJECTED)

        body = self.shop().get(self.url).json()

        self.assertEqual((body["average"], body["count"]), ("4.3", 3))
        self.assertEqual(body["distribution"], {"5": 1, "4": 2, "3": 0, "2": 0, "1": 0})
        self.assertEqual(sorted(r["rating"] for r in body["results"]), [4, 4, 5])
        self.assertTrue(all(r["verified"] for r in body["results"]))
        self.assertEqual(body["viewer"], {"signed_in": False, "can_review": False, "review": None})

    def test_the_viewer_sees_their_own_review_and_whether_they_can_write(self):
        self.purchase()
        self.assertTrue(self.shop(self.buyer).get(self.url).json()["viewer"]["can_review"])

        self.write()
        viewer = self.shop(self.buyer).get(self.url).json()["viewer"]

        self.assertFalse(viewer["can_review"])
        self.assertEqual(viewer["review"]["status"], "pending")

    def test_the_product_carries_its_rating_in_lists_detail_and_seo(self):
        self.review(5)
        self.review(4, n=1)
        base = f"/api/v1/storefront/stores/{self.store.id}/products/"

        listed = self.shop().get(base).json()["results"][0]["rating"]
        detail = self.shop().get(f"{base}mug/").json()["rating"]
        meta = page_meta(self.store.id, "product/mug")

        self.assertEqual(listed, {"average": "4.5", "count": 2})
        self.assertEqual(detail, {"average": "4.5", "count": 2})
        self.assertEqual(meta.json_ld["aggregateRating"]["ratingValue"], "4.5")
        self.assertEqual(meta.json_ld["aggregateRating"]["reviewCount"], 2)


class ModerationTests(ReviewTestCase):
    def setUp(self):
        super().setUp()
        self.purchase()
        self.write()
        self.review = Review.objects.get()
        self.moderate = f"/api/v1/reviews/{self.review.id}/moderate/"

    def test_approval_publishes_and_refreshes_the_cached_product(self):
        product_url = f"/api/v1/storefront/stores/{self.store.id}/products/mug/"
        self.assertEqual(self.shop().get(product_url).json()["rating"]["count"], 0)  # cached now

        response = self.panel(self.owner).post(self.moderate, {"action": "approve"}, format="json")

        self.assertEqual(response.json()["status"], "approved")
        self.assertEqual(self.shop().get(product_url).json()["rating"]["count"], 1)
        self.review.refresh_from_db()
        self.assertEqual(self.review.moderated_by, self.owner)

    def test_a_rejection_needs_a_reason_the_buyer_sees(self):
        client = self.panel(self.owner)
        self.assertEqual(
            client.post(self.moderate, {"action": "reject"}, format="json").status_code, 400
        )

        client.post(self.moderate, {"action": "reject", "reason": "Off topic"}, format="json")

        viewer = self.shop(self.buyer).get(self.url).json()["viewer"]
        self.assertEqual(
            (viewer["review"]["status"], viewer["review"]["rejection_reason"]),
            ("rejected", "Off topic"),
        )
        self.assertTrue(viewer["can_review"])  # may send it again

    def test_the_store_answers_publicly(self):
        client = self.panel(self.owner)
        client.post(self.moderate, {"action": "approve"}, format="json")

        client.patch(
            f"/api/v1/reviews/{self.review.id}/reply/", {"reply": "Thank you!"}, format="json"
        )

        result = self.shop().get(self.url).json()["results"][0]
        self.assertEqual(result["reply"], "Thank you!")
        self.assertIsNotNone(result["replied_at"])

    def test_roles_and_listing(self):
        seller = self.member("seller@example.com", Membership.Role.SALES)
        denied = self.panel(seller).post(self.moderate, {"action": "approve"}, format="json")
        self.assertEqual(denied.status_code, 403)

        listed = self.panel(seller).get("/api/v1/reviews/", {"status": "pending"}).json()

        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["results"][0]["product_name"], "Mug")
        self.review.refresh_from_db()
        self.assertEqual(self.review.status, Review.Status.PENDING)

    def test_catalog_roles_get_a_notice(self):
        keeper = self.member("keeper@example.com", Membership.Role.WAREHOUSE)
        event = OutboxEvent.objects.get(event_type="review.submitted")

        handlers.review_submitted(event)
        handlers.review_submitted(event)

        notices = Notification.objects.filter(kind=Notification.Kind.REVIEW_SUBMITTED)
        self.assertEqual([n.user for n in notices], [self.owner])
        self.assertEqual(notices.get().params, {"product": "Mug", "rating": 4})
        self.assertFalse(Notification.objects.filter(user=keeper).exists())


class BuyerDataTests(ReviewTestCase):
    def test_reviews_are_exported_and_deleted_with_the_account(self):
        self.purchase()
        self.write()

        exported = export_account(self.buyer, self.store)
        self.assertEqual(exported["reviews"][0]["title"], "Solid mug")

        result = delete_account(self.buyer)

        self.assertEqual(result["reviews"], 1)
        self.assertFalse(Review.objects.exists())

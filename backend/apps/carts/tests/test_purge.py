from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from backend.apps.accounts.models import User
from backend.apps.carts.models import Cart, CartItem
from backend.apps.carts.services import purge_carts
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class PurgeCartsTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(organization=self.org, name="Shop", slug="shop")
        user = User.objects.create_user(email="o@example.com", password="x")
        product = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=user
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="MUG"
        )
        self.now = timezone.now()
        self.counter = 0

    def cart(
        self, status=Cart.Status.ACTIVE, age=timedelta(0), expires_in=timedelta(days=30), items=0
    ):
        self.counter += 1
        cart = Cart.objects.create(
            organization=self.org,
            store=self.store,
            guest_token_hash=f"{self.counter:064d}",
            status=status,
            expires_at=self.now + expires_in,
        )
        Cart.objects.filter(pk=cart.pk).update(created_at=self.now - age, updated_at=self.now - age)
        if items:
            CartItem.objects.create(cart=cart, variant=self.variant, quantity=items)
        return cart

    def test_only_unusable_carts_are_deleted(self):
        keep = [
            self.cart(items=1, age=timedelta(days=5)),  # shopping in progress
            self.cart(age=timedelta(hours=2)),  # empty but fresh
            self.cart(status=Cart.Status.CONVERTED, age=timedelta(days=3)),  # recent order
        ]
        drop = [
            self.cart(items=1, expires_in=-timedelta(minutes=1)),  # expired
            self.cart(age=timedelta(days=2)),  # empty, old
            self.cart(status=Cart.Status.EXPIRED),
            self.cart(status=Cart.Status.CONVERTED, age=timedelta(days=31)),
        ]

        purge_carts(self.now)

        remaining = set(Cart.objects.values_list("pk", flat=True))
        self.assertEqual(remaining, {cart.pk for cart in keep})
        self.assertFalse(remaining & {cart.pk for cart in drop})

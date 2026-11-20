"""Smoke test for Django admin: every registered model's pages must render."""

from django.contrib import admin
from django.test import TestCase
from django.urls import reverse

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class AdminPagesTests(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser(email="root@example.com", password="x")
        self.client.force_login(self.root)
        organization = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(organization=organization, name="Sklep", slug="sklep")
        self.product = Product.objects.create(
            organization=organization,
            store=self.store,
            name="Kubek",
            slug="kubek",
            created_by=self.root,
        )
        customer = Customer.objects.create(organization=organization, email="buyer@example.com")
        self.order = Order.objects.create(
            organization=organization, store=self.store, customer=customer, currency="PLN"
        )

    def test_every_changelist_and_add_page_renders(self):
        for model in admin.site._registry:
            info = (model._meta.app_label, model._meta.model_name)
            with self.subTest(model=model.__name__):
                changelist = self.client.get(reverse("admin:{}_{}_changelist".format(*info)))
                self.assertEqual(changelist.status_code, 200)
                add = self.client.get(reverse("admin:{}_{}_add".format(*info)))
                # Some models are read-only in admin on purpose (403).
                self.assertIn(add.status_code, (200, 403))

    def test_change_pages_render(self):
        for instance in (self.root, self.store, self.product, self.order):
            info = (instance._meta.app_label, instance._meta.model_name)
            with self.subTest(model=type(instance).__name__):
                response = self.client.get(
                    reverse("admin:{}_{}_change".format(*info), args=[instance.pk])
                )
                self.assertEqual(response.status_code, 200)

import types

from django.apps import apps
from django.test import SimpleTestCase, TestCase, modify_settings, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.extensions.base import ExtensionConfig, extension_configs
from backend.apps.extensions.env import extension_apps_from_env
from backend.apps.extensions.urls import extension_urlpatterns
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store

EXAMPLE = "backend.apps.extensions.tests.example_extension"


def urlconf_with_extensions():
    """A URLconf built after the test installed the example extension."""
    from config import urls as core_urls

    module = types.ModuleType("test_urlconf_with_extensions")
    module.urlpatterns = [*core_urls.urlpatterns, *extension_urlpatterns()]
    return module


class EnvironmentTests(SimpleTestCase):
    def test_parses_a_comma_separated_list_in_order_without_duplicates(self):
        self.assertEqual(
            extension_apps_from_env(
                " kramio_pro.billing, ,kramio_pro.payments,kramio_pro.billing "
            ),
            ["kramio_pro.billing", "kramio_pro.payments"],
        )

    def test_empty_means_no_extensions(self):
        self.assertEqual(extension_apps_from_env(""), [])

    def test_installed_extensions_are_exactly_those_in_the_environment(self):
        # Empty in the Core's CI; the Pro modules when they are mounted for development.
        installed = [config.name for config in extension_configs()]
        self.assertEqual(installed, extension_apps_from_env())


class PrefixTests(SimpleTestCase):
    def config(self, prefix):
        config = ExtensionConfig.__new__(ExtensionConfig)
        config.name, config.label, config.api_prefix = "x.ext", "ext", prefix
        return config

    def test_core_prefixes_are_reserved(self):
        with self.assertRaisesMessage(ValueError, "Core prefix"):
            self.config("orders").get_api_prefix()

    def test_prefix_must_be_url_safe(self):
        with self.assertRaisesMessage(ValueError, "Invalid api_prefix"):
            self.config("../admin").get_api_prefix()

    def test_label_is_the_default_prefix(self):
        self.assertEqual(self.config(None).get_api_prefix(), "ext")


@modify_settings(INSTALLED_APPS={"append": EXAMPLE})
class InstalledExtensionTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.other = Organization.objects.create(name="Other", slug="other", status="active")
        self.store = Store.objects.create(organization=self.org, name="Shop", slug="shop")
        Store.objects.create(organization=self.other, name="Foreign", slug="foreign")

    def client_for(self, role):
        user = User.objects.create_user(email=f"{role}@example.com", password="x")
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def test_the_extension_app_is_discovered(self):
        self.assertIn(EXAMPLE, [config.name for config in extension_configs()])
        self.assertTrue(apps.is_installed(EXAMPLE))

    def test_api_urls_are_mounted_under_the_extension_prefix(self):
        with override_settings(ROOT_URLCONF=urlconf_with_extensions()):
            response = self.client_for(Membership.Role.VIEWER).get("/api/v1/example/notes/")

        self.assertEqual(response.status_code, 200)
        # The extension sees only the current tenant's data through the Core helpers.
        self.assertEqual(response.data["organization_id"], str(self.org.id))
        self.assertEqual(response.data["stores"], [str(self.store.id)])

    def test_extension_capabilities_guard_writes(self):
        with override_settings(ROOT_URLCONF=urlconf_with_extensions()):
            viewer = self.client_for(Membership.Role.VIEWER).post("/api/v1/example/notes/")
            admin = self.client_for(Membership.Role.ADMIN).post("/api/v1/example/notes/")

        self.assertEqual(viewer.status_code, 403)
        self.assertEqual(admin.status_code, 201)

    def test_extension_endpoints_require_a_selected_organization(self):
        user = User.objects.create_user(email="nobody@example.com", password="x")
        client = APIClient()
        client.force_authenticate(user=user)
        with override_settings(ROOT_URLCONF=urlconf_with_extensions()):
            response = client.get("/api/v1/example/notes/")
        self.assertEqual(response.status_code, 400)

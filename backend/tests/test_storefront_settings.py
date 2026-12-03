"""Panel and storefront hosts come from their base URLs."""

from django.test import SimpleTestCase

from .test_production_settings import load_settings

PRINT_HOSTS = (
    "import django; django.setup(); from django.conf import settings as s; "
    "print(s.PLATFORM_HOSTS, s.STOREFRONT_BASE_URL)"
)


class StorefrontSettingsTests(SimpleTestCase):
    def test_both_public_hosts_are_allowed_without_listing_them(self):
        result = load_settings(
            DJANGO_ALLOWED_HOSTS="backend",
            APP_BASE_URL="https://app.example.com",
            STOREFRONT_BASE_URL="https://shop.example.com/",
            _code=PRINT_HOSTS,
        )

        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        self.assertIn("'backend', 'app.example.com', 'shop.example.com'", result.stdout)
        self.assertIn("https://shop.example.com\n", result.stdout)

    def test_single_host_setup_uses_the_panel_address(self):
        result = load_settings(
            APP_BASE_URL="https://example.com", STOREFRONT_BASE_URL=None, _code=PRINT_HOSTS
        )

        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        self.assertIn("https://example.com\n", result.stdout)

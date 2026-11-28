"""Production settings refuse the public development defaults."""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
SAFE = {
    "DJANGO_DEBUG": "0",
    "DJANGO_SECRET_KEY": "a-real-secret-key-for-the-test",
    "POSTGRES_PASSWORD": "real-db-password",
    "OIDC_CLIENT_SECRET": "real-oidc-secret",
    "OBJECT_STORAGE_SECRET_KEY": "real-storage-secret",
    "CELERY_BROKER_URL": "amqp://kramio:real@rabbitmq:5672//",
}


def load_settings(_code="import django; django.setup()", **overrides):
    """Runs `_code` in a fresh interpreter with these settings; None removes a variable."""
    env = {**os.environ, **SAFE, **overrides, "DJANGO_SETTINGS_MODULE": "config.settings"}
    env = {name: value for name, value in env.items() if value is not None}
    env["PYTHONPATH"] = f"{ROOT / 'backend'}{os.pathsep}{env.get('PYTHONPATH', '')}"
    return subprocess.run(
        [sys.executable, "-c", _code],
        env=env,
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
    )


class ProductionSettingsTests(SimpleTestCase):
    def test_real_values_start(self):
        result = load_settings()
        self.assertEqual(result.returncode, 0, result.stderr[-500:])

    def test_development_defaults_are_refused_by_name_only(self):
        result = load_settings(
            OIDC_CLIENT_SECRET="local-development-only-client-secret",
            POSTGRES_PASSWORD="commerce-local-only",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("OIDC_CLIENT_SECRET, POSTGRES_PASSWORD", result.stderr)
        self.assertNotIn(
            "local-development-only-client-secret", result.stderr.split("ImproperlyConfigured")[-1]
        )

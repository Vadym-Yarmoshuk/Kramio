import json
import logging
from unittest import mock

from django.test import SimpleTestCase, TestCase

from backend.apps.observability import health
from backend.apps.observability.logging import JsonFormatter
from backend.apps.observability.request_id import RequestIDLogFilter


class RequestIDTests(SimpleTestCase):
    def test_every_response_gets_a_request_id(self):
        response = self.client.get("/api/health/live/")
        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f]{32}$")

    def test_a_valid_incoming_id_is_kept(self):
        response = self.client.get("/api/health/live/", HTTP_X_REQUEST_ID="nginx-abc123def456")
        self.assertEqual(response["X-Request-ID"], "nginx-abc123def456")

    def test_an_invalid_incoming_id_is_replaced(self):
        forged = 'x" level=CRITICAL msg="forged'
        response = self.client.get("/api/health/live/", HTTP_X_REQUEST_ID=forged)
        self.assertNotEqual(response["X-Request-ID"], forged)
        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f]{32}$")

    def test_log_lines_inside_a_request_carry_its_id(self):
        seen = []

        class Capture(logging.Handler):
            def emit(self, record):
                seen.append(record.request_id)

        handler = Capture()
        handler.addFilter(RequestIDLogFilter())
        logger = logging.getLogger("backend.apps.observability.health")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)

        failing_only = {"cache": mock.Mock(side_effect=RuntimeError)}
        with mock.patch.dict(health.CHECKS, failing_only, clear=True):
            response = self.client.get("/api/health/ready/", HTTP_X_REQUEST_ID="trace-0001-abcd")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(seen, ["trace-0001-abcd"])


class JsonFormatterTests(SimpleTestCase):
    def test_formats_one_json_object_with_extras_and_exception(self):
        record = logging.makeLogRecord(
            {"name": "orders", "levelname": "ERROR", "msg": "Payment %s failed", "args": ("p1",)}
        )
        record.request_id = "abc12345"
        record.order_id = "o-1"
        try:
            raise ValueError("boom")
        except ValueError:
            import sys

            record.exc_info = sys.exc_info()

        entry = json.loads(JsonFormatter().format(record))

        self.assertEqual(entry["message"], "Payment p1 failed")
        self.assertEqual(entry["level"], "ERROR")
        self.assertEqual(entry["request_id"], "abc12345")
        self.assertEqual(entry["order_id"], "o-1")
        self.assertIn("ValueError: boom", entry["exception"])


class HealthTests(TestCase):
    def test_live_needs_no_dependencies(self):
        response = self.client.get("/api/health/live/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertIn("no-cache", response["Cache-Control"])

    def test_the_legacy_health_url_still_works(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_ready_checks_the_database_and_the_cache(self):
        response = self.client.get("/api/health/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"status": "ok", "checks": {"database": "ok", "cache": "ok"}}
        )

    def test_ready_reports_a_failure_without_details(self):
        failing = mock.Mock(side_effect=RuntimeError("password=secret host=db.internal"))
        with mock.patch.dict(health.CHECKS, {"database": failing}):
            response = self.client.get("/api/health/ready/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"], {"database": "error", "cache": "ok"})
        self.assertNotIn("secret", response.content.decode())

    def test_health_endpoints_are_read_only(self):
        self.assertEqual(self.client.post("/api/health/ready/").status_code, 405)

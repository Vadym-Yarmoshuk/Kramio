"""Error reporting: off without a DSN, and no personal data or secrets in the events."""

from unittest import mock

import sentry_sdk
from django.test import SimpleTestCase
from sentry_sdk.transport import Transport

from backend.apps.observability import errors
from backend.apps.observability.request_id import _current


class MemoryTransport(Transport):
    """Keeps the events instead of sending them."""

    def __init__(self, options=None):
        super().__init__(options)
        self.events = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.type == "event":
                self.events.append(item.payload.json)


def an_event():
    return {
        "request": {
            "url": "https://shop.example.com/api/v1/shipping/webhooks/inpost/?key=secret-key",
            "query_string": "key=secret-key&page=2",
            "cookies": {"commerce_session": "abc"},
            "data": {"email": "anna@example.com", "address": "ul. Prosta 1"},
            "env": {"REMOTE_ADDR": "203.0.113.7"},
            "headers": {
                "User-Agent": "Mozilla/5.0",
                "Authorization": "Bearer token",
                "X-Order-Token": "order-secret",
                "Cookie": "commerce_session=abc",
                "X-CSRFToken": "csrf",
            },
        },
        "user": {"email": "anna@example.com", "ip_address": "203.0.113.7"},
    }


class ScrubTests(SimpleTestCase):
    def test_personal_data_and_secrets_are_removed(self):
        event = errors.scrub(an_event())

        request = event["request"]
        self.assertNotIn("cookies", request)
        self.assertNotIn("data", request)
        self.assertNotIn("env", request)
        self.assertNotIn("user", event)
        self.assertEqual(request["headers"], {"User-Agent": "Mozilla/5.0"})
        self.assertEqual(request["query_string"], "key=[removed]&page=[removed]")
        self.assertEqual(
            request["url"], "https://shop.example.com/api/v1/shipping/webhooks/inpost/"
        )
        self.assertNotIn("secret-key", str(event))
        self.assertNotIn("anna@example.com", str(event))

    def test_request_id_is_a_tag(self):
        token = _current.set("req-12345678")
        try:
            event = errors.scrub({})
        finally:
            _current.reset(token)

        self.assertEqual(event["tags"], {"request_id": "req-12345678"})


class InitTests(SimpleTestCase):
    def test_off_without_a_dsn(self):
        with (
            mock.patch.dict("os.environ", {"SENTRY_DSN": ""}),
            mock.patch.object(sentry_sdk, "init") as init,
        ):
            self.assertFalse(errors.init_error_reporting(debug=False, version="1.0.0"))
        init.assert_not_called()

    def test_reported_errors_carry_no_personal_data(self):
        transport = MemoryTransport()
        environment = {"SENTRY_DSN": "https://public@errors.example.com/1"}
        real_init = sentry_sdk.init
        with (
            mock.patch.dict("os.environ", environment),
            mock.patch.object(
                sentry_sdk, "init", lambda **options: real_init(transport=transport, **options)
            ),
        ):
            self.assertTrue(errors.init_error_reporting(debug=False, version="1.2.3"))
        try:
            with sentry_sdk.new_scope() as scope:
                scope.set_user({"email": "anna@example.com"})
                try:
                    raise ValueError("boom")
                except ValueError:
                    sentry_sdk.capture_exception()
            sentry_sdk.flush()
        finally:
            sentry_sdk.init(dsn=None)  # switch the SDK off again for the other tests

        event = transport.events[0]
        self.assertEqual(event["release"], "kramio@1.2.3")
        self.assertEqual(event["environment"], "production")
        self.assertNotIn("user", event)
        frames = event["exception"]["values"][0]["stacktrace"]["frames"]
        self.assertFalse(any("vars" in frame for frame in frames))


class RequestErrorTests(SimpleTestCase):
    databases = {"default"}

    def test_a_failing_request_is_reported_without_secrets(self):
        from django.test import Client

        transport = MemoryTransport()
        real_init = sentry_sdk.init
        with (
            mock.patch.dict("os.environ", {"SENTRY_DSN": "https://public@errors.example.com/1"}),
            mock.patch.object(
                sentry_sdk, "init", lambda **options: real_init(transport=transport, **options)
            ),
        ):
            errors.init_error_reporting(debug=False, version="1.0.0")
        client = Client(raise_request_exception=False)
        client.cookies["commerce_session"] = "session-secret"
        try:
            with mock.patch(
                "backend.apps.carts.api._store_or_404", side_effect=RuntimeError("boom")
            ):
                response = client.get(
                    "/api/v1/storefront/stores/00000000-0000-0000-0000-000000000001/cart/?key=url-secret",
                    HTTP_X_ORDER_TOKEN="order-secret",
                    HTTP_X_REQUEST_ID="req-abcdef12",
                )
            sentry_sdk.flush()
        finally:
            sentry_sdk.init(dsn=None)

        self.assertEqual(response.status_code, 500)
        event = transport.events[0]
        text = str(event)
        for secret in ("session-secret", "url-secret", "order-secret"):
            self.assertNotIn(secret, text)
        self.assertEqual(event["tags"]["request_id"], "req-abcdef12")
        self.assertEqual(event["exception"]["values"][0]["value"], "boom")

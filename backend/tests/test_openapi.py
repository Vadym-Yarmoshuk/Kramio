import re

from django.test import SimpleTestCase
from django.urls import URLPattern, URLResolver, get_resolver

# API routes that are not JSON endpoints, with the reason.
NOT_IN_SCHEMA = {
    "api/v1/identity/auth/login/": "redirect to Keycloak (OIDC)",
    "api/v1/identity/auth/oidc/callback/": "redirect back from Keycloak (OIDC)",
    "api/v1/identity/auth/csrf/": "sets the CSRF cookie for the SPA",
    "api/v1/storefront/stores/<uuid:store_id>/account/login/": "buyer: redirect to Keycloak",
    "api/v1/storefront/auth/callback/": "buyer: redirect back from Keycloak",
    "api/v1/storefront/auth/handoff/": "buyer: one-time sign-in on a store domain (redirect)",
    "api/v1/storefront/auth/relay/": "buyer: account deletion page from a store domain (redirect)",
}


def api_routes():
    def walk(resolver, prefix=""):
        for pattern in resolver.url_patterns:
            if isinstance(pattern, URLResolver):
                yield from walk(pattern, prefix + str(pattern.pattern))
            elif isinstance(pattern, URLPattern):
                yield prefix + str(pattern.pattern)

    return {route for route in walk(get_resolver()) if route.startswith("api/v1/")}


def as_openapi_path(route: str) -> str:
    """`api/v1/stores/<uuid:store_id>/` → `/api/v1/stores/{store_id}/`."""
    return "/" + re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", route)


class OpenApiSchemaTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from drf_spectacular.generators import SchemaGenerator

        cls.schema = SchemaGenerator().get_schema(request=None, public=True)

    def test_every_api_endpoint_is_documented(self):
        documented = set(self.schema["paths"])
        missing = sorted(
            route
            for route in api_routes()
            if route not in NOT_IN_SCHEMA and as_openapi_path(route) not in documented
        )
        self.assertEqual(missing, [], "Add @extend_schema / an API view for these routes.")

    def test_every_operation_documents_a_success_response(self):
        for path, operations in self.schema["paths"].items():
            for method, operation in operations.items():
                with self.subTest(path=path, method=method):
                    codes = {int(code) for code in operation["responses"]}
                    self.assertTrue(any(200 <= code < 300 for code in codes), codes)

    def test_storefront_operations_need_no_login(self):
        for path, operations in self.schema["paths"].items():
            if not path.startswith("/api/v1/storefront/"):
                continue
            for method, operation in operations.items():
                with self.subTest(path=path, method=method):
                    self.assertIn({}, operation.get("security", [{}]))

    def test_schema_and_docs_are_served(self):
        schema = self.client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(schema.status_code, 200)
        self.assertEqual(schema.json()["info"]["title"], "Kramio API")
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)

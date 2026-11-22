"""Extension points for modules that live outside the Core (for example the Pro package).

An extension is a regular Django app listed in the KRAMIO_EXTENSIONS environment
variable. Its AppConfig subclasses ExtensionConfig to plug into the Core:

    # kramio_pro/billing/apps.py
    from backend.apps.extensions.base import ExtensionConfig

    class BillingConfig(ExtensionConfig):
        name = "kramio_pro.billing"
        api_urls = "kramio_pro.billing.urls"   # mounted at /api/v1/billing/
        api_prefix = "billing"

        def ready(self):
            register_capability("manage_billing", {"owner"})     # tenancy.capabilities
            register_limit_checker(check_plan_limits)            # tenancy.limits

Other hooks need no registration: a `handlers.py` module with `@subscribe(...)`
receives outbox events, and models with `objects = TenantManager()` get tenant scoping.

The Core never imports extension code; extensions import only the Core's public
helpers (tenancy, events). See docs/extensions.md.
"""

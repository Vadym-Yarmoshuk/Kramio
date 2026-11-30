"""AppConfig base class for extension apps."""

from __future__ import annotations

import re

from django.apps import AppConfig, apps

_PREFIX = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# Prefixes the Core already uses under /api/v1/.
RESERVED_PREFIXES = frozenset(
    {
        "identity",
        "organizations",
        "stores",
        "products",
        "categories",
        "warehouses",
        "inventory",
        "orders",
        "payments",
        "storefront",
        "shipping",
        "exchange",
        "integrations",
        "activity",
        "privacy",
    }
)


class ExtensionConfig(AppConfig):
    """Subclass this in an extension's apps.py to plug into the Core."""

    # Django picks an app's config automatically only when apps.py has exactly one
    # default AppConfig subclass. Importing this base class would add a second one, so
    # the base is never a default and every subclass is (unless it says otherwise).
    default = False

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if "default" not in cls.__dict__:
            cls.default = True

    #: Dotted path of a URLconf module to mount under /api/v1/<api_prefix>/.
    api_urls: str | None = None
    #: URL prefix; defaults to the app label with "_" replaced by "-".
    api_prefix: str | None = None
    #: False keeps organization API keys out of these endpoints (billing, administration).
    api_key_access: bool = True

    def get_api_prefix(self) -> str:
        prefix = self.api_prefix or self.label.replace("_", "-")
        if not _PREFIX.match(prefix):
            raise ValueError(f"Invalid api_prefix {prefix!r} for extension {self.name}.")
        if prefix in RESERVED_PREFIXES:
            raise ValueError(f"Extension {self.name} cannot use the Core prefix {prefix!r}.")
        return prefix


def extension_configs() -> list[ExtensionConfig]:
    return [config for config in apps.get_app_configs() if isinstance(config, ExtensionConfig)]

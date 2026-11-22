from backend.apps.extensions.base import ExtensionConfig
from backend.apps.organizations.models import Membership
from backend.apps.tenancy.capabilities import register_capability

PUBLISH_NOTES = "example.publish_notes"


class ExampleExtensionConfig(ExtensionConfig):
    name = "backend.apps.extensions.tests.example_extension"
    label = "example_extension"
    api_urls = "backend.apps.extensions.tests.example_extension.urls"
    api_prefix = "example"

    def ready(self):
        register_capability(PUBLISH_NOTES, {Membership.Role.OWNER, Membership.Role.ADMIN})

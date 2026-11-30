from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.integrations"
    label = "integrations"
    verbose_name = "Integrations (API keys)"

    def ready(self):
        # Registers the "Bearer" security scheme for the OpenAPI schema.
        from backend.apps.integrations import schema  # noqa: F401

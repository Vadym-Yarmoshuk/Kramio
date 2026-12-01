from django.apps import AppConfig


class CatalogConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.catalog"

    def ready(self):
        from backend.apps.catalog import cache

        cache.connect()  # the storefront catalog cache follows every change (plan U2.8)

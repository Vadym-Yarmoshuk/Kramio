from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class EventsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.events"
    label = "events"
    verbose_name = "Domain events"

    def ready(self):
        # Each module registers its event handlers in an optional `handlers.py`.
        autodiscover_modules("handlers")

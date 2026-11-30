from django.apps import AppConfig


class ExchangeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.exchange"
    label = "exchange"
    verbose_name = "CSV import and export"

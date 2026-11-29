from django.apps import AppConfig


class DiscountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.discounts"
    label = "discounts"
    verbose_name = "Discount codes"

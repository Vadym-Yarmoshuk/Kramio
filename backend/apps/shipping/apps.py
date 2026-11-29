from django.apps import AppConfig


class ShippingConfig(AppConfig):
    name = "backend.apps.shipping"
    label = "shipping"
    verbose_name = "Shipping"

    def ready(self):
        from backend.apps.shipping.carriers import register_core_carriers

        register_core_carriers()

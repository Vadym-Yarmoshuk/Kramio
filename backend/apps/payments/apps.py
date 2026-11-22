from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    name = "backend.apps.payments"
    label = "payments"
    verbose_name = "Payments"

    def ready(self):
        from backend.apps.payments.providers import register_core_providers

        register_core_providers()

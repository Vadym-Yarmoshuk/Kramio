from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.notifications"
    label = "notifications"
    verbose_name = "Panel notifications"

    def ready(self):
        from backend.apps.notifications import stock

        stock.connect()  # "stock.low" when available stock falls to the threshold

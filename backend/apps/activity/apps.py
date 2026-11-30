from django.apps import AppConfig


class ActivityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.activity"
    label = "activity"
    verbose_name = "Organization activity log"

    def ready(self):
        from backend.apps.activity.capture import connect

        connect()

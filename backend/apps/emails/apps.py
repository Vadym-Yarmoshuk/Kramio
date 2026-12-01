from django.apps import AppConfig


class EmailsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.emails"
    label = "emails"
    verbose_name = "Emails (HTML layout, store branding, PL/EN texts)"

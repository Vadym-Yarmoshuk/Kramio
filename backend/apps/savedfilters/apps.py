from django.apps import AppConfig


class SavedFiltersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.apps.savedfilters"
    label = "savedfilters"
    verbose_name = "Saved list filters"

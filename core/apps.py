from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Website"

    def ready(self):
        from . import dbtime  # noqa: F401  registers the MySQL time zone check (core.W001)

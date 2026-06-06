from django.apps import AppConfig


class SignalsAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "signals_app"

    def ready(self):
        # Import signals module so all @receiver decorators are registered
        import signals_app.signals  # noqa: F401

from django.apps import AppConfig


class SitebuilderConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sitebuilder"
    verbose_name = "Website builder"

    def ready(self):
        from . import history

        history.connect()

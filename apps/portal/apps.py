from django.apps import AppConfig


class PortalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.portal"

    def ready(self):
        # Django admin's own login has no OTP step: route it through the portal.
        from django.contrib import admin

        from .views import admin_login_redirect

        admin.site.login = admin_login_redirect

        # every 500, on every site, also goes to the error log (errorlog.py)
        from django.core.signals import got_request_exception

        from .errorlog import on_request_exception

        got_request_exception.connect(on_request_exception, dispatch_uid="portal:errorlog")

from .base import *  # noqa: F401,F403
from .base import INSTALLED_APPS, MIDDLEWARE, SHARED_APPS

DEBUG = True

SHARED_APPS += ["debug_toolbar"]
INSTALLED_APPS += ["debug_toolbar"]
MIDDLEWARE.insert(1, "debug_toolbar.middleware.DebugToolbarMiddleware")
DEBUG_TOOLBAR_CONFIG = {"SHOW_TOOLBAR_CALLBACK": lambda request: DEBUG}

# Plain static storage so missing collectstatic never breaks local dev.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Emails (OTP codes) go to Mailpit: http://localhost:8025

# OTP codes are printed in the web container's terminal AND emailed (best effort).
PORTAL_OTP_TO_CONSOLE = True

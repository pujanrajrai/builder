"""URLs served on the platform domain (public schema)."""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.core.views import health, landing

urlpatterns = [
    path("", landing, name="landing"),
    path("portal/", include("apps.portal.urls")),
    path(settings.ADMIN_URL, admin.site.urls),
    path("health/", health, name="health"),
]

if "debug_toolbar" in settings.INSTALLED_APPS:
    urlpatterns += [path("__debug__/", include("debug_toolbar.urls"))]

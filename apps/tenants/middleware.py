from django.shortcuts import render


class TenantAccessMiddleware:
    """Expired, suspended or plan-less sites stop serving on ALL their domains."""

    EXEMPT_PATHS = ("/health/",)
    # Owners can still sign in to see why their site is offline; CSS must load.
    EXEMPT_PREFIXES = ("/admin/", "/static/", "/files/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tenant = getattr(request, "tenant", None)
        if (
            tenant is not None
            and not tenant.is_serving
            and request.path not in self.EXEMPT_PATHS
            and not request.path.startswith(self.EXEMPT_PREFIXES)
        ):
            from apps.core.views import site_context

            response = render(request, "sites/unavailable.html", site_context(request), status=503)
            response["Retry-After"] = "3600"
            response["Cache-Control"] = "no-store"
            return response
        return self.get_response(request)

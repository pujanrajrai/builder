from django.shortcuts import render

from .security import active_block, get_client_ip


class PortalIPBlockMiddleware:
    """Rejects blocked IPs on every portal + admin URL (public schema only)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings

        tenant = getattr(request, "tenant", None)
        if tenant is not None and tenant.schema_name == settings.PUBLIC_SCHEMA_NAME and (
            request.path.startswith("/portal/") or request.path.startswith("/" + settings.ADMIN_URL)
        ):
            block = active_block(get_client_ip(request))
            if block:
                return render(request, "portal/blocked.html", {"block": block}, status=403)
        return self.get_response(request)

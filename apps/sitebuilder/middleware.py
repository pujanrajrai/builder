"""Records who is acting, so every change in the history says who made it."""
from .history import acting_as


class HistoryActorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        support = getattr(request, "support", None)
        if support and user is not None and user.is_authenticated:
            actor = f"support: {support.get('by', '')}"  # the platform's super admin, not the site's people
        elif user is not None and user.is_authenticated:
            actor = user.email
        elif request.path.startswith("/forms/"):
            actor = "website visitor"
        else:
            actor = "visitor"
        with acting_as(actor):
            return self.get_response(request)

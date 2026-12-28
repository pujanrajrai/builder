"""Developer mode: designing the site is only possible while a superadmin has it on (portal).

Off, every design screen and action below is refused on the server (not only hidden), whatever the
link: website pages and components, publishing, form fields, algorithms, SEO, AI prompts, the
built-in home's design and the whole dashboard builder. Using the site keeps working: the dashboard
and its data, entries, files, history (undo of entries) and the person's account."""
from django.http import JsonResponse
from django.shortcuts import redirect, render

DEV_ONLY = {
    # website builder
    "pages", "page_new", "page_edit", "page_delete", "page_toggle", "site_mode", "page_trash", "trash_empty",
    "page_duplicate", "page_restore", "page_purge", "components", "component_new", "component_edit",
    "component_delete", "publish", "discard", "restore", "preview", "ai_prompt", "seo",
    # form design (entries stay open)
    "form_new", "form_edit", "form_delete",
    # algorithms (running them stays open)
    "algorithms", "algorithm_new", "algorithm_edit", "algorithm_delete", "algorithm_test",
    # secrets (payment keys…): only while developer mode is on
    "secrets", "secret_new", "secret_edit", "secret_delete",
    # dashboard design
    "dashboard_design", "dash_builder", "dash_preview", "dash_pages", "dash_page_new", "dash_page_edit",
    "dash_page_delete", "dash_page_toggle", "dash_page_duplicate", "dash_trash", "dash_trash_empty",
    "dash_page_restore", "dash_page_purge", "dash_components", "dash_component_new", "dash_component_edit",
    "dash_component_delete",
}


# Off, and the site has its own dashboard: the built-in admin is gone too, entries included. People
# see only what the dashboard's design shows (its own pages read and change data through the bridge).
BUILT_IN = {"data", "forms", "entries", "entry_new", "entry_export", "entry_bulk", "entry_view", "entry_edit",
            "entry_action", "history", "history_detail", "history_undo", "files", "file_edit", "file_delete",
            "safe_mode", "old_screen"}


def dashboard_only(request):
    """Developer mode off and the site's own dashboard on."""
    if developer_on(request) or not getattr(request, "user", None) or not request.user.is_authenticated:
        return False
    from .views import admin_settings

    try:
        return bool(admin_settings(request).own_dashboard)
    except Exception:
        return False


def developer_on(request):
    tenant = getattr(request, "tenant", None)
    return bool(tenant is not None and getattr(tenant, "developer_on", False))


class DeveloperModeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match = request.resolver_match
        if match is None or match.namespace != "siteadmin":
            return None
        if match.url_name in BUILT_IN and dashboard_only(request):
            if request.method in ("GET", "HEAD"):
                return redirect("siteadmin:dashboard")
            return JsonResponse({"ok": False, "error": "Developer mode is off for this site."}, status=403)
        if match.url_name not in DEV_ONLY or developer_on(request):
            return None
        if not request.user.is_authenticated:
            return None  # the view sends them to sign in
        text = "Developer mode is off for this site. Ask your administrator to switch it on to change the design."
        if request.headers.get("Accept", "").startswith("application/json") or request.content_type == "application/json":
            return JsonResponse({"ok": False, "error": text}, status=403)
        from .views import _ctx

        return render(request, "sites/admin/dev_off.html", _ctx(request, nav="", text=text), status=403)

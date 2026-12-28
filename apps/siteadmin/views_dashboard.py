"""Design the admin dashboard: keep the default, or build your own from widgets."""
import json

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.sitebuilder import dashboard as dash
from apps.sitebuilder.ai_prompt_admin import home_prompt
from apps.sitebuilder.models import SiteForm, SiteSettings

from .views import _ctx, site_login_required


def _forms():
    return {f.slug: f for f in SiteForm.objects.order_by("name")}


def custom_widgets(forms):
    cfg = SiteSettings.load()
    widgets = dash.clean(cfg.dashboard or [], list(forms))
    for w in widgets:
        w["span"] = dash.SIZES[w["size"]]
    return dash.data(widgets, forms)


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def dashboard_design(request):
    forms = _forms()
    cfg = SiteSettings.load()
    error = ""
    if request.method == "POST":
        mode = request.POST.get("mode")
        try:
            widgets = dash.clean(json.loads(request.POST.get("widgets") or "[]"), list(forms))
        except (ValueError, TypeError) as e:
            error = str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) else \
                "The dashboard couldn't be read. Reload the page and try again."
            widgets = None
        if mode not in (SiteSettings.DASHBOARD_DEFAULT, SiteSettings.DASHBOARD_CUSTOM):
            error = error or "Choose Default or My own design."
        if not error:
            with transaction.atomic():
                cfg.dashboard_mode = mode
                cfg.dashboard = widgets
                cfg.save(update_fields=["dashboard_mode", "dashboard", "updated_at"])
            messages.success(request, "Dashboard saved." if mode == "custom" else "You're using the default dashboard.")
            return redirect("siteadmin:dashboard")
    widgets = cfg.dashboard or dash.preset("data", list(forms))
    return render(request, "sites/admin/dashboard_design.html", _ctx(
        request, nav="home", error=error, mode=request.POST.get("mode") or cfg.dashboard_mode,
        ai_prompt=home_prompt(request.tenant.name, ""),
        design={
            "widgets": json.loads(request.POST["widgets"]) if error and request.POST.get("widgets", "").startswith("[") else widgets,
            "types": [{"type": k, "name": v[0], "help": v[1], "size": v[2]} for k, v in dash.TYPES.items()],
            "forms": [{"slug": s, "name": f.name} for s, f in forms.items()],
            "sizes": list(dash.SIZES), "colors": list(dash.COLORS),
            "periods": dash.PERIODS, "filters": dash.FILTERS, "days": list(dash.CHART_DAYS),
            "presets": {"data": dash.preset("data", list(forms)), "default": dash.preset("default", list(forms))},
            "max": dash.MAX_WIDGETS,
        },
    ))

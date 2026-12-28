"""Site admin: the dashboard a client signs in to on their OWN domain
(e.g. acme.example.com/admin/). Users live in the site's schema; brute-force
protection reuses the platform's (IP blocks, account lock, audit log)."""
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.core.views import site_context
from apps.portal import security
from apps.portal.forms import LoginForm
from apps.portal.models import LoginAttempt

SESSION_AGE = 60 * 60 * 8
GENERIC_ERROR = "Invalid email or password."
LOCKED_ERROR = "Too many failed attempts. Please try again later."


def _ctx(request, **extra):
    from .devmode import developer_on

    from .devmode import dashboard_only

    ctx = {**site_context(request), "tenant": request.tenant, "support_session": getattr(request, "support", None), "dev_mode": developer_on(request), "dash_only": dashboard_only(request)}
    if "site_url" not in extra and request.user.is_authenticated:
        domains = _domains(request)
        ctx["site_url"] = domains[0]["url"] if domains else "/"
    nav = extra.get("nav", "")
    ctx.update({f"nav_{n}": nav == n for n in ("dashboard", "data", "history", "errors", "pages", "components", "forms", "algorithms", "files", "seo", "secrets", "ai", "account",
                                                "dash", "dash_pages", "dash_components", "home")})
    ctx["nav_website"] = nav in ("pages", "components", "forms", "algorithms", "files", "seo", "secrets", "ai")
    ctx["nav_dashboard_builder"] = nav in ("dash", "dash_pages", "dash_components", "home")
    ctx.update(_admin_design(request, nav, extra))
    if request.user.is_authenticated:
        from django.conf import settings

        from apps.sitebuilder.models import SiteForm

        from apps.portal.errorlog import open_count

        ctx["error_count"] = open_count(request.tenant)
        ctx["upload_accept"] = ",".join(sorted(settings.SITE_UPLOAD_EXTENSIONS))
        ctx["upload_max_mb"] = settings.SITE_UPLOAD_MAX_BYTES // (1024 * 1024)
        ctx["max_save_bytes"] = int(settings.DATA_UPLOAD_MAX_MEMORY_SIZE * 0.95)  # a page/component save, checked in the editor

        # every form (empty ones too) is listed under Data in the sidebar
        ctx["data_forms"] = list(SiteForm.objects.order_by("name").values("pk", "name"))
        current = extra.get("obj")
        ctx["data_current"] = current.pk if nav == "data" and current is not None else None
        ctx["nav_data_home"] = nav == "data" and ctx["data_current"] is None
    return {**ctx, **extra}


def admin_settings(request):
    """SiteSettings, once per request."""
    from apps.sitebuilder.models import SiteSettings

    if not hasattr(request, "_site_settings"):
        request._site_settings = SiteSettings.load()
    return request._site_settings


def safe_mode(request):
    """Safe mode: the built-in admin, without the owner's own dashboard and home (if one of them breaks)."""
    if not request.user.is_authenticated:
        return False
    from .devmode import dashboard_only

    if dashboard_only(request):  # developer mode off: only the site's own dashboard, never the built-in admin
        request.session.pop("admin_safe_mode", None)
        return False
    # /admin/?safe=1 works even when the owner's own CSS hides every button (harmless: it only switches designs off)
    if request.GET.get("safe") == "1":
        request.session["admin_safe_mode"] = True
    return bool(request.session.get("admin_safe_mode"))


def _admin_design(request, nav, extra):
    """For layout.html: safe mode, and whether the site's own dashboard is on (then the built-in
    admin is where the builders live, and its sidebar links back to the own dashboard)."""
    if not request.user.is_authenticated:
        return {"safe_mode": False, "own_dashboard": False}
    return {"safe_mode": safe_mode(request), "own_dashboard": admin_settings(request).own_dashboard}


def _attempt_key(request, email):
    # Same email can exist on many sites: lock per site, not platform-wide.
    return f"{request.tenant.schema_name}:{email}"


def site_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not (request.user.is_authenticated and request.user.is_active):
            return redirect("siteadmin:login")
        return view(request, *args, **kwargs)

    return wrapper


@never_cache
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("siteadmin:dashboard")

    block = security.active_block(security.get_client_ip(request))
    if block:
        return render(request, "sites/admin/blocked.html", _ctx(request, block=block), status=403)

    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().lower()
        key = _attempt_key(request, email)
        if security.account_locked(key):
            security.record_attempt(request, key, LoginAttempt.STAGE_SITE, success=False)
            form.add_error(None, LOCKED_ERROR)
            return render(request, "sites/admin/login.html", _ctx(request, form=form), status=429)

        user = authenticate(request, username=email, password=form.cleaned_data["password"])
        if user is None or not user.is_active:
            block = security.record_attempt(request, key, LoginAttempt.STAGE_SITE, success=False)
            if block:
                return render(request, "sites/admin/blocked.html", _ctx(request, block=block), status=403)
            form.add_error(None, GENERIC_ERROR)
            return render(request, "sites/admin/login.html", _ctx(request, form=form), status=401)

        security.record_attempt(request, key, LoginAttempt.STAGE_SITE, success=True)
        login(request, user)  # rotates the session key
        request.session.set_expiry(SESSION_AGE)
        return redirect("siteadmin:dashboard")

    return render(request, "sites/admin/login.html", _ctx(request, form=form))


@require_POST
def logout_view(request):
    logout(request)
    return redirect("siteadmin:login")


def _domains(request):
    port = request.get_port()
    suffix = "" if port in ("80", "443") else f":{port}"
    return [
        {"obj": d, "url": f"{request.scheme}://{d.domain}{suffix}"}
        for d in request.tenant.domains.order_by("-is_primary", "kind", "domain")
    ]


from apps.sitebuilder.rendering import live_document  # noqa: E402


def _coming_soon(request):
    from apps.sitebuilder.defaults import ensure_system_pages
    from apps.sitebuilder.models import SiteSettings

    ensure_system_pages(request.tenant.name)
    return SiteSettings.load().coming_soon


@never_cache
@site_login_required
def dashboard_view(request):
    from .views_dash import own_home

    own = own_home(request)  # the site's own dashboard, when it is on
    if own is not None:
        return own
    tenant = request.tenant
    domains = _domains(request)
    current = tenant.current_subscription
    progress = None
    if current and tenant.days_left is not None:
        total = max((current.ends_on - current.starts_on).days, 1)
        progress = max(0, min(100, round(100 * (total - max(tenant.days_left, 0)) / total)))
    from apps.sitebuilder.models import SiteSettings

    coming_soon = _coming_soon(request)
    ctx = dict(nav="dashboard", domains=domains, current=current, progress=progress,
               site_url=domains[0]["url"] if domains else "/", coming_soon=coming_soon,
               support_email=settings.DEFAULT_FROM_EMAIL)
    cfg = admin_settings(request)
    if not safe_mode(request) and cfg.dashboard_mode == SiteSettings.DASHBOARD_CUSTOM:
        from .views_dashboard import _forms, custom_widgets

        widgets = custom_widgets(_forms())
        if any(w["type"] == "website" for w, _ in widgets):
            ctx["live_doc"] = live_document(request)
        return render(request, "sites/admin/dashboard_custom.html", _ctx(request, widgets=widgets, **ctx))
    return render(request, "sites/admin/dashboard.html", _ctx(request, live_doc=live_document(request), **ctx))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def password_view(request):
    if getattr(request, "support", None):
        messages.error(request, "Support can't change passwords.")
        return redirect("siteadmin:dashboard")
    form = PasswordChangeForm(request.user, request.POST or None)
    for f in form.fields.values():
        f.widget.attrs.update({"class": "input"})
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)  # stay signed in on this device
        messages.success(request, "Your password has been changed.")
        return redirect("siteadmin:password")
    return render(request, "sites/admin/password.html", _ctx(request, nav="account", form=form))

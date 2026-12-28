"""Support access, on the site: the site's admin turns it on and off; the platform's super admin
comes in with a one-time ticket from the portal (see apps/portal/support.py)."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.portal import support
from apps.portal.models import SupportAccess, SupportVisit

from .views import _ctx, site_login_required

MAX_SESSION = timedelta(hours=2)  # one visit, even when access lasts longer


def actor(request):
    """Who is acting, for records: the site's person, or the support person by name."""
    info = getattr(request, "support", None)
    return f"support: {info['by']}" if info else request.user.email


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def support_access(request):
    if getattr(request, "support", None):
        messages.error(request, "Support can't change support access: only the site's own admins can.")
        return redirect("siteadmin:dashboard")
    if request.method == "POST":
        if request.POST.get("action") == "off":
            support.revoke(request.tenant, request.user.email)
            messages.success(request, "Support access is off. Anyone from support is signed out now.")
        else:
            try:
                hours = int(request.POST.get("hours", "0"))
                a = support.grant(request.tenant, request.user.email, hours)
            except ValueError:
                messages.error(request, "Choose how long support may help.")
            else:
                messages.success(request, f"Support can open your admin until {timezone.localtime(a.expires_at):%d %b, %H:%M}.")
        return redirect("siteadmin:support_access")
    return render(request, "sites/admin/support_access.html", _ctx(
        request, nav="account", access=support.active_access(request.tenant), durations=support.DURATIONS,
        grants=SupportAccess.objects.filter(tenant=request.tenant)[:10],
        visits=SupportVisit.objects.filter(tenant=request.tenant, started_at__isnull=False)[:20],
        support_actor_prefix="support: "))


@never_cache
def support_enter(request, token):
    """The portal sent a super admin here with a one-time ticket."""
    visit = support.redeem(request.tenant, token)
    if visit is None:
        messages.error(request, "That support link has expired or support access is off for this site.")
        return redirect("siteadmin:login")
    logout(request)  # whoever was signed in on this browser
    user = support.support_user()
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    until = min(visit.access.expires_at, timezone.now() + MAX_SESSION)
    request.session[support.SESSION_KEY] = {"by": visit.staff_email, "until": until.isoformat(), "visit": visit.pk}
    request.session.set_expiry(until)
    r = redirect("siteadmin:dashboard")
    r["Referrer-Policy"] = "no-referrer"
    return r

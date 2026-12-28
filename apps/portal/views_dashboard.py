from datetime import timedelta

from django.conf import settings
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.billing.models import Plan, Subscription
from apps.tenants.models import EXPIRING_SOON_DAYS, Tenant

from .decorators import superadmin_required
from .models import IPBlock, LoginAttempt


def sites_qs():
    return Tenant.objects.exclude(schema_name=settings.PUBLIC_SCHEMA_NAME)


@never_cache
@superadmin_required
def overview(request):
    today = timezone.localdate()
    soon = today + timedelta(days=EXPIRING_SOON_DAYS)
    sites = sites_qs()
    month_start = today.replace(day=1)
    context = {
        "nav": "overview",
        "total_sites": sites.count(),
        "active_sites": sites.filter(is_suspended=False, expires_on__gt=today).count(),
        "expiring_sites": sites.filter(is_suspended=False, expires_on__gt=today, expires_on__lte=soon).count(),
        "down_sites": sites.filter(is_suspended=True).count()
        + sites.filter(is_suspended=False, expires_on__lte=today).count()
        + sites.filter(is_suspended=False, expires_on__isnull=True).count(),
        "revenue_month": Subscription.objects.filter(created_at__date__gte=month_start, cancelled_at__isnull=True)
        .aggregate(total=Sum("final_price"))["total"] or 0,
        "active_plans": Plan.objects.filter(is_active=True).count(),
        "expiring_list": sites.filter(is_suspended=False, expires_on__gt=today, expires_on__lte=today + timedelta(days=14))
        .select_related("plan", "client").order_by("expires_on")[:8],
        "recent_sites": sites.select_related("plan", "client").prefetch_related("domains").order_by("-created_on")[:6],
        "failures_24h": LoginAttempt.objects.filter(success=False, created_at__gte=timezone.now() - timedelta(days=1)).count(),
        "blocked_ips": IPBlock.objects.filter(blocked_until__gt=timezone.now()).count(),
    }
    return render(request, "portal/overview.html", context)


@never_cache
@superadmin_required
def security(request):
    now = timezone.now()
    context = {
        "nav": "security",
        "active_blocks": IPBlock.objects.filter(blocked_until__gt=now)[:50],
        "recent_failures": LoginAttempt.objects.filter(success=False)[:50],
        "recent_success": LoginAttempt.objects.filter(success=True, stage="otp")[:10],
        "failures_24h": LoginAttempt.objects.filter(success=False, created_at__gte=now - timedelta(days=1)).count(),
    }
    return render(request, "portal/security.html", context)


@never_cache
@superadmin_required
def errors(request):
    """Every site's errors, with tracebacks (only here and in `manage.py errors`)."""
    from django.core.paginator import Paginator

    from .models import ErrorLog

    qs = ErrorLog.objects.select_related("tenant")
    show, site = request.GET.get("show", "open"), request.GET.get("site", "")
    qs = qs.filter(resolved_at__isnull=True) if show != "fixed" else qs.filter(resolved_at__isnull=False)
    if site.isdigit():
        qs = qs.filter(tenant_id=int(site))
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "portal/errors.html", {"nav": "errors", "page": page, "show": show, "site": site,
                                                  "open_total": ErrorLog.objects.filter(resolved_at__isnull=True).count()})


@superadmin_required
@require_POST
def error_resolve(request, pk):
    from django.shortcuts import get_object_or_404

    from .models import ErrorLog

    e = get_object_or_404(ErrorLog, pk=pk)
    e.resolved_at, e.resolved_by = timezone.now(), request.user.email[:254]
    e.save(update_fields=["resolved_at", "resolved_by"])
    return redirect(request.POST.get("next") if url_has_allowed_host_and_scheme(request.POST.get("next", ""), None) else "portal:errors")

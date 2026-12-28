"""Errors: what broke on this site (server errors and page problems), for every admin of the site.

Not behind developer mode: people who only use the site should know something is broken, so
they can tell whoever builds it (or their AI assistant). Tracebacks stay with the platform."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.portal.errorlog import ai_text
from apps.portal.models import ErrorLog

from .views import _ctx, site_login_required


def _mine(request):
    return ErrorLog.objects.filter(tenant=request.tenant)


@never_cache
@site_login_required
def error_list(request):
    show = request.GET.get("show", "open")
    qs = _mine(request)
    qs = qs.filter(resolved_at__isnull=True) if show != "fixed" else qs.filter(resolved_at__isnull=False)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    open_errors = list(_mine(request).filter(resolved_at__isnull=True)[:30])
    return render(request, "sites/admin/errors/list.html", _ctx(
        request, nav="errors", page=page, show=show, ai=ai_text(open_errors),
        fixed_count=_mine(request).filter(resolved_at__isnull=False).count()))


@site_login_required
@require_POST
def error_resolve(request, pk=None):
    qs = _mine(request).filter(resolved_at__isnull=True)
    if pk is not None:
        get_object_or_404(_mine(request), pk=pk)
        qs = qs.filter(pk=pk)
    from apps.portal.support import actor

    n = qs.update(resolved_at=timezone.now(), resolved_by=actor(request)[:254])
    messages.success(request, f"Marked {n} as fixed. If it happens again, it comes back here.")
    return redirect("siteadmin:errors")

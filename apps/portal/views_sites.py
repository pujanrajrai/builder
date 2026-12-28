from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.billing.models import Plan
from apps.tenants import services
from apps.tenants.forms import (
    ChangePlanForm, ClientForm, ContactFormSet, DomainFormSet, PlanSelectForm, SiteForm, SiteLoginForm,
)
from apps.tenants.models import EXPIRING_SOON_DAYS

from .decorators import superadmin_required
from .helpers import plans_payload, site_url
from .support import active_access as support_active
from .views_dashboard import sites_qs

STATUS_FILTERS = [
    ("", "All"), ("active", "Active"), ("expiring", "Expiring soon"),
    ("expired", "Expired"), ("suspended", "Suspended"), ("no_plan", "No plan"),
]


def _filter_status(qs, status):
    today = timezone.localdate()
    soon = today + timedelta(days=EXPIRING_SOON_DAYS)
    live = qs.filter(is_suspended=False)
    return {
        "active": live.filter(expires_on__gt=soon),
        "expiring": live.filter(expires_on__gt=today, expires_on__lte=soon),
        "expired": live.filter(expires_on__lte=today),
        "suspended": qs.filter(is_suspended=True),
        "no_plan": live.filter(expires_on__isnull=True),
    }.get(status, qs)


def _get_site(pk):
    return get_object_or_404(sites_qs().select_related("client", "plan"), pk=pk)


@never_cache
@superadmin_required
def site_list(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    qs = sites_qs().select_related("client", "plan").prefetch_related("domains")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(client__name__icontains=q) | Q(domains__domain__icontains=q)).distinct()
    qs = _filter_status(qs, status).order_by("-created_on")
    return render(request, "portal/sites/list.html", {
        "nav": "sites", "sites": qs, "q": q, "status": status, "status_filters": STATUS_FILTERS,
    })


def _site_forms(request, tenant=None, with_plan=True):
    data = request.POST if request.method == "POST" else None
    # Initial values only pre-fill the page. On submit they'd make unchanged
    # rows count as "empty" and fail the at-least-one-contact rule.
    tenant_initial = tenant if data is None else None
    forms = {
        "site_form": SiteForm(data, tenant=tenant, prefix="site", initial=(
            {"name": tenant.name, "subdomain": tenant.subdomain.domain.split(".")[0] if tenant.subdomain else ""}
            if tenant else None)),
        "client_form": ClientForm(data, prefix="client", instance=tenant.client if tenant else None),
        "contact_formset": ContactFormSet(data, prefix="contacts", initial=(
            [{"name": c.name, "phone": c.phone, "position": c.position} for c in tenant.client.contacts.all()]
            if tenant_initial and tenant.client else None)),
        "domain_formset": DomainFormSet(data, tenant=tenant, prefix="domains", initial=(
            [{"domain": d.domain} for d in tenant.custom_domains] if tenant_initial else None)),
    }
    if with_plan:
        forms["plan_form"] = PlanSelectForm(data, prefix="plan")
        forms["owner_form"] = SiteLoginForm(data, prefix="owner")
    return forms


def _form_context(request, forms, **extra):
    plans = Plan.objects.filter(is_active=True).prefetch_related("items")
    return {"nav": "sites", **forms, "plans_data": plans_payload(plans),
            "site_origin": site_url(request, "{sub}." + settings.PLATFORM_DOMAIN), **extra}


@never_cache
@superadmin_required
def site_create(request):
    forms = _site_forms(request)
    if request.method == "POST" and all(f.is_valid() for f in forms.values()):
        client = forms["client_form"].cleaned_data
        tenant = services.create_tenant(
            site=forms["site_form"].cleaned_data,
            client={k: client[k] for k in ("name", "email", "phone", "address", "notes")},
            contacts=forms["contact_formset"].contacts,
            custom_domains=forms["domain_formset"].domains,
            plan=forms["plan_form"].cleaned_data["plan"],
            starts_on=forms["plan_form"].cleaned_data["starts_on"],
            owner=forms["owner_form"].cleaned_data,
            user=request.user,
        )
        messages.success(request, f"{tenant.name} is live. Owner login created for {forms['owner_form'].cleaned_data['email']}.")
        return redirect("portal:site_detail", pk=tenant.pk)
    return render(request, "portal/sites/form.html", _form_context(request, forms, mode="create"))


@never_cache
@superadmin_required
def site_edit(request, pk):
    tenant = _get_site(pk)
    forms = _site_forms(request, tenant=tenant, with_plan=False)
    if request.method == "POST" and all(f.is_valid() for f in forms.values()):
        client = forms["client_form"].cleaned_data
        services.update_tenant(
            tenant,
            site=forms["site_form"].cleaned_data,
            client={k: client[k] for k in ("name", "email", "phone", "address", "notes")},
            contacts=forms["contact_formset"].contacts,
            custom_domains=forms["domain_formset"].domains,
        )
        messages.success(request, "Site details saved.")
        return redirect("portal:site_detail", pk=tenant.pk)
    return render(request, "portal/sites/form.html", _form_context(request, forms, mode="edit", tenant=tenant))


def _detail_context(request, tenant, **overrides):
    plans = Plan.objects.filter(is_active=True).prefetch_related("items")
    domains = [{"obj": d, "url": site_url(request, d.domain)} for d in tenant.domains.order_by("-is_primary", "kind", "domain")]
    primary = next((d for d in domains if d["obj"].is_primary), domains[0] if domains else None)
    context = {
        "nav": "sites",
        "tenant": tenant,
        "domains": domains,
        "site_admin_url": f"{primary['url']}/admin/" if primary else None,
        "contacts": tenant.client.contacts.all() if tenant.client else [],
        "current": tenant.current_subscription,
        "history": tenant.subscriptions.select_related("created_by", "cancelled_by"),
        "logins": services.list_logins(tenant),
        "support_access": support_active(tenant),
        "support_visits": tenant.support_visits.filter(started_at__isnull=False)[:5],
        "change_form": ChangePlanForm(prefix="change"),
        "login_form": SiteLoginForm(prefix="login"),
        "plans_data": plans_payload(plans),
        "open_panel": "",
    }
    context.update(overrides)
    return context


@never_cache
@superadmin_required
def site_detail(request, pk):
    tenant = _get_site(pk)
    return render(request, "portal/sites/detail.html", _detail_context(request, tenant))


@require_POST
@superadmin_required
def site_change_plan(request, pk):
    tenant = _get_site(pk)
    form = ChangePlanForm(request.POST, prefix="change")
    if form.is_valid():
        sub = services.change_plan(tenant, form.cleaned_data["plan"], form.cleaned_data["starts_on"],
                                   form.cleaned_data["reason"], charge=form.cleaned_data["charge"], user=request.user)
        messages.success(request, f"Previous plan cancelled. {sub.plan_name} issued until {sub.ends_on:%b %d, %Y}.")
        return redirect("portal:site_detail", pk=tenant.pk)
    return render(request, "portal/sites/detail.html",
                  _detail_context(request, tenant, change_form=form, open_panel="change"), status=400)


@require_POST
@superadmin_required
def site_renew(request, pk):
    tenant = _get_site(pk)
    try:
        sub = services.renew(tenant, user=request.user)
        messages.success(request, f"Renewed {sub.plan_name} until {sub.ends_on:%b %d, %Y} at {settings.PLATFORM_CURRENCY} {sub.final_price:,.2f}.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("portal:site_detail", pk=tenant.pk)


@require_POST
@superadmin_required
def site_toggle_suspend(request, pk):
    tenant = _get_site(pk)
    services.set_suspended(tenant, not tenant.is_suspended)
    messages.success(request, f"{tenant.name} {'suspended: all its domains now show “unavailable”' if tenant.is_suspended else 'reactivated'}.")
    return redirect("portal:site_detail", pk=tenant.pk)


@require_POST
@superadmin_required
def site_developer_mode(request, pk):
    """Off, on, or on until a time (it then switches itself off)."""
    from datetime import datetime

    tenant = _get_site(pk)
    mode = request.POST.get("mode")
    until = None
    if mode == "until":
        try:
            until = timezone.make_aware(datetime.strptime(request.POST.get("until", ""), "%Y-%m-%dT%H:%M"))
        except ValueError:
            messages.error(request, "Choose the date and time developer mode should switch off.")
            return redirect("portal:site_detail", pk=tenant.pk)
        if until <= timezone.now():
            messages.error(request, "That time has passed: choose a time in the future.")
            return redirect("portal:site_detail", pk=tenant.pk)
    elif mode not in ("on", "off"):
        messages.error(request, "Choose Off, On or On until.")
        return redirect("portal:site_detail", pk=tenant.pk)
    tenant.developer_mode = mode != "off"
    tenant.developer_until = until
    tenant.save(update_fields=["developer_mode", "developer_until"])
    messages.success(request, f"Developer mode for {tenant.name}: " + (
        "off. Nobody on the site can change its design." if mode == "off"
        else f"on until {timezone.localtime(until):%b %-d, %H:%M}." if until else "on."))
    return redirect("portal:site_detail", pk=tenant.pk)


@require_POST
@superadmin_required
def site_save_login(request, pk):
    tenant = _get_site(pk)
    form = SiteLoginForm(request.POST, prefix="login")
    if form.is_valid():
        try:
            created = services.save_login(tenant, form.cleaned_data["email"], form.cleaned_data["password"],
                                          form.cleaned_data["full_name"])
        except ValueError as e:
            messages.error(request, str(e))
            return redirect("portal:site_detail", pk=tenant.pk)
        messages.success(request, f"Login {'created' if created else 'password updated'} for {form.cleaned_data['email']}.")
        return redirect("portal:site_detail", pk=tenant.pk)
    return render(request, "portal/sites/detail.html",
                  _detail_context(request, tenant, login_form=form, open_panel="login"), status=400)


@require_POST
@superadmin_required
def site_support_open(request, pk):
    """Open the site's admin as support, if the site's admin has allowed it right now."""
    from apps.portal.security import get_client_ip

    from . import support

    tenant = _get_site(pk)
    domain = tenant.domains.filter(is_primary=True).first() or tenant.domains.first()
    token = support.issue_ticket(tenant, request.user.email, ip=get_client_ip(request)) if domain else None
    if token is None:
        messages.error(request, "This site hasn't turned on support access. Ask its admin to turn it on "
                                "(their admin > Support access) for as long as you need.")
        return redirect("portal:site_detail", pk=tenant.pk)
    r = redirect(f"{site_url(request, domain.domain)}/admin/support/{token}/")
    r["Referrer-Policy"] = "no-referrer"
    return r

"""Business operations on sites. Views stay thin; everything that must happen
together happens here."""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django_tenants.utils import schema_context

from apps.billing.models import Subscription

from .models import Client, ContactPerson, Domain, Tenant

logger = logging.getLogger("apps.tenants")


def subdomain_fqdn(subdomain):
    return f"{subdomain}.{settings.PLATFORM_DOMAIN}"


def schema_for(subdomain):
    return subdomain.replace("-", "_")


def _save_contacts(client, contacts):
    client.contacts.all().delete()
    ContactPerson.objects.bulk_create(
        [ContactPerson(client=client, sort_order=i, **c) for i, c in enumerate(contacts)]
    )


def _save_custom_domains(tenant, domains):
    wanted = set(domains)
    tenant.domains.filter(kind=Domain.KIND_CUSTOM).exclude(domain__in=wanted).delete()
    existing = set(tenant.domains.filter(kind=Domain.KIND_CUSTOM).values_list("domain", flat=True))
    for d in sorted(wanted - existing):
        Domain.objects.create(domain=d, tenant=tenant, kind=Domain.KIND_CUSTOM, is_primary=False)


def save_login(tenant, email, password, full_name=""):
    """Create or update a login inside the site's own schema. Returns created?"""
    from apps.portal.support import support_email

    if email.strip().lower() == support_email():
        raise ValueError("That is the support login: it has no password, by design.")
    User = get_user_model()
    with schema_context(tenant.schema_name):
        user = User.objects.filter(email__iexact=email).first()
        created = user is None
        if created:
            user = User(email=email.lower())
        user.full_name = full_name or user.full_name
        user.is_active = user.is_staff = user.is_superuser = True  # owner of their site
        user.set_password(password)
        user.save()
    return created


def list_logins(tenant):
    User = get_user_model()
    with schema_context(tenant.schema_name):
        from apps.portal.support import support_email

        return list(User.objects.exclude(email=support_email()).order_by("date_joined")
                    .values("email", "full_name", "last_login", "date_joined"))


def create_tenant(*, site, client, contacts, custom_domains, plan, starts_on, owner, user=None):
    """One call creates everything; if any step fails nothing is left behind."""
    sub = site["subdomain"]
    client_obj = Client.objects.create(**client)
    tenant = Tenant(schema_name=schema_for(sub), name=site["name"], client=client_obj)
    try:
        tenant.save()  # creates the Postgres schema and runs tenant migrations
        with schema_context(tenant.schema_name):
            from apps.sitebuilder.defaults import ensure_system_pages

            ensure_system_pages(tenant.name)  # Home + Coming soon (live) pages, all editable
        with transaction.atomic():
            _save_contacts(client_obj, contacts)
            Domain.objects.create(domain=subdomain_fqdn(sub), tenant=tenant, kind=Domain.KIND_SUBDOMAIN, is_primary=True)
            _save_custom_domains(tenant, custom_domains)
            issue_subscription(tenant, plan, starts_on, kind=Subscription.KIND_INITIAL, user=user, note="New site")
        save_login(tenant, owner["email"], owner["password"], owner.get("full_name", ""))
    except Exception:
        logger.exception("Creating site %s failed; rolling back", sub)
        with schema_context(settings.PUBLIC_SCHEMA_NAME):
            if tenant.pk:
                tenant.delete(force_drop=True)
            client_obj.delete()
        raise
    return tenant


@transaction.atomic
def update_tenant(tenant, *, site, client, contacts, custom_domains):
    tenant.name = site["name"]
    tenant.save(update_fields=["name"])

    sub_domain = tenant.subdomain
    fqdn = subdomain_fqdn(site["subdomain"])
    if sub_domain and sub_domain.domain != fqdn:
        sub_domain.domain = fqdn
        sub_domain.save(update_fields=["domain"])

    client_obj = tenant.client or Client()
    for k, v in client.items():
        setattr(client_obj, k, v)
    client_obj.save()
    if tenant.client_id != client_obj.pk:
        tenant.client = client_obj
        tenant.save(update_fields=["client"])
    _save_contacts(client_obj, contacts)
    _save_custom_domains(tenant, custom_domains)
    return tenant


def _sync_tenant_plan(tenant):
    current = tenant.current_subscription
    tenant.plan = current.plan if current else None
    tenant.expires_on = current.ends_on if current else None
    tenant.save(update_fields=["plan", "expires_on"])


@transaction.atomic
def issue_subscription(tenant, plan, starts_on, kind=Subscription.KIND_RENEWAL, user=None, note=""):
    sub = Subscription.for_plan(tenant, plan, starts_on, kind=kind, user=user, note=note)
    sub.save()
    _sync_tenant_plan(tenant)
    return sub


@transaction.atomic
def change_plan(tenant, plan, starts_on, reason, charge=Subscription.KIND_RENEWAL, user=None):
    """Cancel every live subscription, then issue the new one. Old rows are
    kept untouched apart from the cancellation stamp."""
    now = timezone.now()
    tenant.subscriptions.filter(cancelled_at__isnull=True).update(
        cancelled_at=now, cancelled_by=user, cancel_reason=reason[:200]
    )
    return issue_subscription(tenant, plan, starts_on, kind=charge, user=user, note=f"Plan change: {reason}"[:200])


def renew(tenant, user=None):
    """Same plan again, starting when the current one ends (or today if lapsed)."""
    current = tenant.current_subscription
    if current is None:
        raise ValueError("This site has no plan to renew.")
    start = max(current.ends_on, timezone.localdate())
    return issue_subscription(tenant, current.plan, start, kind=Subscription.KIND_RENEWAL, user=user, note="Renewal")


def set_suspended(tenant, suspended):
    tenant.is_suspended = suspended
    tenant.save(update_fields=["is_suspended"])

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django_tenants.models import DomainMixin, TenantMixin

EXPIRING_SOON_DAYS = 7


class Client(models.Model):
    """The customer who owns one or more sites."""

    name = models.CharField("Company / client name", max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ContactPerson(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    position = models.CharField(max_length=100, blank=True, help_text="Role at the company, e.g. Marketing Manager")
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.name} ({self.position})" if self.position else self.name


class Tenant(TenantMixin):
    """A customer site. Each tenant gets its own Postgres schema."""

    STATUS_ACTIVE, STATUS_EXPIRING, STATUS_EXPIRED = "active", "expiring", "expired"
    STATUS_SUSPENDED, STATUS_NO_PLAN = "suspended", "no_plan"
    STATUS_LABELS = {
        STATUS_ACTIVE: "Active", STATUS_EXPIRING: "Expiring soon", STATUS_EXPIRED: "Expired",
        STATUS_SUSPENDED: "Suspended", STATUS_NO_PLAN: "No plan",
    }

    name = models.CharField(max_length=100)
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="sites")
    plan = models.ForeignKey("billing.Plan", null=True, blank=True, on_delete=models.PROTECT, related_name="sites")
    # Site serves while today < expires_on. Denormalised from the latest
    # subscription so the per-request check costs no extra query.
    expires_on = models.DateField(null=True, blank=True, db_index=True)
    is_suspended = models.BooleanField(default=False)
    # Developer mode (set by a superadmin in the portal): only while it is on can the site's people
    # design anything (website pages and components, form fields, algorithms, SEO, the dashboard).
    # Off, they use the site: data entries, files, history, their account.
    developer_mode = models.BooleanField(default=True)
    developer_until = models.DateTimeField(null=True, blank=True, help_text="Developer mode switches itself off at this time.")
    created_on = models.DateTimeField(auto_now_add=True)

    auto_create_schema = True
    auto_drop_schema = False

    def __str__(self):
        return self.name

    @property
    def developer_on(self):
        return self.developer_mode and (self.developer_until is None or self.developer_until > timezone.now())

    @property
    def is_public(self):
        return self.schema_name == settings.PUBLIC_SCHEMA_NAME

    @property
    def status(self):
        if self.is_suspended:
            return self.STATUS_SUSPENDED
        if not self.expires_on:
            return self.STATUS_NO_PLAN
        today = timezone.localdate()
        if today >= self.expires_on:
            return self.STATUS_EXPIRED
        if self.expires_on - today <= timedelta(days=EXPIRING_SOON_DAYS):
            return self.STATUS_EXPIRING
        return self.STATUS_ACTIVE

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status]

    @property
    def is_serving(self):
        return self.is_public or self.status in (self.STATUS_ACTIVE, self.STATUS_EXPIRING)

    @property
    def days_left(self):
        if not self.expires_on:
            return None
        return (self.expires_on - timezone.localdate()).days

    @property
    def current_subscription(self):
        return self.subscriptions.filter(cancelled_at__isnull=True).order_by("-ends_on", "-id").first()

    @property
    def subdomain(self):
        return self.domains.filter(kind=Domain.KIND_SUBDOMAIN).first()

    @property
    def custom_domains(self):
        return self.domains.filter(kind=Domain.KIND_CUSTOM).order_by("domain")


class Domain(DomainMixin):
    """Hostname that routes to a tenant. Exactly one subdomain per tenant
    (<name>.<platform domain>) plus any number of custom domains."""

    KIND_SUBDOMAIN, KIND_CUSTOM = "subdomain", "custom"
    KINDS = [(KIND_SUBDOMAIN, "Subdomain"), (KIND_CUSTOM, "Custom domain")]

    kind = models.CharField(max_length=10, choices=KINDS, default=KIND_CUSTOM)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant"], condition=Q(kind="subdomain"), name="one_subdomain_per_tenant"
            )
        ]

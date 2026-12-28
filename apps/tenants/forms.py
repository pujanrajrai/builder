import re

from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.forms import BaseFormSet, formset_factory
from django.utils import timezone

from apps.billing.models import Plan

from .models import Client, Domain, Tenant

SUBDOMAIN_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}[a-z0-9]$")
HOSTNAME_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
RESERVED_SUBDOMAINS = {
    "www", "admin", "portal", "api", "app", "dashboard", "static", "media", "assets", "cdn",
    "mail", "email", "smtp", "imap", "pop", "webmail", "cpanel", "ftp", "ns1", "ns2", "mx",
    "dev", "staging", "test", "demo", "help", "support", "status", "billing", "docs", "blog",
    "public", "internal", "auth", "login", "account", "accounts",
}


def normalize_hostname(value):
    value = (value or "").strip().lower()
    value = re.sub(r"^[a-z]+://", "", value)
    return value.split("/")[0].split(":")[0].rstrip(".")


def _domain_taken(fqdn, tenant=None):
    qs = Domain.objects.filter(domain=fqdn)
    if tenant is not None:
        qs = qs.exclude(tenant=tenant)
    return qs.exists()


# --- Site -------------------------------------------------------------------
class SiteForm(forms.Form):
    name = forms.CharField(label="Site name", max_length=100,
                           widget=forms.TextInput(attrs={"placeholder": "Acme Bakery", "data-site-name": True}))
    subdomain = forms.CharField(
        max_length=42,
        help_text="Lowercase letters, numbers and hyphens. Every site has exactly one subdomain.",
        widget=forms.TextInput(attrs={"placeholder": "acme-bakery", "data-subdomain": True,
                                      "autocomplete": "off", "spellcheck": "false"}),
    )

    def __init__(self, *args, tenant=None, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean_subdomain(self):
        sub = self.cleaned_data["subdomain"].strip().lower()
        if not SUBDOMAIN_RE.match(sub) or "--" in sub:
            raise forms.ValidationError("Use 3–42 lowercase letters, numbers or single hyphens, starting with a letter.")
        if sub in RESERVED_SUBDOMAINS:
            raise forms.ValidationError("That subdomain is reserved.")
        fqdn = f"{sub}.{settings.PLATFORM_DOMAIN}"
        if _domain_taken(fqdn, self.tenant):
            raise forms.ValidationError("That subdomain is already in use.")
        if self.tenant is None and Tenant.objects.filter(schema_name=sub.replace("-", "_")).exists():
            raise forms.ValidationError("That subdomain is already in use.")
        return sub


# --- Custom domains ---------------------------------------------------------
class CustomDomainForm(forms.Form):
    domain = forms.CharField(
        max_length=253, required=False,
        widget=forms.TextInput(attrs={"placeholder": "www.acmebakery.com", "autocomplete": "off", "spellcheck": "false"}),
    )

    def clean_domain(self):
        value = normalize_hostname(self.cleaned_data.get("domain"))
        if not value:
            return ""
        if not HOSTNAME_RE.match(value):
            raise forms.ValidationError("Enter a valid domain, e.g. www.example.com")
        platform = settings.PLATFORM_DOMAIN
        if value == platform or value.endswith("." + platform):
            raise forms.ValidationError("Use the subdomain field for addresses on the platform domain.")
        return value


class BaseDomainFormSet(BaseFormSet):
    def __init__(self, *args, tenant=None, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean(self):
        # Check every valid row, even when other rows have errors, so all
        # problems show up in one pass.
        seen = set()
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            d = getattr(form, "cleaned_data", {}).get("domain")
            if not d:
                continue
            if d in seen:
                form.add_error("domain", "Listed twice.")
            elif _domain_taken(d, self.tenant):
                form.add_error("domain", "Already connected to another site.")
            seen.add(d)

    @property
    def domains(self):
        return sorted({
            f.cleaned_data["domain"] for f in self.forms
            if f.cleaned_data.get("domain") and not (self.can_delete and self._should_delete_form(f))
        })


DomainFormSet = formset_factory(CustomDomainForm, formset=BaseDomainFormSet, extra=0, can_delete=True, max_num=20)


# --- Client + contacts ------------------------------------------------------
class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["name", "email", "phone", "address", "notes"]
        labels = {"name": "Company / client name", "email": "Billing email", "phone": "Office phone"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Acme Bakery Pvt. Ltd."}),
            "email": forms.EmailInput(attrs={"placeholder": "accounts@acmebakery.com"}),
            "phone": forms.TextInput(attrs={"placeholder": "+977 1 4XXXXXX"}),
            "address": forms.TextInput(attrs={"placeholder": "Street, City"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Anything the team should know"}),
        }


class ContactForm(forms.Form):
    name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"placeholder": "Full name"}))
    phone = forms.CharField(max_length=30, widget=forms.TextInput(attrs={"placeholder": "+977 98XXXXXXXX"}))
    position = forms.CharField(max_length=100, required=False,
                               widget=forms.TextInput(attrs={"placeholder": "e.g. Marketing Manager"}))


class BaseContactFormSet(BaseFormSet):
    @property
    def contacts(self):
        return [
            {k: f.cleaned_data[k] for k in ("name", "phone", "position")}
            for f in self.forms
            if f.cleaned_data and not self._should_delete_form(f)
        ]


ContactFormSet = formset_factory(
    ContactForm, formset=BaseContactFormSet, extra=0, min_num=1, validate_min=True, can_delete=True, max_num=20
)


# --- Plan -------------------------------------------------------------------
class PlanSelectForm(forms.Form):
    plan = forms.ModelChoiceField(queryset=Plan.objects.none(), empty_label="Choose a plan",
                                  widget=forms.Select(attrs={"data-plan-select": True}))
    starts_on = forms.DateField(initial=timezone.localdate,
                                widget=forms.DateInput(attrs={"type": "date", "data-plan-start": True}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["plan"].queryset = Plan.objects.filter(is_active=True).prefetch_related("items")


class ChangePlanForm(PlanSelectForm):
    charge = forms.ChoiceField(
        label="Charge", initial="renewal",
        choices=[("renewal", "Renewal price (maintenance)"), ("initial", "First-term price (includes development)")],
        widget=forms.Select(attrs={"data-plan-charge": True}),
        help_text="Use the first-term price only if the site needs to be rebuilt.",
    )
    reason = forms.CharField(max_length=180, label="Reason for change",
                             widget=forms.TextInput(attrs={"placeholder": "e.g. Upgraded to Business"}))


# --- Logins -----------------------------------------------------------------
class SiteLoginForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"placeholder": "owner@acmebakery.com", "autocomplete": "off"}))
    full_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"placeholder": "Full name"}))
    password = forms.CharField(
        strip=False,
        help_text="At least 12 characters. Share it with the client securely.",
        widget=forms.TextInput(attrs={"autocomplete": "new-password", "data-password": True, "spellcheck": "false"}),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean(self):
        data = super().clean()
        if data.get("password"):
            try:
                password_validation.validate_password(data["password"])
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return data

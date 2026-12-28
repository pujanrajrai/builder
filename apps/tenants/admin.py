from django.contrib import admin
from django_tenants.admin import TenantAdminMixin

from .models import Client, ContactPerson, Domain, Tenant


class DomainInline(admin.TabularInline):
    model = Domain
    extra = 0


class ContactInline(admin.TabularInline):
    model = ContactPerson
    extra = 0


@admin.register(Tenant)
class TenantAdmin(TenantAdminMixin, admin.ModelAdmin):
    list_display = ("name", "schema_name", "plan", "expires_on", "is_suspended", "created_on")
    inlines = [DomainInline]


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "phone")
    inlines = [ContactInline]


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("domain", "kind", "tenant", "is_primary")

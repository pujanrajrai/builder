from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from apps.tenants.models import Domain, Tenant


class Command(BaseCommand):
    help = "Create the public (platform) tenant and its domain if missing. Idempotent."

    def handle(self, *args, **options):
        connection.set_schema_to_public()
        domain = settings.PLATFORM_DOMAIN

        tenant, created = Tenant.objects.get_or_create(
            schema_name=settings.PUBLIC_SCHEMA_NAME, defaults={"name": "Platform"}
        )
        Domain.objects.get_or_create(
            domain=domain, defaults={"tenant": tenant, "is_primary": True}
        )
        state = "created" if created else "exists"
        self.stdout.write(self.style.SUCCESS(f"Public tenant {state} ({domain})"))

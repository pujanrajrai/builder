from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.tenants.models import Domain, Tenant


class Command(BaseCommand):
    help = "Quick local helper: create_site <schema> <domain> [--name NAME] [--days 30]. Use the portal for real sites."

    def add_arguments(self, parser):
        parser.add_argument("schema")
        parser.add_argument("domain")
        parser.add_argument("--name", default=None)
        parser.add_argument("--days", type=int, default=30)

    def handle(self, schema, domain, name=None, days=30, **options):
        if Tenant.objects.filter(schema_name=schema).exists():
            raise CommandError(f"Tenant '{schema}' already exists")
        tenant = Tenant.objects.create(
            schema_name=schema, name=name or schema, expires_on=timezone.localdate() + timedelta(days=days)
        )
        Domain.objects.create(domain=domain, tenant=tenant, is_primary=True, kind=Domain.KIND_SUBDOMAIN)
        self.stdout.write(self.style.SUCCESS(f"Created '{schema}' at {domain} (serving {days} days)"))

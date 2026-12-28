from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.portal.models import IPBlock


class Command(BaseCommand):
    help = "Lift active portal blocks for an IP: unblock_ip <ip>"

    def add_arguments(self, parser):
        parser.add_argument("ip")

    def handle(self, ip, **options):
        n = IPBlock.objects.filter(ip=ip, blocked_until__gt=timezone.now()).update(blocked_until=timezone.now())
        self.stdout.write(self.style.SUCCESS(f"Lifted {n} block(s) for {ip}"))

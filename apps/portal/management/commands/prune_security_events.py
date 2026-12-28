from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.portal.models import IPBlock, LoginAttempt, OTPChallenge


class Command(BaseCommand):
    help = "Delete old login attempts, expired OTPs and expired IP blocks (run daily)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)

    def handle(self, days, **options):
        cutoff = timezone.now() - timedelta(days=days)
        a = LoginAttempt.objects.filter(created_at__lt=cutoff).delete()[0]
        o = OTPChallenge.objects.filter(created_at__lt=timezone.now() - timedelta(days=1)).delete()[0]
        b = IPBlock.objects.filter(blocked_until__lt=cutoff).delete()[0]
        self.stdout.write(self.style.SUCCESS(f"Pruned {a} attempts, {o} OTPs, {b} blocks"))

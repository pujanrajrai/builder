import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.portal.models import LoginAttempt


class Command(BaseCommand):
    help = "LOCAL ONLY: set a super admin's password (random if not given) and clear their lockout."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--password", default=None)

    def handle(self, email, password=None, **options):
        if not settings.DEBUG:
            raise CommandError("reset_password is for local only. Use `manage changepassword` elsewhere.")
        email = email.strip().lower()
        password = password or secrets.token_urlsafe(18)
        user, created = User.objects.get_or_create(email=email, defaults={"is_staff": True, "is_superuser": True})
        user.is_staff = user.is_superuser = user.is_active = True
        user.set_password(password)
        user.save()
        cleared = LoginAttempt.objects.filter(email=email, success=False).delete()[0]
        # Machine-readable last line for scripts/local.sh
        self.stdout.write(f"{'Created' if created else 'Reset'} {email} (cleared {cleared} failed attempts)")
        self.stdout.write(f"PASSWORD={password}")

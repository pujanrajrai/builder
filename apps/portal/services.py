from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from . import security
from .models import OTPChallenge


import logging

logger = logging.getLogger("apps.portal")


class OTPDeliveryFailed(Exception):
    pass


class OTPThrottled(Exception):
    def __init__(self, wait_seconds):
        self.wait_seconds = wait_seconds


def issue_otp(request, user):
    """Create a new challenge (invalidating older ones) and email the code."""
    now = timezone.now()
    recent = OTPChallenge.objects.filter(user=user, created_at__gte=now - security.conf("OTP_SEND_WINDOW"))
    last = recent.first()
    if last and (now - last.created_at).total_seconds() < security.conf("OTP_RESEND_COOLDOWN_SECONDS"):
        raise OTPThrottled(security.conf("OTP_RESEND_COOLDOWN_SECONDS") - int((now - last.created_at).total_seconds()))
    if recent.count() >= security.conf("OTP_MAX_SENDS"):
        oldest = recent.order_by("created_at").first()
        raise OTPThrottled(int((oldest.created_at + security.conf("OTP_SEND_WINDOW") - now).total_seconds()) + 1)

    code = security.generate_otp()
    with transaction.atomic():
        OTPChallenge.objects.filter(user=user, used_at__isnull=True, invalidated=False).update(invalidated=True)
        challenge = OTPChallenge(user=user, ip=security.get_client_ip(request), expires_at=now + security.otp_ttl(), created_at=now)
        challenge.code_hash = security.hash_otp(now.isoformat(), code)
        challenge.save()

    minutes = security.conf("OTP_TTL_SECONDS") // 60
    to_console = getattr(settings, "PORTAL_OTP_TO_CONSOLE", False)
    if to_console:
        print(f"\n{'=' * 44}\n  OTP for {user.email}: {code}\n  (local only, expires in {minutes} min)\n{'=' * 44}\n", flush=True)
    try:
        send_mail(
            subject=f"{code} is your sign-in code",
            message=(
                f"Your super admin sign-in code is: {code}\n\n"
                f"It expires in {minutes} minutes and can be used once.\n"
                f"Requested from IP {challenge.ip}.\n\n"
                "If this wasn't you, someone knows your password: change it immediately."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
        )
    except Exception as exc:  # SMTP down / bad credentials: never a 500 on the login page
        if to_console:
            logger.warning("OTP email to %s failed (%s); use the code printed above.", user.email, exc)
            return challenge
        logger.exception("Could not send OTP email to user %s", user.pk)
        OTPChallenge.objects.filter(pk=challenge.pk).update(invalidated=True)
        raise OTPDeliveryFailed from exc
    return challenge


def verify_otp(challenge_id, code):
    """Returns (status, challenge). status: ok | invalid | exhausted | expired.
    Row lock prevents parallel guesses from exceeding the attempt limit."""
    with transaction.atomic():
        challenge = OTPChallenge.objects.select_for_update().filter(pk=challenge_id).first()
        if challenge is None or not challenge.is_usable:
            return "expired", challenge
        if security.otp_matches(challenge, code):
            challenge.used_at = timezone.now()
            challenge.save(update_fields=["used_at"])
            return "ok", challenge
        challenge.attempts += 1
        if challenge.attempts >= security.conf("OTP_MAX_ATTEMPTS"):
            challenge.invalidated = True
        challenge.save(update_fields=["attempts", "invalidated"])
        return ("exhausted" if challenge.invalidated else "invalid"), challenge

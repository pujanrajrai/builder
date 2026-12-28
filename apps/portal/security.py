"""Brute-force protection for the super admin portal.

Layers (outermost first):
  1. nginx limit_req on login endpoints (per IP, before Django is touched)
  2. IP block: too many failures from one IP -> blocked, escalating on repeat
  3. Account lock: too many failures against one email (from any IPs) -> short lock
     (stops distributed attacks that rotate IPs)
  4. OTP: 6 digits, short TTL, single use, limited attempts per code
"""
import hashlib
import hmac
import ipaddress
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import IPBlock, LoginAttempt

logger = logging.getLogger("apps.portal.security")


def conf(key):
    return settings.PORTAL_SECURITY[key]


# --- client IP -------------------------------------------------------------
def get_client_ip(request):
    """IP of the real client. Only trusts a header that OUR proxy sets
    (settings.CLIENT_IP_HEADER, e.g. X-Real-IP from nginx); never X-Forwarded-For
    as sent by the client."""
    header = getattr(settings, "CLIENT_IP_HEADER", None)
    candidate = request.META.get(header, "") if header else ""
    for value in (candidate.strip(), request.META.get("REMOTE_ADDR", "")):
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            continue
    return "0.0.0.0"


# --- IP blocks -------------------------------------------------------------
def active_block(ip):
    return IPBlock.objects.filter(ip=ip, blocked_until__gt=timezone.now()).order_by("-blocked_until").first()


def _block_ip(ip, failures):
    now = timezone.now()
    repeat = IPBlock.objects.filter(ip=ip, created_at__gte=now - conf("IP_REPEAT_WINDOW")).exists()
    duration = conf("IP_REPEAT_BLOCK") if repeat else conf("IP_BLOCK")
    block = IPBlock.objects.create(
        ip=ip,
        reason=f"{failures} failed sign-in attempts" + (" (repeat offender)" if repeat else ""),
        blocked_until=now + duration,
    )
    logger.warning("Blocked IP %s until %s (%s)", ip, block.blocked_until, block.reason)
    return block


# --- account lock ----------------------------------------------------------
def account_locked(email):
    since = timezone.now() - conf("ACCOUNT_WINDOW")
    failures = LoginAttempt.objects.filter(email=email, success=False, created_at__gte=since).count()
    return failures >= conf("ACCOUNT_MAX_FAILURES")


# --- recording -------------------------------------------------------------
def record_attempt(request, email, stage, success):
    ip = get_client_ip(request)
    LoginAttempt.objects.create(
        email=email[:320], ip=ip, stage=stage, success=success,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:300],
    )
    if success:
        return None
    since = timezone.now() - conf("IP_WINDOW")
    failures = LoginAttempt.objects.filter(ip=ip, success=False, created_at__gte=since).count()
    if failures >= conf("IP_MAX_FAILURES") and not active_block(ip):
        return _block_ip(ip, failures)
    return None


# --- OTP -------------------------------------------------------------------
def generate_otp():
    return f"{secrets.randbelow(10 ** conf('OTP_DIGITS')):0{conf('OTP_DIGITS')}d}"


def hash_otp(challenge_salt, code):
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, f"{challenge_salt}:{code}".encode(), hashlib.sha256).hexdigest()


def otp_matches(challenge, code):
    expected = hash_otp(challenge.created_at.isoformat(), code)
    return hmac.compare_digest(expected, challenge.code_hash)


def otp_ttl():
    return timedelta(seconds=conf("OTP_TTL_SECONDS"))

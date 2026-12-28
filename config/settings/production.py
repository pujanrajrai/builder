from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import ADMIN_URL, SECRET_KEY, env, env_bool, env_list  # noqa: F401

DEBUG = False

# Refuse to boot with placeholder / weak secrets.
if len(SECRET_KEY) < 50 or "replace" in SECRET_KEY or "insecure" in SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a random string of 50+ characters")
if ADMIN_URL in ("admin/", ""):
    raise ImproperlyConfigured("Set DJANGO_ADMIN_URL to a non-default path, e.g. 'ops-7f3k2/'")
if not SECRETS_KEYS:  # noqa: F405
    raise ImproperlyConfigured("Set SECRETS_KEYS (see .envs/.production.example): it encrypts sites' secrets")

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# TLS terminates at nginx, which sets X-Forwarded-Proto from its own scheme.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SECURE_HSTS_SECONDS = int(env("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True

# nginx overwrites X-Real-IP with the connecting address, so it can't be spoofed.
CLIENT_IP_HEADER = "HTTP_X_REAL_IP"

SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# Never print sign-in codes outside local.
PORTAL_OTP_TO_CONSOLE = False

# /files/<link> is resolved by Django (per site), the bytes are sent by nginx.
MEDIA_ACCEL_PREFIX = "/_media/"

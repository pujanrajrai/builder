"""Settings shared by every environment. Environment modules extend this."""
import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Environment variable {name} is required")
    return value


def env_bool(name, default=False):
    return str(env(name, default)).lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")

# Keys that encrypt each site's private secrets (payment gateway keys…), see apps/sitebuilder/secrets.py.
# "id:key,id:key": the first one encrypts, all of them decrypt (add a new one first to rotate).
# Make one with: python -c "import os,base64;print('k1:'+base64.urlsafe_b64encode(os.urandom(32)).decode())"
SECRETS_KEYS = env("SECRETS_KEYS", "")

# --- Multi-tenancy (django-tenants) ----------------------------------------
# Public schema only: platform-level data (tenants, domains, platform users).
SHARED_APPS = [
    "django_tenants",  # must be first
    "apps.tenants",
    "apps.accounts",
    "apps.billing",
    "apps.portal",
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.admin",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
]

# Every tenant schema: per-site data.
TENANT_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.admin",
    "apps.accounts",
    "apps.core",
    "apps.sitebuilder",
]

INSTALLED_APPS = list(SHARED_APPS) + [a for a in TENANT_APPS if a not in SHARED_APPS]

TENANT_MODEL = "tenants.Tenant"
TENANT_DOMAIN_MODEL = "tenants.Domain"
PUBLIC_SCHEMA_NAME = "public"
PUBLIC_SCHEMA_URLCONF = "config.urls.public"
ROOT_URLCONF = "config.urls.tenant"
SHOW_PUBLIC_IF_NO_TENANT_FOUND = False
DATABASE_ROUTERS = ("django_tenants.routers.TenantSyncRouter",)

MIDDLEWARE = [
    "django_tenants.middleware.main.TenantMainMiddleware",  # must be first
    "apps.tenants.middleware.TenantAccessMiddleware",  # expired/suspended sites stop serving
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.portal.support.SupportSessionMiddleware",  # support sessions end with the site's permission
    "apps.sitebuilder.middleware.HistoryActorMiddleware",  # who made each change (history / undo)
    "apps.siteadmin.devmode.DeveloperModeMiddleware",  # designing only while a superadmin allows it
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.portal.middleware.PortalIPBlockMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.portal.context_processors.portal",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django_tenants.postgresql_backend",
        "NAME": env("POSTGRES_DB", required=True),
        "USER": env("POSTGRES_USER", required=True),
        "PASSWORD": env("POSTGRES_PASSWORD", required=True),
        "HOST": env("POSTGRES_HOST", "db"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": int(env("POSTGRES_CONN_MAX_AGE", "60")),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", "Asia/Kathmandu")  # plan expiry dates follow this
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Production sets this so nginx (internal location) sends file bytes.
MEDIA_ACCEL_PREFIX = None

# Site files (Website > Files). nginx's client_max_body_size must be larger.
SITE_UPLOAD_MAX_BYTES = 20 * 1024 * 1024
SITE_UPLOAD_EXTENSIONS = {
    # images
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico",
    # fonts
    ".woff", ".woff2", ".ttf", ".otf",
    # documents & data
    ".pdf", ".txt", ".csv", ".json", ".xml",
    # audio / video
    ".mp4", ".webm", ".mp3", ".wav", ".ogg",
    # code libraries
    ".css", ".js", ".map",
}
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Auth --------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "portal:login"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS[1]["OPTIONS"] = {"min_length": 12}

# --- Email -------------------------------------------------------------------
EMAIL_BACKEND = env("DJANGO_EMAIL_BACKEND", "apps.core.mail.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")  # also the name the TLS certificate is verified against
# Optional: dial this address instead (e.g. an unproxied DNS record when EMAIL_HOST is behind Cloudflare).
EMAIL_CONNECT_HOST = env("EMAIL_CONNECT_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)  # STARTTLS, port 587
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)  # implicit TLS, port 465
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Builder <no-reply@localhost>")

# --- Super admin portal security -------------------------------------------
# Header set by OUR reverse proxy carrying the real client IP. None = REMOTE_ADDR.
CLIENT_IP_HEADER = None
PORTAL_SESSION_AGE = 60 * 60 * 8  # 8h, then sign in again
# Local only: also print OTP codes to the server terminal, and don't fail the
# login if the email can't be sent. Forced off in production/dev.
PORTAL_OTP_TO_CONSOLE = False
PORTAL_SECURITY = {
    # IP: 10 failures in 15 min -> blocked 1h; blocked again within 24h -> 24h.
    "IP_MAX_FAILURES": 10,
    "IP_WINDOW": timedelta(minutes=15),
    "IP_BLOCK": timedelta(hours=1),
    "IP_REPEAT_WINDOW": timedelta(hours=24),
    "IP_REPEAT_BLOCK": timedelta(hours=24),
    # Account: 5 failures in 15 min (from any IPs) -> locked until the window passes.
    "ACCOUNT_MAX_FAILURES": 5,
    "ACCOUNT_WINDOW": timedelta(minutes=15),
    # OTP: 6 digits, valid 5 min, 5 tries per code, resend after 60s, max 3 codes per 15 min.
    "OTP_DIGITS": 6,
    "OTP_TTL_SECONDS": 300,
    "OTP_MAX_ATTEMPTS": 5,
    "OTP_RESEND_COOLDOWN_SECONDS": 60,
    "OTP_MAX_SENDS": 3,
    "OTP_SEND_WINDOW": timedelta(minutes=15),
}

# Hostname of the platform itself (public schema), e.g. "localhost" or "example.com".
PLATFORM_DOMAIN = env("PLATFORM_DOMAIN", "localhost")
PLATFORM_CURRENCY = env("PLATFORM_CURRENCY", "Rs")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "standard"}},
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", "INFO")},
}

# Admin lives at an unguessable path outside local (e.g. "ops-7f3k2/").
ADMIN_URL = env("DJANGO_ADMIN_URL", "admin/")

# Algorithm sandbox (sandbox/runner.py): reached through a socket file shared with web only.
# The token is generated by scripts/*.sh into .envs/.<env>.sandbox.
SANDBOX_SOCKET = env("SANDBOX_SOCKET", "/run/sandbox/sandbox.sock")
SANDBOX_TOKEN = env("SANDBOX_TOKEN", "")

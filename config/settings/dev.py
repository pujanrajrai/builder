"""Dev server (shared development environment): mirrors production, a few knobs relaxed."""
from .production import *  # noqa: F401,F403

# Short HSTS so a misconfigured dev domain isn't pinned for a year.
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_PRELOAD = False

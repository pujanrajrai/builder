"""Support access: the platform's super admins open a site's admin without its password, but
only while the site's own admin allows it, and only for the time they chose.

1. A site admin turns support access on for 1 hour … 7 days (Account > Support access), and can
   turn it off any time. While it is off, nothing below works.
2. A super admin (signed in to the portal with password + emailed code) presses "Open site admin".
   The portal makes a one-time ticket, good for 60 seconds, and sends them to the site's own
   domain with it. The site checks the ticket and signs them in as the site's "Platform support"
   user: never as one of the site's own people, so every change in History says it was support.
3. Each request checks that access is still on; when it ends or is turned off, the session ends.
4. While in a support session: same screens as the site's admin (secrets masked like for them),
   but no password changes and no changes to support access itself. A banner says it is support.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

DURATIONS = [(1, "1 hour"), (4, "4 hours"), (24, "1 day"), (72, "3 days"), (168, "7 days")]
TICKET_SECONDS = 60
SESSION_KEY = "support"


def support_email():
    return f"support@{getattr(settings, 'PLATFORM_DOMAIN', 'localhost')}"


def active_access(tenant):
    from .models import SupportAccess

    return (SupportAccess.objects.filter(tenant=tenant, revoked_at__isnull=True, expires_at__gt=timezone.now())
            .order_by("-expires_at").first())


def grant(tenant, by_email, hours):
    from .models import SupportAccess

    if hours not in dict(DURATIONS):
        raise ValueError("Choose one of the offered times.")
    now = timezone.now()
    SupportAccess.objects.filter(tenant=tenant, revoked_at__isnull=True, expires_at__gt=now).update(
        revoked_at=now, revoked_by=by_email[:254])  # one at a time: the new one replaces it
    return SupportAccess.objects.create(tenant=tenant, granted_by=by_email[:254], granted_at=now,
                                        expires_at=now + timedelta(hours=hours))


def revoke(tenant, by_email):
    from .models import SupportAccess

    now = timezone.now()
    return SupportAccess.objects.filter(tenant=tenant, revoked_at__isnull=True, expires_at__gt=now).update(
        revoked_at=now, revoked_by=by_email[:254])


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_ticket(tenant, staff_email, ip=None):
    """For the portal: a one-time token, or None when the site hasn't allowed support."""
    from .models import SupportVisit

    access = active_access(tenant)
    if access is None:
        return None
    token = secrets.token_urlsafe(32)
    SupportVisit.objects.create(tenant=tenant, access=access, staff_email=staff_email[:254], ticket_hash=_hash(token),
                                ticket_expires_at=timezone.now() + timedelta(seconds=TICKET_SECONDS), ip=ip)
    return token


def redeem(tenant, token):
    """On the site: the visit this ticket opens (once), or None."""
    from django.db import transaction

    from .models import SupportVisit

    if not token or len(token) > 100:
        return None
    with transaction.atomic():
        visit = (SupportVisit.objects.select_for_update().select_related("access")
                 .filter(tenant=tenant, ticket_hash=_hash(token), started_at__isnull=True,
                         ticket_expires_at__gt=timezone.now()).first())
        if visit is None or not visit.access.active:
            return None
        visit.started_at = timezone.now()
        visit.save(update_fields=["started_at"])
    return visit


def support_user():
    """The site's own "Platform support" user (current schema). It has no password: the only
    way in is a ticket."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    user, created = User.objects.get_or_create(email=support_email(), defaults={"full_name": "Platform support"})
    if created or user.has_usable_password():
        user.set_unusable_password()
        user.is_active, user.is_staff, user.is_superuser = True, False, False
        user.save()
    return user


def actor(request):
    """Who is acting, for every record: the site's person, or "support: <super admin>"."""
    info = getattr(request, "support", None)
    return f"support: {info['by']}"[:254] if info else request.user.email


def session_info(request):
    """{"by", "until"} while this request is a support session, else None."""
    session = getattr(request, "session", None)
    return session.get(SESSION_KEY) if session is not None else None


class SupportSessionMiddleware:
    """On every site request of a support session: end it when access ended or was turned off."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        info = session_info(request)
        if info and getattr(getattr(request, "tenant", None), "schema_name", "public") != "public":
            from django.contrib import messages
            from django.contrib.auth import logout
            from django.shortcuts import redirect

            from .models import SupportAccess

            access = SupportAccess.objects.filter(pk=info.get("access"), tenant=request.tenant).first()
            until = info.get("until", "")
            if access is None or not access.active or until <= timezone.now().isoformat():
                logout(request)
                if request.path.startswith("/admin/") and request.path != "/admin/login/":
                    messages.info(request, "Support access has ended for this site.")
                    return redirect("siteadmin:login")
            else:
                request.support = info
        return self.get_response(request)

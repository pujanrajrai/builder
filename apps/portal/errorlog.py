"""The error log: every server error (500) on every site, and the problems a page's own code has.

- Crashes are caught with Django's got_request_exception signal, so a 500 still happens (and
  still goes to the server log), but it is also saved here, with the page, the error and time.
- Page problems (a template mistake, a page's algorithm that failed) are already shown on the
  page as a red note; they are saved here too, so nobody has to spot them by chance.
- The same error again is one row: count and last_seen go up. A fixed one that comes back is
  opened again.
- Nothing the visitor sent (form fields, passwords, secrets) is stored: only the address, the
  error and where in the code it happened. Saving never breaks the request: if it fails, the
  failure is only logged.
"""
import hashlib
import logging
import re
import traceback as tb

from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

log = logging.getLogger(__name__)

MAX_OPEN_PER_SITE = 500  # a broken loop can't fill the table
APP_FRAME = re.compile(r"/app/(apps|config|sandbox)/")


def _tenant(request):
    t = getattr(request, "tenant", None) if request is not None else None
    if t is None or getattr(t, "schema_name", "public") == "public":
        return None
    return t if t.pk else None


def _where(exc):
    """The last frame in our own code ("apps/x.py:12 in view"), else the last frame."""
    frames = tb.extract_tb(exc.__traceback__) if exc is not None else []
    own = [f for f in frames if APP_FRAME.search(f.filename)] or frames
    if not own:
        return ""
    f = own[-1]
    name = f.filename.split("/app/", 1)[-1]
    return f"{name}:{f.lineno} in {f.name}"[:300]


def _route(request):
    match = getattr(request, "resolver_match", None)
    if match is not None and match.route:
        return match.route
    return re.sub(r"\d+", "<n>", request.path)[:300]


def _save(*, tenant, fingerprint, kind, request, error_type, message, where, trace):
    from .models import ErrorLog

    now = timezone.now()
    user = getattr(request, "user", None)
    email = user.email if user is not None and getattr(user, "is_authenticated", False) else ""
    path = request.get_full_path()[:500] if request is not None else ""
    with transaction.atomic():
        n = (ErrorLog.objects.filter(tenant=tenant, fingerprint=fingerprint)
             .update(count=F("count") + 1, last_seen=now, path=path, user=email[:254],
                     message=message[:1000], traceback=trace, resolved_at=None, resolved_by=""))
        if n:
            return
        if ErrorLog.objects.filter(tenant=tenant, resolved_at__isnull=True).count() >= MAX_OPEN_PER_SITE:
            return
        ErrorLog.objects.create(
            tenant=tenant, fingerprint=fingerprint, kind=kind, method=(request.method if request else "")[:10],
            path=path, error_type=error_type[:200], message=message[:1000], where=where, traceback=trace,
            user=email[:254], first_seen=now, last_seen=now)


def record_exception(request, exc):
    """A request crashed (500)."""
    try:
        if connection.needs_rollback or not connection.is_usable():
            return  # the database is what broke: the server log has it
        error_type = type(exc).__name__
        where = _where(exc)
        trace = "".join(tb.format_exception(type(exc), exc, exc.__traceback__))[-20000:]
        key = f"crash|{error_type}|{where}|{_route(request)}"
        _save(tenant=_tenant(request), fingerprint=hashlib.sha256(key.encode()).hexdigest(), kind="crash",
              request=request, error_type=error_type, message=str(exc), where=where, trace=trace)
    except Exception:
        log.exception("Could not save an error to the error log")



def record_problem(request, message, where=""):
    """A page's own code has a mistake (shown on the page as a note). Not a crash."""
    try:
        key = f"page|{request.path}|{message}"
        _save(tenant=_tenant(request), fingerprint=hashlib.sha256(key.encode()).hexdigest(), kind="page",
              request=request, error_type="", message=message, where=where[:300], trace="")
    except Exception:
        log.exception("Could not save a page problem to the error log")


def on_request_exception(sender, request=None, **kwargs):
    import sys

    exc = sys.exc_info()[1]
    if exc is not None and request is not None:
        record_exception(request, exc)


def open_count(tenant):
    from .models import ErrorLog

    return ErrorLog.objects.filter(tenant=tenant, resolved_at__isnull=True).count()


def ai_text(errors):
    """Open errors as plain text, to paste to an AI assistant (no tracebacks)."""
    lines = []
    for e in errors:
        kind = "Server error (500)" if e.kind == "crash" else "Page problem"
        lines.append(f"- {kind} at {e.method + ' ' if e.method else ''}{e.path or '/'}: {e.summary}"
                     f"  ({e.count}x, last {timezone.localtime(e.last_seen):%Y-%m-%d %H:%M})")
    return "\n".join(lines)


def prompt_section():
    """Open errors of the current site, for the AI prompts (empty when there are none)."""
    from .models import ErrorLog

    tenant = getattr(connection, "tenant", None)
    if tenant is None or getattr(tenant, "schema_name", "public") == "public":
        return ""
    errors = list(ErrorLog.objects.filter(tenant=tenant, resolved_at__isnull=True)[:15])
    if not errors:
        return ""
    return ("\n\n### Errors on the site right now (fix these if your change touches them)\n" + ai_text(errors))

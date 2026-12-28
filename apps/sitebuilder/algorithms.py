"""Running owner-written algorithms.

The Python itself runs in the sandbox container (sandbox/runner.py): no network, no
database, no files. When the code asks for data (data["blog-posts"].find(...)), the
sandbox passes the request here, and it is run with the ORM inside the current site's
own schema: no SQL, no other site, no other tables than its own forms' entries.

Limits on top of the sandbox's (10 s, 256 MB, 200 data operations a run):
  * find: at most 100 entries at a time
  * delete: at most 10 entries a call, and 10 a minute for the whole site
  * create / update: validated exactly like the admin's entry form
  * every change is kept in History, as "algorithm:<slug>", one batch per run
  * a run that fails is rolled back: nothing it changed is kept
"""
import json
import socket
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import F, Q
from django.db.models.fields.json import KT
from django.http import QueryDict
from django.utils import timezone

from .formbuilder import MEDIA_TYPES, build_form, entry_uses, ftype, to_json
from .history import acting_as
from .models import ChangeLog, FormEntry, SiteForm

TIMEOUT = 10            # seconds per run
MAX_FIND = 100          # entries per find()
MAX_OFFSET = 100_000
DELETE_PER_CALL = 10
DELETE_PER_MINUTE = 10  # per site, all algorithms together
MAX_WHERE = 10
LOOKUPS = {"exact", "contains", "icontains", "startswith", "gt", "gte", "lt", "lte", "in", "ne", "isnull"}
META_KEYS = {"id", "created_at", "updated_at", "public"}


class OpError(Exception):
    """Refused: the message goes back to the algorithm as a DataError."""


def _form(slug):
    if not isinstance(slug, str):
        raise OpError("Form id must be text.")
    f = SiteForm.objects.filter(slug=slug).first()
    if f is None:
        raise OpError(f"No form {slug!r}. Forms: {', '.join(SiteForm.objects.values_list('slug', flat=True))}")
    return f


def _row(e, urls=None):
    row = {"id": e.pk, **e.data, "public": e.is_published,
           "created_at": e.created_at.isoformat(), "updated_at": e.updated_at.isoformat()}
    for f in e.form.active_fields:  # images / files: their address too, e.g. cover_image_url
        if ftype(f) in MEDIA_TYPES:
            v = e.data.get(f["key"])
            row[f"{f['key']}_url"] = (urls or {}).get(v, "") if isinstance(v, int) else ""
    return row


def _rows(site_form, entries):
    from .models import MediaFile

    media = [f["key"] for f in site_form.active_fields if ftype(f) in MEDIA_TYPES]
    ids = {e.data.get(k) for e in entries for k in media} - {None, ""}
    urls = {m.pk: m.url for m in MediaFile.objects.filter(pk__in=[i for i in ids if isinstance(i, int)])}
    for e in entries:
        e.form = site_form
    return [_row(e, urls) for e in entries]


def _scalar(v):
    if isinstance(v, bool) or v is None or isinstance(v, (int, float, str)):
        return v
    raise OpError("Filter values must be text, numbers, true/false or null.")


def _where(site_form, where):
    """{"title__icontains": "nepal", "category": 3, "public": True} -> a queryset of this form's entries."""
    if not isinstance(where, dict):
        raise OpError("Bad filters.")
    if len(where) > MAX_WHERE:
        raise OpError(f"At most {MAX_WHERE} filters.")
    keys = {f["key"] for f in site_form.active_fields}
    qs = site_form.entries.all()
    for n, (raw, value) in enumerate(where.items()):
        key, _, op = str(raw).partition("__")
        op = op or "exact"
        if op not in LOOKUPS:
            raise OpError(f"Unknown filter {raw!r}. Use __{', __'.join(sorted(LOOKUPS))}.")
        if key not in keys and key not in META_KEYS:
            raise OpError(f"{site_form.slug!r} has no field {key!r}. Fields: {', '.join(sorted(keys))}")
        meta = {"id": "pk", "created_at": "created_at", "updated_at": "updated_at", "public": "is_published"}.get(key)
        if op == "in":
            if not isinstance(value, (list, tuple)) or len(value) > 100:
                raise OpError("__in needs a list of at most 100 values.")
            value = [_scalar(v) for v in value]
        elif op == "isnull":
            value = bool(value)
        else:
            value = _scalar(value)
        if meta in ("created_at", "updated_at") and isinstance(value, str):
            value = _when(value)  # "2026-12-25" or an ISO time, in the site's time zone
        if meta:
            column = meta
        elif op in ("contains", "icontains", "startswith"):
            column = f"_t{n}"  # text inside the value, not JSON containment
            qs = qs.annotate(**{column: KT(f"data__{key}")})
            value = str(value)
        else:
            column = f"data__{key}"
        cond = Q(**{column if op in ("exact", "ne") else f"{column}__{op}": value})
        qs = qs.exclude(cond) if op == "ne" else qs.filter(cond)
    return qs


def _when(text):
    from django.utils.dateparse import parse_date, parse_datetime

    try:
        d = parse_datetime(text)
        if d is None:
            day = parse_date(text)
            if day is None:
                raise ValueError
            from datetime import datetime

            d = datetime(day.year, day.month, day.day)
    except ValueError:
        raise OpError(f"{text!r} is not a date: use 2026-12-25 or 2026-12-25T10:30:00.") from None
    return timezone.make_aware(d) if timezone.is_naive(d) else d


def _order(site_form, order):
    if order in (None, ""):
        return ["-created_at", "-id"]
    items = order if isinstance(order, (list, tuple)) else [order]
    keys = {f["key"] for f in site_form.active_fields}
    out = []
    for o in items[:3]:
        o = str(o)
        desc, key = o.startswith("-"), o.lstrip("-")
        if key not in keys and key not in META_KEYS:
            raise OpError(f"Can't sort by {key!r}.")
        col = {"id": "id", "created_at": "created_at", "updated_at": "updated_at", "public": "is_published"}.get(key)
        expr = F(col) if col else F(f"data__{key}")
        out.append(expr.desc(nulls_last=True) if desc else expr.asc(nulls_last=True))
    return out + ["-id"]


def _int(v, name, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise OpError(f"{name} must be a whole number from {lo} to {hi}.")
    return v


def _post_data(site_form, values):
    """JSON values -> what the entry form expects (like a browser would send)."""
    qd = QueryDict(mutable=True)
    for f in site_form.active_fields:
        k = f["key"]
        if k not in values:
            continue
        v = values[k]
        t = ftype(f)
        if t == "checkbox":
            if v:
                qd[k] = "on"
        elif isinstance(v, (list, tuple)):
            qd.setlist(k, [str(x) for x in v])
        elif v is None:
            qd[k] = ""
        elif isinstance(v, bool):
            qd[k] = "true" if v else "false"
        else:
            qd[k] = str(v)
    return qd


def _save(site_form, values, entry=None, public=None, actor="", visitor=False):
    if not isinstance(values, dict):
        raise OpError("Values must be a dict of field: value.")
    keys = {f["key"] for f in site_form.active_fields}
    unknown = set(values) - keys
    if unknown:
        raise OpError(f"{site_form.slug!r} has no field {', '.join(sorted(map(str, unknown)))}.")
    merged = {**(entry.data if entry else {}), **values}
    form = build_form(site_form, data=_post_data(site_form, merged), entry_id=entry.pk if entry else None)
    if not form.is_valid():
        errs = "; ".join(f"{k}: {' '.join(v)}" for k, v in form.errors.items())
        raise OpError(f"Not saved: {errs}")
    data = to_json(form.cleaned_data)
    if entry is None:
        entry = FormEntry(form=site_form, source=FormEntry.SOURCE_WEBSITE if visitor else FormEntry.SOURCE_ADMIN,
                          created_by=actor[:254], is_read=True)
    entry.data = data
    if public is not None:
        entry.is_published = bool(public)
    entry.save()
    return _rows(site_form, [entry])[0]


def _delete(site_form, ids):
    if not isinstance(ids, list) or not ids:
        raise OpError("delete() needs entry ids.")
    if len(ids) > DELETE_PER_CALL:
        raise OpError(f"At most {DELETE_PER_CALL} entries per delete().")
    ids = [_int(i, "id", 1, 2**62) for i in ids]
    # one site-wide counter: deletes by any algorithm in the last minute (lock: no race between runs)
    with connection.cursor() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(current_schema() || ':algorithm-delete'))")
    recent = ChangeLog.objects.filter(model="entry", action=ChangeLog.DELETE, actor__startswith="algorithm:",
                                      created_at__gte=timezone.now() - timedelta(minutes=1)).count()
    entries = list(site_form.entries.filter(pk__in=ids))
    if recent + len(entries) > DELETE_PER_MINUTE:
        raise OpError(f"Algorithms can delete at most {DELETE_PER_MINUTE} entries a minute "
                      f"({recent} in the last minute). Try again shortly.")
    for e in entries:
        n = entry_uses(site_form, e.pk)
        if n:
            raise OpError(f"Entry {e.pk} is used by {n} other entr{'y' if n == 1 else 'ies'}: not deleted.")
    for e in entries:
        e.delete()
    return len(entries)


def run_op(msg, actor, visitor):
    op = msg.get("op")
    if op == "forms":
        return [{"id": f.slug, "name": f.name,
                 "fields": [{"key": x["key"], "label": x["label"], "type": ftype(x), "required": bool(x.get("required")),
                             **({"options": x["options"]} if x.get("options") else {})} for x in f.active_fields]}
                for f in SiteForm.objects.all()]
    site_form = _form(msg.get("form"))
    if op == "find":
        limit = _int(msg.get("limit", 20), "limit", 1, MAX_FIND)
        offset = _int(msg.get("offset", 0), "offset", 0, MAX_OFFSET)
        qs = _where(site_form, msg.get("where") or {}).order_by(*_order(site_form, msg.get("order")))
        return _rows(site_form, list(qs[offset:offset + limit]))
    if op == "count":
        return _where(site_form, msg.get("where") or {}).count()
    if op == "get":
        e = site_form.entries.filter(pk=_int(msg.get("id"), "id", 1, 2**62)).first()
        return _rows(site_form, [e])[0] if e else None
    if op == "create":
        public = msg.get("public")
        return _save(site_form, msg.get("values"), public=bool(public), actor=actor, visitor=visitor)
    if op == "update":
        e = site_form.entries.filter(pk=_int(msg.get("id"), "id", 1, 2**62)).first()
        if e is None:
            raise OpError(f"No entry {msg.get('id')} in {site_form.slug!r}.")
        return _save(site_form, msg.get("values"), entry=e, public=msg.get("public"), actor=actor)
    if op == "delete":
        return _delete(site_form, msg.get("ids"))
    raise OpError(f"Unknown operation {op!r}.")


# ---------------------------------------------------------------- talking to the sandbox
class SandboxUnavailable(Exception):
    pass


def _lines(sock):
    buf = b""
    while True:
        chunk = sock.recv(65536)
        if not chunk:
            if buf:
                yield buf
            return
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line
        if len(buf) > 4 * 1024 * 1024:
            raise SandboxUnavailable("Sandbox sent too much.")


def execute(algorithm_slug, code, request_info, actor, visitor=False, dry_run=False, timeout=TIMEOUT):
    """Run code in the sandbox. Returns {ok, result, logs, error, ms, ops, batch}.
    Every change it makes is kept only if the run succeeds (and dry_run is off)."""
    batch = uuid.uuid4().hex
    started = time.monotonic()
    path = getattr(settings, "SANDBOX_SOCKET", "")
    token = getattr(settings, "SANDBOX_TOKEN", "")
    if not path or not token:
        raise SandboxUnavailable("The algorithm sandbox isn't configured.")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout + 5)
    try:
        sock.connect(path)
    except OSError as e:
        sock.close()
        raise SandboxUnavailable("The algorithm sandbox isn't running.") from e
    done = None
    try:
        with transaction.atomic(), acting_as(f"algorithm:{algorithm_slug}"[:120], batch=batch):
            with connection.cursor() as c:  # no single query may hold the database for long
                c.execute("SET LOCAL statement_timeout = '3s'")
            job = {"token": token, "code": code, "request": request_info, "timeout": timeout}
            sock.sendall((json.dumps(job, default=str) + "\n").encode())
            for line in _lines(sock):
                msg = json.loads(line)
                if msg.get("done"):
                    done = msg
                    break
                if time.monotonic() - started > timeout + 1:
                    raise SandboxUnavailable("Stopped: took too long.")
                try:
                    sid = transaction.savepoint()
                    answer = {"ok": True, "result": run_op(msg, actor, visitor)}
                    transaction.savepoint_commit(sid)
                except OpError as e:
                    transaction.savepoint_rollback(sid)
                    answer = {"ok": False, "error": str(e)}
                except Exception as e:  # a bad value deep in the ORM: refuse, keep the run going
                    transaction.savepoint_rollback(sid)
                    answer = {"ok": False, "error": f"Refused: {type(e).__name__}"}
                sock.sendall((json.dumps(answer, default=str) + "\n").encode())
            if done is None:
                done = {"ok": False, "error": "The sandbox stopped unexpectedly."}
            if not done.get("ok") or dry_run:
                transaction.set_rollback(True)
    finally:
        sock.close()
    done.pop("done", None)
    done["batch"] = batch if done.get("ok") and not dry_run else ""
    done.setdefault("ms", int((time.monotonic() - started) * 1000))
    return done

"""History of every change to a site's content, and Undo.

Every create / update / delete of entries, forms, pages, components and algorithms is
recorded with who did it (the signed-in owner, a website visitor, an algorithm), when, and
the full row before and after. One request or one algorithm run is a "batch", so a bad
run can be undone in one go.

Who is acting is set per request (middleware) or per run with `acting_as(...)`.
"""
import contextlib
import contextvars
import uuid
from datetime import date, datetime
from decimal import Decimal

from django.db import IntegrityError, models, transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.utils import timezone

_actor = contextvars.ContextVar("history_actor", default="system")
_batch = contextvars.ContextVar("history_batch", default="")

# fields that change without anyone editing anything: not worth a history row on their own
QUIET_FIELDS = {"updated_at", "is_read"}


@contextlib.contextmanager
def acting_as(actor, batch=None):
    """Everything saved inside is recorded as done by `actor`, in one batch."""
    t1, t2 = _actor.set(str(actor)[:120]), _batch.set(batch or uuid.uuid4().hex)
    try:
        yield _batch.get()
    finally:
        _actor.reset(t1)
        _batch.reset(t2)


def current_batch():
    return _batch.get()


def _json(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def snapshot(obj):
    """All concrete columns of a row (foreign keys as ids), JSON-safe."""
    return {f.attname: _json(getattr(obj, f.attname)) for f in obj._meta.concrete_fields}


def _label(obj):
    from .models import FormEntry

    if isinstance(obj, FormEntry):
        from .formbuilder import Lookup

        named = next((f for f in obj.form.active_fields
                      if f.get("type") not in ("richtext", "textarea", "image", "file")), None)
        title = Lookup().show(named, obj.data.get(named["key"])) if named else ""
        return f"{obj.form.name} · {title or f'#{obj.pk}'}"[:200]
    if obj._meta.model_name == "seosettings":
        return "SEO settings"
    for attr in ("name", "title", "path"):
        if getattr(obj, attr, ""):
            return str(getattr(obj, attr))[:200]
    return f"#{obj.pk}"


def _tracked():
    from .models import Algorithm, Component, FormEntry, Page, SeoSettings, SiteForm

    return {FormEntry: "entry", SiteForm: "form", Page: "page", Component: "component", Algorithm: "algorithm",
            SeoSettings: "seo"}


# ---------------------------------------------------------------- signal handlers
def _pre_save(sender, instance, **kwargs):
    instance._history_before = None
    if instance.pk:
        old = sender._base_manager.filter(pk=instance.pk).first()
        instance._history_before = snapshot(old) if old else None


def _post_save(sender, instance, created, **kwargs):
    from .models import ChangeLog

    before = getattr(instance, "_history_before", None)
    after = snapshot(instance)
    if before is not None and not created:
        changed = {k for k in after if before.get(k) != after.get(k)} - QUIET_FIELDS
        if not changed:
            return
    ChangeLog.objects.create(
        model=_tracked()[sender], object_id=instance.pk, label=_label(instance),
        action=ChangeLog.CREATE if created or before is None else ChangeLog.UPDATE,
        before=before, after=after, actor=_actor.get(), batch=_batch.get() or uuid.uuid4().hex)


def _post_delete(sender, instance, **kwargs):
    from .models import ChangeLog

    try:
        label = _label(instance)
    except Exception:  # its form is being deleted in the same go
        label = f"#{instance.pk}"
    ChangeLog.objects.create(
        model=_tracked()[sender], object_id=instance.pk, label=label, action=ChangeLog.DELETE,
        before=snapshot(instance), after=None, actor=_actor.get(), batch=_batch.get() or uuid.uuid4().hex)


def connect():
    for model in _tracked():
        uid = f"history:{model.__name__}"
        pre_save.connect(_pre_save, sender=model, dispatch_uid=uid + ":pre")
        post_save.connect(_post_save, sender=model, dispatch_uid=uid + ":post")
        post_delete.connect(_post_delete, sender=model, dispatch_uid=uid + ":del")


# ---------------------------------------------------------------- undo
class UndoError(Exception):
    pass


def _model_for(name):
    return {v: k for k, v in _tracked().items()}[name]


def _restore_row(model, values):
    """Put a row back exactly as it was (same id), unless something else now has that id."""
    fields = {f.attname: f for f in model._meta.concrete_fields}
    clean = {}
    for k, v in values.items():
        if k not in fields:
            continue  # a column that no longer exists
        f = fields[k]
        if v is not None and isinstance(f, models.DateTimeField):
            v = datetime.fromisoformat(v)
        elif v is not None and isinstance(f, models.DateField):
            v = date.fromisoformat(v)
        clean[k] = v
    obj = model(**clean)
    obj.save(force_insert=not model._base_manager.filter(pk=obj.pk).exists())
    # auto_now / auto_now_add overwrote the original times: put them back (no history row for this)
    times = {f.attname: clean[f.attname] for f in model._meta.concrete_fields
             if (getattr(f, "auto_now", False) or getattr(f, "auto_now_add", False)) and clean.get(f.attname)}
    if times:
        model._base_manager.filter(pk=obj.pk).update(**times)
    return obj


def undo(log):
    """Reverse one change: a delete brings the row back, an edit restores the old values,
    a create removes what was created."""
    if log.model == "secret":  # History never keeps secret values, so there is nothing to put back
        raise UndoError("Secrets can't be undone: open the secret and enter the value again.")
    model = _model_for(log.model)
    try:
        with transaction.atomic():
            _undo(log, model)
    except IntegrityError:
        raise UndoError("Something else now uses its address or ID: change that first.")


def _undo(log, model):
    from .models import ChangeLog, FormEntry, SiteForm

    if log.action == ChangeLog.DELETE:
        if model._base_manager.filter(pk=log.object_id).exists():
            raise UndoError("It already exists again.")
        if model is FormEntry and not SiteForm.objects.filter(pk=log.before.get("form_id")).exists():
            raise UndoError("Its form was deleted: undo the form's deletion first.")
        _restore_row(model, log.before)
    elif log.action in (ChangeLog.UPDATE, ChangeLog.RESTORE):
        if not model._base_manager.filter(pk=log.object_id).exists():
            raise UndoError("It has been deleted since: undo that deletion first.")
        _restore_row(model, log.before)
    elif log.action == ChangeLog.CREATE:
        obj = model._base_manager.filter(pk=log.object_id).first()
        if obj is None:
            raise UndoError("It has already been deleted.")
        obj.delete()


def undo_batch(batch, actor):
    """Undo every change of one batch (newest first), all or nothing."""
    from .models import ChangeLog

    logs = list(ChangeLog.objects.filter(batch=batch, undone_at__isnull=True).order_by("-id"))
    if not logs:
        raise UndoError("Nothing to undo.")
    # forms first when the batch deleted a form together with its entries
    logs.sort(key=lambda log: (0 if (log.model == "form" and log.action == ChangeLog.DELETE) else 1, -log.id))
    with transaction.atomic(), acting_as(f"{actor} (undo)"):
        for log in logs:
            undo(log)
        ChangeLog.objects.filter(pk__in=[log.pk for log in logs]).update(undone_at=timezone.now(), undone_by=actor[:120])
    return len(logs)


def undo_one(log, actor):
    from .models import ChangeLog

    if log.undone_at:
        raise UndoError("Already undone.")
    with transaction.atomic(), acting_as(f"{actor} (undo)"):
        undo(log)
        ChangeLog.objects.filter(pk=log.pk).update(undone_at=timezone.now(), undone_by=actor[:120])


def delete_entries_logged(qs):
    """Delete many entries fast: one bulk insert of history rows, one DELETE."""
    from .models import ChangeLog, FormEntry

    actor, batch = _actor.get(), _batch.get() or uuid.uuid4().hex
    entries = list(qs.select_related("form"))
    logs, now = [], timezone.now()
    for e in entries:
        logs.append(ChangeLog(model="entry", object_id=e.pk, label=f"{e.form.name} · #{e.pk}", action=ChangeLog.DELETE,
                              before=snapshot(e), after=None, actor=actor, batch=batch, created_at=now))
    with transaction.atomic():
        ChangeLog.objects.bulk_create(logs, batch_size=1000)
        FormEntry.objects.filter(pk__in=[e.pk for e in entries])._raw_delete(FormEntry.objects.db)
    return len(entries)

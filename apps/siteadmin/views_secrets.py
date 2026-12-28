"""Secrets: API keys, passwords and tokens for any service the site uses. Write-only (see sitebuilder/secrets.py).

A private value is never sent back to the browser: not in the form, not after an error, not in
History. People see a hint and can only replace it. Developer mode only, like algorithms."""
import re

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from apps.sitebuilder import secrets
from apps.sitebuilder.models import ChangeLog, Secret, SecretField

from .views import _ctx, site_login_required

MAX_FIELDS = 30
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")


@never_cache
@site_login_required
def secret_list(request):
    items = Secret.objects.prefetch_related("fields")
    return render(request, "sites/admin/secrets/list.html", _ctx(
        request, nav="secrets", items=items, configured=secrets.configured()))


def _rows_from_post(post, existing):
    """The rows the person sent, checked. Returns (rows, errors)."""
    ids, keys = post.getlist("field_id"), post.getlist("field_key")
    vis, values = post.getlist("field_visibility"), post.getlist("field_value")
    remove = set(post.getlist("remove"))
    rows, errors, seen = [], [], set()
    for i, key in enumerate(keys):
        fid = ids[i] if i < len(ids) else ""
        key = key.strip().lower()
        value = values[i] if i < len(values) else ""
        public = (vis[i] if i < len(vis) else "private") == "public"
        field = existing.get(int(fid)) if fid.isdigit() else None
        if fid and field is None:
            errors.append("A key was removed by someone else meanwhile: reload the page.")
            continue
        if field is not None and fid in remove:
            rows.append({"field": field, "remove": True})
            continue
        if not key and field is None:
            if value.strip():
                errors.append("Give every value a key name.")
            continue
        if not KEY_RE.match(key):
            errors.append(f"“{key or '(empty)'}”: key names use small letters, numbers, - and _.")
            continue
        if key in seen:
            errors.append(f"The key “{key}” is there twice.")
            continue
        seen.add(key)
        rows.append({"field": field, "key": key, "public": public, "value": value, "remove": False})
    if len([r for r in rows if not r["remove"]]) > MAX_FIELDS:
        errors.append(f"At most {MAX_FIELDS} keys in one secret.")
    return rows, errors


@never_cache
@sensitive_post_parameters("field_value")
@site_login_required
@require_http_methods(["GET", "POST"])
def secret_edit(request, pk=None):
    obj = get_object_or_404(Secret.objects.prefetch_related("fields"), pk=pk) if pk else None
    from apps.portal.support import actor as _actor

    actor = _actor(request)
    errors, posted = [], None
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:120]
        code = slugify(request.POST.get("code", "") or name).replace("-", "_")[:80]
        description = request.POST.get("description", "").strip()[:300]
        existing = {f.pk: f for f in obj.fields.all()} if obj else {}
        rows, errors = _rows_from_post(request.POST, existing)
        if not name:
            errors.insert(0, "Give it a name, e.g. SMS gateway.")
        if not code:
            errors.insert(0, "Give it a code, e.g. sms_gateway.")
        elif Secret.objects.filter(code=code).exclude(pk=obj.pk if obj else None).exists():
            errors.insert(0, f"Another secret already uses the code “{code}”.")
        if not errors and not secrets.configured() and any(
                not r["remove"] and not r["public"] and r["value"].strip() for r in rows):
            errors.append("Secrets aren't set up on this server (SECRETS_KEYS): private values can't be saved yet.")
        if not errors:
            try:
                obj = _save(obj, name, code, description, rows, actor)
            except secrets.SecretError as e:
                errors.append(str(e))
            else:
                messages.success(request, f"“{obj.name}” saved. Private values are encrypted and can't be shown again.")
                return redirect("siteadmin:secret_edit", pk=obj.pk)
        # show what they typed again, except private values: those are never sent back
        posted = {"name": name, "code": request.POST.get("code", ""), "description": description,
                  "rows": [{"id": r["field"].pk if r["field"] else "", "key": r.get("key") or r["field"].key,
                            "public": r.get("public", r["field"].is_public if r["field"] else False),
                            "value": r.get("value", "") if r.get("public") else "",
                            "masked": r["field"].masked if r["field"] and not r["field"].is_public else "",
                            "remove": r["remove"]} for r in rows]}
    if posted is None:
        posted = {"name": obj.name if obj else "", "code": obj.code if obj else "",
                  "description": obj.description if obj else "",
                  "rows": [{"id": f.pk, "key": f.key, "public": f.is_public,
                            "value": f.public_value if f.is_public else "",
                            "masked": "" if f.is_public else f.masked, "remove": False}
                           for f in (obj.fields.all() if obj else [])]}
        if not posted["rows"]:
            posted["rows"] = [{"id": "", "key": "", "public": False, "value": "", "masked": "", "remove": False}]
    history = list(ChangeLog.objects.filter(model="secret", object_id=obj.pk)[:20]) if obj else []
    for c in history:
        c.summary = (c.after or {}).get("values changed", "")
    return render(request, "sites/admin/secrets/edit.html", _ctx(
        request, nav="secrets", obj=obj, data=posted, errors=errors, configured=secrets.configured(),
        history=history))


@transaction.atomic
def _save(obj, name, code, description, rows, actor):
    before = secrets.snapshot(obj) if obj else None
    created = obj is None
    if created:
        obj = Secret(created_by=actor[:254])
    obj.name, obj.code, obj.description, obj.updated_by = name, code, description, actor[:254]
    obj.save()
    replaced = []
    for r in rows:
        f = r["field"]
        if r["remove"]:
            replaced.append(f"{f.key} (removed)")
            f.delete()
            continue
        if f is None:
            f = SecretField(secret=obj, key=r["key"], is_public=r["public"])
            secrets.set_value(f, r["value"], actor)
            if r["value"].strip():
                replaced.append(r["key"])
            f.save()
            continue
        changed = f.key != r["key"] or f.is_public != r["public"]
        if f.is_public != r["public"]:
            secrets.make_public(f, r["public"])  # never turns a private value into a visible one
            replaced.append(f"{r['key']} (now {'public' if r['public'] else 'private'})")
        f.key = r["key"]
        if f.is_public:
            if f.public_value != r["value"].strip():
                secrets.set_value(f, r["value"], actor)
                replaced.append(r["key"])
                changed = True
        elif r["value"].strip():  # private: empty means "keep what is there"
            secrets.set_value(f, r["value"], actor)
            replaced.append(r["key"])
            changed = True
        if changed:
            f.updated_by = actor[:254]
            f.save()
    obj = Secret.objects.prefetch_related("fields").get(pk=obj.pk)
    after = secrets.snapshot(obj)
    if replaced:
        after["values changed"] = ", ".join(replaced)
    if created or before != after:
        secrets.log(obj.pk, obj.name, ChangeLog.CREATE if created else ChangeLog.UPDATE, before, after, actor)
    return obj


@site_login_required
@require_POST
def secret_delete(request, pk):
    obj = get_object_or_404(Secret, pk=pk)
    with transaction.atomic():
        from apps.portal.support import actor

        secrets.log(obj.pk, obj.name, ChangeLog.DELETE, secrets.snapshot(obj), None, actor(request))
        obj.delete()
    messages.success(request, f"“{obj.name}” deleted. Code that used it gets nothing now.")
    return redirect("siteadmin:secrets")

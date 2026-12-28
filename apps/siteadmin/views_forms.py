"""Website Builder > Forms: build forms, read and manage their entries."""
import csv
import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, TextField
from django.db.models.functions import Cast
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.sitebuilder.formbuilder import (
    CODE_NAMES, FILTER_TYPES, META_COLUMNS, PAGE_SIZES, SORT_TYPES, Lookup, clean_admin, SchemaError, build_form, clean_html, clean_schema, entry_uses,
    ftype, links_to, options_for, to_json,
)
from apps.sitebuilder.models import MediaFile
from apps.sitebuilder.models import FormEntry, SiteForm

from .views import _ctx, site_login_required
from apps.portal.support import actor

SETTINGS = ("accept_submissions", "public_entries")


@never_cache
@site_login_required
def form_list(request):
    forms_ = SiteForm.objects.annotate(
        total=Count("entries"))
    templates = [
        ("contact", "Contact us", "Name, email, phone, subject and message from visitors."),
        ("categories", "Categories", "A list to link other forms to, like blog categories."),
        ("blog", "Blog posts", "Title, rich text body, cover image and a linked category."),
        ("service", "Services", "Service name, description, price and image."),
        ("testimonial", "Testimonials", "Reviews from customers; you publish the good ones."),
        ("", "Blank form", "Start from scratch with your own fields."),
    ]
    return render(request, "sites/admin/forms/list.html", _ctx(request, nav="forms", forms=forms_, templates=templates))


@never_cache
@site_login_required
def data_home(request):
    """Data: every form's entries in one place, newest activity first."""
    from django.db.models import Max

    forms_ = SiteForm.objects.annotate(
        total=Count("entries"),
        latest=Max("entries__created_at")).order_by("name")
    recent = FormEntry.objects.select_related("form").order_by("-created_at")[:12]
    lookup = Lookup()
    rows = []
    for e in recent:
        named = next((f for f in e.form.active_fields if ftype(f) not in ("richtext", "textarea", "image", "file")), None)
        rows.append((e, lookup.show(named, e.data.get(named["key"])) if named else ""))
    return render(request, "sites/admin/forms/data.html", _ctx(request, nav="data", forms=forms_, recent=rows))


def _starter(kind):
    """Ready-made field sets for the 'New form' templates."""
    f = lambda key, label, type_, **kw: {"key": key, "label": label, "type": type_, "required": kw.pop("required", False), **kw}
    cats = SiteForm.objects.filter(slug__in=["blog-categories", "categories"]).first()
    category = (f("category", "Category", "link", public=True, target=cats.pk) if cats
                else f("category", "Category", "select", public=True, options=["News", "Guides"]))
    return {
        "contact": ("Contact us", [
            f("name", "Name", "text", required=True),
            f("email", "Email", "email", required=True),
            f("phone", "Phone", "phone"),
            f("subject", "Subject", "select", options=["General enquiry", "Quote", "Support"]),
            f("message", "Message", "textarea", required=True)],
            {"list_display": ["name", "email", "subject", "created_at"], "list_filter": ["subject"],
             "search_fields": ["name", "email", "message"]}),
        "categories": ("Blog categories", [
            f("name", "Name", "text", required=True, public=True, unique=True),
            f("description", "Description", "textarea", public=True)],
            {"list_display": ["name", "description"], "ordering": ["name"]}),
        "blog": ("Blog posts", [
            f("title", "Title", "text", required=True, public=True, max_length=200),
            f("slug", "Slug", "slug", required=True, public=True, unique=True),
            f("summary", "Summary", "textarea", public=True),
            f("body", "Body", "richtext", required=True, public=True),
            f("cover_image", "Cover image", "image", public=True),
            f("published_on", "Publish date", "date", public=True),
            category],
            {"list_display": ["title", "category", "published_on"], "list_filter": ["category"],
             "search_fields": ["title", "summary", "body"], "ordering": ["-published_on"]}),
        "service": ("Services", [
            f("name", "Service name", "text", required=True, public=True),
            f("description", "Description", "richtext", public=True),
            f("price", "Price from", "number", public=True),
            f("image", "Image", "image", public=True)]),
        "testimonial": ("Testimonials", [
            f("name", "Your name", "text", required=True, public=True),
            f("company", "Company", "text", public=True),
            f("rating", "Rating", "select", required=True, public=True, options=["5", "4", "3", "2", "1"]),
            f("review", "Your review", "textarea", required=True, public=True),
            f("email", "Email (not shown)", "email", required=True)]),
    }.get(kind)


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def form_edit(request, pk=None):
    obj = get_object_or_404(SiteForm, pk=pk) if pk else None
    errors = {}
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:120]
        slug = slugify(request.POST.get("slug", "") or name)[:60]
        try:
            schema = clean_schema(json.loads(request.POST.get("schema") or "[]"), obj.fields if obj else None,
                                  form_ids=set(SiteForm.objects.values_list("pk", flat=True)))
        except (SchemaError, ValueError) as e:
            errors["fields"] = str(e) if isinstance(e, SchemaError) else "Invalid form fields."
            schema = None
        if not name:
            errors["name"] = "Give the form a name."
        if not slug:
            errors["slug"] = "Use letters, numbers and hyphens."
        elif SiteForm.objects.filter(slug=slug).exclude(pk=obj.pk if obj else None).exists():
            errors["slug"] = "Another form already uses this ID."
        if schema is not None and not [f for f in schema if not f.get("deleted")]:
            errors["fields"] = "Add at least one field."
        admin = {}
        if schema is not None and "fields" not in errors:
            try:
                admin = clean_admin(json.loads(request.POST.get("admin") or "{}"), schema)
            except (SchemaError, ValueError) as e:
                errors["fields"] = str(e) if isinstance(e, SchemaError) else "Invalid Admin options."
        if not errors:
            obj = obj or SiteForm()
            obj.name, obj.slug, obj.fields, obj.list_options = name, slug, schema, admin
            obj.description = request.POST.get("description", "").strip()[:300]

            for s in SETTINGS:
                setattr(obj, s, s in request.POST)
            obj.save()
            messages.success(request, f"Form “{obj.name}” saved.")
            return redirect("siteadmin:form_edit", pk=obj.pk)
        posted = {"name": name, "slug": request.POST.get("slug", ""), "description": request.POST.get("description", ""),
                  "submit_label": request.POST.get("submit_label", ""), "success_message": request.POST.get("success_message", ""),
                  **{s: s in request.POST for s in SETTINGS}}
        schema_json = request.POST.get("schema") or "[]"
        admin_json = request.POST.get("admin") or "{}"
    else:
        starter = None if obj else _starter(request.GET.get("template", ""))
        posted = None
        schema_json = json.dumps(obj.active_fields if obj else (starter[1] if starter else []))
        admin_json = json.dumps(obj.list_options if obj else (starter[2] if starter and len(starter) > 2 else {}))
        if starter:
            posted = {"name": starter[0], "slug": slugify(starter[0]), "description": "", "submit_label": "Send",
                      "success_message": "Thank you! We'll get back to you soon.", "accept_submissions": request.GET.get("template") in ("contact", "testimonial"),
                      "public_entries": request.GET.get("template") in ("categories", "blog", "service", "testimonial")}
    existing_keys = [f["key"] for f in obj.fields] if obj else []
    src = posted if posted is not None else obj
    toggles = ({s: (posted[s] if posted is not None else getattr(obj, s)) for s in SETTINGS} if src is not None
               else {"accept_submissions": True, "public_entries": False})
    return render(request, "sites/admin/forms/builder.html", _ctx(
        request, nav="forms", obj=obj, v=posted, errors=errors, schema_json=schema_json, admin_json=admin_json,
        existing_keys=existing_keys, toggles=toggles,
        type_names=CODE_NAMES,
        link_forms=[{"id": x.pk, "slug": x.slug, "name": x.name, "public": x.public_entries} for x in SiteForm.objects.all()],
        entry_count=obj.entries.count() if obj else 0))


@site_login_required
@require_POST
def form_delete(request, pk):
    obj = get_object_or_404(SiteForm, pk=pk)
    users = sorted({other.name for other, _ in links_to(obj) if other.pk != obj.pk})
    if users:
        messages.error(request, f"“{obj.name}” can't be deleted: {', '.join(users)} link to it. Remove those link fields first.")
        return redirect("siteadmin:form_edit", pk=obj.pk)
    from apps.sitebuilder.history import delete_entries_logged

    with transaction.atomic():
        n = delete_entries_logged(obj.entries.all())  # every entry kept in History, so it can be undone
        obj.delete()
    messages.success(request, f"Form “{obj.name}” and its {n} entr{'y' if n == 1 else 'ies'} deleted.")
    return redirect("siteadmin:forms")


# ---------------------------------------------------------------- Data table


def _columns(obj):
    """[(key, label, spec or None)] for the table: `list_display` or the first fields."""
    specs = {f["key"]: f for f in obj.active_fields}
    keys = (obj.list_options or {}).get("list_display") or [
        f["key"] for f in obj.active_fields if ftype(f) not in ("textarea", "richtext", "file")][:4] or list(specs)[:4]
    cols = []
    for k in keys:
        if k in specs:
            cols.append((k, specs[k]["label"], specs[k]))
        elif k in META_COLUMNS:
            cols.append((k, META_COLUMNS[k], None))
    return cols


def _cell(e, key, spec, lookup):
    """One table cell: the text plus how to show it (chip, number, date, image…)."""
    if spec is None:  # id, created_at, … (columns of the entry itself)
        v = getattr(e, key)
        if key == "source":
            return {"kind": "chip", "chips": [(e.get_source_display(), 0 if v == "website" else 3)]}
        if key == "is_published":
            return {"kind": "bool", "value": bool(v)}
        if hasattr(v, "hour"):
            local = timezone.localtime(v)
            return {"kind": "datetime", "date": local.strftime("%b %-d, %Y"), "time": local.strftime("%H:%M"),
                    "title": local.strftime("%A %-d %B %Y, %H:%M")}
        return {"kind": "number", "text": str(v)}
    t, v = ftype(spec), e.data.get(key)
    text = lookup.show(spec, v)
    if v in (None, "", []):
        return {"kind": "empty"}
    if t == "select":
        opts = spec.get("options", [])
        return {"kind": "chip", "chips": [(text, opts.index(v) % 6 if v in opts else 5)]}
    if t == "checkboxes" and isinstance(v, list):
        opts = spec.get("options", [])
        return {"kind": "chip", "chips": [(x, opts.index(x) % 6 if x in opts else 5) for x in v]}
    if t in ("link", "links"):
        names = lookup.choices(spec.get("target"))
        ids = [v] if t == "link" else (v if isinstance(v, list) else [])
        return {"kind": "links", "links": [(spec.get("target"), i, names.get(i, f"#{i}")) for i in ids if isinstance(i, int)]}
    if t == "checkbox":
        return {"kind": "bool", "value": v is True}
    if t == "number":
        return {"kind": "number", "text": f"{v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) else text}
    if t == "date":
        try:
            from datetime import date

            return {"kind": "date", "date": date.fromisoformat(str(v)).strftime("%b %-d, %Y")}
        except ValueError:
            return {"kind": "text", "text": text}
    if t == "image":
        m = lookup.files().get(v) if isinstance(v, int) else None
        return {"kind": "image", "url": m.url if m else "", "text": text}
    if t == "url":
        from urllib.parse import urlsplit

        return {"kind": "url", "url": str(v), "text": urlsplit(str(v)).netloc or text}
    if t == "email":
        return {"kind": "email", "text": text}
    return {"kind": "text", "text": text}


def _order_field(key, specs):
    bare = key.lstrip("-")
    desc = "-" if key.startswith("-") else ""
    if bare in ("id", "created_at", "updated_at"):
        return f"{desc}{bare}"
    if bare in specs and ftype(specs[bare]) in SORT_TYPES:
        return f"{desc}data__{bare}"
    return None


def _filters(obj, lookup):
    """Dropdowns for `list_filter`: [(key, label, [(value, name)])]."""
    specs = {f["key"]: f for f in obj.active_fields}
    out = []
    for k in (obj.list_options or {}).get("list_filter", []):
        if k == "source":
            out.append((k, "From", [("website", "Website"), ("admin", "Added by you")]))
        elif k == "is_published":
            out.append((k, "Public", [("1", "Yes"), ("0", "No")]))
        elif k in specs:
            f, t = specs[k], ftype(specs[k])
            if t == "checkbox":
                choices = [("1", "Yes"), ("0", "No")]
            elif t in ("link", "links"):
                choices = [(str(i), n) for i, n in lookup.choices(f.get("target")).items()]
            else:
                choices = [(o, o) for o in f.get("options", [])]
            out.append((k, f["label"], choices))
    return out


def _apply_filter(qs, f, raw):
    t, key = ftype(f), f["key"]
    if t in ("link", "links"):
        if not raw.isdigit():
            return qs.none()
        return qs.filter(**({f"data__{key}": int(raw)} if t == "link" else {f"data__{key}__contains": [int(raw)]}))
    if t == "checkboxes":
        return qs.filter(**{f"data__{key}__contains": [raw]})
    if t == "checkbox":
        return qs.filter(**{f"data__{key}": raw == "1"})
    return qs.filter(**{f"data__{key}": raw})


@never_cache
@site_login_required
def entry_list(request, pk):
    obj = get_object_or_404(SiteForm, pk=pk)
    opts = obj.list_options or {}
    specs = {f["key"]: f for f in obj.active_fields}
    lookup = Lookup()
    qs = obj.entries.all()
    q = request.GET.get("q", "").strip()
    if q:
        search = [k for k in opts.get("search_fields", []) if k in specs]
        if search:
            cond = Q()
            for k in search:
                cond |= Q(**{f"data__{k}__icontains": q})
            qs = qs.filter(cond)
        else:
            qs = qs.annotate(text=Cast("data", TextField())).filter(text__icontains=q)
    # filters: list_filter dropdowns, and ?<link field>=<id> from "linked here" lists
    active_filters, linked_by = {}, None
    for k, raw in request.GET.items():
        raw = raw.strip()
        if not raw:
            continue
        if k == "source" and raw in ("website", "admin"):
            qs, active_filters[k] = qs.filter(source=raw), raw
        elif k == "is_published" and raw in ("0", "1"):
            qs, active_filters[k] = qs.filter(is_published=raw == "1"), raw
        elif k in specs and ftype(specs[k]) in FILTER_TYPES:
            qs, active_filters[k] = _apply_filter(qs, specs[k], raw), raw
            if ftype(specs[k]) in ("link", "links") and raw.isdigit() and k not in opts.get("list_filter", []):
                linked_by = (specs[k]["label"], lookup.choices(specs[k].get("target")).get(int(raw), f"#{raw}"))
    # sorting: ?o=title / ?o=-title, else `ordering`, else newest first
    o = request.GET.get("o", "")
    order = [x for x in ([_order_field(o, specs)] if o else [_order_field(k, specs) for k in opts.get("ordering", [])]) if x]
    qs = qs.order_by(*(order or ["-created_at"]), "-id")
    # rows per page: 10 / 20 / 50 / 100 — ?per= sets it and it's remembered per form
    per_key = f"siteadmin:per:{obj.pk}"
    per = request.GET.get("per", "")
    if per.isdigit() and int(per) in PAGE_SIZES:
        per = int(per)
        request.session[per_key] = per
    else:
        per = request.session.get(per_key) or opts.get("list_per_page", 50)
        per = per if per in PAGE_SIZES else 50
    paginator = Paginator(qs, per)
    page = paginator.get_page(request.GET.get("page"))
    page_range = list(paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1))
    cols = _columns(obj)
    rows = [(e, [_cell(e, k, spec, lookup) for k, _, spec in cols]) for e in page]
    numeric = {k for k, _, spec in cols if (spec and ftype(spec) == "number") or k == "id"}
    current = order[0] if order else "-created_at"
    headers = []
    for k, label, spec in cols:
        sortable = _order_field(k, specs) is not None
        field = _order_field(k, specs) or ""
        state = "asc" if current == field else "desc" if current == f"-{field}" else ""
        headers.append({"key": k, "label": label, "sortable": sortable, "state": state,
                        "next": f"-{k}" if state == "asc" else k, "numeric": k in numeric})
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("per", None)
    keep = params.urlencode()
    params.pop("o", None)
    total_all = obj.entries.count()
    return render(request, "sites/admin/forms/entries.html", _ctx(
        request, nav="data", obj=obj, page=page, rows=rows, headers=headers, q=q, linked_by=linked_by,
        filters=_filters(obj, lookup), active_filters=active_filters, keep=keep,
        per=per, page_sizes=PAGE_SIZES, page_range=page_range, ellipsis=Paginator.ELLIPSIS,
        filtered=bool(q or active_filters), total_all=total_all, total_label=f"{total_all:,}",
        keep_no_order=params.urlencode(),
))


def _related(obj, e, lookup):
    """Entries elsewhere that link to this one, like Django's related objects."""
    related = []
    for other, f in links_to(obj):
        where = {f"data__{f['key']}": e.pk} if ftype(f) == "link" else {f"data__{f['key']}__contains": [e.pk]}
        qs = other.entries.filter(**where)
        if other.pk == obj.pk:
            qs = qs.exclude(pk=e.pk)
        total = qs.count()
        if total:
            names = lookup.choices(other.pk)
            related.append({"form": other, "field": f, "total": total,
                            "entries": [(x.pk, names.get(x.pk, f"#{x.pk}")) for x in qs[:10]]})
    return related


def _removed(obj, e, lookup):
    active = {f["key"] for f in obj.active_fields}
    specs = {f["key"]: f for f in obj.fields}
    return [(specs[k]["label"] if k in specs else k, lookup.show(specs.get(k, {}), v))
            for k, v in e.data.items() if k not in active]


def _back(request, obj):
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    return nxt if nxt.startswith("/admin/") and "//" not in nxt else ""


@never_cache
@site_login_required
def entry_view(request, pk, entry):
    """Read-only view of one entry."""
    obj = get_object_or_404(SiteForm, pk=pk)
    e = get_object_or_404(obj.entries, pk=entry)
    if not e.is_read:
        e.is_read = True
        e.save(update_fields=["is_read"])
    lookup = Lookup()
    files = lookup.files()
    values = []
    for f in obj.active_fields:
        t, v = ftype(f), e.data.get(f["key"])
        item = {"spec": f, "type": t, "text": lookup.show(f, v), "empty": v in (None, "", [])}
        if t == "richtext":
            item["html"] = clean_html(v)
        elif t in ("image", "file"):
            item["file"] = files.get(v) if isinstance(v, int) else None
        elif t in ("link", "links"):
            names = lookup.choices(f.get("target"))
            ids = [v] if t == "link" else (v if isinstance(v, list) else [])
            item["links"] = [(f.get("target"), i, names.get(i, f"#{i} (removed)")) for i in ids if isinstance(i, int)]
        values.append(item)
    newer = obj.entries.filter(created_at__gt=e.created_at).order_by("created_at", "id").first()
    older = obj.entries.filter(created_at__lt=e.created_at).order_by("-created_at", "-id").first()
    return render(request, "sites/admin/forms/entry_view.html", _ctx(
        request, nav="data", obj=obj, entry=e, values=values, removed=_removed(obj, e, lookup),
        related=_related(obj, e, lookup), newer=newer, older=older))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def entry_edit(request, pk, entry=None):
    obj = get_object_or_404(SiteForm, pk=pk)
    e = get_object_or_404(obj.entries, pk=entry) if entry else None
    lookup = Lookup()
    form = build_form(obj, data=request.POST or None, initial=e.data if e else None, lookup=lookup,
                      entry_id=e.pk if e else None)
    shown_on = _entry_pages(obj)
    seo, seo_errors = (_seo_from_post(request.POST) if request.method == "POST" and shown_on
                       else ((e.seo if e else {}) or {}, {}))
    if request.method == "POST" and form.is_valid() and not seo_errors:
        data = to_json(form.cleaned_data)
        if e:
            e.data = {**e.data, **data}  # keep values of removed fields
            if "_publish_field" in request.POST:
                e.is_published = "is_published" in request.POST
            if shown_on:
                e.seo = seo
            e.save()
            messages.success(request, "Entry saved.")
        else:
            e = FormEntry.objects.create(form=obj, data=data, source=FormEntry.SOURCE_ADMIN, is_read=True,
                                         is_published="is_published" in request.POST, created_by=actor(request),
                                         seo=seo if shown_on else {})
            messages.success(request, "Entry added.")
        if "_addanother" in request.POST:
            return redirect("siteadmin:entry_new", pk=obj.pk)
        return redirect(_back(request, obj) or reverse("siteadmin:entry_view", args=[obj.pk, e.pk]))
    fields = []
    for f in obj.active_fields:
        bound = form[f["key"]]
        fields.append({"bound": bound, "spec": f, "type": ftype(f), "options": options_for(bound, f, lookup),
                       "html": clean_html(bound.value()) if ftype(f) == "richtext" else "",
                       "target": lookup.form(f.get("target")) if f.get("target") else None})
    images = []  # the rich text editor picks images in the file picker pop-up (mediapicker.js)
    seo_box = None
    if shown_on:
        from apps.sitebuilder.models import SeoSettings

        page = shown_on[0]
        cfg = SeoSettings.load()
        slug = str((e.data.get(page.source_field) if e else "") or "")
        custom = bool(seo)
        seo = {"title": "", "description": "", "image": None, "noindex": False, **(seo or {})}
        seo_box = {"page": page, "values": seo, "custom": custom, "errors": seo_errors, "base": page.path[:-2] + "/",
                   "slug": slug, "slug_id": f"id_{page.source_field}", "cfg": cfg,
                   "favicon": cfg.favicon.url if cfg.favicon_id else "",
                   "images": [(m.pk, m.title, m.url) for m in MediaFile.objects.filter(pk=seo.get("image"))],
                   "auto": _entry_auto_seo(page, e, cfg) if e else {"title": "", "description": ""}}
    return render(request, "sites/admin/forms/entry.html", _ctx(
        request, nav="data", obj=obj, entry=e, form=form, fields=fields, images=images, back=_back(request, obj),
        seo_box=seo_box,
        removed=_removed(obj, e, lookup) if e else [], related=_related(obj, e, lookup) if e else []))


@site_login_required
@require_POST
def entry_action(request, pk, entry, action):
    obj = get_object_or_404(SiteForm, pk=pk)
    e = get_object_or_404(obj.entries, pk=entry)
    back = _back(request, obj) or reverse("siteadmin:entries", args=[obj.pk])
    if action not in ("delete", "publish"):
        return redirect(back)
    if action == "delete":
        uses = entry_uses(obj, e.pk)
        if uses:
            messages.error(request, f"This entry can't be deleted: {uses} entr{'y links' if uses == 1 else 'ies link'} to it. Change those first.")
            return redirect("siteadmin:entry_view", pk=obj.pk, entry=e.pk)
        e.delete()
        messages.success(request, "Entry deleted.")
        return redirect(reverse("siteadmin:entries", args=[obj.pk]) if f"/entries/{e.pk}/" in back else back)
    if action == "publish":
        e.is_published = not e.is_published
    e.save(update_fields=["is_published", "updated_at"])
    return redirect(back)


BULK = {"delete": "Delete", "publish": "Make public", "hide": "Hide from public"}


@site_login_required
@require_POST
def entry_bulk(request, pk):
    """Actions on the rows ticked in the table (like Django admin actions)."""
    obj = get_object_or_404(SiteForm, pk=pk)
    back = _back(request, obj) or reverse("siteadmin:entries", args=[obj.pk])
    action = request.POST.get("action", "")
    ids = [int(x) for x in request.POST.getlist("ids") if x.isdigit()]
    qs = obj.entries.filter(pk__in=ids)
    if action not in BULK or not ids:
        messages.error(request, "Tick some rows and choose an action.")
        return redirect(back)
    if action == "delete":
        kept = [e.pk for e in qs if entry_uses(obj, e.pk)]
        n, _ = qs.exclude(pk__in=kept).delete()
        msg = f"Deleted {n} entr{'y' if n == 1 else 'ies'}."
        if kept:
            msg += f" {len(kept)} kept because other entries link to them."
        messages.success(request, msg)
    else:
        field, value = {"publish": ("is_published", True), "hide": ("is_published", False)}[action]
        n = 0
        for e in qs:  # one by one, so each change is kept in History
            if getattr(e, field) != value:
                setattr(e, field, value)
                e.save(update_fields=[field, "updated_at"])
                n += 1
        messages.success(request, f"{BULK[action]}: {n} entr{'y' if n == 1 else 'ies'}.")
    return redirect(back)


@site_login_required
def entry_export(request, pk):
    obj = get_object_or_404(SiteForm, pk=pk)
    fields = obj.fields  # include removed fields too: an export is a full record
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{obj.slug}-{timezone.localdate():%Y-%m-%d}.csv"'
    response.write("﻿")  # Excel-friendly UTF-8
    w = csv.writer(response)
    w.writerow(["id", "date", "source", "published"] + [f["label"] for f in fields])
    lookup = Lookup()
    for e in obj.entries.all().iterator():
        row = [e.pk, timezone.localtime(e.created_at).strftime("%Y-%m-%d %H:%M"), e.source, "yes" if e.is_published else ""]
        row += [_csv_safe(str(e.data.get(f["key"]) or "") if ftype(f) == "richtext" else lookup.show(f, e.data.get(f["key"])))
                for f in fields]
        w.writerow(row)
    return response


def _csv_safe(v):
    """Stop spreadsheet formula injection from visitor-submitted text."""
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


# ---------------------------------------------------------------- SEO of entries a page shows
def _entry_pages(site_form):
    """Pages like /blogs/* that show this form's entries (see Page.source_form)."""
    from apps.sitebuilder.models import Page

    return list(Page.objects.filter(source_form=site_form, path__endswith="/*").order_by("path"))


def _seo_from_post(post):
    out, errors = {}, {}
    title = post.get("seo-title", "").strip()
    desc = " ".join(post.get("seo-description", "").split())
    if len(title) > 200:
        errors["title"] = "At most 200 characters."
    if len(desc) > 300:
        errors["description"] = "At most 300 characters."
    if title:
        out["title"] = title[:200]
    if desc:
        out["description"] = desc[:300]
    raw = post.get("seo-image", "")
    if raw:
        m = MediaFile.objects.filter(pk=int(raw)).first() if raw.isdigit() else None
        if m is None or not m.is_image:
            errors["image"] = "Pick one of your images."
        else:
            out["image"] = m.pk
    if post.get("seo-noindex"):
        out["noindex"] = True
    return out, errors


def _entry_auto_seo(page, entry, cfg):
    """What the post shows in Google when its SEO fields are empty."""
    from apps.sitebuilder.seo import EntryValues, page_description, page_title

    v = EntryValues(entry, page)
    saved, entry.seo = entry.seo, {}
    try:
        return {"title": page_title(page, cfg, v)[0], "description": page_description(page, cfg, v)}
    finally:
        entry.seo = saved

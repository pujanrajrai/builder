"""Website section of the site admin: pages, components, files and the AI prompt.

Editing never changes the live site: code is saved as a draft and goes live
only on Publish (which also keeps a Revision for History / restore)."""
import os

from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.sitebuilder.ai_prompt import editor_prompt, site_prompt
from apps.sitebuilder.defaults import ensure_system_pages
from apps.sitebuilder.forms import ComponentForm, FileDetailsForm, PageForm, validate_upload
from apps.sitebuilder.formbuilder import FORM_CSS, Lookup, field_inputs, render_public
from apps.sitebuilder.models import (Component, MediaFile, Page, Revision, SeoSettings, SiteForm, SiteSettings,
                                     title_from_filename)
from apps.sitebuilder.rendering import components_map, expand, preview_document
from apps.sitebuilder.seo import site_icon

from .views import _ctx, _domains, site_login_required
from apps.portal.support import actor


def _site_url(request):
    domains = _domains(request)
    return domains[0]["url"] if domains else ""


def _editor_ctx(request, form, *, exclude_component=None, kind="page", obj=None):
    comps = Component.objects.all()
    return {
        "ai_prompt": editor_prompt(request.tenant.name, _site_url(request), kind, obj),
        "form": form,
        "components": comps.exclude(pk=exclude_component) if exclude_component else comps,
        "files": MediaFile.objects.all()[:200],
        "components_json": components_map(comps, draft=True),  # previews show drafts
        "history": Revision.for_object(obj)[:15] if obj else [],
        "site_forms": SiteForm.objects.all(),
        "forms_json": _forms_json(),
        "site_url": _site_url(request),
    }


def _model(kind):
    from apps.sitebuilder.models import DashComponent, DashPage

    return {"page": Page, "component": Component, "dpage": DashPage, "dcomponent": DashComponent}[kind]


def _edit_url(kind, obj):
    name = {"page": "siteadmin:page_edit", "component": "siteadmin:component_edit",
            "dpage": "siteadmin:dash_page_edit", "dcomponent": "siteadmin:dash_component_edit"}[kind]
    return reverse(name, args=[obj.pk])


def _usage(slug):
    needle = f'name="{slug}"'
    return (Page.objects.filter(draft_html__contains=needle).count()
            + Component.objects.filter(draft_html__contains=needle).exclude(slug=slug).count())


def _share_default(cfg):
    """What a page without its own share image sends: the site's share image, else the logo."""
    f = cfg.share_image or cfg.logo
    return f.url if f is not None else ""


def kind_of(obj):
    return Revision.kind_of(obj)


def _publish(request, obj):
    obj.publish(actor(request))
    if isinstance(obj, Page):
        if not obj.is_published:
            obj.is_published = True
            obj.save(update_fields=["is_published"])
        used = expand(obj.html, components_map(Component.objects.all(), draft=True))[1]
        pending = [c.name for c in Component.objects.filter(slug__in=used) if c.has_changes]
        messages.success(request, f"“{obj.title}” is live.")
        if pending:
            messages.error(request, "These components have changes that aren't live yet: "
                           + ", ".join(pending) + ". Publish them too, or visitors see their old version.")
    elif kind_of(obj) == "dpage":
        if not obj.is_published:
            obj.is_published = True
            obj.save(update_fields=["is_published"])
        from apps.sitebuilder.models import DashComponent

        used = expand(obj.html, components_map(DashComponent.objects.all(), draft=True))[1]
        if obj.use_layout:
            used.append(DashComponent.LAYOUT)
        pending = [c.name for c in DashComponent.objects.filter(slug__in=used) if c.has_changes]
        messages.success(request, f"“{obj.title}” is live in your dashboard.")
        if pending:
            messages.error(request, "These dashboard components have changes that aren't live yet: "
                           + ", ".join(pending) + ". Publish them too, or your team sees their old version.")
    elif kind_of(obj) == "dcomponent":
        from apps.sitebuilder.dashpages import component_usage

        n = component_usage(obj.slug)
        messages.success(request, f"“{obj.name}” is live" + (f" on {n} dashboard page{'s' if n != 1 else ''}." if n else "."))
    else:
        n = _usage(obj.slug)
        messages.success(request, f"“{obj.name}” is live" + (f" in {n} place{'s' if n != 1 else ''}." if n else "."))


# ---------------- pages ----------------
def _ago(when):
    """Compact time for lists: just now, 5m, 3h, 2d, Mar 4."""
    from django.utils import timezone

    secs = (timezone.now() - when).total_seconds()
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{int(secs // 60)}m ago"
    if secs < 86400:
        return f"{int(secs // 3600)}h ago"
    if secs < 7 * 86400:
        return f"{int(secs // 86400)}d ago"
    return when.strftime("%b %-d" if when.year == timezone.now().year else "%b %-d, %Y")


def _status(p):
    if not p.ever_published:
        return "draft"
    if not p.is_published:
        return "hidden"
    return "changes" if p.has_changes else "live"


def _page_rows(pages):
    """Pages as a tree: /services/insurance sits under /services when that page exists."""
    paths = {p.path for p in pages}
    rows = []
    for p in sorted(pages, key=lambda x: x.path.replace("/*", "/\x00")):  # "/blogs/*" right after "/blogs"
        parts = [x for x in p.path.split("/") if x]
        parent = None
        for i in range(len(parts) - 1, 0, -1):
            candidate = "/" + "/".join(parts[:i])
            if candidate in paths:
                parent = candidate
                break
        kind = "entries" if p.path.endswith("/*") else ("notfound" if p.path == "/not-found" else "page")
        rows.append({"p": p, "name": p.title.split(" | ")[0].strip() or p.title, "parent": parent or "",
                     "depth": 1 if parent else 0, "kind": kind, "status": _status(p), "ago": _ago(p.updated_at),
                     "children": 0})
    by_path = {r["p"].path: r for r in rows}
    for r in rows:
        if r["parent"]:
            by_path[r["parent"]]["children"] += 1
    return rows


@never_cache
@site_login_required
def page_list(request):
    ensure_system_pages(request.tenant.name)
    pages = list(Page.objects.select_related("source_form"))
    system = {p.role: p for p in pages if p.is_system}
    rows = _page_rows([p for p in pages if not p.is_system])
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in ("live", "hidden", "draft", "changes")}
    return render(request, "sites/admin/builder/pages.html", _ctx(
        request, nav="pages", home=system.get(Page.ROLE_HOME), coming=system.get(Page.ROLE_COMING_SOON),
        rows=rows, counts=counts, settings_obj=SiteSettings.load(),
        home_status=_status(system[Page.ROLE_HOME]) if Page.ROLE_HOME in system else "",
        trash_count=Page.all_objects.filter(deleted_at__isnull=False).count(),
        site_url=_site_url(request)))


@site_login_required
@require_POST
def page_duplicate(request, pk):
    """A copy as a new, unpublished page at <address>-copy."""
    src = get_object_or_404(Page, pk=pk)
    if src.is_system:
        messages.error(request, "Use Edit for this page.")
        return redirect("siteadmin:pages")
    base = (src.path[:-2] if src.path.endswith("/*") else src.path) + "-copy"
    path, n = base, 2
    while Page.all_objects.filter(path=path).exists():
        path, n = f"{base}-{n}", n + 1
    name, _, rest = src.title.partition(" | ")
    copy = Page.objects.create(
        title=f"{name} (copy)" + (f" | {rest}" if rest else ""), path=path, description=src.description,
        seo_title="", share_image=src.share_image, schema_type=src.schema_type, is_published=False,
        draft_html=src.draft_html, draft_css=src.draft_css, draft_js=src.draft_js)
    messages.success(request, f"Copied to {path}. It's a draft: publish it when it's ready.")
    return redirect("siteadmin:page_edit", pk=copy.pk)


@site_login_required
@require_POST
def site_mode(request):
    """Exactly one of Home / Coming soon is live."""
    obj = SiteSettings.load()
    obj.coming_soon = request.POST.get("live") == "coming_soon"
    obj.save(update_fields=["coming_soon", "updated_at"])
    messages.success(request, "Coming soon page is now live. Visitors see it on every address."
                     if obj.coming_soon else "Your Home page is now live.")
    return redirect("siteadmin:pages")


@site_login_required
@require_POST
def page_toggle(request, pk):
    page = get_object_or_404(Page, pk=pk)
    if page.is_system:
        messages.error(request, "Use the Home / Coming soon switch for this page.")
    else:
        page.is_published = not page.is_published
        page.save(update_fields=["is_published", "updated_at"])
        if page.is_published and not page.ever_published:
            page.publish(actor(request))  # first time: its draft becomes the live version
        messages.success(request, f"“{page.title}” is now {'published' if page.is_published else 'hidden'}.")
    return redirect("siteadmin:pages")



def _forms_json():
    """Forms as the website shows them, for the editor's live preview."""
    lookup = Lookup(public=True)
    return {"css": FORM_CSS, "forms": {f.slug: {"html": str(render_public(f, lookup=lookup)), "fields": field_inputs(f, lookup)}
                                       for f in SiteForm.objects.all()}}


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def page_edit(request, pk=None):
    page = get_object_or_404(Page, pk=pk) if pk else None
    form = PageForm(request.POST or None, instance=page)
    old_path = page.path if page else None
    if request.method == "POST" and form.is_valid():
        new = page is None
        page = form.save(commit=False)
        if new:
            page.is_published = False  # a new page goes live on its first Publish
        page.save()
        moved = old_path is not None and page.path != old_path and page.ever_published
        if moved:
            # the address is not part of the draft: it changes on save, for visitors too
            messages.warning(request, f"Address changed: the page is at {page.path} now, for visitors too. "
                                      f"{old_path} no longer works, so update links to it.")
        if "_publish" in request.POST:
            _publish(request, page)
        elif moved:
            if page.has_changes:
                messages.info(request, "Your content changes are saved as a draft: visitors see them after Publish.")
        else:
            messages.success(request, "Draft saved. Visitors still see the live version; preview it, then Publish."
                             if page.ever_published else "Draft saved. Publish it when it's ready.")
        return redirect("siteadmin:page_edit", pk=page.pk)
    cfg = SeoSettings.load()
    return render(request, "sites/admin/builder/editor.html", _ctx(
        request, nav="pages", kind="page", obj=page, site_settings=SiteSettings.load(),
        seo_cfg=cfg, seo_favicon=site_icon(cfg)[0], seo_share=_share_default(cfg),
        source_forms=_source_forms(), entry_sample=_entry_sample(page),
        **_editor_ctx(request, form, kind="page", obj=page)))


def _source_forms():
    """For the page editor's Content panel: what each form can fill in."""
    from apps.sitebuilder.formbuilder import ftype
    from apps.sitebuilder.seo import public_fields, slug_fields

    out = {}
    for f in SiteForm.objects.all():
        tokens = [{"token": "{{ entry.%s }}" % x["key"], "label": x["label"], "type": ftype(x)} for x in public_fields(f)]
        for x in public_fields(f):
            if ftype(x) == "date":
                tokens.append({"token": "{{ entry.%s|date }}" % x["key"], "label": x["label"] + " (24 December 2026)", "type": "date"})
            if ftype(x) in ("image", "file"):
                tokens.append({"token": "{{ entry.%s.title }}" % x["key"], "label": x["label"] + " title", "type": "text"})
        tokens.append({"token": "{{ entry.url }}", "label": "Address", "type": "url"})
        out[f.pk] = {"name": f.name, "public": f.public_entries, "tokens": tokens,
                     "slugs": [{"key": x["key"], "label": x["label"]} for x in slug_fields(f)]}
    return out


def _entry_sample(page):
    """Values of one public entry, so the live preview shows a real post."""
    from apps.sitebuilder.seo import EntryValues, sample_entry

    if page is None or not page.source_form_id:
        return None
    e = sample_entry(page)
    return EntryValues(e, page).tokens() if e is not None else None


@site_login_required
@require_POST
def page_delete(request, pk):
    """Moves the page to the Trash. It can be restored from there."""
    page = get_object_or_404(Page, pk=pk)
    if page.is_system:
        messages.error(request, "This page can't be deleted. You can change it any way you like.")
        return redirect("siteadmin:pages")
    old_path = page.path
    page.trash(actor(request))
    messages.success(request, f"“{page.title}” moved to the Trash. {old_path} is off your site; restore it from the Trash any time.")
    return redirect("siteadmin:pages")


@never_cache
@site_login_required
def page_trash(request):
    pages = Page.all_objects.filter(deleted_at__isnull=False).order_by("-deleted_at")
    return render(request, "sites/admin/builder/trash.html", _ctx(request, nav="pages", pages=pages))


def _trashed(pk):
    return get_object_or_404(Page.all_objects, pk=pk, deleted_at__isnull=False)


@site_login_required
@require_POST
def page_restore(request, pk):
    page = _trashed(pk)
    wanted = page.trashed_path
    path = page.restore_from_trash()
    state = "live again" if page.is_published and page.ever_published else "back as a hidden page"
    if path != wanted:
        messages.success(request, f"“{page.title}” restored at {path}: another page now uses {wanted}. It is {state}.")
    else:
        messages.success(request, f"“{page.title}” restored at {path}. It is {state}.")
    return redirect("siteadmin:page_edit", pk=page.pk)


def _purge(page):
    Revision.for_object(page).delete()
    page.delete()


@site_login_required
@require_POST
def page_purge(request, pk):
    page = _trashed(pk)
    _purge(page)
    messages.success(request, f"“{page.title}” deleted forever.")
    return redirect("siteadmin:page_trash")


@site_login_required
@require_POST
def trash_empty(request):
    pages = list(Page.all_objects.filter(deleted_at__isnull=False))
    for page in pages:
        _purge(page)
    messages.success(request, f"Trash emptied: {len(pages)} page{'s' if len(pages) != 1 else ''} deleted forever.")
    return redirect("siteadmin:page_trash")


# ---------------- publish / discard / history / preview (pages + components) ----------------
@site_login_required
@require_POST
def publish(request, kind, pk):
    obj = get_object_or_404(_model(kind), pk=pk)
    _publish(request, obj)
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/admin/") and not nxt.startswith("//") else _edit_url(kind, obj))


@site_login_required
@require_POST
def discard(request, kind, pk):
    obj = get_object_or_404(_model(kind), pk=pk)
    if obj.ever_published:
        obj.discard_changes()
        messages.success(request, "Changes discarded. The editor shows the live version again.")
    return redirect(_edit_url(kind, obj))


@site_login_required
@require_POST
def restore(request, kind, pk, rev):
    obj = get_object_or_404(_model(kind), pk=pk)
    r = get_object_or_404(Revision.for_object(obj), pk=rev)
    obj.draft_html, obj.draft_css, obj.draft_js = r.html, r.css, r.js
    obj.save()
    messages.success(request, f"Loaded the version published {r.created_at:%b %d, %H:%M} as your draft. "
                     "Preview it, then Publish to make it live again.")
    return redirect(_edit_url(kind, obj))


@never_cache
@site_login_required
def preview(request, kind, pk):
    obj = get_object_or_404(_model(kind), pk=pk)
    if kind == "dpage":  # a dashboard page is previewed where it lives
        return redirect(f"{obj.get_absolute_url()}?draft=1")
    if kind == "dcomponent":
        return redirect(_edit_url(kind, obj))
    return render(request, "sites/admin/builder/preview.html", _ctx(
        request, nav="pages" if kind == "page" else "components", kind=kind, obj=obj,
        doc=preview_document(obj, kind), edit_url=_edit_url(kind, obj)))


# ---------------- components ----------------
@never_cache
@site_login_required
def component_list(request):
    comps = [(c, _usage(c.slug)) for c in Component.objects.all()]
    return render(request, "sites/admin/builder/components.html", _ctx(
        request, nav="components", components=comps))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def component_edit(request, pk=None):
    comp = get_object_or_404(Component, pk=pk) if pk else None
    form = ComponentForm(request.POST or None, instance=comp)
    if request.method == "POST" and form.is_valid():
        comp = form.save()
        if "_publish" in request.POST:
            _publish(request, comp)
        else:
            messages.success(request, "Draft saved. Pages keep showing the live version until you Publish.")
        return redirect("siteadmin:component_edit", pk=comp.pk)
    return render(request, "sites/admin/builder/editor.html", _ctx(
        request, nav="components", kind="component", obj=comp,
        usage=_usage(comp.slug) if comp else 0,
        **_editor_ctx(request, form, exclude_component=comp.pk if comp else None, kind="component", obj=comp)))


@site_login_required
@require_POST
def component_delete(request, pk):
    comp = get_object_or_404(Component, pk=pk)
    Revision.for_object(comp).delete()
    comp.delete()
    messages.success(request, f"Component “{comp.name}” deleted. Pages that used it now skip it.")
    return redirect("siteadmin:components")


# ---------------- AI prompt ----------------
@never_cache
@site_login_required
def ai_prompt(request):
    ensure_system_pages(request.tenant.name)
    return render(request, "sites/admin/builder/ai_prompt.html", _ctx(
        request, nav="ai", prompt=site_prompt(request.tenant.name, _site_url(request))))


# ---------------- files ----------------
@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def file_list(request):
    if request.method == "POST":
        uploads = request.FILES.getlist("files")
        if not uploads:
            messages.error(request, "Choose at least one file to upload.")
        given_title = request.POST.get("title", "").strip()[:150] if len(uploads) == 1 else ""
        saved, errors = _save_uploads(request, uploads, given_title)
        if saved:
            messages.success(request, f"{len(saved)} file{'s' if len(saved) != 1 else ''} uploaded.")
        for e in errors:
            messages.error(request, e)
        if len(saved) == 1 and not errors:
            return redirect("siteadmin:file_edit", pk=saved[0].pk)  # name it / copy its link right away
        return redirect("siteadmin:files")

    q = request.GET.get("q", "").strip()
    kind = request.GET.get("type", "")
    files = MediaFile.objects.all()
    if q:
        files = files.filter(Q(title__icontains=q) | Q(slug__icontains=q) | Q(name__icontains=q))
    images = Q(ext__in=MediaFile.IMAGE_EXTS)
    if kind == "images":
        files = files.filter(images)
    elif kind == "other":
        files = files.exclude(images)
    return render(request, "sites/admin/builder/files.html", _ctx(
        request, nav="files", files=files, q=q, kind=kind,
        accept=",".join(sorted(settings.SITE_UPLOAD_EXTENSIONS)),
        max_mb=settings.SITE_UPLOAD_MAX_BYTES // (1024 * 1024)))


MAX_UPLOADS = 20  # files per upload


def _save_uploads(request, uploads, given_title="", only_images=False):
    saved, errors = [], []
    for f in uploads[:MAX_UPLOADS]:
        err = validate_upload(f)
        if not err and only_images and os.path.splitext(f.name)[1].lower() not in MediaFile.IMAGE_EXTS:
            err = f"{f.name}: not an image."
        if err:
            errors.append(err)
            continue
        title = given_title or title_from_filename(f.name)
        saved.append(MediaFile.objects.create(
            file=f, title=title, slug=MediaFile.unique_slug(title),
            ext=os.path.splitext(f.name)[1].lower(), name=os.path.basename(f.name)[:255], size=f.size,
            content_type=(f.content_type or "")[:100], uploaded_by=actor(request)[:254]))
    if len(uploads) > MAX_UPLOADS:
        errors.append(f"Only the first {MAX_UPLOADS} files were uploaded. Upload the rest in another go.")
    return saved, errors


def _file_json(m):
    size = m.size
    label = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size / 1024))} KB"
    return {"id": m.pk, "url": m.url, "title": m.title, "ext": m.ext.lstrip(".").upper(), "image": m.is_image,
            "size": label, "uploaded": m.uploaded_at.strftime("%b %-d, %Y")}


LIBRARY_PAGE = 30


@never_cache
@site_login_required
def file_library(request):
    """The file picker's data: ?type=images|all &q=… &page=N, newest first, 30 a page."""
    from django.core.paginator import Paginator
    from django.http import JsonResponse

    files = MediaFile.objects.all()
    if request.GET.get("type", "images") == "images":
        files = files.filter(ext__in=MediaFile.IMAGE_EXTS)
    q = request.GET.get("q", "").strip()[:100]
    if q:
        files = files.filter(Q(title__icontains=q) | Q(slug__icontains=q) | Q(name__icontains=q))
    pages = Paginator(files.order_by("-uploaded_at", "-id"), LIBRARY_PAGE)
    page = pages.get_page(request.GET.get("page"))
    return JsonResponse({"items": [_file_json(m) for m in page], "page": page.number, "pages": pages.num_pages,
                         "total": pages.count})


@site_login_required
@require_POST
def file_library_upload(request):
    """Upload from the picker: answers JSON with the new files (and any that were refused)."""
    from django.http import JsonResponse

    uploads = request.FILES.getlist("files")
    if not uploads:
        return JsonResponse({"items": [], "errors": ["Choose at least one file."]}, status=400)
    saved, errors = _save_uploads(request, uploads, only_images=request.POST.get("type") == "images")
    return JsonResponse({"items": [_file_json(m) for m in saved], "errors": errors}, status=200 if saved else 400)


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def file_edit(request, pk):
    f = get_object_or_404(MediaFile, pk=pk)
    form = FileDetailsForm(request.POST or None, request.FILES or None, instance=f)
    if request.method == "POST" and form.is_valid():
        f = form.save(commit=False)
        new = form.cleaned_data.get("replace")
        if new:
            old_name = f.file.name
            f.file.save(os.path.basename(new.name), new, save=False)
            f.size, f.content_type = new.size, (new.content_type or "")[:100]
            f.name = os.path.basename(new.name)[:255]
            f.file.storage.delete(old_name)
        f.save()
        messages.success(request, f"“{f.title}” saved." + (" New version uploaded; the link is unchanged." if new else ""))
        return redirect("siteadmin:file_edit", pk=f.pk)
    return render(request, "sites/admin/builder/file_edit.html", _ctx(
        request, nav="files", file=f, form=form, full_url=_site_url(request) + f.url,
        max_mb=settings.SITE_UPLOAD_MAX_BYTES // (1024 * 1024)))


@site_login_required
@require_POST
def file_delete(request, pk):
    f = get_object_or_404(MediaFile, pk=pk)
    f.file.delete(save=False)
    f.delete()
    messages.success(request, f"“{f.title}” deleted.")
    return redirect("siteadmin:files")

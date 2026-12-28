"""Dashboard builder: the site's own dashboard, built exactly like the website.

  /admin/dashboard-builder/              overview: switch it on, starter code, safe mode
  /admin/dashboard-builder/pages/        dashboard pages (like Pages), with Trash
  /admin/dashboard-builder/components/   dashboard components (like Components); "layout" wraps every page
  /admin/dashboard-builder/preview/      the editor's live preview (unsaved code, real data)
  /admin/  and  /admin/d/<path>          the dashboard itself: ONE sealed, full-screen frame

The builders (website and dashboard) are always built in: broken dashboard code can't lock anyone out.
"""
import json
import os
import re

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.sitebuilder import adminui, dashpages
from apps.sitebuilder.ai_prompt_admin import dash_prompt
from apps.sitebuilder.forms import DashComponentForm, DashPageForm
from apps.sitebuilder.models import Algorithm, DashComponent, DashPage, MediaFile, Revision

from .views import _ctx, _domains, admin_settings, safe_mode, site_login_required
from apps.portal.support import actor


def _site_url(request):
    d = _domains(request)
    return d[0]["url"] if d else ""


def _status(p):
    if not p.ever_published:
        return "draft"
    if not getattr(p, "is_published", True):
        return "hidden"
    return "changes" if p.has_changes else "live"


# ---------------------------------------------------------------- overview
@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def overview(request):
    from apps.sitebuilder import dash_starter

    cfg = admin_settings(request)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "starter":
            made = dash_starter.install(request)
            if made:
                messages.success(request, "Added: " + ", ".join(made) + ". They're drafts until you publish them; "
                                          "nothing you already had was changed.")
            else:
                messages.info(request, "You already have every starter part. Nothing was changed.")
        elif action in ("on", "off"):
            if action == "on":
                home = DashPage.objects.filter(path="/", published_at__isnull=False, is_published=True).first()
                if home is None:
                    messages.error(request, "Publish a dashboard page at / first: it is what everyone sees at /admin/.")
                    return redirect("siteadmin:dash_builder")
            cfg.own_dashboard = action == "on"
            cfg.save(update_fields=["own_dashboard", "updated_at"])
            messages.success(request, "Your own dashboard is on: everyone sees it at /admin/. The builders stay "
                                      "here, under the Builder button." if cfg.own_dashboard
                             else "Your own dashboard is off: everyone sees the built-in admin.")
        return redirect("siteadmin:dash_builder")
    pages = list(DashPage.objects.all())
    comps = list(DashComponent.objects.all())
    have = {c.slug for c in comps}
    return render(request, "sites/admin/dash/overview.html", _ctx(
        request, nav="dash", cfg=cfg, pages=pages, comps=comps,
        pages_live=sum(1 for p in pages if _status(p) in ("live", "changes")),
        comps_live=sum(1 for c in comps if c.ever_published),
        home=next((p for p in pages if p.path == "/"), None),
        layout=next((c for c in comps if c.slug == DashComponent.LAYOUT), None),
        starter_missing=[s for s in dash_starter.COMPONENT_SLUGS if s not in have]
        + [p for p in dash_starter.PAGE_PATHS if p not in {x.path for x in DashPage.all_objects.all()}]))


# ---------------------------------------------------------------- pages
@never_cache
@site_login_required
def page_list(request):
    rows = [{"p": p, "status": _status(p), "url": p.get_absolute_url()}
            for p in DashPage.objects.select_related("algorithm")]
    return render(request, "sites/admin/dash/pages.html", _ctx(
        request, nav="dash_pages", rows=rows,
        trash_count=DashPage.all_objects.filter(deleted_at__isnull=False).count()))


def _editor(request, *, kind, obj, form, usage=0):
    comps = DashComponent.objects.all()
    if kind == "dcomponent" and obj is not None:
        comps = comps.exclude(pk=obj.pk)
    pages_using = []
    if kind == "dcomponent" and obj is not None:
        needle = f'name="{obj.slug}"'
        pages_using = list(DashPage.objects.all() if obj.slug == DashComponent.LAYOUT
                           else DashPage.objects.filter(draft_html__contains=needle))
    return render(request, "sites/admin/builder/editor.html", _ctx(
        request, nav="dash_pages" if kind == "dpage" else "dash_components", kind=kind, obj=obj, form=form,
        usage=usage, ai_prompt=dash_prompt(request, kind), components=comps,
        files=MediaFile.objects.all()[:200], components_json={}, forms_json={"css": "", "forms": {}},
        history=Revision.for_object(obj)[:15] if obj else [], site_forms=[],
        icons=adminui.ICON_NAMES, icon_svgs=adminui.ICONS, site_url=_site_url(request),
        preview_url=reverse("siteadmin:dash_preview"), dash_forms=dashpages.form_summaries(),
        preview_pages=pages_using or list(DashPage.objects.all()[:50]),
        algorithms=Algorithm.objects.filter(is_active=True)))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def page_edit(request, pk=None):
    from .views_builder import _publish

    page = get_object_or_404(DashPage, pk=pk) if pk else None
    form = DashPageForm(request.POST or None, instance=page)
    if request.method == "POST" and form.is_valid():
        new = page is None
        page = form.save()
        if "_publish" in request.POST:
            _publish(request, page)
        else:
            messages.success(request, "Draft saved. Your team still sees the published version; Publish when it's ready."
                             if page.ever_published else "Draft saved. Publish it to add it to your dashboard.")
        return redirect("siteadmin:dash_page_edit", pk=page.pk)
    return _editor(request, kind="dpage", obj=page, form=form)


@site_login_required
@require_POST
def page_duplicate(request, pk):
    src = get_object_or_404(DashPage, pk=pk)
    base = (src.path if src.path != "/" else "/home") + "-copy"
    path, n = base, 2
    while DashPage.all_objects.filter(path=path).exists():
        path, n = f"{base}-{n}", n + 1
    copy = DashPage.objects.create(
        title=f"{src.title} (copy)", path=path, algorithm=src.algorithm, use_layout=src.use_layout,
        in_menu=False, icon=src.icon, draft_html=src.draft_html, draft_css=src.draft_css, draft_js=src.draft_js)
    messages.success(request, f"Copied to {path}. It's a draft: publish it when it's ready.")
    return redirect("siteadmin:dash_page_edit", pk=copy.pk)


@site_login_required
@require_POST
def page_toggle(request, pk):
    page = get_object_or_404(DashPage, pk=pk)
    page.is_published = not page.is_published
    page.save(update_fields=["is_published", "updated_at"])
    if page.is_published and not page.ever_published:
        page.publish(actor(request))
    messages.success(request, f"“{page.title}” is now {'live' if page.is_published else 'hidden'}.")
    return redirect("siteadmin:dash_pages")


@site_login_required
@require_POST
def page_delete(request, pk):
    page = get_object_or_404(DashPage, pk=pk)
    cfg = admin_settings(request)
    if page.path == "/" and cfg.own_dashboard:
        messages.error(request, "This is your dashboard's home while your own dashboard is on. "
                                "Switch it off first, or publish another page at /.")
        return redirect("siteadmin:dash_page_edit", pk=page.pk)
    old = page.path
    page.trash(actor(request))
    messages.success(request, f"“{page.title}” moved to the Trash. {old} is free again; restore it any time.")
    return redirect("siteadmin:dash_pages")


@never_cache
@site_login_required
def page_trash(request):
    pages = DashPage.all_objects.filter(deleted_at__isnull=False).order_by("-deleted_at")
    return render(request, "sites/admin/dash/trash.html", _ctx(request, nav="dash_pages", pages=pages))


def _trashed(pk):
    return get_object_or_404(DashPage.all_objects, pk=pk, deleted_at__isnull=False)


@site_login_required
@require_POST
def page_restore(request, pk):
    page = _trashed(pk)
    wanted = page.trashed_path
    path = page.restore_from_trash()
    messages.success(request, f"“{page.title}” restored at {path}" + (f": another page now uses {wanted}." if path != wanted else "."))
    return redirect("siteadmin:dash_page_edit", pk=page.pk)


@site_login_required
@require_POST
def page_purge(request, pk):
    page = _trashed(pk)
    Revision.for_object(page).delete()
    page.delete()
    messages.success(request, f"“{page.title}” deleted forever.")
    return redirect("siteadmin:dash_trash")


@site_login_required
@require_POST
def trash_empty(request):
    pages = list(DashPage.all_objects.filter(deleted_at__isnull=False))
    for p in pages:
        Revision.for_object(p).delete()
        p.delete()
    messages.success(request, f"Trash emptied: {len(pages)} page{'s' if len(pages) != 1 else ''} deleted forever.")
    return redirect("siteadmin:dash_trash")


# ---------------------------------------------------------------- components
@never_cache
@site_login_required
def component_list(request):
    rows = [{"c": c, "status": _status(c), "usage": dashpages.component_usage(c.slug)} for c in DashComponent.objects.all()]
    return render(request, "sites/admin/dash/components.html", _ctx(request, nav="dash_components", rows=rows))


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def component_edit(request, pk=None):
    from .views_builder import _publish

    comp = get_object_or_404(DashComponent, pk=pk) if pk else None
    form = DashComponentForm(request.POST or None, instance=comp)
    if request.method == "POST" and form.is_valid():
        comp = form.save()
        if "_publish" in request.POST:
            _publish(request, comp)
        else:
            messages.success(request, "Draft saved. Your dashboard keeps the live version until you Publish.")
        return redirect("siteadmin:dash_component_edit", pk=comp.pk)
    return _editor(request, kind="dcomponent", obj=comp, form=form,
                   usage=dashpages.component_usage(comp.slug) if comp else 0)


@site_login_required
@require_POST
def component_delete(request, pk):
    comp = get_object_or_404(DashComponent, pk=pk)
    Revision.for_object(comp).delete()
    comp.delete()
    messages.success(request, f"Component “{comp.name}” deleted. Pages that used it now skip it."
                     + (" Pages show without a layout now." if comp.slug == DashComponent.LAYOUT else ""))
    return redirect("siteadmin:dash_components")


# ---------------------------------------------------------------- live preview
@never_cache
@site_login_required
@require_POST
def preview(request):
    """The editor's unsaved code, rendered with drafts and real data (algorithms run as a test: no changes kept)."""
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"ok": False, "error": "Bad request."}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({"ok": False, "error": "Bad request."}, status=400)
    code = {k: str(body.get(k) or "")[:2_000_000] for k in ("html", "css", "js")}
    kind = body.get("kind")
    if kind == "dpage":
        page = DashPage.objects.filter(pk=body.get("pk")).first() or DashPage(title="", path="/new")
        algo = Algorithm.objects.filter(pk=body.get("algorithm") or 0, is_active=True).first()
        override = {**code, "title": str(body.get("title") or page.title or "Untitled")[:150],
                    "use_layout": bool(body.get("use_layout")), "algorithm": algo}
        path = str(body.get("path") or page.path or "/")
        doc, _ = dashpages.dash_document(request, page, draft=True, override=override, page_path=path if path.startswith("/") else "/")
    elif kind == "dcomponent":
        slug = str(body.get("slug") or "").strip().lower() or "new-component"
        page = DashPage.objects.filter(pk=body.get("in_page") or 0).first()
        if page is None:
            page = DashPage(title=str(body.get("name") or "Component")[:150], path="/preview",
                            draft_html="" if slug == DashComponent.LAYOUT else f'<x-component name="{slug}"></x-component>')
        doc, _ = dashpages.dash_document(request, page, draft=True, component=(slug, code))
    else:
        return JsonResponse({"ok": False, "error": "Bad request."}, status=400)
    r = JsonResponse({"ok": True, "doc": doc})
    r["Cache-Control"] = "no-store"
    return r


# ---------------------------------------------------------------- the dashboard itself
def _render_host(request, page, path, *, draft):
    doc, title = dashpages.dash_document(request, page, draft=draft, page_path=path)
    if request.headers.get("X-Dash-Doc") == "1":  # moving between pages without reloading the admin
        r = JsonResponse({"ok": True, "doc": doc, "title": f"{title} · {dashpages._site_name(request)}",
                          "edit": reverse("siteadmin:dash_page_edit", args=[page.pk]) if page is not None and page.pk else ""})
        r["Cache-Control"] = "no-store"
        return r
    return render(request, "sites/admin/dash/host.html", _ctx(
        request, nav="dash_view", doc=doc, page=page, page_title=title, draft=draft, dash_site=dashpages._site_name(request),
        own_on=admin_settings(request).own_dashboard))


def dash_page(request, path):
    path = "/" + path.strip("/") if path.strip("/") else "/"
    page = DashPage.objects.filter(path=path).first()
    draft = request.GET.get("draft") == "1"
    if page is not None and not draft and not (page.ever_published and page.is_published):
        page = None  # not live: only its editor's preview (?draft=1) shows it
    if safe_mode(request) and request.GET.get("run") != "1":
        return render(request, "sites/admin/dash/safe.html", _ctx(request, nav="dash_view", page=page, path=path))
    return _render_host(request, page, path, draft=draft)


@never_cache
@site_login_required
def dash_view(request, path=""):
    return dash_page(request, path)


@site_login_required
def old_screen(request, slug):
    """Admin screens became dashboard pages."""
    return redirect(f"/admin/d/{slug}")


def own_home(request):
    """/admin/ when the own dashboard is on (and not in safe mode): its home page, or None."""
    if not admin_settings(request).own_dashboard or safe_mode(request):
        return None
    page = DashPage.objects.filter(path="/", published_at__isnull=False, is_published=True).first()
    if page is None:
        return None
    return _render_host(request, page, "/", draft=False)


# ---------------------------------------------------------------- safe mode + the bridge
@site_login_required
@require_POST
def safe_mode_toggle(request):
    from urllib.parse import parse_qsl, urlencode, urlsplit

    on = request.POST.get("on") == "1"
    request.session["admin_safe_mode"] = on
    if on:
        messages.info(request, "Safe mode is on: your own dashboard and home designs are switched off for you "
                               "until you turn it off. Nothing was changed or deleted.")
    else:
        messages.success(request, "Safe mode is off: your own dashboard is back.")
    nxt = request.POST.get("next", "")
    if not (nxt.startswith("/admin/") and not nxt.startswith("//")):
        return redirect("siteadmin:dash_builder")
    parts = urlsplit(nxt)  # never back to ?safe=1, which would turn it on again
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if k != "safe"])
    return redirect(parts.path + (f"?{query}" if query else ""))


@never_cache
@site_login_required
@require_POST
def api_data(request):
    """CSRF-checked (Django's middleware), signed-in only; limits in sitebuilder/adminapi.py."""
    from django.http import HttpResponse

    from apps.sitebuilder import adminapi

    status, payload = adminapi.handle(request.body, actor(request))
    r = (HttpResponse(payload, content_type="application/json", status=status) if isinstance(payload, str)
         else JsonResponse(payload, status=status))
    r["Cache-Control"] = "no-store"
    return r


# ---------------------------------------------------------------- private files (ID scans…)
UPLOAD_LIMITS = ((60, 20), (86400, 300))  # per person: 20 a minute, 300 a day


@never_cache
@site_login_required
@require_POST
def api_upload(request):
    """admin.upload(file) from the dashboard: one image (JPG, PNG, WebP) or PDF, at most 5 MB, kept
    private. CSRF-checked by Django's middleware like every POST."""
    from apps.sitebuilder import adminapi
    from apps.sitebuilder.models import PrivateFile

    f = request.FILES.get("file")
    if f is None:
        return JsonResponse({"ok": False, "error": "No file sent."}, status=400)
    if f.size > PrivateFile.MAX_SIZE:
        return JsonResponse({"ok": False, "error": "Too big: at most 5 MB."}, status=413)
    ext = PrivateFile.sniff(f.read(16))
    f.seek(0)
    if ext is None:
        return JsonResponse({"ok": False, "error": "Only photos (JPG, PNG, WebP) and PDF files."}, status=400)
    who = actor(request)
    for seconds, limit in UPLOAD_LIMITS:
        if not adminapi.take(f"upload:{who}"[:180], seconds, limit):
            return JsonResponse({"ok": False, "error": "Too many uploads: try again later."}, status=429)
    name = (os.path.basename(f.name or "file")[:200] or "file")
    f.name = "x" + ext
    obj = PrivateFile.objects.create(file=f, name=name, content_type=PrivateFile.TYPES[ext], size=f.size, uploaded_by=who)
    r = JsonResponse({"ok": True, "result": {"id": obj.id.hex, "name": obj.name, "url": obj.url, "size": obj.size}})
    r["Cache-Control"] = "no-store"
    return r


@never_cache
@site_login_required
@require_safe
def private_file(request, file_id):
    from django.conf import settings
    from django.views.static import serve

    from apps.sitebuilder.models import PrivateFile

    obj = get_object_or_404(PrivateFile, pk=file_id)
    accel = getattr(settings, "MEDIA_ACCEL_PREFIX", None)
    if accel:
        r = HttpResponse(content_type=obj.content_type)
        r["X-Accel-Redirect"] = accel + obj.file.name
    else:
        r = serve(request, obj.file.name, document_root=settings.MEDIA_ROOT)
        r["Content-Type"] = obj.content_type
    safe = re.sub(r'[^\w. -]', "_", obj.name)[:150] or "file"
    r["Content-Disposition"] = f'inline; filename="{safe}"'
    r["X-Content-Type-Options"] = "nosniff"
    if obj.content_type != "application/pdf":  # (Chrome's PDF viewer won't open under a sandbox policy)
        r["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    r["Cache-Control"] = "private, no-store"
    r["Referrer-Policy"] = "no-referrer"
    return r

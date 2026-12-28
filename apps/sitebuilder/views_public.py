"""Serves a site's pages to visitors."""
from django.conf import settings
import os
from urllib.parse import urlsplit

from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_safe
from django.shortcuts import redirect, render
from django.views.static import serve

from apps.core.views import site_context

from .models import Component, MediaFile, Page, SiteSettings, normalize_path
from .rendering import components_map, render_page
from apps.portal.support import actor as support_actor


def site_page(request, path=""):
    from . import seo

    if path.endswith("/"):
        return redirect("/" + path.rstrip("/"), permanent=True)
    is_owner = request.user.is_authenticated
    coming_soon = SiteSettings.load().coming_soon
    entry = None

    if coming_soon and not is_owner:
        # Only the Coming soon page is live: show it on "/", send every other address there.
        if path:
            return redirect("/")
        page = Page.objects.filter(role=Page.ROLE_COMING_SOON).first()
        if page is None:
            return render(request, "sites/coming_soon.html", site_context(request))
    else:
        wanted = normalize_path(path)
        page = Page.objects.filter(path=wanted).first()
        if page is not None and not (page.ever_published and page.is_published):
            # a hidden or never-published page is not on the site, for anyone (admins too: use
            # Preview). Its address falls through to a "/parent/*" page, like any other address.
            page = None
        if page is None and wanted.count("/") >= 2:
            # no page of its own: a "/blogs/*" page shows it
            page = (Page.objects.filter(path=wanted.rsplit("/", 1)[0] + "/*").select_related("source_form").first())
            if page is not None and page.source_form_id:
                # linked to a form: the entry with this slug, sent ready-made (no such entry: a real 404)
                entry = seo.find_entry(page, wanted.rsplit("/", 1)[1], owner=is_owner)
                if entry is None:
                    return _not_found(request)
        if page is None or not page.ever_published or not page.is_published:
            return _not_found(request)

    parts = render_page(page, components_map(Component.objects.all()))
    if entry is not None:
        parts["body"] = seo.EntryValues(entry, page).fill(parts["body"])
    owner_note = None
    if is_owner and coming_soon:
        owner_note = "Coming soon is live: visitors don't see this page yet"
    elif is_owner and entry is not None and not seo.entry_is_public(entry):
        owner_note = "Not public: only you can see this entry"
    head = seo.meta(page, request, entry=entry, owner_note=owner_note)
    return render(request, "sites/page.html", {"page": page, "owner_note": owner_note, "seo": head, **parts})


NOT_FOUND_PATH = "/not-found"  # an owner page at this address is shown for every missing address


def _not_found(request):
    page = Page.objects.filter(path=NOT_FOUND_PATH, is_published=True).exclude(published_at=None).first()
    if page is None or SiteSettings.load().coming_soon:
        return render(request, "sites/not_found.html", site_context(request), status=404)
    from .seo import meta

    parts = render_page(page, components_map(Component.objects.all()))
    head = {**meta(page, request), "robots": "noindex, nofollow", "canonical": "", "jsonld": ""}
    return render(request, "sites/page.html", {"page": page, "owner_note": None, "seo": head, **parts}, status=404)


def _text(body, content_type, max_age=300):
    r = HttpResponse(body, content_type=content_type)
    r["Cache-Control"] = f"public, max-age={max_age}"
    r["X-Content-Type-Options"] = "nosniff"
    return r


def _icon_sources(request):
    from .models import SeoSettings
    from . import seo

    cfg = SeoSettings.load()
    return cfg, seo.site_icon(cfg)


@require_safe
def favicon_ico(request):
    """Browsers and Google ask for /favicon.ico even when no page names it: send them the site's icon."""
    _, (url, _, _) = _icon_sources(request)
    r = redirect(url)
    r["Cache-Control"] = "public, max-age=3600"
    return r


@require_safe
def favicon_svg(request):
    """The letter icon used until the owner picks a favicon or a logo."""
    from . import adminui, seo

    cfg, _ = _icon_sources(request)
    name = cfg.site_name or getattr(request.tenant, "name", "")
    accent = (SiteSettings.load().admin_theme or {}).get("accent")
    colour = None
    if accent:
        colour = adminui.palette(accent if (accent in adminui.PALETTES or adminui.HEX_RE.match(str(accent))) else "indigo")[600]
    r = _text(seo.letter_icon(name, colour), "image/svg+xml", max_age=3600)
    r["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return r


@require_GET
def robots_txt(request):
    from .seo import robots_txt as build

    return _text(build(request), "text/plain; charset=utf-8")


@require_GET
def sitemap_xml(request):
    from .seo import sitemap_xml as build

    return _text(build(request), "application/xml; charset=utf-8")


@require_GET
def llms_txt(request):
    from .seo import llms_txt as build

    body = build(request)
    if body is None:
        raise Http404
    return _text(body, "text/plain; charset=utf-8")


FILE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    # Opened directly, an uploaded file (e.g. an SVG) can never run as part of the site.
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    # Files can be replaced under the same link: cache briefly, revalidate after.
    "Cache-Control": "public, max-age=300",
    # Public files may be read from other origins (fonts in the admin's sandboxed preview,
    # which has an opaque origin). Never with cookies: no Allow-Credentials.
    "Access-Control-Allow-Origin": "*",
}


def site_file(request, filename):
    slug, ext = os.path.splitext(filename)
    f = MediaFile.objects.filter(slug=slug, ext=ext.lower()).first()
    if f is None:
        raise Http404
    accel = getattr(settings, "MEDIA_ACCEL_PREFIX", None)
    if accel:  # production: nginx sends the bytes
        response = HttpResponse(content_type=f.content_type or "")
        response["X-Accel-Redirect"] = accel + f.file.name
        if not f.content_type:
            del response["Content-Type"]  # let nginx pick from the extension
    else:
        response = serve(request, f.file.name, document_root=settings.MEDIA_ROOT)
    for k, v in FILE_HEADERS.items():
        response[k] = v
    return response


# ---------------------------------------------------------------- forms
FORM_LIMIT = 5          # entries per visitor per form …
FORM_WINDOW_MIN = 10    # … in this many minutes


def _same_site(request):
    """Browsers send Origin (or Referer) on form posts: it must be this site."""
    src = request.headers.get("Origin") or request.headers.get("Referer")
    if not src:
        return True  # old browsers / privacy tools: other guards still apply
    return (urlsplit(src).hostname or "") == request.get_host().split(":")[0]


@csrf_exempt  # anonymous public form: guarded by origin check, honeypot, signed timer and rate limit
@require_POST
def form_submit(request, slug):
    from datetime import timedelta

    from django.utils import timezone

    from apps.portal.security import get_client_ip

    from .formbuilder import build_form, ip_hash, to_json, token_ok
    from .models import FormEntry, SiteForm

    wants_json = "application/json" in request.headers.get("Accept", "")

    def reply(status, message, errors=None):
        if wants_json:
            return JsonResponse({"ok": status == 200, "message": message, "errors": errors or {}}, status=status)
        ctx = {**site_context(request), "ok": status == 200, "message": message, "errors": errors or {},
               "back": urlsplit(request.headers.get("Referer", "")).path or "/"}
        return render(request, "sites/form_result.html", ctx, status=status)

    site_form = SiteForm.objects.filter(slug=slug).first()
    if site_form is None or not site_form.accept_submissions:
        return reply(404, "This form isn't available.")
    if not _same_site(request):
        return reply(403, "This form can only be sent from its own website.")
    if request.POST.get("hp_website") or not token_ok(request.POST.get("ts", "")):
        # Bots: pretend it worked, store nothing.
        return reply(200, site_form.success_message)
    ip = ip_hash(get_client_ip(request))
    since = timezone.now() - timedelta(minutes=FORM_WINDOW_MIN)
    if ip and FormEntry.objects.filter(form=site_form, ip_hash=ip, created_at__gte=since).count() >= FORM_LIMIT:
        return reply(429, "You've sent this form several times. Please try again in a few minutes.")

    form = build_form(site_form, data=request.POST, visitor=True)
    if not form.is_valid():
        return reply(400, "Please fix the highlighted fields.", {k: list(v) for k, v in form.errors.items()})
    FormEntry.objects.create(form=site_form, data=to_json(form.cleaned_data), source=FormEntry.SOURCE_WEBSITE,
                             ip_hash=ip, page=urlsplit(request.headers.get("Referer", "")).path[:300])
    return reply(200, site_form.success_message)


@require_GET
def form_feed(request, slug):
    """Read-only, opt-in: published entries and public fields only."""
    from .formbuilder import public_feed
    from .models import SiteForm

    site_form = SiteForm.objects.filter(slug=slug).first()
    feed = public_feed(site_form, request.GET) if site_form else None
    if feed is None:
        raise Http404
    response = JsonResponse(feed)
    response["Cache-Control"] = "public, max-age=60"
    response["X-Content-Type-Options"] = "nosniff"
    response["Access-Control-Allow-Origin"] = "*"  # public data; no credentials, so no session is ever used
    return response


# ---------------------------------------------------------------- algorithms
RUN_LIMIT = 30          # runs per visitor per minute (all algorithms)
RUN_SITE_LIMIT = 600    # runs per algorithm per minute (everyone)
RUN_USER_LIMIT = 60     # runs per signed-in person per minute (all algorithms)
MAX_BODY = 64 * 1024


@csrf_exempt  # checked below: same-site always, CSRF token too for signed-in admins
def algorithm_run(request, slug):
    """/run/<slug>/: runs an owner's algorithm in the sandbox and answers with its JSON result."""
    import json
    from datetime import timedelta

    from django.middleware.csrf import CsrfViewMiddleware
    from django.utils import timezone

    from apps.portal.security import get_client_ip

    from .algorithms import SandboxUnavailable, execute
    from .formbuilder import ip_hash
    from .models import Algorithm, AlgorithmRun

    def reply(status, payload):
        r = JsonResponse(payload, status=status)
        r["Cache-Control"] = "no-store"
        r["X-Content-Type-Options"] = "nosniff"
        return r

    if request.method not in ("GET", "POST"):
        return reply(405, {"ok": False, "error": "Use GET or POST."})
    algo = Algorithm.objects.filter(slug=slug, is_active=True).first()
    if algo is None:
        return reply(404, {"ok": False, "error": "Not found."})
    # A sandboxed preview (or any opaque origin) sends Origin: null. Its page code is not trusted
    # to act as the admin, even if the browser attached the session cookie: it runs as a visitor.
    # A link or page on another site (other client sites included: they share the platform's domain,
    # so the browser calls them "same-site") must not run it as the admin either: a GET can change
    # data, and the browser attaches the session cookie to a top-level link. Only this site's own
    # pages (same-origin) or the address typed in (none) act as the signed-in person.
    from_elsewhere = request.headers.get("Sec-Fetch-Site", "") in ("cross-site", "same-site")
    signed_in = (request.user.is_authenticated and request.user.is_active
                 and request.headers.get("Origin") != "null" and not from_elsewhere)
    if algo.login_required and not signed_in:
        return reply(401, {"ok": False, "error": "Sign in to use this."})
    if request.method == "POST":
        if not _same_site(request):
            return reply(403, {"ok": False, "error": "Only this website can send to it."})
        if signed_in:  # a signed-in admin's session must not be usable by other sites
            bad = CsrfViewMiddleware(lambda r: None).process_view(request, None, (), {})
            if bad is not None:
                return reply(403, {"ok": False, "error": "Security check failed: reload the page."})
    ip = ip_hash(get_client_ip(request))
    minute = timezone.now() - timedelta(minutes=1)
    if not signed_in and ip and AlgorithmRun.objects.filter(ip_hash=ip, created_at__gte=minute).count() >= RUN_LIMIT:
        return reply(429, {"ok": False, "error": "Too many requests. Try again in a minute."})
    # a signed-in admin too (an admin screen's code may loop): per person, all algorithms
    if signed_in and AlgorithmRun.objects.filter(by=request.user.email[:120], created_at__gte=minute).count() >= RUN_USER_LIMIT:
        return reply(429, {"ok": False, "error": f"Too many runs: at most {RUN_USER_LIMIT} a minute per person. Try again in a minute."})
    if AlgorithmRun.objects.filter(algorithm=algo, created_at__gte=minute).count() >= RUN_SITE_LIMIT:
        return reply(429, {"ok": False, "error": "Busy. Try again in a minute."})

    body = None
    if request.method == "POST":
        if len(request.body) > MAX_BODY:
            return reply(413, {"ok": False, "error": "Too much data."})
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body or b"null")
            except ValueError:
                return reply(400, {"ok": False, "error": "Body is not valid JSON."})
        else:
            body = {k: (v if len(v) > 1 else v[0]) for k, v in request.POST.lists() if k != "csrfmiddlewaretoken"}
    info = {"method": request.method, "query": {k: request.GET.get(k)[:2000] for k in list(request.GET)[:50]},
            "body": body, "user": request.user.email if signed_in else None, "logged_in": signed_in,
            "path": request.path, "test": False}
    actor = support_actor(request) if signed_in else "visitor"
    try:
        out = execute(algo.slug, algo.code, info, actor=actor, visitor=not signed_in)
    except SandboxUnavailable:
        return reply(503, {"ok": False, "error": "Not available right now."})
    AlgorithmRun.objects.create(algorithm=algo, ok=bool(out.get("ok")), error=(out.get("error") or "")[:500],
                                duration_ms=out.get("ms", 0), ops=out.get("ops", 0), by=actor[:120],
                                ip_hash=ip, batch=out.get("batch", ""))
    if AlgorithmRun.objects.count() % 200 == 0:  # keep a week of runs
        AlgorithmRun.objects.filter(created_at__lt=timezone.now() - timedelta(days=7)).delete()
    if out.get("ok"):
        r = reply(200, {"ok": True, "result": out.get("result")})
        if request.method == "GET" and not algo.login_required:
            # open to visitors anyway: readable from the admin's sandboxed preview (opaque origin).
            # Without Allow-Credentials a browser never sends cookies cross-origin, so it runs as a visitor.
            r["Access-Control-Allow-Origin"] = "*"
        return r
    # The owner's code failed: not a server crash, so no 500 (that would page whoever watches errors).
    # Visitors never see the owner's code details or logs.
    err = out.get("error", "")
    if err.startswith("Stopped: took longer"):
        status, public = 504, "This took too long. Please try again."
    elif err.startswith("DataError"):
        status, public = 400, "Something went wrong."
    else:
        status, public = 422, "Something went wrong."
    return reply(status, {"ok": False, "error": err if signed_in else public})

"""The site's own dashboard: DashPage + DashComponent, built like the website, run sealed.

What a dashboard page is made of, in order:

  1. the "layout" component (if published and the page uses it): the page goes where it has <x-page></x-page>
  2. components: <x-component name="sidebar"></x-component> (dashboard components only)
  3. the page's algorithm (optional) runs first, on the server: what it returns is {{ data }}
  4. the template language, filled in on the server (never Django's: owner code is not trusted):

       {{ user.name }}  {{ data.total|number }}     a value, always HTML-escaped
       <x-for each="forms" as="f"> … {{ f.name }} {{ loop.index }} … </x-for>
       <x-if test="data.late > 0"> … <x-else> … </x-if>     tests: a.b, !a.b, a.b == "x", !=, >, <, >=, <=
       <x-icon name="truck"></x-icon>                    one of the built-in icons (adminui.ICONS)

  5. the whole document runs in ONE sandboxed frame (no allow-same-origin): no access to the admin,
     its cookies or its session. Data only through window.admin (the bridge: adminapi.py, hard limits).

Limits here: 500 items per loop, 3 MB of HTML, 20 levels of nesting, the algorithm's own limits
(algorithms.py) plus 5 s for a page and the per-person run limit.
"""
import html as html_lib
import json
import re
from datetime import timedelta

from django.utils import timezone
from apps.portal.support import actor

MAX_LOOP = 500
MAX_OUTPUT = 3 * 1024 * 1024
MAX_NESTING = 20
PAGE_ALGO_TIMEOUT = 5
QUERY_KEYS, QUERY_CHARS = 50, 500

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
PAGE_SLOT_RE = re.compile(r"<x-page\s*(?:/>|>\s*</x-page\s*>)", re.I)
_ATTRS = r"""((?:[^>"']|"[^"]*"|'[^']*')*)"""  # attributes, with ">" allowed inside quotes (test="n > 3")
BLOCK_RE = re.compile(rf"<x-for\b{_ATTRS}>|</x-for\s*>|<x-if\b{_ATTRS}>|<x-else\s*/?>|</x-else\s*>|</x-if\s*>", re.I)
ATTR_RE = re.compile(r'([a-z][a-z-]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', re.I)
TOKEN_RE = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*(?:\.[a-z0-9_]+)*)\s*((?:\|\s*[a-z]+(?::\s*\"[^\"]*\")?\s*)*)\}\}", re.I)
FILTER_RE = re.compile(r'\|\s*([a-z]+)(?::\s*"([^"]*)")?', re.I)
ICON_RE = re.compile(r'<x-icon\s+name\s*=\s*["\']([^"\']*)["\'][^>]*?(?:/>|>\s*</x-icon\s*>)', re.I)
TEST_RE = re.compile(r'^\s*(!?)\s*([a-z_][a-z0-9_.]*)\s*(?:(==|!=|>=|<=|>|<)\s*(?:"([^"]*)"|\'([^\']*)\'|(-?\d+(?:\.\d+)?)|(true|false|null)))?\s*$', re.I)
NAME_RE = re.compile(r"^[a-z_][a-z0-9_]*$", re.I)


class TemplateError(Exception):
    pass


# ---------------------------------------------------------------- the template language
def _attrs(raw):
    return {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)) for m in ATTR_RE.finditer(raw or "")}


def _parse(text):
    """Text -> a tree of ("text", str) / ("for", attrs, children) / ("if", attrs, yes, no)."""
    root = []
    stack = [("root", root, None)]  # (kind, current children list, node)
    pos = 0
    for m in BLOCK_RE.finditer(text):
        if m.start() > pos:
            stack[-1][1].append(("text", text[pos:m.start()]))
        pos = m.end()
        tag = m.group(0).lower()
        if tag.startswith("<x-for"):
            node = ["for", _attrs(m.group(1)), []]
            stack[-1][1].append(node)
            stack.append(("for", node[2], node))
        elif tag.startswith("<x-if"):
            node = ["if", _attrs(m.group(2)), [], []]
            stack[-1][1].append(node)
            stack.append(("if", node[2], node))
        elif tag.startswith("<x-else"):
            if stack[-1][0] != "if":
                raise TemplateError("<x-else> outside an <x-if>.")
            stack[-1] = ("else", stack[-1][2][3], stack[-1][2])
        elif tag.startswith("</x-else"):
            continue
        elif tag.startswith("</x-for"):
            if stack[-1][0] != "for":
                raise TemplateError("A </x-for> without its <x-for>.")
            stack.pop()
        else:  # </x-if>
            if stack[-1][0] not in ("if", "else"):
                raise TemplateError("A </x-if> without its <x-if>.")
            stack.pop()
        if len(stack) > MAX_NESTING:
            raise TemplateError(f"More than {MAX_NESTING} <x-for>/<x-if> inside each other.")
    if len(stack) > 1:
        raise TemplateError(f"An <x-{stack[-1][0] if stack[-1][0] != 'else' else 'if'}> is never closed.")
    if pos < len(text):
        root.append(("text", text[pos:]))
    return root


def resolve(ctx, dotted):
    cur = ctx
    for part in dotted.split("."):
        if part.startswith("_"):
            return None  # private names are never read
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, (list, tuple)) and part.isdigit():
            i = int(part)
            cur = cur[i] if i < len(cur) else None
        elif isinstance(cur, (list, tuple)) and part == "count":
            cur = len(cur)
        else:
            return None
        if cur is None:
            return None
    return cur


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _test(expr, ctx):
    m = TEST_RE.match(expr or "")
    if not m:
        raise TemplateError(f'Can\'t read the test "{expr}". Like: data.late, !user.name, data.status == "late", data.n > 3')
    neg, name, op = m.group(1), m.group(2), m.group(3)
    value = resolve(ctx, name)
    if not op:
        ok = bool(value) if not isinstance(value, (int, float)) or isinstance(value, bool) else value != 0
        return not ok if neg else ok
    if m.group(4) is not None or m.group(5) is not None:
        other = m.group(4) if m.group(4) is not None else m.group(5)
    elif m.group(6) is not None:
        other = float(m.group(6))
    else:
        other = {"true": True, "false": False, "null": None}[m.group(7).lower()]
    if op in ("==", "!="):
        if isinstance(other, float) and _num(value) is not None:
            same = _num(value) == other
        else:
            same = (value == other) or (value is not None and other is not None and str(value) == str(other))
        ok = same if op == "==" else not same
    else:
        a, b = _num(value), _num(other)
        if a is None or b is None:
            ok = False
        else:
            ok = {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]
    return not ok if neg else ok


def _fmt(value, filters):
    for name, arg in FILTER_RE.findall(filters or ""):
        name = name.lower()
        if name == "json":
            value = json.dumps(value, ensure_ascii=False, default=str)
        elif name == "default":
            value = value if value not in (None, "", [], {}) else arg
        elif name == "number":
            n = _num(value)
            value = (f"{int(n):,}" if float(n).is_integer() else f"{n:,.2f}") if n is not None else value
        elif name == "date":
            value = _date(value, time=False)
        elif name == "datetime":
            value = _date(value, time=True)
        elif name == "ago":
            value = _ago(value)
        elif name == "upper":
            value = str(value or "").upper()
        elif name == "lower":
            value = str(value or "").lower()
        elif name == "count":
            value = len(value) if isinstance(value, (list, tuple, dict, str)) else 0
        elif name == "yesno":
            value = "Yes" if value else "No"
        elif name == "initials":
            words = [w for w in re.split(r"[\s@._-]+", str(value or "")) if w and w[0].isalnum()]
            value = "".join(w[0] for w in words[:2]).upper() or "•"
        else:
            raise TemplateError(f"Unknown filter |{name}. Use: json, default, number, date, datetime, ago, upper, lower, count, yesno, initials.")
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _when(value):
    from datetime import datetime

    if not isinstance(value, str) or not value:
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is not None:
        d = timezone.localtime(d)
    return d


def _date(value, time=False):
    d = _when(value)
    if d is None:
        return value
    out = f"{d.day} {d:%b %Y}"
    return f"{out}, {d:%H:%M}" if time and len(value) > 10 else out


def _ago(value):
    d = _when(value)
    if d is None:
        return value
    now = timezone.localtime() if d.tzinfo else timezone.localtime().replace(tzinfo=None)
    secs = (now - d).total_seconds()
    for limit, size, unit in ((60, 1, None), (3600, 60, "m"), (86400, 3600, "h"), (7 * 86400, 86400, "d")):
        if secs < limit:
            return "just now" if unit is None else f"{int(secs // size)}{unit} ago"
    return f"{d.day} {d:%b}" if d.year == now.year else f"{d.day} {d:%b %Y}"


def _fill(text, ctx):
    def sub(m):
        return html_lib.escape(_fmt(resolve(ctx, m.group(1)), m.group(2)), quote=True)

    return TOKEN_RE.sub(sub, text)


def _render(nodes, ctx, out, size):
    for node in nodes:
        if node[0] == "text":
            piece = _fill(node[1], ctx)
            size[0] += len(piece)
            if size[0] > MAX_OUTPUT:
                raise TemplateError("The page is bigger than 3 MB: show fewer items (page through them).")
            out.append(piece)
        elif node[0] == "for":
            each, name = node[1].get("each", ""), node[1].get("as", "item")
            if not NAME_RE.match(name or "") or name in ("data", "user", "site", "loop"):
                raise TemplateError(f'<x-for as="{name}">: use a simple name like "row".')
            items = resolve(ctx, each.strip()) if each else None
            if isinstance(items, dict):
                items = [{"key": k, "value": v} for k, v in items.items()]
            if not isinstance(items, (list, tuple)):
                items = []
            items = items[:MAX_LOOP]
            for i, item in enumerate(items):
                _render(node[2], {**ctx, name: item, "loop": {"index": i + 1, "index0": i, "first": i == 0,
                                                              "last": i == len(items) - 1, "count": len(items)}},
                        out, size)
        else:  # if
            _render(node[2] if _test(node[1].get("test", ""), ctx) else node[3], ctx, out, size)


def render_template(text, ctx):
    """The template language over owner HTML. Errors become a visible note, never a crash."""
    try:
        out, size = [], [0]
        _render(_parse(text or ""), ctx, out, size)
        return "".join(out), ""
    except TemplateError as e:
        return "", str(e)


def icons(text):
    from .adminui import ICONS

    def sub(m):
        name = m.group(1).strip().lower()
        if name in ICONS:
            return ('<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
                    f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')
        if name and not name.isascii() and len(name) <= 8:  # an emoji
            return f'<span class="icon" aria-hidden="true">{html_lib.escape(name)}</span>'
        return ""

    return ICON_RE.sub(sub, text)


# ---------------------------------------------------------------- what every page knows
def form_summaries():
    from django.db.models import Count, Q

    from .formbuilder import ftype
    from .models import FormEntry, SiteForm

    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    counts = {r["form_id"]: r for r in FormEntry.objects.values("form_id").annotate(
        total=Count("id"), unread=Count("id", filter=Q(is_read=False)),
        today=Count("id", filter=Q(created_at__gte=start)),
        week=Count("id", filter=Q(created_at__gte=start - timedelta(days=6))))}
    out = []
    for f in SiteForm.objects.order_by("name"):
        c = counts.get(f.pk, {})
        out.append({"slug": f.slug, "name": f.name, "total": c.get("total", 0), "unread": c.get("unread", 0),
                    "today": c.get("today", 0), "week": c.get("week", 0),
                    "fields": [{"key": x["key"], "label": x["label"], "type": ftype(x),
                                **({"options": x["options"]} if x.get("options") else {})} for x in f.active_fields],
                    "admin_url": f"/admin/forms/{f.pk}/entries/"})
    return out


def clean_query(querydict):
    out = {}
    for k in list(querydict)[:QUERY_KEYS]:
        if k in ("draft", "safe", "run"):
            continue
        out[str(k)[:60]] = str(querydict.get(k, ""))[:QUERY_CHARS]
    return out


def _site_name(request):
    """The name the owner gave the site in SEO (e.g. "New York Cargo"), else its account name."""
    from .models import SeoSettings

    try:
        return (SeoSettings.load().site_name or "").strip() or request.tenant.name
    except Exception:  # no SEO row yet on a brand-new site
        return request.tenant.name


def base_context(request, page_path, query, page=None):
    dev = bool(getattr(getattr(request, "tenant", None), "developer_on", False))  # design links only then
    from .models import DashPage

    u = request.user
    now = timezone.localtime()
    forms = form_summaries()
    pages = []
    for p in DashPage.objects.filter(in_menu=True, published_at__isnull=False, is_published=True).order_by("path"):
        url = p.get_absolute_url()
        pages.append({"title": p.title, "path": p.path, "url": url, "icon": p.icon or "grid",
                      "active": p.path == page_path or (p.path != "/" and page_path.startswith(p.path + "/"))})
    primary = request.tenant.domains.order_by("-is_primary", "kind", "domain").first()
    port = request.get_port()
    host = f"{primary.domain}{'' if port in ('80', '443') else ':' + port}" if primary else ""
    return {
        "user": {"email": u.email, "name": getattr(u, "full_name", "") or u.email.split("@")[0],
                 "first_name": (getattr(u, "full_name", "") or u.email.split("@")[0]).split(" ")[0]},
        "site": {"name": _site_name(request), "url": f"{request.scheme}://{host}" if host else "/",
                 "domain": primary.domain if primary else ""},
        "page": {"title": page.title if page else "", "path": page_path,
                 "url": "/admin/" if page_path == "/" else f"/admin/d{page_path}"},
        "path": page_path, "query": query, "forms": forms, "pages": pages,
        "form": {f["slug"].replace("-", "_"): f for f in forms},
        "now": {"iso": now.isoformat(), "date": now.date().isoformat(), "time": now.strftime("%H:%M"),
                "weekday": now.strftime("%A"), "hour": now.hour,
                "greeting": "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 17 else "Good evening"},
        "links": {"website_builder": "/admin/pages/" if dev else "", "dashboard_builder": "/admin/dashboard-builder/" if dev else "",
                  "built_in": "/admin/data/" if dev else "", "account": "/admin/account/password/", "sign_out": "/admin/logout/",
                  "site": f"{request.scheme}://{host}/" if host else "/"},
        "data": {}, "algorithm": None,
    }


def run_page_algorithm(request, algo, page_path, query, *, dry_run):
    """The page's algorithm, before the page is shown. Returns (result, error)."""
    from .algorithms import SandboxUnavailable, execute
    from .models import AlgorithmRun
    from .views_public import RUN_SITE_LIMIT, RUN_USER_LIMIT

    if algo is None or not algo.is_active:
        return {}, ("" if algo is None else f"The algorithm “{algo.name}” is switched off.")
    email = actor(request)[:120]
    minute = timezone.now() - timedelta(minutes=1)
    if AlgorithmRun.objects.filter(by=email, created_at__gte=minute).count() >= RUN_USER_LIMIT:
        return {}, f"Too many algorithm runs: at most {RUN_USER_LIMIT} a minute per person. Try again in a minute."
    if AlgorithmRun.objects.filter(algorithm=algo, created_at__gte=minute).count() >= RUN_SITE_LIMIT:
        return {}, "Busy. Try again in a minute."
    info = {"method": "GET", "query": query, "body": None, "user": request.user.email, "logged_in": True,
            "path": page_path, "dashboard": True, "test": dry_run}
    try:
        out = execute(algo.slug, algo.code, info, actor=actor(request), dry_run=dry_run, timeout=PAGE_ALGO_TIMEOUT)
    except SandboxUnavailable as e:
        return {}, str(e)
    AlgorithmRun.objects.create(algorithm=algo, ok=bool(out.get("ok")), error=(out.get("error") or "")[:500],
                                duration_ms=out.get("ms", 0), ops=out.get("ops", 0), by=email,
                                batch=out.get("batch", ""))
    if not out.get("ok"):
        return {}, out.get("error") or "The algorithm failed."
    result = out.get("result")
    return (result if result is not None else {}), ""


# ---------------------------------------------------------------- the document
BASE_CSS = ("*,*::before,*::after{box-sizing:border-box}html,body{margin:0;height:100%}"
            "body{font:15px/1.5 ui-sans-serif,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#1c1917}"
            ".icon{width:1.15em;height:1.15em;flex-shrink:0;display:inline-block;vertical-align:-.2em}")
NOTE_CSS = ("position:relative;z-index:99;margin:12px;padding:10px 14px;border-radius:10px;font:13px/1.45 system-ui;"
            "border:1px solid #fecaca;background:#fef2f2;color:#991b1b")


def _note(text):
    return f'<div role="alert" style="{NOTE_CSS}">{html_lib.escape(text)}</div>'


def dash_document(request, page, *, draft=False, override=None, component=None, page_path=None, query=None):
    """The full HTML of a dashboard page (layout + components + page), for the sealed frame.

    override:  {"html", "css", "js", "title", "use_layout", "algorithm"} – the editor's unsaved page
    component: (slug, {"html", "css", "js"}) – the editor's unsaved component (previewed in its page)
    page=None: the not-found page, inside the layout."""
    from .adminui import BRIDGE_CLIENT
    from .models import DashComponent
    from .rendering import _safe_script, _safe_style, components_map, expand

    query = query if query is not None else clean_query(request.GET)
    comps = components_map(DashComponent.objects.all(), draft=draft)
    if component is not None:
        comps[component[0]] = component[1]
    o = override or {}
    if page is not None:
        html = o.get("html", page.draft_html if draft else page.html)
        css = o.get("css", page.draft_css if draft else page.css)
        js = o.get("js", page.draft_js if draft else page.js)
        title = o.get("title", page.title)
        use_layout = o.get("use_layout", page.use_layout)
        algo = o.get("algorithm", page.algorithm)
        path = page_path or page.path
    else:
        title, use_layout, algo, css, js = "Not found", True, None, "", ""
        path = page_path or "/"
        html = ('<div style="padding:48px 24px;text-align:center;font:15px/1.5 system-ui;color:#57534e">'
                '<h1 style="font-size:20px;color:#1c1917;margin:0 0 6px">Nothing here</h1>'
                f'<p style="margin:0">Your dashboard has no page at {html_lib.escape(path)}.</p></div>')

    layout = comps.get(DashComponent.LAYOUT) if use_layout else None
    if layout and layout["html"].strip():
        src = COMMENT_RE.sub("", layout["html"])  # (an <x-page> written in a comment is not the slot)
        src = PAGE_SLOT_RE.sub(lambda _: html, src, count=1) if PAGE_SLOT_RE.search(src) else src + html
        body, used = expand(src, comps)
        used = [DashComponent.LAYOUT] + [u for u in used if u != DashComponent.LAYOUT]
    else:
        body, used = expand(html, comps)

    ctx = base_context(request, path, query, page)
    ctx["page"]["title"] = title
    notes = []
    if algo is not None:
        result, error = run_page_algorithm(request, algo, path, query, dry_run=draft)
        ctx["data"] = result
        ctx["algorithm"] = {"name": algo.name, "slug": algo.slug, "ok": not error, "error": error}
        if error:
            notes.append(f"The algorithm “{algo.name}” didn't run: {error}")
    body, error = render_template(body, ctx)
    if error:
        notes.append(f"The page's template has a mistake: {error}")
    body = icons(body)
    if notes and not draft:  # the live page has a problem: put it in the error log too
        from apps.portal.errorlog import record_problem

        for n in notes:
            record_problem(request, n, where=f"dashboard page {path}")
    if notes:
        body = "".join(_note(n) for n in notes) + body

    styles = [BASE_CSS] + [comps[s]["css"] for s in used if comps[s]["css"].strip()] + [css]
    scripts = [comps[s]["js"] for s in used if comps[s]["js"].strip()] + [js]
    info = json.dumps({"user": ctx["user"], "site": ctx["site"]["name"], "path": path, "query": query,
                       "dashboard": True}).replace("<", "\\u003c")
    data = json.dumps(ctx, default=str).replace("<", "\\u003c")
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<base target=\"_blank\"><title>{html_lib.escape(title)}</title>"
            f"<script>window.__ADMIN__={info};window.__DATA__={data};</script><script>{BRIDGE_CLIENT}</script>"
            f"<style>{_safe_style(chr(10).join(s for s in styles if s and s.strip()))}</style></head>"
            f"<body>{body}" + "".join(f"<script>{_safe_script(s)}</script>" for s in scripts if s and s.strip())
            + "</body></html>"), title


def component_usage(slug):
    from .models import DashComponent, DashPage

    needle = f'name="{slug}"'
    if slug == DashComponent.LAYOUT:
        return DashPage.objects.filter(use_layout=True).count()
    return (DashPage.objects.filter(draft_html__contains=needle).count()
            + DashComponent.objects.filter(draft_html__contains=needle).exclude(slug=slug).count())

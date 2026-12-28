"""Starter code for a site's own dashboard: the built-in admin, rewritten as dashboard pages and
components the owner can change in any way (like the website builder's pages and components).

install() only ADDS what is missing (as drafts): it never changes a page, component or algorithm
the site already has. Colours, brand and menu come from the old Look / Menu designers' settings."""
from html import escape

from .adminui import BACKGROUNDS, FONTS, PALETTES, palette

COMPONENT_SLUGS = ("layout", "sidebar", "topbar", "stat-cards", "data-table", "entry-editor")
PAGE_PATHS = ("/", "/data", "/entry")
HOME_ALGORITHM = "dashboard-home"


# ---------------------------------------------------------------- look, from the old Look designer
def _theme(cfg):
    t = cfg.admin_theme or {}
    accent = t.get("accent") or "indigo"
    try:
        p = palette(accent if (accent in PALETTES or str(accent).startswith("#")) else "indigo")
    except Exception:  # noqa: BLE001 - a bad old value: the default
        p = palette("indigo")
    sidebar = t.get("sidebar") or "light"
    side = {
        "light": ("#ffffff", "#1c1917", "#78716c", "#f5f5f4", "#e7e5e4"),
        "dark": ("#1c1917", "#f5f5f4", "#a8a29e", "#292524", "#292524"),
        "brand": (p[700], "#ffffff", "rgba(255,255,255,.72)", "rgba(255,255,255,.14)", "rgba(255,255,255,.18)"),
        "tinted": (p[50], "#1c1917", "#78716c", "#ffffff", p[100]),
    }.get(sidebar, ("#ffffff", "#1c1917", "#78716c", "#f5f5f4", "#e7e5e4"))
    bg = BACKGROUNDS.get(t.get("background"), ("", "#fafaf9"))[1] or p[50]
    font = FONTS.get(t.get("font"), FONTS["system"])[1]
    radius = {"sharp": "4px", "round": "18px"}.get(t.get("radius"), "12px")
    return {
        "accent": p[600], "accent_dark": p[700], "accent_soft": p[50], "accent_line": p[200],
        "side_bg": side[0], "side_text": side[1], "side_muted": side[2], "side_hover": side[3], "side_line": side[4],
        "font": font,
        "bg": bg, "radius": radius,
        "brand": t.get("name") or "", "subtitle": t.get("subtitle") or "Dashboard",
        **{f"a{k}": v for k, v in p.items()},
    }


# ---------------------------------------------------------------- menu, from the old Menu designer
def _menu_html(cfg):
    """The old custom menu as plain links, or None for the automatic one (pages + forms)."""
    from django.urls import NoReverseMatch, reverse

    from .adminui import SCREENS

    from .models import DashPage

    menu = cfg.admin_menu or {}
    if menu.get("mode") != "custom" or not menu.get("items"):
        return None
    pages = {p.path: p for p in DashPage.objects.all()}
    out = []
    for it in menu["items"][:60]:
        if it.get("hidden"):
            continue
        icon = escape(str(it.get("icon") or "grid"))
        label = escape(str(it.get("label") or ""))
        t = it.get("type")
        if t == "heading":
            out.append(f'  <p class="sb-head">{label}</p>')
            continue
        if t == "form":
            slug = escape(str(it.get("slug") or ""))
            key = slug.replace("-", "_")
            badge = it.get("badge") if it.get("badge") in ("unread", "total", "today") else ""
            b = (f'<x-if test="form.{key}.{badge} > 0"><b class="sb-badge">{{{{ form.{key}.{badge} }}}}</b></x-if>'
                 if badge else "")
            out.append(f'  <a class="sb-link" href="/admin/d/data?form={slug}"><x-icon name="{icon}"></x-icon>'
                       f'<span>{label or f"{{{{ form.{key}.name }}}}"}</span>{b}</a>')
        elif t == "forms":
            out.append('  <x-for each="forms" as="f"><a class="sb-link sb-sub" href="/admin/d/data?form={{ f.slug }}">'
                       '<span>{{ f.name }}</span></a></x-for>')
        elif t == "admin":  # one of the owner's own screens: now a dashboard page
            slug = str(it.get("slug") or "")
            page = pages.get(f"/{slug}")
            if page is None and slug:
                continue
            out.append(f'  <a class="sb-link" href="/admin/d/{escape(slug)}"><x-icon name="{icon}"></x-icon>'
                       f'<span>{label or escape(page.title)}</span></a>')
        elif t == "screen":  # a built-in screen
            key = it.get("key")
            if key == "dashboard":
                out.append(f'  <a class="sb-link" href="/admin/"><x-icon name="{icon if it.get("icon") else "home"}"></x-icon><span>{label or "Home"}</span></a>')
                continue
            if key == "data":
                out.append(f'  <a class="sb-link" href="/admin/d/data"><x-icon name="{icon if it.get("icon") else "data"}"></x-icon><span>{label or "All data"}</span></a>')
                continue
            entry = SCREENS.get(key)
            if not entry or key in ("menu", "look"):
                continue
            try:
                url = reverse(entry[2])
            except NoReverseMatch:
                continue
            out.append(f'  <a class="sb-link" href="{escape(url)}"><x-icon name="{icon if it.get("icon") else escape(entry[1])}"></x-icon>'
                       f'<span>{label or escape(entry[0])}</span></a>')
        elif t == "link":
            url = str(it.get("url") or "")
            if url.startswith("/") and not url.startswith("//") or url.startswith(("http://", "https://")):
                out.append(f'  <a class="sb-link" href="{escape(url)}"><x-icon name="{icon}"></x-icon><span>{label or escape(url)}</span></a>')
    return "\n".join(out) or None


# ---------------------------------------------------------------- the code
LAYOUT_HTML = """<!-- The layout wraps every dashboard page: the page goes where x-page is, below. -->
<div class="app" data-app>
  <x-component name="sidebar"></x-component>
  <div class="app-shade" data-close-menu></div>
  <div class="app-main">
    <x-component name="topbar"></x-component>
    <main class="app-content">
      <x-page></x-page>
    </main>
  </div>
</div>"""

LAYOUT_CSS = """/* The whole dashboard's look. Change the colours here. */
:root {
  --accent: {accent}; --accent-dark: {accent_dark}; --accent-soft: {accent_soft}; --accent-line: {accent_line};
  --side-bg: {side_bg}; --side-text: {side_text}; --side-muted: {side_muted}; --side-hover: {side_hover}; --side-line: {side_line};
  --bg: {bg}; --card: #fff; --line: #e7e5e4; --text: #1c1917; --muted: #78716c;
  --radius: {radius}; --font: {font};
  --accent-50: {a50}; --accent-100: {a100}; --accent-200: {a200}; --accent-300: {a300}; --accent-500: {a500}; --accent-600: {a600}; --accent-700: {a700};
}
body { background: var(--bg); color: var(--text); font-family: var(--font); }
a { color: inherit; }
.app { display: flex; min-height: 100vh; }
.app-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.app-content { flex: 1; width: 100%; max-width: 1200px; margin: 0 auto; padding: 24px; }
.app-shade { display: none; }
@media (max-width: 860px) {
  .app-content { padding: 16px; }
  .app.menu-open .app-shade { display: block; position: fixed; inset: 0; background: rgba(28,25,23,.45); z-index: 30; }
}

/* shared pieces, used by every page */
h1.title { font-size: 22px; line-height: 1.25; margin: 0; letter-spacing: -.01em; }
.subtitle { margin: 4px 0 0; color: var(--muted); font-size: 14px; }
.head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 20px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: 0 1px 2px rgba(0,0,0,.03); }
.card-pad { padding: 18px; }
.card h2 { font-size: 15px; margin: 0; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); }
.stack > * + * { margin-top: 16px; }
.btn { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); background: #fff; color: var(--text);
  border-radius: calc(var(--radius) - 4px); padding: 8px 14px; font: 600 14px var(--font); cursor: pointer; text-decoration: none; }
.btn:hover { background: #f5f5f4; }
.btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-dark); }
.btn-danger { color: #b91c1c; }
.btn:disabled { opacity: .55; cursor: default; }
.badge { display: inline-block; border-radius: 999px; padding: 1px 8px; font-size: 12px; font-weight: 600; background: var(--accent-soft); color: var(--accent-dark); }
.muted { color: var(--muted); }
.empty { padding: 36px 16px; text-align: center; color: var(--muted); font-size: 14px; }
.input { width: 100%; border: 1px solid #d6d3d1; border-radius: calc(var(--radius) - 4px); padding: 9px 12px; font: 15px var(--font); background: #fff; color: var(--text); }
.input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
label.field { display: block; font-size: 14px; font-weight: 500; }
label.field > span { display: block; margin-bottom: 6px; }"""

LAYOUT_JS = """// Phone: the sidebar opens over the page.
const app = document.querySelector("[data-app]");
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-open-menu]")) app.classList.add("menu-open");
  else if (e.target.closest("[data-close-menu]") || e.target.closest(".sb a")) app.classList.remove("menu-open");
});"""

SIDEBAR_AUTO = """  <a class="sb-link" href="/admin/"><x-icon name="home"></x-icon><span>Home</span></a>
  <x-for each="pages" as="p"><x-if test='p.path != "/"'>
  <a class="sb-link" href="{{ p.url }}"><x-icon name="{{ p.icon }}"></x-icon><span>{{ p.title }}</span></a>
  </x-if></x-for>
  <p class="sb-head">Data</p>
  <x-for each="forms" as="f">
  <a class="sb-link" href="/admin/d/data?form={{ f.slug }}"><x-icon name="data"></x-icon><span>{{ f.name }}</span><x-if test="f.unread > 0"><b class="sb-badge">{{ f.unread }}</b></x-if></a>
  </x-for>"""

SIDEBAR_HTML = """<aside class="sb">
  <a class="sb-brand" href="/admin/">
    {logo}
    <span class="sb-name"><b>{brand}</b><small>{subtitle}</small></span>
  </a>
  <nav class="sb-nav">
{menu}
  </nav>
  <div class="sb-foot">
    <a class="sb-link" href="{{ links.site }}"><x-icon name="globe"></x-icon><span>Visit site</span></a>
    <x-if test="links.dashboard_builder"><a class="sb-link" href="{{ links.dashboard_builder }}"><x-icon name="layout"></x-icon><span>Dashboard builder</span></a>
    <a class="sb-link" href="{{ links.website_builder }}"><x-icon name="pages"></x-icon><span>Website builder</span></a></x-if>
    <div class="sb-user">
      <span class="sb-avatar">{{ user.name|initials }}</span>
      <span class="sb-name"><b>{{ user.name }}</b><small>{{ user.email }}</small></span>
      <a href="/admin/logout/" title="Sign out" class="sb-out"><x-icon name="logout"></x-icon></a>
    </div>
  </div>
</aside>"""

SIDEBAR_CSS = """.sb { width: 248px; flex-shrink: 0; height: 100vh; position: sticky; top: 0; display: flex; flex-direction: column;
  background: var(--side-bg); color: var(--side-text); border-right: 1px solid var(--side-line); }
.sb-brand { display: flex; align-items: center; gap: 10px; padding: 16px; text-decoration: none; }
.sb-logo, .sb-avatar { display: grid; place-items: center; width: 36px; height: 36px; flex-shrink: 0; border-radius: 10px;
  background: var(--accent); color: #fff; font-weight: 700; font-size: 13px; }
.sb-avatar { width: 32px; height: 32px; border-radius: 999px; background: var(--side-hover); color: var(--side-text); }
.sb-logo-img { width: 36px; height: 36px; flex-shrink: 0; border-radius: 10px; object-fit: contain; }
.sb-name { min-width: 0; display: flex; flex-direction: column; line-height: 1.25; }
.sb-name b, .sb-name small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sb-name b { font-size: 14px; }
.sb-name small { color: var(--side-muted); font-size: 12px; }
.sb-nav { flex: 1; overflow-y: auto; padding: 4px 10px; }
.sb-head { margin: 18px 10px 6px; font-size: 11px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--side-muted); }
.sb-link { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 8px; font-size: 14px; font-weight: 500;
  text-decoration: none; color: var(--side-text); }
.sb-link span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sb-link .icon { color: var(--side-muted); }
.sb-link:hover { background: var(--side-hover); }
.sb-link[aria-current="page"] { background: var(--accent); color: #fff; }
.sb-link[aria-current="page"] .icon { color: #fff; }
.sb-sub { padding-left: 36px; font-size: 13px; color: var(--side-muted); }
.sb-badge { border-radius: 999px; padding: 0 7px; font-size: 11px; line-height: 18px; background: var(--accent-soft); color: var(--accent-dark); }
.sb-foot { padding: 10px; border-top: 1px solid var(--side-line); }
.sb-user { display: flex; align-items: center; gap: 10px; padding: 10px; margin-top: 6px; }
.sb-out { margin-left: auto; color: var(--side-muted); }
@media (max-width: 860px) {
  .sb { position: fixed; z-index: 40; left: 0; transform: translateX(-100%); transition: transform .2s; }
  .app.menu-open .sb { transform: none; }
}"""

TOPBAR_HTML = """<header class="tb">
  <button class="tb-menu" type="button" data-open-menu aria-label="Menu"><x-icon name="menu"></x-icon></button>
  <h1 class="tb-title">{{ page.title }}</h1>
  <span class="tb-date">{{ now.weekday }}, {{ now.date|date }}</span>
  <a class="btn" href="{{ links.site }}"><x-icon name="external"></x-icon> View site</a>
</header>"""

TOPBAR_CSS = """.tb { position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 12px; height: 60px; padding: 0 24px;
  background: rgba(255,255,255,.85); backdrop-filter: blur(8px); border-bottom: 1px solid var(--line); }
.tb-title { flex: 1; min-width: 0; margin: 0; font-size: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tb-date { color: var(--muted); font-size: 13px; }
.tb-menu { display: none; border: 0; background: none; padding: 6px; border-radius: 8px; cursor: pointer; color: var(--text); }
@media (max-width: 860px) { .tb { padding: 0 12px; } .tb-menu { display: inline-flex; } .tb-date { display: none; } }"""

STATS_HTML = """<!-- One card per form: today, this week, unread. Numbers come from {{ forms }}. -->
<div class="grid">
  <x-for each="forms" as="f">
  <a class="card card-pad stat" href="/admin/d/data?form={{ f.slug }}">
    <span class="stat-name">{{ f.name }}</span>
    <span class="stat-num">{{ f.total|number }}</span>
    <span class="stat-meta">{{ f.today }} today · {{ f.week }} this week<x-if test="f.unread > 0"> · <b>{{ f.unread }} unread</b></x-if></span>
  </a>
  </x-for>
</div>"""

STATS_CSS = """.stat { display: flex; flex-direction: column; gap: 2px; text-decoration: none; border-top: 3px solid var(--accent); }
.stat:hover { border-color: var(--accent-line); border-top-color: var(--accent); }
.stat-name { font-size: 13px; color: var(--muted); font-weight: 500; }
.stat-num { font-size: 28px; font-weight: 700; letter-spacing: -.02em; }
.stat-meta { font-size: 12px; color: var(--muted); }
.stat-meta b { color: var(--accent-dark); }"""

TABLE_HTML = """<!-- The data table's code. Put it on a page once, then any number of tables:
  <div data-table data-form="FORM-ID" data-columns="field1,field2,created_at" data-limit="25" data-search="field1"></div>
  data-columns: which fields (default: the first 4). data-search: a text field to search in.
  data-where: filters as JSON, like {"status": "Pending"}. Click a row: its entry opens. -->"""

TABLE_CSS = """.dt { overflow: hidden; }
.dt-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--line); }
.dt-bar h2 { flex: 1; }
.dt-bar .input { width: 220px; padding: 7px 10px; font-size: 14px; }
.dt-scroll { overflow-x: auto; }
.dt table { width: 100%; border-collapse: collapse; font-size: 14px; }
.dt th { text-align: left; font-size: 12px; font-weight: 600; color: var(--muted); padding: 10px 14px; background: #fafaf9; white-space: nowrap; }
.dt td { padding: 10px 14px; border-top: 1px solid #f5f5f4; max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dt tbody tr { cursor: pointer; }
.dt tbody tr:hover { background: var(--accent-soft); }
.dt-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 14px; border-top: 1px solid var(--line); font-size: 13px; color: var(--muted); }"""

TABLE_JS = """// Data tables: every <div data-table data-form="…"> on the page. Reads at most 100 entries at a time
// (the server's limit), a page at a time.
(() => {
  const forms = Object.fromEntries((admin.data.forms || []).map((f) => [f.slug, f]));
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const show = (v, type) => {
    if (v === null || v === undefined || v === "") return '<span class="muted">—</span>';
    if (type === "datetime" || (typeof v === "string" && /^\\d{4}-\\d\\d-\\d\\dT/.test(v))) return esc(new Date(v).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }));
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (Array.isArray(v)) return esc(v.join(", "));
    if (typeof v === "object") return esc(JSON.stringify(v));
    return esc(v);
  };
  document.querySelectorAll("[data-table]").forEach((box) => {
    const slug = box.dataset.form, form = forms[slug];
    if (!form) { box.innerHTML = `<div class="card empty">No form “${esc(slug)}”.</div>`; return; }
    const types = Object.fromEntries(form.fields.map((f) => [f.key, f.type]));
    const labels = { ...Object.fromEntries(form.fields.map((f) => [f.key, f.label])), created_at: "Received", updated_at: "Changed", id: "#" };
    const cols = (box.dataset.columns || form.fields.slice(0, 4).map((f) => f.key).join(",")).split(",").map((c) => c.trim()).filter(Boolean);
    const limit = Math.min(100, +box.dataset.limit || 25), searchKey = box.dataset.search || "";
    let where = {}; try { where = JSON.parse(box.dataset.where || "{}"); } catch {}
    let offset = 0, q = "", total = 0, timer;
    box.classList.add("card", "dt");
    box.innerHTML = `<div class="dt-bar"><h2>${esc(box.dataset.title || form.name)}</h2>
      ${searchKey ? `<input class="input" type="search" placeholder="Search ${esc(labels[searchKey] || searchKey)}" data-q>` : ""}
      ${box.hasAttribute("data-new") ? `<a class="btn btn-primary" href="/admin/d/entry?form=${esc(slug)}">+ New</a>` : ""}</div>
      <div class="dt-scroll"><table><thead><tr>${cols.map((c) => `<th>${esc(labels[c] || c)}</th>`).join("")}</tr></thead><tbody data-rows></tbody></table></div>
      <div class="dt-foot"><span data-info>Loading…</span><span><button class="btn" data-prev>Previous</button> <button class="btn" data-next>Next</button></span></div>`;
    const rows = box.querySelector("[data-rows]"), info = box.querySelector("[data-info]");
    const prev = box.querySelector("[data-prev]"), next = box.querySelector("[data-next]");
    const load = async () => {
      const w = { ...where };
      if (q && searchKey) w[searchKey + "__icontains"] = q;
      info.textContent = "Loading…";
      try {
        const [list, n] = await Promise.all([admin.find(slug, { where: w, limit, offset }), admin.count(slug, w)]);
        total = n;
        rows.innerHTML = list.length ? list.map((r) => `<tr data-id="${r.id}">${cols.map((c) => `<td>${show(r[c], types[c])}</td>`).join("")}</tr>`).join("")
          : `<tr><td colspan="${cols.length}" class="empty">Nothing here yet.</td></tr>`;
        info.textContent = total ? `${offset + 1}–${offset + list.length} of ${total.toLocaleString()}` : "0 entries";
        prev.disabled = offset === 0; next.disabled = offset + limit >= total;
      } catch (e) { info.textContent = e.message; }
    };
    rows.addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) admin.go(`/admin/d/entry?form=${encodeURIComponent(slug)}&id=${tr.dataset.id}`); });
    prev.addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
    next.addEventListener("click", () => { offset += limit; load(); });
    const input = box.querySelector("[data-q]");
    if (input) input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { q = input.value.trim(); offset = 0; load(); }, 300); });
    load();
  });
})();"""

ENTRY_HTML = """<!-- The entry editor's code. Put on a page: <div data-entry-editor></div>.
  It edits /admin/d/entry?form=FORM-ID&id=ENTRY-ID, or adds a new entry without &id. -->"""

ENTRY_CSS = """.ee { max-width: 760px; }
.ee-fields { display: grid; gap: 16px; padding: 18px; }
.ee-actions { display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 18px; border-top: 1px solid var(--line); }
.ee-actions .spacer { flex: 1; }
.ee-checks { display: flex; flex-wrap: wrap; gap: 6px 14px; font-weight: 400; }
.ee-error { color: #b91c1c; font-size: 14px; padding: 0 18px; }"""

ENTRY_JS = """// One entry: read with admin.get, saved with admin.update / admin.create (checked by the server like
// the built-in form), deleted with admin.delete after a second click.
(() => {
  const box = document.querySelector("[data-entry-editor]");
  if (!box) return;
  const slug = admin.query.form, id = +admin.query.id || null;
  const form = (admin.data.forms || []).find((f) => f.slug === slug);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  if (!form) { box.innerHTML = '<div class="card empty">Pick a form first.</div>'; return; }
  const back = `/admin/d/data?form=${encodeURIComponent(slug)}`;
  const inputFor = (f, v) => {
    const name = `name="${esc(f.key)}"`;
    if (f.type === "textarea") return `<textarea class="input" rows="4" ${name}>${esc(v)}</textarea>`;
    if (f.type === "checkbox" || f.type === "boolean") return `<input type="checkbox" ${name} ${v ? "checked" : ""}>`;
    const opts = f.options || [];
    if ((f.type === "select" || f.type === "radio") && opts.length)
      return `<select class="input" ${name}><option value=""></option>${opts.map((o) => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    if (f.type === "checkboxes" && opts.length) {
      const on = Array.isArray(v) ? v : [];
      return `<span class="ee-checks">${opts.map((o) => `<label><input type="checkbox" data-multi="${esc(f.key)}" value="${esc(o)}" ${on.includes(o) ? "checked" : ""}> ${esc(o)}</label>`).join("")}</span>`;
    }
    if (["image", "file", "link", "links", "richtext"].includes(f.type))
      return `<span class="muted">${esc(Array.isArray(v) ? v.length + " item(s)" : (v ?? "—"))} · change it in the built-in admin</span>`;
    const t = { number: "number", email: "email", date: "date", url: "url", phone: "tel" }[f.type] || "text";
    return `<input class="input" type="${t}" ${name} value="${esc(v)}">`;
  };
  const draw = (entry) => {
    box.classList.add("card", "ee");
    box.innerHTML = `<div class="ee-fields">${form.fields.map((f) => `<label class="field"><span>${esc(f.label)}</span>${inputFor(f, entry[f.key])}</label>`).join("")}</div>
      <p class="ee-error" data-error></p>
      <div class="ee-actions"><button class="btn btn-primary" data-save>${id ? "Save" : "Add"}</button><a class="btn" href="${back}">Back</a>
      <span class="spacer"></span>${id ? '<button class="btn btn-danger" data-delete>Delete</button>' : ""}</div>`;
    const err = box.querySelector("[data-error]");
    box.querySelector("[data-save]").addEventListener("click", async (e) => {
      const values = {};
      form.fields.forEach((f) => {
        const multi = box.querySelectorAll(`[data-multi="${f.key}"]`);
        if (multi.length) { values[f.key] = [...multi].filter((x) => x.checked).map((x) => x.value); return; }
        const el = box.querySelector(`[name="${f.key}"]`);
        if (el) values[f.key] = el.type === "checkbox" ? el.checked : el.type === "number" && el.value !== "" ? +el.value : el.value;
      });
      e.target.disabled = true; err.textContent = "";
      try {
        const saved = id ? await admin.update(slug, id, values) : await admin.create(slug, values);
        admin.toast(id ? "Saved." : "Added.");
        if (!id && saved && saved.id) admin.go(`/admin/d/entry?form=${encodeURIComponent(slug)}&id=${saved.id}`);
      } catch (x) { err.textContent = x.message; }
      e.target.disabled = false;
    });
    const del = box.querySelector("[data-delete]");
    if (del) del.addEventListener("click", async () => {
      if (!del.dataset.sure) { del.dataset.sure = "1"; del.textContent = "Click again to delete"; return; }
      try { await admin.delete(slug, [id]); admin.toast("Deleted."); admin.go(back); } catch (x) { err.textContent = x.message; }
    });
  };
  if (!id) { draw({}); return; }
  admin.get(slug, id).then((e) => (e ? draw(e) : (box.innerHTML = '<div class="card empty">This entry no longer exists.</div>')),
    (e) => (box.innerHTML = `<div class="card empty">${esc(e.message)}</div>`));
})();"""

HOME_HTML = """<div class="head">
  <div>
    <h1 class="title">{{ now.greeting }}, {{ user.first_name }}</h1>
    <p class="subtitle">Here's how {{ site.name }} is doing.</p>
  </div>
  <a class="btn" href="/admin/d/data"><x-icon name="data"></x-icon> All data</a>
</div>

<!-- What the "dashboard-home" algorithm decided needs attention ({{ data }} is what it returned). -->
<x-if test="data.attention">
<section class="card card-pad attention">
  <h2><x-icon name="bell"></x-icon> Needs your attention</h2>
  <ul>
    <x-for each="data.attention" as="a">
    <li><a href="{{ a.url }}">{{ a.text }}</a></li>
    </x-for>
  </ul>
</section>
</x-if>

<x-component name="stat-cards"></x-component>

<x-component name="data-table"></x-component>
<div class="latest">
  <x-for each="forms" as="f"><x-if test="loop.index <= 2">
  <div data-table data-form="{{ f.slug }}" data-limit="5" data-title="Latest: {{ f.name }}"></div>
  </x-if></x-for>
</div>"""

HOME_CSS = """.attention { margin-bottom: 16px; border-left: 4px solid var(--accent); }
.attention h2 { display: flex; align-items: center; gap: 8px; }
.attention ul { margin: 8px 0 0; padding-left: 20px; }
.attention a { color: var(--accent-dark); font-weight: 500; }
.latest { display: grid; gap: 16px; margin-top: 16px; }
@media (min-width: 1000px) { .latest { grid-template-columns: 1fr 1fr; } }"""

DATA_HTML = """<x-component name="data-table"></x-component>
<x-if test="query.form">
  <div data-table data-form="{{ query.form }}" data-limit="25" data-new></div>
<x-else>
  <div class="head"><div><h1 class="title">Data</h1><p class="subtitle">Everything your forms collected.</p></div></div>
  <div class="grid">
    <x-for each="forms" as="f">
    <a class="card card-pad" href="?form={{ f.slug }}" style="text-decoration:none">
      <h2>{{ f.name }}</h2>
      <p class="muted" style="margin:4px 0 0;font-size:13px">{{ f.total|number }} entries<x-if test="f.unread > 0"> · {{ f.unread }} unread</x-if></p>
    </a>
    </x-for>
  </div>
</x-if>"""

ENTRY_PAGE_HTML = """<x-component name="entry-editor"></x-component>
<div class="head"><div>
  <h1 class="title"><x-if test="query.id">Entry #{{ query.id }}<x-else>New entry</x-if></h1>
  <p class="subtitle"><a href="/admin/d/data?form={{ query.form }}">Back to the list</a></p>
</div></div>
<div data-entry-editor></div>"""

HOME_ALGORITHM_CODE = '''# Runs on the server before your dashboard's home page is shown.
# Whatever you put in `result` is {{ data }} on the page. Here: what needs attention today.
import datetime

today = datetime.date.today().isoformat()
attention = []
for f in data.forms():
    new = data[f["id"]].count(created_at__gte=today)
    if new:
        attention.append({"text": f"{new} new in {f['name']} today", "url": "/admin/d/data?form=" + f["id"]})
result = {"attention": attention[:6]}
'''


def install(request):
    """Adds the starter parts that are missing, as drafts. Returns what it added."""
    from .models import Algorithm, DashComponent, DashPage, MediaFile, SiteSettings

    cfg = SiteSettings.load()
    t = _theme(cfg)
    brand = escape(t["brand"]) if t["brand"] else "{{ site.name }}"
    css = LAYOUT_CSS
    for k, v in t.items():
        css = css.replace("{" + k + "}", str(v))
    logo = MediaFile.objects.filter(pk=(cfg.admin_theme or {}).get("logo") or 0).first()
    logo_html = (f'<img class="sb-logo-img" src="{escape(logo.url)}" alt="">' if logo is not None and logo.is_image
                 else '<span class="sb-logo">{{ site.name|initials }}</span>')
    sidebar = SIDEBAR_HTML.replace("{logo}", logo_html).replace("{brand}", brand).replace("{subtitle}", escape(t["subtitle"]))
    sidebar = sidebar.replace("{menu}", _menu_html(cfg) or SIDEBAR_AUTO)
    parts = {
        "layout": ("Layout", LAYOUT_HTML, css, LAYOUT_JS),
        "sidebar": ("Sidebar", sidebar, SIDEBAR_CSS, ""),
        "topbar": ("Top bar", TOPBAR_HTML, TOPBAR_CSS, ""),
        "stat-cards": ("Stat cards", STATS_HTML, STATS_CSS, ""),
        "data-table": ("Data table", TABLE_HTML, TABLE_CSS, TABLE_JS),
        "entry-editor": ("Entry editor", ENTRY_HTML, ENTRY_CSS, ENTRY_JS),
    }
    made = []
    for slug, (name, html, c, js) in parts.items():
        if not DashComponent.objects.filter(slug=slug).exists():
            DashComponent.objects.create(name=name, slug=slug, draft_html=html, draft_css=c, draft_js=js)
            made.append(f"the {name.lower()} component")
    algo = Algorithm.objects.filter(slug=HOME_ALGORITHM).first()
    if algo is None and not DashPage.all_objects.filter(path="/").exists():
        algo = Algorithm.objects.create(name="Dashboard home", slug=HOME_ALGORITHM, code=HOME_ALGORITHM_CODE,
                                        login_required=True)
        made.append("the “Dashboard home” algorithm")
    pages = {
        "/": ("Home", HOME_HTML, HOME_CSS, "home", True, algo),
        "/data": ("Data", DATA_HTML, "", "data", False, None),
        "/entry": ("Entry", ENTRY_PAGE_HTML, "", "file-text", False, None),
    }
    for path, (title, html, c, icon, in_menu, a) in pages.items():
        if not DashPage.all_objects.filter(path=path).exists():
            DashPage.objects.create(title=title, path=path, draft_html=html, draft_css=c, icon=icon, in_menu=in_menu,
                                    algorithm=a, is_published=True)
            made.append(f"the page {path}")
    return made


def publish_all(user_email=""):
    """For seeds: publish every dashboard page and component that was never published."""
    from .models import DashComponent, DashPage

    for obj in list(DashComponent.objects.filter(published_at__isnull=True)) + list(DashPage.objects.filter(published_at__isnull=True)):
        obj.publish(user_email)

"""Dashboard builder examples on the local test sites (from seed_test_sites): each gets its own
dashboard, as code: the starter code (layout, sidebar, top bar, data table…) in its own colours and
menu, plus pages of its own that use the data bridge. Then the own dashboard is switched on.

Local only. Safe to run again: it rewrites its own pages (by address) and the starter components."""
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django_tenants.utils import schema_context

SHARED_CSS = r"""
:root{--line:#e7e5e4;--muted:#78716c}
body{padding:2px;font-family:var(--font)}
h1{font-size:20px;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 16px;font-size:14px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:16px}
input,select,textarea,button{font:inherit}
input,select{padding:8px 10px;border:1px solid #d6d3d1;border-radius:10px;background:#fff}
button{cursor:pointer;border:0;border-radius:10px;padding:8px 12px;font-weight:600;background:var(--accent);color:#fff}
button.ghost{background:#fff;color:#44403c;border:1px solid var(--line)}
button:disabled{opacity:.5;cursor:default}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px}
.muted{color:var(--muted);font-size:13px}
.err{color:#b91c1c;font-size:14px}
.pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;font-weight:600;background:var(--accent-50);color:var(--accent-700)}
"""

BOARD_HTML = r"""
<h1>Shipments board</h1>
<p class="sub">Every shipment by status. Move one along with its button; each move is kept in History.</p>
<div class="bar">
  <input id="q" placeholder="Search tracking code or receiver" aria-label="Search">
  <button class="ghost" id="refresh">Refresh</button>
  <span class="muted" id="note"></span>
</div>
<div class="board" id="board"></div>
"""
BOARD_CSS = SHARED_CSS + r"""
.board{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
.col{background:#f5f5f4;border-radius:14px;padding:10px;min-height:120px}
.col h2{display:flex;justify-content:space-between;font-size:13px;margin:2px 4px 10px;text-transform:uppercase;letter-spacing:.04em;color:#57534e}
.ship{background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px;margin-bottom:8px}
.ship b{font-family:ui-monospace,monospace;font-size:13px}
.ship .route{font-size:13px;margin:4px 0}
.ship button{margin-top:6px;padding:5px 9px;font-size:12px}
.more{font-size:12px;color:var(--muted);text-align:center;padding:4px}
"""
BOARD_JS = r"""
const STATUSES = ["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Returned"];
const NEXT = {"Picked up": "In transit", "In transit": "At hub", "At hub": "Out for delivery", "Out for delivery": "Delivered"};
const PER_COLUMN = 20;  // the bridge gives at most 100 a call; a board needs far fewer
const board = document.getElementById("board"), note = document.getElementById("note"), q = document.getElementById("q");
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };

async function column(status, col) {
  const where = { status };
  const term = q.value.trim();
  if (term) where[/^gt\d/i.test(term) ? "tracking_code__icontains" : "receiver__icontains"] = term;
  const [total, rows] = await Promise.all([admin.count("shipments", where), admin.find("shipments", { where, order: "-updated", limit: PER_COLUMN })]);
  col.textContent = "";
  const h = el("h2"); h.append(el("span", "", status), el("span", "pill", String(total)));
  col.append(h);
  for (const s of rows) {
    const card = el("div", "ship");
    card.append(el("b", "", s.tracking_code), el("div", "route", `${s.from} → ${s.to}`), el("div", "muted", `${s.receiver} · ${s.updated || ""}`));
    if (NEXT[status]) {
      const b = el("button", "", `Move to ${NEXT[status]}`);
      b.onclick = async () => {
        b.disabled = true;
        try {
          await admin.update("shipments", s.id, { status: NEXT[status], updated: new Date().toISOString().slice(0, 10) });
          admin.toast(`${s.tracking_code}: ${NEXT[status]}`);
          await load();
        } catch (e) { b.disabled = false; admin.toast(e.message, "error"); }
      };
      card.append(b);
    }
    col.append(card);
  }
  if (total > rows.length) col.append(el("div", "more", `+ ${total - rows.length} more: search to find one`));
}

async function load() {
  note.textContent = "Loading…";
  const cols = STATUSES.map((s) => { const c = el("div", "col"); c.append(el("div", "muted", s)); return c; });
  board.replaceChildren(...cols);
  try {
    for (let i = 0; i < STATUSES.length; i += 3)  // a few at a time, never all at once
      await Promise.all(STATUSES.slice(i, i + 3).map((s, j) => column(s, cols[i + j])));
    note.textContent = `Updated ${new Date().toLocaleTimeString()}`;
  } catch (e) { note.textContent = ""; board.replaceChildren(el("p", "err", e.message)); }
}
let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 400); });
document.getElementById("refresh").onclick = load;
load();
"""

REPORT_HTML = r"""
<h1>Status report</h1>
<p class="sub">Counted on the server by the <code>shipment-report</code> algorithm (signed-in only), so nothing big comes to your browser.</p>
<div class="card"><div id="bars" class="muted">Loading…</div></div>
<p class="muted" id="when"></p>
"""
REPORT_CSS = SHARED_CSS + r"""
.row{display:grid;grid-template-columns:140px 1fr 60px;gap:10px;align-items:center;margin:8px 0;font-size:14px}
.track{background:#f5f5f4;border-radius:999px;height:12px;overflow:hidden}
.fill{background:var(--accent);height:100%;border-radius:999px}
.n{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
"""
REPORT_JS = r"""
const bars = document.getElementById("bars");
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
admin.run("shipment-report").then((r) => {
  const counts = r && (r.counts || r);
  const entries = Object.entries(counts || {}).filter(([, n]) => typeof n === "number");
  const top = Math.max(1, ...entries.map(([, n]) => n));
  bars.replaceChildren(...entries.map(([k, n]) => {
    const row = el("div", "row"), track = el("div", "track"), fill = el("div", "fill");
    fill.style.width = `${Math.round((100 * n) / top)}%`; track.append(fill);
    row.append(el("span", "", k), track, el("span", "n", n.toLocaleString()));
    return row;
  }));
  document.getElementById("when").textContent = `As of ${new Date().toLocaleString()}`;
}).catch((e) => { bars.className = "err"; bars.textContent = e.message; });
"""

APPOINTMENTS_HTML = r"""
<h1>Appointments</h1>
<p class="sub">Who is coming on a day, with a note for the team.</p>
<div class="bar"><input type="date" id="day" aria-label="Day"><button class="ghost" id="today">Today</button><span class="muted" id="sum"></span></div>
<div id="list" class="list"></div>
"""
APPOINTMENTS_CSS = SHARED_CSS + r"""
.list{display:grid;gap:10px}
.appt{display:grid;grid-template-columns:110px 1fr;gap:12px}
.appt .time{font-weight:700;color:var(--accent-700)}
.appt textarea{width:100%;min-height:52px;margin-top:8px;padding:8px;border:1px solid #d6d3d1;border-radius:10px}
.appt .actions{display:flex;gap:8px;align-items:center;margin-top:6px}
@media(max-width:560px){.appt{grid-template-columns:1fr}}
"""
APPOINTMENTS_JS = r"""
const day = document.getElementById("day"), list = document.getElementById("list"), sum = document.getElementById("sum");
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const ORDER = { Morning: 0, Afternoon: 1, Evening: 2 };
const iso = (d) => d.toISOString().slice(0, 10);
day.value = iso(new Date());
async function load() {
  list.replaceChildren(el("p", "muted", "Loading…"));
  try {
    const rows = await admin.find("appointments", { where: { preferred_date: day.value }, limit: 100 });
    rows.sort((a, b) => (ORDER[a.time] ?? 9) - (ORDER[b.time] ?? 9));
    sum.textContent = `${rows.length} appointment${rows.length === 1 ? "" : "s"}` + (rows.length === 100 ? " (first 100)" : "");
    if (!rows.length) { list.replaceChildren(el("p", "muted", "Nobody booked for this day.")); return; }
    list.replaceChildren(...rows.map((a) => {
      const card = el("div", "card appt"), left = el("div"), right = el("div");
      left.append(el("div", "time", a.time || "Any time"), el("div", "muted", a.reason || ""));
      const name = el("div"); name.append(el("b", "", a.name), document.createTextNode(" "));
      if (a.first_visit) name.append(el("span", "pill", "First visit"));
      const notes = el("textarea"); notes.value = a.notes || ""; notes.setAttribute("aria-label", `Note for ${a.name}`);
      const save = el("button", "ghost", "Save note"), msg = el("span", "muted");
      save.onclick = async () => {
        save.disabled = true;
        try { await admin.update("appointments", a.id, { notes: notes.value }); msg.textContent = "Saved"; }
        catch (e) { msg.className = "err"; msg.textContent = e.message; }
        save.disabled = false;
      };
      const actions = el("div", "actions"); actions.append(save, msg);
      right.append(name, el("div", "muted", `${a.phone || ""} ${a.email ? "· " + a.email : ""}`), notes, actions);
      card.append(left, right);
      return card;
    }));
  } catch (e) { list.replaceChildren(el("p", "err", e.message)); }
}
day.addEventListener("change", load);
document.getElementById("today").onclick = () => { day.value = iso(new Date()); load(); };
load();
"""

DESK_HTML = r"""
<h1>News desk</h1>
<p class="sub">Articles per topic, and what is marked Breaking right now.</p>
<div class="grid" id="topics"></div>
<h2 class="h2">Breaking</h2>
<div id="breaking" class="list"></div>
"""
DESK_CSS = SHARED_CSS + r"""
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.grid .card b{display:block;font-size:24px}
.h2{font-size:16px;margin:24px 0 8px}
.list{display:grid;gap:8px}
.list .card{display:flex;justify-content:space-between;gap:12px;align-items:center}
"""
DESK_JS = r"""
const TOPICS = ["Startups", "Policy", "Gadgets", "Internet", "Fintech"];
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const topics = document.getElementById("topics"), breaking = document.getElementById("breaking");
async function load() {
  try {
    const counts = await Promise.all(TOPICS.map((t) => admin.count("articles", { topic: t })));  // 5 calls at once at most
    topics.replaceChildren(...TOPICS.map((t, i) => { const c = el("div", "card"); c.append(el("b", "", counts[i].toLocaleString()), el("span", "muted", t)); return c; }));
    const rows = await admin.find("articles", { where: { breaking: true }, order: "-published_on", limit: 20 });
    if (!rows.length) { breaking.replaceChildren(el("p", "muted", "Nothing is marked Breaking.")); return; }
    breaking.replaceChildren(...rows.map((a) => {
      const c = el("div", "card"), left = el("div");
      left.append(el("b", "", a.title), el("div", "muted", `${a.topic} · ${a.published_on || ""}`));
      const b = el("button", "ghost", "Not breaking");
      b.onclick = async () => { b.disabled = true; try { await admin.update("articles", a.id, { breaking: false }); admin.toast("Updated"); load(); } catch (e) { b.disabled = false; admin.toast(e.message, "error"); } };
      c.append(left, b);
      return c;
    }));
  } catch (e) { topics.replaceChildren(el("p", "err", e.message)); }
}
load();
"""

ORDERS_HTML = r"""
<h1>Good morning</h1>
<p class="sub" id="date"></p>
<div class="stats" id="stats"></div>
<h2 class="h2">Pick-ups and deliveries today</h2>
<div id="list" class="list"><p class="muted">Loading…</p></div>
"""
ORDERS_CSS = SHARED_CSS + r"""
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}
.stats .card b{display:block;font-size:26px}
.h2{font-size:16px;margin:24px 0 8px}
.list{display:grid;gap:8px}
.order{display:grid;grid-template-columns:1fr auto;gap:8px}
.order pre{white-space:pre-wrap;font:inherit;margin:6px 0 0;color:#44403c}
"""
ORDERS_JS = r"""
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const today = new Date().toISOString().slice(0, 10);
document.getElementById("date").textContent = new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
async function load() {
  try {
    const [todayN, delivery, week] = await Promise.all([
      admin.count("orders", { pick_up_date: today }),
      admin.count("orders", { pick_up_date: today, delivery: true }),
      admin.count("orders", { created_at__gte: new Date(Date.now() - 7 * 864e5).toISOString() }),
    ]);
    const stat = (n, label) => { const c = el("div", "card"); c.append(el("b", "", n.toLocaleString()), el("span", "muted", label)); return c; };
    document.getElementById("stats").replaceChildren(stat(todayN, "orders today"), stat(delivery, "to deliver today"), stat(week, "new this week"));
    const rows = await admin.find("orders", { where: { pick_up_date: today }, order: "name", limit: 50 });
    const list = document.getElementById("list");
    if (!rows.length) { list.replaceChildren(el("p", "muted", "No orders for today yet.")); return; }
    list.replaceChildren(...rows.map((o) => {
      const c = el("div", "card order"), left = el("div");
      left.append(el("b", "", o.name), el("div", "muted", o.delivery ? `Delivery · ${o.address || "no address"}` : "Pick-up"), el("pre", "", o.items || ""));
      c.append(left, el("span", "pill", o.phone || ""));
      return c;
    }));
  } catch (e) { document.getElementById("list").replaceChildren(el("p", "err", e.message)); }
}
load();
"""

DESIGNS = {
    "gati_logistics": {
        "screens": [
            {"slug": "shipments-board", "title": "Shipments board", "icon": "board", "layout": "wide",
             "html": BOARD_HTML, "css": BOARD_CSS, "js": BOARD_JS},
            {"slug": "status-report", "title": "Status report", "icon": "chart", "layout": "contained",
             "html": REPORT_HTML, "css": REPORT_CSS, "js": REPORT_JS},
        ],
        "menu": {"items": [
            {"type": "screen", "key": "dashboard", "label": "Home", "icon": "home"},
            {"type": "heading", "label": "Operations", "collapsible": True},
            {"type": "admin", "slug": "shipments-board", "label": "Board", "icon": "board"},
            {"type": "form", "slug": "shipments", "label": "Shipments", "icon": "truck", "badge": "today"},
            {"type": "form", "slug": "enquiries", "label": "Enquiries", "icon": "inbox", "badge": "unread"},
            {"type": "form", "slug": "job-applications", "label": "Job applications", "icon": "briefcase", "badge": "unread"},
            {"type": "form", "slug": "locations", "label": "Branches", "icon": "map-pin"},
            {"type": "admin", "slug": "status-report", "icon": "chart"},
            {"type": "heading", "label": "Content", "collapsible": True},
            {"type": "screen", "key": "data", "label": "All data"}, {"type": "forms"},
            {"type": "screen", "key": "history"},
            {"type": "heading", "label": "Website", "collapsible": True},
            *[{"type": "screen", "key": k} for k in ("pages", "components", "forms", "algorithms", "files", "seo", "ai")],
            {"type": "heading", "label": "Dashboard builder", "collapsible": True},
            *[{"type": "screen", "key": k} for k in ("screens", "menu", "look", "home")],
            {"type": "link", "url": "/track", "label": "Public tracking page", "icon": "qr", "new_tab": True},
        ], "topbar": [
            {"type": "form", "slug": "shipments", "label": "New shipment"},
            {"type": "admin", "slug": "shipments-board"},
        ]},
        "theme": {"name": "Gati Ops", "subtitle": "Operations", "accent": "#0f766e", "sidebar": "dark", "active": "accent",
                  "background": "slate", "font": "system", "radius": "normal", "density": "compact", "login": True, "css": ""},
    },
    "lalitpur_dental": {
        "screens": [{"slug": "appointments-day", "title": "Appointments", "icon": "calendar", "layout": "contained",
                     "html": APPOINTMENTS_HTML, "css": APPOINTMENTS_CSS, "js": APPOINTMENTS_JS}],
        "menu": {"items": [
            {"type": "screen", "key": "dashboard", "icon": "home"},
            {"type": "admin", "slug": "appointments-day", "icon": "calendar"},
            {"type": "form", "slug": "appointments", "label": "All appointments", "icon": "clipboard", "badge": "unread"},
            {"type": "form", "slug": "contact", "label": "Messages", "icon": "mail", "badge": "unread"},
            {"type": "heading", "label": "Clinic", "collapsible": True},
            {"type": "form", "slug": "treatments", "icon": "tooth"},
            {"type": "form", "slug": "doctors", "icon": "users"},
            {"type": "heading", "label": "Website", "collapsible": True},
            *[{"type": "screen", "key": k} for k in ("pages", "components", "forms", "files", "seo")],
            {"type": "heading", "label": "Settings", "collapsible": True},
            *[{"type": "screen", "key": k} for k in ("builder", "history", "account")],
        ], "topbar": [{"type": "form", "slug": "appointments", "label": "Book"}]},
        "theme": {"name": "Lalitpur Dental", "subtitle": "Front desk", "accent": "sky", "sidebar": "tinted", "active": "soft",
                  "background": "white", "font": "rounded", "radius": "round", "density": "normal", "login": True, "css": ""},
    },
    "himal_tech_news": {
        "screens": [{"slug": "news-desk", "title": "News desk", "icon": "megaphone", "layout": "contained",
                     "html": DESK_HTML, "css": DESK_CSS, "js": DESK_JS}],
        "theme": {"name": "Himal Tech News", "subtitle": "Newsroom", "accent": "red", "sidebar": "brand", "active": "dark",
                  "background": "stone", "font": "serif", "radius": "sharp", "density": "normal", "login": True,
                  "css": ".card{box-shadow:none}"},
    },
    "kathmandu_bakery": {
        "screens": [{"slug": "today", "title": "Today at the bakery", "icon": "coffee", "layout": "contained",
                     "html": ORDERS_HTML, "css": ORDERS_CSS, "js": ORDERS_JS}],
        "home": "today",
        "theme": {"accent": "amber", "sidebar": "light", "active": "soft", "background": "cream", "font": "humanist",
                  "radius": "round", "density": "normal", "login": True, "css": ""},
    },
}


class Command(BaseCommand):
    help = "Local only: own dashboards (pages, components, colours, menus) on the seed_test_sites sites."

    def handle(self, **o):
        import os

        if not settings.DEBUG or os.environ.get("APP_ENV", "local") != "local":
            raise CommandError("seed_admin_designs runs only on a local machine (DEBUG on, APP_ENV=local).")
        from django.test import RequestFactory

        from apps.sitebuilder import dash_starter
        from apps.sitebuilder.history import acting_as
        from apps.sitebuilder.models import DashComponent, DashPage, MediaFile, SiteSettings
        from apps.tenants.models import Tenant

        for schema, d in DESIGNS.items():
            tenant = Tenant.objects.filter(schema_name=schema).first()
            if tenant is None:
                self.stdout.write(f"  {schema}: not found (run seed_test_sites first)")
                continue
            with schema_context(schema), acting_as("setup: seed_admin_designs"):
                cfg = SiteSettings.load()
                theme = dict(d.get("theme") or {})
                logo = MediaFile.objects.filter(ext=".png").order_by("pk")[1:2].first()
                if logo and schema != "kathmandu_bakery":
                    theme["logo"] = logo.pk
                cfg.admin_theme = theme
                cfg.admin_menu = {"mode": "custom", **d["menu"]} if "menu" in d else {}
                cfg.save()
                for s in d.get("screens", []):
                    path = "/" if d.get("home") == s["slug"] else f"/{s['slug']}"
                    obj = DashPage.all_objects.filter(path=path).first() or DashPage(path=path)
                    obj.title, obj.icon, obj.in_menu, obj.deleted_at = s["title"], s["icon"], path != "/", None
                    obj.draft_html, obj.draft_css, obj.draft_js = s["html"].strip(), s["css"].strip(), s["js"].strip()
                    obj.save()
                    obj.publish("seed@example.test")
                # the starter code, in this site's colours and menu (its own components are rewritten)
                DashComponent.objects.filter(slug__in=dash_starter.COMPONENT_SLUGS).delete()
                own = {"/" if d.get("home") == x["slug"] else f"/{x['slug']}" for x in d.get("screens", [])}
                DashPage.all_objects.filter(path__in=set(dash_starter.PAGE_PATHS) - own).delete()
                request = RequestFactory().get("/admin/", HTTP_HOST=tenant.domains.first().domain)
                request.tenant = tenant
                made = dash_starter.install(request)
                dash_starter.publish_all("seed@example.test")
                cfg.own_dashboard = True
                cfg.save(update_fields=["own_dashboard", "updated_at"])
                self.stdout.write(f"  {schema}: {len(d.get('screens', []))} page(s) of its own, "
                                  f"starter: {len(made)} part(s), own dashboard on")
        self.stdout.write(self.style.SUCCESS("Done. " + json.dumps({"sites": len(DESIGNS)})))

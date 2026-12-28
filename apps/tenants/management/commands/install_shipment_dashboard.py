"""A courier's own dashboard, built with the dashboard builder: create a shipment (AWB), view it,
and print its label. Brand colours and the logo are taken from the site.

    manage.py install_shipment_dashboard <schema> [--switch-on]

Adds only what is missing: the "shipments" form (private: no public submissions), the
"create-shipment" algorithm (numbers, weights and checks on the server), the "shipment-lists" and
"countries" forms every dropdown comes from, the components and the pages. Pages read their data
straight from the page (no algorithm before they show), so they open at once. Nothing that
already exists is changed. Everything stays the owner's code: they can change any of it in the
Dashboard builder."""
import re

from django.core.management.base import BaseCommand, CommandError
from django_tenants.utils import schema_context

from apps.tenants.shipment_kit import (COMBO_CSS, COMBO_HTML, COMBO_JS, COUNTRY_FIELDS, CREATE_CODE, FIELDS,
                                       LABEL_JS, LIST_FIELDS, NEW_CSS, NEW_JS, STATUSES, VIEW_JS, _opts, default_countries,
                                       default_lists, new_html)
from apps.tenants.shipment_kit import DATA_CSS, DATA_HTML, DATA_JS, ENTRY_CSS, ENTRY_HTML, ENTRY_JS

# ---------------------------------------------------------------------------------------- algorithms

# ---------------------------------------------------------------------------------------- components

LAYOUT_HTML = """{sprite}
<div class="app" data-app>
  <aside class="side">
    <a class="brand" href="/admin/" aria-label="{{ site.name }} dashboard"><span class="brand-full">{logo}</span><span class="brand-mini">{{ site.name|initials }}</span></a>
    <nav class="nav">
      <a href="/admin/" title="Dashboard"><x-icon name="dashboard"></x-icon><span>Dashboard</span></a>
      <p class="nav-h">Shipments</p>
      <a href="/admin/d/shipments" title="All shipments"><x-icon name="truck"></x-icon><span>All shipments</span><x-if test="form.shipments.today > 0"><b class="pill">{{ form.shipments.today }}</b></x-if></a>
      <a href="/admin/d/shipments/new" title="Create shipment"><x-icon name="plus"></x-icon><span>Create shipment</span></a>
      <a href="/admin/d/data?form=shipment-lists" title="The shipment form's dropdowns"><x-icon name="list"></x-icon><span>Shipment lists</span></a>
      <a href="/admin/d/data?form=countries" title="Countries and phone codes"><x-icon name="globe"></x-icon><span>Countries</span></a>
      <p class="nav-h">Website</p>
      <x-for each="forms" as="f"><x-if test="f.slug != 'shipments'"><x-if test="f.slug != 'shipment-lists'"><x-if test="f.slug != 'countries'"><a href="/admin/d/data?form={{ f.slug }}" title="{{ f.name }}"><x-icon name="inbox"></x-icon><span>{{ f.name }}</span><x-if test="f.unread > 0"><b class="pill pill-soft">{{ f.unread|number }}</b></x-if></a></x-if></x-if></x-if></x-for>
      <a href="{{ links.site }}" target="_blank" title="Visit website"><x-icon name="external"></x-icon><span>Visit website</span></a>
    </nav>
    <div class="side-foot">
      <x-if test="links.website_builder"><a href="{{ links.website_builder }}" title="Website builder"><x-icon name="layout"></x-icon><span>Website builder</span></a>
      <a href="{{ links.dashboard_builder }}" title="Dashboard builder"><x-icon name="components"></x-icon><span>Dashboard builder</span></a></x-if>
      <div class="me"><span class="avatar">{{ user.name|initials }}</span><span class="me-text"><b>{{ user.name }}</b><small>{{ user.email }}</small></span>
        <a class="icon-btn" href="{{ links.sign_out }}" title="Sign out" aria-label="Sign out"><x-icon name="logout"></x-icon></a></div>
    </div>
  </aside>
  <div class="shade" data-close-menu></div>
  <div class="main">
    <header class="top">
      <button class="icon-btn menu-btn" type="button" data-menu-toggle aria-label="Show or hide the menu" title="Show or hide the menu"><x-icon name="menu"></x-icon></button>
      <h1 class="top-title">{{ page.title }}</h1>
      <div class="awb-search" data-awb-search role="search">
        <span>AWB</span><input name="q" placeholder="Search AWB no." value="{{ query.q }}" autocomplete="off" inputmode="numeric">
        <button type="button" aria-label="Search"><x-icon name="search"></x-icon></button>
      </div>
      <a class="btn btn-light" href="/admin/d/shipments/new"><x-icon name="plus"></x-icon><span>Create shipment</span></a>
    </header>
    <main class="content"><x-page></x-page></main>
    <footer class="foot">{{ site.name }} · shipments dashboard</footer>
  </div>
</div>"""

LAYOUT_CSS = """:root {
  --navy: #262262; --deep: #17143f; --red: #ed1c24; --red-dark: #c5121a; --yellow: #ffc72c;
  --bg: #f3f4f8; --card: #fff; --line: #e3e5ee; --text: #1c1b33; --muted: #6b6f85; --radius: 10px;
  --font: "Archivo", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; }
body { background: var(--bg); color: var(--text); font: 14px/1.45 var(--font); }
a { color: inherit; }
svg { flex-shrink: 0; }
.app { display: flex; min-height: 100vh; }
.side { position: sticky; top: 0; display: flex; flex-direction: column; width: 248px; height: 100vh; flex-shrink: 0;
  background: var(--deep); color: #d7d6ee; overflow-y: auto; overflow-x: hidden; transition: width .18s; }
/* the logo sits in a white strip exactly as tall as the red top bar, so the two line up */
.brand { display: flex; align-items: center; height: 58px; flex-shrink: 0; padding: 0 18px; background: #fff; text-decoration: none; box-shadow: 0 2px 10px rgba(197,18,26,.18); }
.brand-full svg { display: block; width: 150px; height: auto; }
.brand-mini { display: none; place-items: center; width: 38px; height: 38px; border-radius: 10px; background: var(--red); color: #fff; font-weight: 800; font-size: 13px; letter-spacing: .02em; }
.nav { flex: 1; padding: 12px 10px; }
.nav-h { margin: 16px 10px 6px; font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: #8d8bb5; }
.nav a, .side-foot > a { display: flex; align-items: center; gap: 10px; padding: 9px 10px; border-radius: 8px;
  text-decoration: none; font-weight: 500; color: #d7d6ee; }
.nav a svg, .side-foot svg { width: 18px; height: 18px; }
.nav a:hover, .side-foot > a:hover { background: rgba(255,255,255,.07); color: #fff; }
.nav a[aria-current="page"] { background: var(--red); color: #fff; }
.nav a span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pill { min-width: 22px; padding: 1px 7px; border-radius: 99px; background: var(--yellow); color: var(--deep); font-size: 11px; text-align: center; }
.pill-soft { background: rgba(255,255,255,.14); color: #fff; }
.side-foot { padding: 10px; border-top: 1px solid rgba(255,255,255,.08); }
.me { display: flex; align-items: center; gap: 10px; margin-top: 8px; padding: 8px 6px; }
.avatar { display: grid; place-items: center; width: 34px; height: 34px; flex-shrink: 0; border-radius: 50%; background: var(--red); color: #fff; font-weight: 700; font-size: 12px; }
.me-text { flex: 1; min-width: 0; line-height: 1.2; }
.me-text b, .me-text small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.me-text b { color: #fff; font-size: 13px; }
.me-text small { color: #8d8bb5; font-size: 11px; }
.icon-btn { display: grid; place-items: center; width: 34px; height: 34px; border: 0; border-radius: 8px; background: transparent; color: inherit; cursor: pointer; }
.icon-btn svg { width: 18px; height: 18px; }
.icon-btn:hover { background: rgba(255,255,255,.12); }
.main { display: flex; flex: 1; min-width: 0; flex-direction: column; }
.top { position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 14px; height: 58px; padding: 0 20px;
  background: var(--red); color: #fff; box-shadow: 0 2px 10px rgba(197,18,26,.25); }
.top-title { flex: 1; min-width: 0; margin: 0; font-size: 17px; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.menu-btn { margin-left: -8px; }
/* the folded sidebar (☰ on a computer): icons only, the names show on hover */
@media (min-width: 901px) {
  .app.mini .side { width: 72px; }
  .app.mini .brand { justify-content: center; padding: 0; }
  .app.mini .brand-full, .app.mini .nav-h, .app.mini .nav a span, .app.mini .side-foot > a span, .app.mini .me-text, .app.mini .pill { display: none; }
  .app.mini .brand-mini { display: grid; }
  .app.mini .nav a, .app.mini .side-foot > a { justify-content: center; padding: 10px 0; }
  .app.mini .nav-h + a { margin-top: 14px; }
  .app.mini .me { flex-direction: column; gap: 6px; }
}
.awb-search { display: flex; align-items: center; height: 36px; border-radius: 8px; background: #fff; overflow: hidden; }
.awb-search span { align-self: stretch; display: grid; place-items: center; padding: 0 10px; background: var(--deep); color: #fff; font-size: 11px; font-weight: 700; letter-spacing: .05em; }
.awb-search input { width: 200px; height: 100%; padding: 0 10px; border: 0; outline: 0; font: inherit; color: var(--text); }
.awb-search button { height: 100%; padding: 0 12px; border: 0; background: var(--yellow); color: var(--deep); cursor: pointer; }
.awb-search button svg { width: 16px; height: 16px; display: block; }
.content { flex: 1; padding: 22px; }
.foot { padding: 14px 22px; color: var(--muted); font-size: 12px; text-align: center; }
.shade { display: none; }

/* shared parts for every page */
.card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: 0 1px 2px rgba(23,20,63,.04); }
.card-pad { padding: 18px; }
.card-head { display: flex; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.card-head h2 { flex: 1; margin: 0; font-size: 15px; }
.btn { display: inline-flex; align-items: center; justify-content: center; gap: 7px; height: 36px; padding: 0 14px; border: 1px solid var(--line);
  border-radius: 8px; background: #fff; color: var(--text); font: 600 13px var(--font); text-decoration: none; cursor: pointer; white-space: nowrap; }
.btn svg { width: 16px; height: 16px; }
.btn:hover { border-color: #c9cbe0; }
.btn:disabled { opacity: .55; cursor: default; }
.btn-red { border-color: var(--red); background: var(--red); color: #fff; }
.btn-red:hover { background: var(--red-dark); border-color: var(--red-dark); }
.btn-navy { border-color: var(--navy); background: var(--navy); color: #fff; }
.btn-light { border-color: #fff; background: #fff; color: var(--red); }
.btn-sm { height: 30px; padding: 0 10px; font-size: 12px; }
.muted { color: var(--muted); }
.input, select.input, textarea.input { width: 100%; height: 36px; padding: 0 10px; border: 1px solid #d3d6e3; border-radius: 8px; background: #fff; font: inherit; color: var(--text); }
textarea.input { height: auto; padding: 8px 10px; }
select.input.input-inline { display: inline-block; width: auto; height: 30px; margin: 0 4px; }
.input:focus { outline: 2px solid rgba(38,34,98,.18); border-color: var(--navy); }
.field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; font-weight: 600; color: #474a63; }
.field i { color: var(--red); font-style: normal; }
.status { display: inline-block; padding: 2px 9px; border-radius: 99px; font-size: 11px; font-weight: 700; background: #eef0f6; color: #4a4e68; white-space: nowrap; }
.status[data-s="Booked"] { background: #fff4d1; color: #8a5d00; }
.status[data-s="Picked up"], .status[data-s="Arrived"] { background: #e6efff; color: #1d4fb8; }
.status[data-s="In transit"], .status[data-s="Departed"], .status[data-s="Out for delivery"] { background: #e9e7ff; color: var(--navy); }
.status[data-s="Delivered"] { background: #dcf5e7; color: #12714a; }
.status[data-s="On hold"], .status[data-s="Returned"], .status[data-s="Cancelled"] { background: #fde4e5; color: var(--red-dark); }
.empty { padding: 40px 18px; text-align: center; color: var(--muted); }
.error { color: var(--red-dark); font-weight: 600; }
table.grid { width: 100%; border-collapse: collapse; font-size: 13px; }
table.grid th { padding: 10px 12px; background: var(--navy); color: #fff; font-size: 12px; font-weight: 600; text-align: left; white-space: nowrap; }
table.grid td { padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
table.grid tr:hover td { background: #fafbfe; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 600; }
.scroll { overflow-x: auto; }

@media (max-width: 900px) {
  .side { position: fixed; z-index: 40; left: 0; transform: translateX(-100%); transition: transform .2s; }
  .app.open .side { transform: none; box-shadow: 0 0 40px rgba(0,0,0,.3); }
  .app.open .shade { display: block; position: fixed; inset: 0; z-index: 30; background: rgba(23,20,63,.45); }
  .top { gap: 8px; padding: 0 12px; }
  .top-title { font-size: 15px; }
  .awb-search input { width: 120px; }
  .top .btn-light span { display: none; }
  .content { padding: 12px; }
  .card-head { flex-wrap: wrap; padding: 12px 14px; }
  .card-pad { padding: 14px; }
  .input, select.input, textarea.input { font-size: 16px; } /* phones don't zoom into a field */
}
@media (max-width: 560px) {
  .awb-search span, .top .btn-light { display: none; }
  .awb-search input { width: 96px; }
  /* tables become cards: each cell shows its own heading (data-l) */
  table.cards thead { display: none; }
  table.cards, table.cards tbody, table.cards tfoot, table.cards tr, table.cards td { display: block; width: 100%; }
  table.cards tr { padding: 10px 12px; border-bottom: 1px solid var(--line); }
  table.cards td { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 4px 0; border: 0; white-space: normal; text-align: right; }
  table.cards td[data-l]::before { content: attr(data-l); flex-shrink: 0; color: var(--muted); font-size: 12px; font-weight: 600; text-align: left; }
  table.cards td .input { max-width: 60%; }
  table.cards td:empty { display: none; }
}
@media print {
  .side, .top, .foot, .shade, .no-print { display: none !important; }
  body { background: #fff; }
  .content { padding: 0; }
}"""

LAYOUT_JS = """// ☰ folds the sidebar to icons on a computer (remembered for this person) and opens it on a phone.
// Also the AWB search in the top bar. Every page opens at the top.
(() => {
  const app = document.querySelector("[data-app]");
  if (admin.prefs.side === "mini") app.classList.add("mini");
  const phone = () => window.matchMedia("(max-width: 900px)").matches;
  document.querySelector("[data-menu-toggle]")?.addEventListener("click", () => {
    if (phone()) { app.classList.toggle("open"); return; }
    const mini = app.classList.toggle("mini");
    admin.pref("side", mini ? "mini" : null);
  });
  document.querySelector("[data-close-menu]")?.addEventListener("click", () => app.classList.remove("open"));
  window.scrollTo(0, 0);
  // (a sealed frame can't submit forms: Enter and the button do the search)
  const box = document.querySelector("[data-awb-search]");
  if (box) {
    const input = box.querySelector("input");
    const search = () => { const q = input.value.trim(); admin.go("/admin/d/shipments" + (q ? "?q=" + encodeURIComponent(q) : "")); };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
    box.querySelector("button").addEventListener("click", search);
  }
})();"""

BARCODE_HTML = "<!-- Barcodes: <svg data-barcode=\"1000001\"></svg> anywhere on the page is drawn as a Code 128 barcode. -->"
BARCODE_JS = r"""// Code 128 (set B) barcodes, drawn as SVG: <svg data-barcode="TEXT"></svg>. window.drawBarcodes() redraws.
(() => {
  const P = "212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232".split(" ");
  const code128 = (text) => {
    const codes = [104];
    for (const ch of String(text)) {
      const c = ch.charCodeAt(0);
      if (c < 32 || c > 126) continue;
      codes.push(c - 32);
    }
    codes.push(codes.reduce((sum, c, i) => sum + c * (i || 1), 0) % 103);
    return codes.map((c) => P[c]).join("") + "2331112";
  };
  window.drawBarcodes = () => document.querySelectorAll("svg[data-barcode]").forEach((svg) => {
    const widths = code128(svg.dataset.barcode || ""), quiet = 10;
    let x = quiet, bars = "";
    [...widths].forEach((w, i) => { w = +w; if (i % 2 === 0) bars += `<rect x="${x}" y="0" width="${w}" height="60"/>`; x += w; });
    svg.setAttribute("viewBox", `0 0 ${x + quiet} 60`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("shape-rendering", "crispEdges");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `Barcode ${svg.dataset.barcode}`);
    svg.innerHTML = `<rect width="100%" height="60" fill="#fff"/><g fill="#000">${bars}</g>`;
  });
  window.drawBarcodes();
})();"""

SHIP_HTML = """<!-- Helpers for the shipment pages (window.ship), and the icons their scripts use (window.__ICONS__). -->
<div hidden data-ship-icons><span data-i="eye"><x-icon name="eye"></x-icon></span><span data-i="printer"><x-icon name="printer"></x-icon></span><span data-i="plus"><x-icon name="plus"></x-icon></span></div>"""

SHIP_JS = r"""// Shared by the shipment pages: formatting and one entry's boxes.
window.__ICONS__ = Object.fromEntries([...document.querySelectorAll("[data-ship-icons] [data-i]")].map((x) => [x.dataset.i, x.innerHTML]));
window.ship = {
  esc: (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])),
  kg: (v) => (v === null || v === undefined || v === "" ? "—" : (+v).toFixed(2)),
  date: (v) => (v ? new Date(v).toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : ""),
  day: (v) => (v ? new Date(v).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : ""),
  boxes: (e) => { try { const b = JSON.parse(e.boxes || "[]"); return Array.isArray(b) ? b : []; } catch { return []; } },
  status: (s) => `<span class="status" data-s="${window.ship.esc(s)}">${window.ship.esc(s || "—")}</span>`,
};"""

# ---------------------------------------------------------------------------------------- pages

HOME_HTML = """<div class="hello">
  <div>
    <h2>{{ now.greeting }}, {{ user.first_name|default:"there" }}</h2>
    <p class="muted">{{ now.weekday }}, {{ now.date|date }} · here's how shipments are moving.</p>
  </div>
  <a class="btn btn-red" href="/admin/d/shipments/new"><x-icon name="plus"></x-icon> Create shipment</a>
</div>

<div class="stats">
  <a class="stat card" href="/admin/d/shipments"><x-icon name="box"></x-icon><b data-n="total">…</b><span>All shipments</span></a>
  <div class="stat card"><x-icon name="calendar"></x-icon><b data-n="today">…</b><span>Booked today · <i data-n="week">…</i> this week</span></div>
  <a class="stat card stat-yellow" href="/admin/d/shipments?status=Booked"><x-icon name="clipboard"></x-icon><b data-n="booked">…</b><span>Waiting for pick-up</span></a>
  <div class="stat card stat-navy"><x-icon name="plane"></x-icon><b data-n="moving">…</b><span>On the way</span></div>
  <a class="stat card stat-green" href="/admin/d/shipments?status=Delivered"><x-icon name="check"></x-icon><b data-n="delivered">…</b><span>Delivered</span></a>
</div>

<div class="two">
  <section class="card">
    <div class="card-head"><h2>Latest shipments</h2><a class="btn btn-sm" href="/admin/d/shipments">View all</a></div>
    <div class="scroll"><table class="grid cards">
      <thead><tr><th>AWB no.</th><th>Date</th><th>Receiver</th><th>Route</th><th>Status</th><th></th></tr></thead>
      <tbody data-recent><tr><td class="empty" colspan="6">Loading…</td></tr></tbody>
    </table></div>
  </section>
  <section class="card">
    <div class="card-head"><h2>By status</h2></div>
    <div class="card-pad bars" data-bars><p class="muted">Loading…</p></div>
  </section>
</div>"""

HOME_JS = r"""// The dashboard home: numbers by status, today and this week, and the latest shipments.
// Read here, a few at a time, so the page shows at once and the numbers follow.
(async () => {
  const { esc, date, status } = window.ship;
  const S = "shipments";
  const icon = (n) => (window.__ICONS__ || {})[n] || "";
  const STATUSES = ["Booked", "Picked up", "In transit", "Departed", "Arrived", "Out for delivery", "Delivered", "On hold", "Returned", "Cancelled"];
  const MOVING = ["Picked up", "In transit", "Departed", "Arrived", "Out for delivery"];
  const put = (k, v) => document.querySelectorAll(`[data-n="${k}"]`).forEach((x) => (x.textContent = (+v || 0).toLocaleString()));
  const day = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const now = new Date(), monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  try {
    const recent = admin.find(S, { order: "-created_at", limit: 8 });
    const [total, today, week] = await Promise.all([admin.count(S), admin.count(S, { created_at__gte: day(now) }), admin.count(S, { created_at__gte: day(monday) })]);
    put("total", total); put("today", today); put("week", week);
    const n = {};
    for (let i = 0; i < STATUSES.length; i += 5) { // at most 5 calls at a time
      const part = STATUSES.slice(i, i + 5);
      (await Promise.all(part.map((s) => admin.count(S, { status: s })))).forEach((c, j) => (n[part[j]] = c));
    }
    put("booked", n.Booked); put("delivered", n.Delivered); put("moving", MOVING.reduce((a, s) => a + n[s], 0));
    const bars = STATUSES.filter((s) => n[s]);
    document.querySelector("[data-bars]").innerHTML = bars.length
      ? bars.map((s) => `<a href="/admin/d/shipments?status=${encodeURIComponent(s)}" class="bar">${status(s)}<b>${n[s].toLocaleString()}</b></a>`).join("")
      : '<p class="muted">Nothing yet.</p>';
    const rows = await recent;
    document.querySelector("[data-recent]").innerHTML = rows.length ? rows.map((r) => `<tr>
        <td data-l="AWB no."><a class="mono" href="/admin/d/shipments/view?id=${r.id}">${esc(r.awb_no)}</a></td>
        <td class="muted" data-l="Date">${esc(date(r.created_at))}</td>
        <td data-l="Receiver">${esc(r.receiver_name)}</td>
        <td data-l="Route">${esc(r.shipper_country || "")} → ${esc(r.receiver_country || "")}</td>
        <td data-l="Status">${status(r.status)}</td>
        <td data-l="Label"><a class="btn btn-sm" href="/admin/d/shipments/label?id=${r.id}" title="Print label">${icon("printer")}</a></td></tr>`).join("")
      : '<tr><td class="empty" colspan="6">No shipments yet. <a href="/admin/d/shipments/new">Create the first one</a>.</td></tr>';
  } catch (x) {
    document.querySelector("[data-recent]").innerHTML = `<tr><td class="empty error" colspan="6">${esc(x.message)}</td></tr>`;
  }
})();"""

HOME_CSS = """.hello { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 18px; }
.hello > div { flex: 1; min-width: 220px; }
.hello h2 { margin: 0; font-size: 22px; color: var(--navy); }
.hello p { margin: 3px 0 0; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 160px), 1fr)); gap: 14px; margin-bottom: 18px; }
.stat { display: grid; grid-template-columns: auto 1fr; align-items: center; gap: 2px 12px; padding: 16px; text-decoration: none; border-top: 3px solid var(--red); }
.stat svg { grid-row: span 2; width: 40px; height: 40px; padding: 9px; border-radius: 10px; background: #fde8e9; color: var(--red); }
.stat b { font-size: 24px; line-height: 1.1; color: var(--navy); }
.stat span { color: var(--muted); font-size: 12px; }
.stat-yellow { border-top-color: var(--yellow); } .stat-yellow svg { background: #fff4d1; color: #8a5d00; }
.stat-navy { border-top-color: var(--navy); } .stat-navy svg { background: #e9e7ff; color: var(--navy); }
.stat-green { border-top-color: #18a167; } .stat-green svg { background: #dcf5e7; color: #12714a; }
.two { display: grid; grid-template-columns: minmax(0, 2fr) minmax(240px, 1fr); gap: 18px; align-items: start; }
.bars { display: grid; gap: 8px; }
.bar { display: flex; align-items: center; justify-content: space-between; padding: 8px 10px; border-radius: 8px; background: #f7f8fc; text-decoration: none; }
.bar:hover { background: #eef0f8; }
@media (max-width: 900px) { .two { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .stats { grid-template-columns: 1fr 1fr; gap: 10px; } .stat { padding: 12px; } .stat b { font-size: 20px; } .hello .btn { width: 100%; } }"""

LIST_HTML = """<section class="card">
  <div class="filters" data-filters>
    <label class="field">From <input class="input" type="date" name="from"></label>
    <label class="field">To <input class="input" type="date" name="to"></label>
    <label class="field">Status <select class="input" name="status" data-combo data-placeholder="All"><option value="">All</option>{statuses}</select></label>
    <label class="field">Service <select class="input" name="service" data-combo data-placeholder="All"><option value="">All</option></select></label>
    <div class="filter-btns"><button type="button" class="btn btn-red" data-apply><x-icon name="search"></x-icon> Filter</button><button type="button" class="btn" data-reset>Reset</button></div>
  </div>
  <div class="list-bar">
    <label class="muted">Show <select class="input input-inline" data-size><option>25</option><option>50</option><option>100</option></select> entries</label>
    <span class="muted" data-info></span>
  </div>
  <div class="scroll"><table class="grid ship-table cards">
    <thead>
      <tr class="col-search">
        <td></td><td></td><td></td>
        <td><input class="input" data-col="awb_no" placeholder="Search AWB"></td>
        <td><input class="input" data-col="shipper_name" placeholder="Search shipper"></td>
        <td><input class="input" data-col="receiver_name" placeholder="Search receiver"></td>
        <td><input class="input" data-col="receiver_country" placeholder="Search destination"></td>
        <td></td><td></td><td><input class="input" data-col="ref_no_1" placeholder="Search ref"></td><td></td>
      </tr>
      <tr><th>Action</th><th>Date</th><th>Status</th><th>AWB no.</th><th>Shipper</th><th>Receiver</th><th>Destination</th><th>Pieces</th><th>A / V / C wt (kg)</th><th>Reference</th><th>Service</th></tr>
    </thead>
    <tbody data-rows><tr><td colspan="11" class="empty">Loading…</td></tr></tbody>
  </table></div>
  <div class="pager"><span class="muted" data-showing></span><span class="spacer"></span><button class="btn btn-sm" data-prev>Previous</button><b data-page>1</b><button class="btn btn-sm" data-next>Next</button></div>
</section>"""

LIST_CSS = """.filters { display: grid; grid-template-columns: repeat(4, minmax(140px, 1fr)) auto; gap: 12px; align-items: end; padding: 16px 18px; border-bottom: 1px solid var(--line); }
.filter-btns { display: flex; gap: 8px; }
.list-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 18px; }
.col-search td { padding: 8px 6px; background: #f7f8fc; border-bottom: 1px solid var(--line); }
.col-search .input { height: 30px; min-width: 120px; font-size: 12px; }
.ship-table td { white-space: nowrap; }
.actions { display: flex; gap: 6px; }
.actions .btn { width: 30px; padding: 0; }
.actions .btn-view { background: var(--navy); border-color: var(--navy); color: #fff; }
.actions .btn-print { background: var(--red); border-color: var(--red); color: #fff; }
.pager { display: flex; align-items: center; gap: 8px; padding: 12px 18px; }
.pager b { display: grid; place-items: center; min-width: 30px; height: 30px; border-radius: 6px; background: var(--navy); color: #fff; font-size: 12px; }
.spacer { flex: 1; }
@media (max-width: 900px) { .filters { grid-template-columns: 1fr 1fr; padding: 14px; } .filter-btns { grid-column: span 2; } }
@media (max-width: 560px) {
  .filters { grid-template-columns: 1fr; } .filter-btns { grid-column: auto; } .filter-btns .btn { flex: 1; }
  .list-bar, .pager { flex-wrap: wrap; padding: 10px 14px; }
  .col-search { display: none !important; }
  .ship-table td:first-child { justify-content: flex-end; }
}"""

LIST_JS = r"""// The shipment list: filters, column search, paging. Reads 25-100 at a time (never everything).
(() => {
  const { esc, kg, date, status } = window.ship;
  const $ = (s) => document.querySelector(s);
  const filters = $("[data-filters]"), rows = $("[data-rows]");
  const f = (n) => filters.querySelector(`[name="${n}"]`);
  const icon = (n) => (window.__ICONS__ || {})[n] || "";
  let page = 0, size = 25, total = 0, timer;
  const q = admin.query || {};
  if (q.status) { f("status").value = q.status; window.combo?.refresh(f("status")); }
  if (q.q) document.querySelector('[data-col="awb_no"]').value = q.q;

  const where = () => {
    const w = {};
    if (f("status").value) w.status = f("status").value;
    if (f("service").value) w.service = f("service").value;
    if (f("from").value) w.created_at__gte = f("from").value;
    if (f("to").value) { const d = new Date(f("to").value); d.setDate(d.getDate() + 1); w.created_at__lt = d.toISOString().slice(0, 10); }
    document.querySelectorAll("[data-col]").forEach((i) => { if (i.value.trim()) w[i.dataset.col + "__icontains"] = i.value.trim(); });
    return w;
  };
  const view = (id) => `/admin/d/shipments/view?id=${id}`;
  // the Service filter: the services in "Shipment lists" (one quick read; no algorithm, so the page opens at once)
  admin.find("shipment-lists", { where: { kind: "Service", hidden__ne: true }, order: "name", limit: 100 }).then((list) => {
    const sel = f("service");
    list.forEach((r) => sel.add(new Option(r.name, r.name)));
    window.combo?.refresh(sel);
  }, () => {});
  const load = async () => {
    rows.innerHTML = '<tr><td colspan="11" class="empty">Loading…</td></tr>';
    try {
      const w = where();
      const [list, n] = await Promise.all([admin.find("shipments", { where: w, order: "-created_at", limit: size, offset: page * size }), admin.count("shipments", w)]);
      total = n;
      rows.innerHTML = list.length ? list.map((e) => `<tr>
          <td data-l=""><div class="actions"><a class="btn btn-view" href="${view(e.id)}" title="View">${icon("eye")}</a><a class="btn btn-print" href="/admin/d/shipments/label?id=${e.id}" title="Print label">${icon("printer")}</a></div></td>
          <td class="muted" data-l="Date">${esc(date(e.created_at))}</td>
          <td data-l="Status">${status(e.status)}</td>
          <td data-l="AWB no."><a class="mono" href="${view(e.id)}">${esc(e.awb_no)}</a></td>
          <td data-l="Shipper"><span>${esc(e.shipper_name)}<br><small class="muted">${esc(e.shipper_country)}</small></span></td>
          <td data-l="Receiver"><span>${esc(e.receiver_name)}<br><small class="muted">${esc(e.receiver_phone)}</small></span></td>
          <td data-l="Destination">${esc(e.receiver_city)}, ${esc(e.receiver_country)}</td>
          <td data-l="Pieces">${esc(e.box_count ?? "")}</td>
          <td data-l="A / V / C kg">${kg(e.actual_weight)} / ${kg(e.volumetric_weight)} / <b>${kg(e.charged_weight)}</b></td>
          <td data-l="Reference">${esc([e.reference, e.ref_no_1, e.ref_no_2, e.ref_no_3].filter(Boolean).join(" / "))}</td>
          <td data-l="Service">${esc(e.service)}</td></tr>`).join("")
        : '<tr><td colspan="11" class="empty">No shipments match. <a href="/admin/d/shipments/new">Create one</a>.</td></tr>';
      const from = total ? page * size + 1 : 0, to = Math.min(total, (page + 1) * size);
      $("[data-showing]").textContent = `Showing ${from} to ${to} of ${total.toLocaleString()} shipments`;
      $("[data-info]").textContent = Object.keys(w).length ? "Filtered" : "";
      $("[data-page]").textContent = page + 1;
      $("[data-prev]").disabled = page === 0;
      $("[data-next]").disabled = to >= total;
    } catch (x) {
      rows.innerHTML = `<tr><td colspan="11" class="empty error">${esc(x.message)}</td></tr>`;
    }
  };
  const again = () => { page = 0; load(); };
  $("[data-apply]").addEventListener("click", again);
  $("[data-reset]").addEventListener("click", () => {
    ["from", "to", "status", "service"].forEach((n) => { f(n).value = ""; window.combo?.refresh(f(n)); });
    document.querySelectorAll("[data-col]").forEach((i) => (i.value = ""));
    again();
  });
  document.querySelectorAll("[data-col]").forEach((i) => i.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(again, 400); }));
  $("[data-size]").addEventListener("change", (e) => { size = +e.target.value; again(); });
  $("[data-prev]").addEventListener("click", () => { if (page > 0) { page--; load(); } });
  $("[data-next]").addEventListener("click", () => { page++; load(); });
  load();
})();"""

VIEW_HTML = """<div data-ship-view><div class="card empty">Loading…</div></div>"""

VIEW_CSS = """.v-head { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; padding: 18px; }
.v-head h2 { margin: 0; font-size: 22px; color: var(--navy); }
.v-head .grow { flex: 1; min-width: 200px; }
.v-head svg[data-barcode] { width: 220px; height: 54px; }
.v-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; margin-top: 18px; }
.v-grid h3 { margin: 0 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: var(--red); }
dl.kv { display: grid; grid-template-columns: auto 1fr; gap: 6px 14px; margin: 0; }
dl.kv dt { color: var(--muted); }
dl.kv dd { margin: 0; font-weight: 500; overflow-wrap: anywhere; }
.party p { margin: 0 0 3px; }
.party b { font-size: 15px; }
.party .docs { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.v-boxes { margin-top: 18px; }
@media (max-width: 1000px) { .v-grid { grid-template-columns: 1fr; } }
@media (max-width: 560px) {
  .v-head { padding: 14px; } .v-head .btn { flex: 1; } .v-head svg[data-barcode] { width: 100%; }
  dl.kv { grid-template-columns: 1fr; gap: 0; } dl.kv dd { margin-bottom: 8px; }
}"""

LABEL_HTML = """{sprite}
<div class="toolbar no-print">
  <a class="btn" href="/admin/d/shipments" data-back>← Back</a>
  <span class="grow">Label for A4 paper. In the print window, choose your printer and “Portrait”.</span>
  <button class="btn btn-red" type="button" data-print><x-icon name="printer"></x-icon> Print label</button>
</div>
<div class="sheet" data-label><p class="muted">Loading…</p></div>"""

LABEL_CSS = """:root { --navy: #262262; --red: #ed1c24; --font: "Archivo", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; background: #e9eaf0; color: #111; font: 12px/1.35 var(--font); }
.toolbar { position: sticky; top: 0; display: flex; align-items: center; gap: 12px; padding: 10px 16px; background: var(--navy); color: #fff; }
.toolbar .grow { flex: 1; font-size: 13px; opacity: .85; }
.btn { display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 14px; border: 1px solid #fff; border-radius: 8px; background: #fff; color: var(--navy); font: 600 13px var(--font); text-decoration: none; cursor: pointer; }
.btn svg { width: 16px; height: 16px; }
.btn-red { background: var(--red); border-color: var(--red); color: #fff; }
.sheet { width: 210mm; min-height: 297mm; margin: 18px auto; padding: 10mm; background: #fff; box-shadow: 0 4px 24px rgba(0,0,0,.12); }
.l-head { display: grid; grid-template-columns: 1fr auto; gap: 10px 20px; align-items: center; padding-bottom: 10px; border-bottom: 3px solid var(--red); }
.l-logo svg { width: 200px; height: auto; display: block; }
.l-company { margin-top: 6px; color: #333; font-size: 11px; }
.l-cells .l-cell:nth-last-child(-n+4) b { font-size: 12px; }
.l-awb { text-align: center; }
.l-awb small { display: block; font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: #555; }
.l-awb b { display: block; font: 700 24px/1.1 ui-monospace, Menlo, monospace; letter-spacing: .04em; }
.l-awb svg { display: block; width: 72mm; height: 18mm; margin-top: 4px; }
.l-parties { display: grid; grid-template-columns: 1fr 1fr; margin-top: 10px; border: 1.5px solid #111; }
.l-party { padding: 8px 10px; }
.l-party + .l-party { border-left: 1.5px solid #111; }
.l-party h4, .l-cell small { margin: 0 0 4px; font-size: 9.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; color: #555; }
.l-party p { margin: 0 0 2px; font-size: 12.5px; }
.l-party .name { font-size: 15px; font-weight: 700; }
.l-party .country { font-weight: 700; font-size: 14px; }
.l-cells { display: grid; grid-template-columns: repeat(4, 1fr); border: 1.5px solid #111; border-top: 0; }
.l-cell { padding: 6px 10px; border-top: 1px solid #111; }
.l-cell:not(:nth-child(4n + 1)) { border-left: 1px solid #111; }
.l-cell small { display: block; }
.l-cell b { font-size: 13px; }
.l-cell.wide { grid-column: span 2; }
.l-dest { background: #111; color: #fff; } .l-dest small { color: #ccc; } .l-dest b { font-size: 16px; }
table.l-boxes { width: 100%; margin-top: 10px; border-collapse: collapse; }
.l-boxes th, .l-boxes td { padding: 5px 8px; border: 1px solid #111; text-align: left; }
.l-boxes th { background: #f0f0f4; font-size: 10px; text-transform: uppercase; letter-spacing: .05em; }
.l-note { margin: 10px 0; font-size: 10.5px; color: #333; }
.l-sign { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-top: 22px; }
.l-sign div { height: 22mm; padding-top: 4px; border-top: 1px solid #111; font-size: 10px; color: #444; }
@media screen and (max-width: 820px) {
  .toolbar .grow { display: none; }
  .sheet { width: auto; min-height: 0; margin: 10px; padding: 14px; }
  .l-head, .l-parties { grid-template-columns: 1fr; }
  .l-party + .l-party { border-left: 0; border-top: 1.5px solid #111; }
  .l-cells { grid-template-columns: 1fr 1fr; }
  .l-cell:not(:nth-child(4n + 1)) { border-left: 0; } .l-cell:nth-child(even) { border-left: 1px solid #111; }
  .l-cell.wide { grid-column: 1 / -1; }
  .l-boxes { display: block; overflow-x: auto; }
  .l-sign { grid-template-columns: 1fr; }
}
@page { size: A4 portrait; margin: 0; }
@media print {
  body { background: #fff; }
  .no-print { display: none !important; }
  .sheet { margin: 0; box-shadow: none; }
}"""

class Command(BaseCommand):
    help = "Adds a shipment dashboard (create, view, print label) to one site. Adds only what is missing."

    def add_arguments(self, parser):
        parser.add_argument("schema")
        parser.add_argument("--switch-on", action="store_true", help="Publish everything and make it the site's dashboard.")

    def handle(self, schema, switch_on=False, **o):
        from django.utils.html import escape

        from apps.sitebuilder.formbuilder import clean_schema
        from apps.sitebuilder.history import acting_as
        from apps.sitebuilder.models import (Algorithm, Component, DashComponent, DashPage, FormEntry, SeoSettings, SiteForm,
                                              SiteSettings)
        from apps.tenants.models import Tenant

        tenant = Tenant.objects.filter(schema_name=schema).first()
        if tenant is None:
            raise CommandError(f"No site with schema {schema!r}.")
        made = []
        with schema_context(schema), acting_as("setup: install_shipment_dashboard"):
            old = SiteForm.objects.filter(slug="shipments").first()
            if old is not None:
                have = {x["key"] for x in old.active_fields}
                lacking = [x["key"] for x in FIELDS if x.get("required") and x["key"] not in have]
                if lacking:
                    raise CommandError(f"{schema} already has a “shipments” form with other fields (no {', '.join(lacking[:4])}…). "
                                       "Nothing was added.")
            if old is None:
                f = SiteForm.objects.create(name="Shipments", slug="shipments", fields=[], accept_submissions=False,
                                            public_entries=False, description="AWBs made in the shipments dashboard.")
                f.fields = clean_schema(FIELDS, form_ids=set(SiteForm.objects.values_list("id", flat=True)))
                f.save()
                made.append("form shipments")
            name = (SeoSettings.load().site_name or "").strip() or tenant.name
            # the shipment form's dropdowns come from these two forms (the team keeps them up to date)
            for slug, fname, fields, rows, about in (
                    ("shipment-lists", "Shipment lists", LIST_FIELDS, default_lists(name),
                     "Every dropdown of the shipment form: companies, agencies, hubs, vendors, services, product types, "
                     "currencies, incoterms, shipment terms, reasons for export, document types, dividing factors."),
                    ("countries", "Countries", COUNTRY_FIELDS, default_countries(),
                     "Origins, destinations and phone codes in the shipment form.")):
                if SiteForm.objects.filter(slug=slug).exists():
                    continue
                f = SiteForm.objects.create(name=fname, slug=slug, fields=[], accept_submissions=False,
                                            public_entries=False, description=about)
                f.fields = clean_schema(fields, form_ids=set(SiteForm.objects.values_list("id", flat=True)))
                f.save()
                FormEntry.objects.bulk_create([FormEntry(form=f, data=row, source=FormEntry.SOURCE_ADMIN, is_read=True,
                                                         created_by="setup@example.test") for row in rows])
                made.append(f"form {slug} ({len(rows)} rows)")
            for slug, name_, code in (("create-shipment", "Create shipment", CREATE_CODE),):
                if not Algorithm.objects.filter(slug=slug).exists():
                    Algorithm.objects.create(slug=slug, name=name_, code=code.strip(), login_required=True, is_active=True)
                    made.append(f"algorithm {slug}")

            # the site's own logo (the header's SVG symbol), else its name
            sprite, logo = "", f'<b style="font-size:20px;color:var(--navy)">{escape(name)}</b>'
            header = Component.objects.filter(slug="site-header").first()
            m = header and re.search(r'<svg width="0".*?</svg>', header.html or "", re.S)
            sym = m and re.search(r'<symbol id="([\w-]+)" viewBox="([^"]+)"', m.group(0))
            if sym:
                sprite = m.group(0)
                w, h = (float(x) for x in sym.group(2).split()[2:4])
                logo = (f'<svg style="aspect-ratio:{w:g}/{h:g}" aria-label="{escape(name)}"><use href="#{sym.group(1)}"></use></svg>')
            company = escape(name)
            footer = Component.objects.filter(slug="site-footer").first()
            if footer:
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(svg|script|style)\b.*?</\1>", " ", footer.html or "", flags=re.S)))
                addr = re.search(r"Visit or call (.+?) (\S+@\S+) (\+[\d ]+?)(?= \+| [A-Z])", text)
                if addr:
                    company = f"{escape(addr.group(1))}<br>{escape(addr.group(3))} · {escape(addr.group(2))}"
            logo_css = ".lm{fill:var(--lm,var(--navy))}.la{fill:var(--la,var(--red))}\n" if sym else ""

            comps = {
                "layout": ("Layout", LAYOUT_HTML.replace("{sprite}", sprite).replace("{logo}", logo), logo_css + LAYOUT_CSS, LAYOUT_JS),
                "barcode": ("Barcode", BARCODE_HTML, "", BARCODE_JS),
                "ship-tools": ("Shipment tools", SHIP_HTML, "", SHIP_JS),
                "searchable-select": ("Searchable dropdowns", COMBO_HTML, COMBO_CSS, COMBO_JS),
            }
            for slug, (cname, html, css, js) in comps.items():
                if not DashComponent.objects.filter(slug=slug).exists():
                    DashComponent.objects.create(name=cname, slug=slug, draft_html=html.strip(), draft_css=css.strip(), draft_js=js.strip())
                    made.append(f"component {slug}")

            tools = '<x-component name="ship-tools"></x-component><x-component name="searchable-select"></x-component>'
            pages = [
                ("/", "Dashboard", "dashboard", True, None, True, tools + HOME_HTML, HOME_CSS, HOME_JS),
                ("/shipments", "Shipments", "truck", True, None, True,
                 tools + LIST_HTML.replace("{statuses}", _opts(STATUSES)), LIST_CSS, LIST_JS),
                ("/shipments/new", "Create shipment", "plus", False, None, True,
                 tools + new_html(), NEW_CSS, NEW_JS),
                ("/shipments/view", "Shipment", "eye", False, None, True,
                 tools + '<x-component name="barcode"></x-component>' + VIEW_HTML, VIEW_CSS, VIEW_JS),
                ("/data", "Data", "data", False, None, True, tools + DATA_HTML, DATA_CSS, DATA_JS),
                ("/data/entry", "Entry", "file-text", False, None, True, tools + ENTRY_HTML, ENTRY_CSS, ENTRY_JS),
                ("/shipments/label", "Shipment label", "printer", False, None, False,
                 tools + '<x-component name="barcode"></x-component>' + LABEL_HTML.replace("{sprite}", sprite),
                 logo_css + LABEL_CSS, LABEL_JS.replace("{logo}", logo.replace("`", "")).replace("{company}", company.replace("`", "")).replace("{site}", escape(name))),
            ]
            for path, title, icon, in_menu, algo, layout, html, css, js in pages:
                if DashPage.all_objects.filter(path=path).exists():
                    continue
                DashPage.objects.create(path=path, title=title, icon=icon, in_menu=in_menu, algorithm=algo, use_layout=layout,
                                        draft_html=html.strip(), draft_css=css.strip(), draft_js=js.strip())
                made.append(f"page {path}")

            if switch_on:
                who = "setup@example.test"
                for c in DashComponent.objects.filter(slug__in=comps):
                    if c.has_changes or not c.ever_published:
                        c.publish(who)
                for p in DashPage.objects.filter(path__in=[x[0] for x in pages]):
                    if p.has_changes or not p.ever_published:
                        p.publish(who)
                cfg = SiteSettings.load()
                cfg.own_dashboard = True
                cfg.save(update_fields=["own_dashboard", "updated_at"])
        self.stdout.write(self.style.SUCCESS(f"{schema}: added {len(made)}: " + (", ".join(made) or "nothing (all there)")
                                             + (". Published and switched on." if switch_on else ". Drafts: publish them in the Dashboard builder.")))

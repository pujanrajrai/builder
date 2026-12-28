"""AI prompts for the dashboard builder: dashboard pages, dashboard components, the built-in home.

Each prompt is plain text for any AI assistant: how that part works, what it may and may not do,
the hard limits, what this site has right now (forms and their fields, dashboard pages and
components, algorithms, files) and how to reply so the answer can be pasted straight back."""
import json

from . import dashboard as dash
from .models import Algorithm, DashComponent, DashPage, MediaFile, SiteForm

def _fields(f):
    from .formbuilder import ftype

    out = []
    for x in f.active_fields:
        t = ftype(x)
        extra = f" options={x['options']}" if x.get("options") else ""
        flags = "".join(f" {k}" for k in ("required", "public") if x.get(k))
        out.append(f"{x['key']} ({t}{extra}{flags})")
    return ", ".join(out) or "no fields yet"


def _site(site_name, site_url):
    lines = [f'Site: "{site_name}" ({site_url or "this site"})', "", "### Forms (the site's data)"]
    forms = list(SiteForm.objects.all())
    for f in forms:
        lines.append(f'- "{f.slug}"  {f.name}: {f.entries.count()} entries. Fields: {_fields(f)}')
    if not forms:
        lines.append("- (none yet)")
    lines += ["", "### Dashboard pages"]
    lines += [f'- {p.path}  "{p.title}"  ({"published" if p.ever_published else "draft"}'
              f'{", runs " + p.algorithm.slug if p.algorithm_id else ""}{", no layout" if not p.use_layout else ""})'
              for p in DashPage.objects.select_related("algorithm")] or ["- (none yet)"]
    lines += ["", "### Dashboard components"]
    lines += [f'- "{c.slug}"  {c.name}  ({"published" if c.ever_published else "draft"})'
              for c in DashComponent.objects.all()] or ["- (none yet)"]
    lines += ["", "### Algorithms (server code: a page can run one first, JS can call admin.run)"]
    algos = list(Algorithm.objects.filter(is_active=True))
    lines += [f'- "{a.slug}"  {a.name}' for a in algos] or ["- (none yet)"]
    lines += ["", "### Files"]
    lines += [f"- {m.url}  \"{m.title}\"  (id {m.pk})" for m in MediaFile.objects.all()[:150]] or ["- (none yet)"]
    from apps.portal.errorlog import prompt_section

    return "\n".join(lines) + prompt_section()


DASH_RULES = """# How the dashboard builder works

You are writing code for the PRIVATE dashboard of a website (its admin), built exactly like the
website builder: dashboard pages and dashboard components, each with HTML, CSS and JavaScript.
Only the site's signed-in team sees it. Everything is the owner's code: the sidebar, the top bar,
tables, cards, forms, charts.

## How a page is put together (on the server, before it is shown)
1. The component "layout" (if the page uses it) wraps the page: the page goes where the layout
   has <x-page></x-page>. The starter layout has a sidebar, a top bar and the page.
2. <x-component name="component-id"></x-component> is replaced by that component (dashboard
   components only; CSS and JS of every component used are added once).
3. The page's algorithm (optional, "Runs first") runs on the server. What it returns is {{ data }}.
4. The template language is filled in. Values are ALWAYS HTML-escaped (entries are written by
   visitors: never try to output raw HTML from them).
     {{ user.name }} {{ user.first_name }} {{ user.email }}   {{ site.name }} {{ site.url }}
     {{ page.title }} {{ path }} {{ query.form }}   ({{ query.x }} is ?x=… in the address)
     {{ now.greeting }} {{ now.date|date }} {{ now.time }} {{ now.weekday }} {{ now.hour }}
     {{ forms }}  every form: {"slug", "name", "total", "unread", "today", "week", "fields": [{"key","label","type"}]}
     {{ form.shipments.unread }}   one form by id ("-" in the id becomes "_")
     {{ pages }}  the dashboard's published pages that are "In the menu": {"title", "path", "url", "icon", "active"}
     {{ data.x }} what the page's algorithm returned        {{ links.dashboard_builder }} {{ links.site }}
     Filters: |number |date |datetime |ago |default:"—" |upper |lower |count |yesno |initials |json
     <x-for each="forms" as="f">{{ f.name }} {{ loop.index }} {{ loop.first }} {{ loop.last }}</x-for>
       (at most 500 items; a dict gives {key, value} items)
     <x-if test="data.late > 0">…<x-else>…</x-if>
       tests: name, !name, name == "text", name != "text", name > 3, < , >=, <=, == true/false/null
     <x-icon name="truck"></x-icon>  built-in icons: {icons}
5. The whole page (layout + page) runs in ONE sealed frame: it can NOT read the admin, its cookies
   or its session, and it can't send forms. Data goes only through the `admin` object below.
   Links to /admin/… open inside the dashboard (no reload); other links open in a new tab.

## The code
- HTML is the content of <body>: no <!DOCTYPE>, <html>, <head>, <body>, no <style> or <script>
  (CSS and JS have their own boxes; JS runs at the end of <body>).
- Write the {{ … }} / <x-for> / <x-if> parts in the HTML only (not in CSS or JS). In JS, use
  admin.data (the same values as JSON) and admin.query.
- Style with your own CSS. The starter layout sets CSS variables you can use: --accent,
  --accent-dark, --accent-soft, --bg, --card, --line, --text, --muted, --radius, --font,
  and classes: .card .card-pad .grid .btn .btn-primary .badge .muted .empty .input .head h1.title.
- localStorage and cookies don't work in the sealed frame (use the data instead).
- window.print() prints the page (for labels, invoices): use @media print to hide the layout. It works on
  the live dashboard, not in the editor's preview. Barcodes and QR codes: draw them yourself as SVG.

## The `admin` object in JavaScript (every call returns a Promise)
- admin.user {"email", "name"}, admin.site, admin.path, admin.query, admin.data (every {{ }} value:
    admin.data.data is what the page's algorithm returned)
- admin.forms() -> [{"id", "name", "fields": [{"key", "label", "type", ...}]}]
- admin.find("form-id", {where, order, limit, offset}) -> [entry, …]   (limit 1-100, default 20)
    entry = {"id", <field key>: value, "public", "created_at", "updated_at", "<image key>_url"}
    where: {"status": "Delivered", "city__icontains": "pokhara", "weight__gte": 5,
            "created_at__gte": "2026-12-01", "id__in": [1, 2], "notes__isnull": false}
      lookups: exact, ne, contains, icontains, startswith, gt, gte, lt, lte, in, isnull. At most 10.
    order: "-created_at" (default), "title", ["status", "-id"]
- admin.count("form-id", where) -> number         admin.get("form-id", id) -> entry or null
- admin.create("form-id", {field: value}) / admin.update("form-id", id, {field: value})
    checked exactly like the admin's own entry form; a bad value rejects with a message (show it).
    Every change is kept in History and can be undone.
- admin.delete("form-id", [ids]) -> how many (at most 10 ids a call). Ask first, in your own UI.
- admin.run("algorithm-id", {input}) -> its result.   admin.reload() runs the page again.
- admin.go("/admin/d/shipments?status=late")   admin.open("https://…")   admin.toast("Saved", "success"|"error"|"info")
- admin.upload(file) -> {"id", "name", "url", "size"}: a PRIVATE file (JPG, PNG, WebP or PDF, at most
    5 MB; 20 a minute) that only the signed-in team can open. Keep "id:name" in a text field; open it
    with admin.open("/admin/private/<id>/"). Use <input type="file"> and upload on "change".
- admin.prefs.side, admin.pref("side", "mini") / admin.pref("side", null): small choices kept for this
    person in this browser (localStorage doesn't work in the sealed frame). Keys a-z 0-9 - _.

## Speed: a page must open at once
An algorithm on a page ("Runs first") starts a sealed Python run EVERY time the page opens: 0.2-1.5 s before
anything shows. Don't give a page one just to read lists, counts or the latest entries: read those in
the page's JS (admin.find / admin.count, up to 5 at a time with Promise.all; each takes ~10 ms) and show
"…" or "Loading…" until they come. Use a page algorithm only for work that must stay on the server
(secret rules, maths over many entries). Saving with checks: admin.run("algorithm-id") on the click.

## Algorithms (Python, written in Algorithms) – "how it looks, what to show"
A page's algorithm runs on the server every time the page opens, before the HTML is filled in:
    request = {"path": "/shipments", "query": {"status": "late"}, "user": "email", "dashboard": True}
    data["form-id"].find(status="Late", order="-created_at", limit=20)   .count(**where)  .get(id)
    data.forms()       result = {...}     # JSON: this is {{ data }} on the page
Use it to decide what to show (<x-if test="data.show_warning">), to do maths on the server
(totals, groups, KPIs) and to prepare lists. Same limits: 100 entries per find, 10 s, 200 data
operations a run, a page waits at most 5 s. In the editor's preview it runs as a test: nothing it
changes is kept.

## Limits (enforced on the server whatever the code does: going over rejects, it never half works)
- find: at most 100 entries a call (page with offset; use count() or an algorithm for totals).
- Per person per minute: 300 reads, 60 creates/updates, 20 deletes, 60 algorithm runs.
  Per person per day: 2,000 creates/updates, 200 deletes. Per call: 64 KB in, 2 MB out, 5 s.
- A page: 3 MB of HTML, 500 items per <x-for>, 20 levels of <x-for>/<x-if>.

## Never (the server refuses most of these; the rest freeze the person's browser)
- Never load "everything": no loops that page through a whole form. Use count(), filters, or an algorithm.
- Never call in a loop without waiting: await each call, or Promise.all at most 5 at a time.
- Never poll faster than every 30 seconds; stop when document.visibilityState is "hidden".
- Never while(true), endless recursion or timers that never stop.
- Never bulk-create/update/delete without a click for it, never more than 10 at a time.
- Never alert(), confirm(), prompt(), document.write, eval or new Function.
- Never send the site's data to another website, never ask for passwords.
- Never put entry values into innerHTML without escaping them (use textContent or escape).
- If something fails, show the message and stop: never retry in a loop.

## Forms: when the person says "I need a form for …"
A form is where entries are kept (shipments, customers, bookings…). Write every form the page needs
as its own ```form block, in the Code tab's syntax; the owner pastes it in Forms → New form → Code:
```form
# form id: shipments   name: Shipments
awb_no      = CharField(verbose_name="AWB no.", unique=True, required=True)
company     = CharField(required=True)              # a dropdown: its choices come from a list form
weight      = DecimalField(min_value=0, max_value=1000)
paid        = BooleanField()
status      = ChoiceField(choices=["Booked", "In transit", "Delivered"], required=True)
customer    = ForeignKey("customers")               # links to one entry of another form
notes       = TextField()

class Admin:  # how the Data table lists entries
    list_display  = ["awb_no", "company", "status", "created_at"]
    list_filter   = ["status"]
    search_fields = ["awb_no", "company"]
    ordering      = ["-created_at"]
```
Field types: CharField (text, max 500), TextField (long text), RichTextField, SlugField, DecimalField
/ IntegerField (numbers), EmailField, PhoneField, URLField, DateField, BooleanField (yes/no),
ChoiceField (one of choices), MultipleChoiceField, ForeignKey("form-id") (one entry of another form),
ManyToManyField("form-id"), ImageField, FileField (picked from Files; admin only).
Options: verbose_name, required, unique, public, max_length, min_value, max_value, default, choices.
Limits: 100 fields a form, field names a-z 0-9 _ (at most 40, starting with a letter), 100 choices.
Write EVERY field the person's paper or old system has (all of them, in its order); don't shorten it.

## Dropdowns: the choices live in a form, never in the code
Never type a dropdown's choices into HTML, JS or a ChoiceField when the team may change them
(companies, hubs, vendors, services, currencies, countries, document types…). Put them in a form:
- Many small lists → one "lists" form:  kind = ChoiceField(choices=["Company", "Hub", "Service", …]),
  name = CharField(required=True), code = CharField(), is_default = BooleanField(), hidden = BooleanField()
- A list with its own details → its own form, e.g. "countries": name, code (ISO), dial_code.
- A real link between entries (a shipment's customer) → ForeignKey("customers").
- A ChoiceField is right only for fixed values the code depends on (a workflow's status).
Load them fast: in the page's JS, read each list form straight away and all at once
(admin.find("shipment-lists", {where: {hidden__ne: true}, order: "name", limit: 100, offset}) - page with
offset only while 100 come back), fill each <select data-list="company"> and select the row marked is_default. The algorithm that SAVES checks each value is still on its list
(data["lists"].count(kind="Company", name=value, hidden__ne=True)) so the data stays consistent.
More than ~8 choices → a searchable dropdown: a small component that turns every <select data-combo>
into a button + search box + list (type to filter; ↑ ↓ Enter Esc; click outside closes). The real
<select> stays, hidden: it keeps the value and fires "change". Give a link to each list form's admin
page in the sidebar ({{ form.<id>.admin_url }}) so the team can add a row.

## Phones and tablets: every page must work from 360 px wide
- Write the CSS for the computer, then @media (max-width: 900px) for tablets and (max-width: 560px)
  for phones. Check it at 360, 768 and 1280 px wide.
- Sidebar: under 900px it is a menu that slides in (☰ button, a dark shade, tap outside closes); on a
  computer ☰ folds it to icons (keep that choice with admin.pref("side", "mini") / admin.prefs.side).
- Grids: grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)). Form fields: one
  column under 640px. Two-column layouts become one under 900px.
- Nothing wider than the screen: no fixed widths in px over ~300 (use max-width, %, min()), flex-wrap
  on rows of buttons, min-width: 0 on flex/grid children with text, overflow-wrap: anywhere on long text.
- Tables: under 560px turn each row into a card: hide <thead>; every <td data-l="Label"> becomes
  display: flex with td::before { content: attr(data-l) }. Wide tables that must stay tables go in a
  box with overflow-x: auto. Put data-l on every cell you write.
- Touch: buttons and inputs at least 36-40px tall; inputs font-size 16px on phones (no zoom);
  inputmode="decimal" / "tel" / "email"; in a top bar hide button text under 560px (keep the icon with
  title and aria-label); in a long form a sticky footer with the save buttons (each flex: 1 on phones).
- Drop-downs and pop-ups: max-width: calc(100vw - 32px), max-height: 45vh, scroll inside.
- A printed page (label, invoice): fit the phone with @media screen and (max-width: 820px), keep A4
  in @media print.

## Quality bar
Clear, calm admin UI: headings, short helper text, tables or cards, empty, loading and error
states. Works on phones (see above). Accessible labels. Vanilla JS, no build step. A page opens at
the top: never focus a field on load (only after the person clicks, e.g. "Add box").

## How to reply
Exactly three fenced code blocks, in this order, ready to paste (leave one empty if not needed):
```html
...
```
```css
...
```
```js
...
```
Then, only if needed: the algorithm's Python in a ```python block (say its id), one ```form block
for each form to create (with ALL its fields), the rows to put in each list form, and the
components the owner must create.
"""

KIND_TASK = {
    "dpage": "# Your task: a dashboard page\nWrite the page's own code (the layout adds the sidebar and top bar around it).\n",
    "dcomponent": "# Your task: a dashboard component\nWrite one reusable part. If it is \"layout\", it wraps every page and must contain <x-page></x-page>.\n",
}


def dash_prompt(request, kind):
    from .adminui import ICON_NAMES

    rules = DASH_RULES.replace("{icons}", ", ".join(ICON_NAMES))
    d = request.tenant.domains.order_by("-is_primary").first()
    return f"{rules}\n## This site right now\n\n{_site(request.tenant.name, d.domain if d else '')}\n\n{KIND_TASK.get(kind, '')}"


HOME_RULES = """# How the home dashboard works (the dashboard builder)

The built-in admin's first screen. The owner chooses: the default, or a grid of widgets (this
format). The owner pastes your JSON into "Built-in home". (Their own dashboard, built as code,
is the Dashboard builder's job, not this.)

## Format: a JSON list of widgets (at most {max_widgets}), shown in order on a 6-column grid
Every widget: {{"type": "…", "title": "…", "size": "{sizes}"}}
- {{"type": "stat", "form": "<form id> | all", "period": "{periods}", "filter": "{filters}", "color": "{colors}"}}
    A number, with the change against the period before.
- {{"type": "chart", "form": "<form id> | all", "days": {days}, "color": "…"}}   entries per day
- {{"type": "recent", "form": "<form id> | all", "limit": 3-20}}   latest entries, with links
- {{"type": "links", "links": [{{"label": "…", "url": "/admin/…"}}]}}   up to 12 buttons
- {{"type": "note", "text": "…", "color": "…"}}   plain text
- {{"type": "html", "html": "<your HTML, CSS in <style>, JS in <script>>", "height": 80-1200}}
    Runs in a sandboxed frame with the same `admin` object as dashboard pages:
    admin.find / count / get / create / update / delete / run / go / toast, with the same
    limits: at most 100 entries per find, 300 reads and 60 saves a minute per person.
    Keep it light: a dashboard loads every time someone opens the admin. Use count()
    for totals, never loop over all entries, never poll faster than every 30 seconds.
- {{"type": "website"}}, {{"type": "pages"}}, {{"type": "plan"}}, {{"type": "domains"}}, {{"type": "start"}}
    the built-in cards (online status, page counts, plan, addresses, checklist).

## Rules
- Lead with what the team checks every morning (new orders, unread messages, today).
- Sizes on one row should add up: third+third+third, half+half, two_thirds+third, full.
- Use only the forms listed (by id).

## How to reply
One fenced ```json block with the whole list, nothing else in it.
"""


def home_prompt(site_name, site_url):
    rules = HOME_RULES.format(
        max_widgets=dash.MAX_WIDGETS, sizes=" | ".join(dash.SIZES), periods=" | ".join(dash.PERIODS),
        filters=" | ".join(dash.FILTERS), colors=" | ".join(dash.COLORS), days=" | ".join(map(str, dash.CHART_DAYS)))
    return f"{rules}\n## This site right now\n\n{_site(site_name, site_url)}\n\n# Your task: the home dashboard\n"


def current_json(value):
    return json.dumps(value, indent=2, ensure_ascii=False)

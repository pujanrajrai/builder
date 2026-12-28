"""LOCAL ONLY: register one more test tenant, "Doko Logistics", laid out like a national
courier site (services menu, coverage, branch finder, tracking, impact, careers, contact).

The page structure follows upaya.com.np; every name, number, person, client and line of copy
is made up. Nothing is copied from that site.

    ./scripts/local.sh manage seed_courier_site          # create it if missing
    ./scripts/local.sh manage seed_courier_site --reset  # drop and recreate it

The tenant goes through services.create_tenant, the same call the super admin portal makes.
Logins are added to LOCAL_CREDENTIALS.md (git-ignored).
"""
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone
from django_tenants.utils import schema_context

from . import seed_test_sites as S
from .seed_test_sites import CITIES, F, R, days_ago, faq_html, person, phone, quotes_html, slugify, stats_html

SPEC = dict(
    sub="doko-logistics", name="Doko Logistics", sector="Logistics", accent="#1f4fd1", accent2="#ffb020", soft="#eef3ff",
    font="'Inter',system-ui,sans-serif", display="'Inter',system-ui,sans-serif", mark="D", mode="live",
    tagline="Parcels, trucks and warehouses for businesses in all 77 districts of Nepal.",
    address="Sinamangal, Kathmandu 44600", phone="01-5000123", email="hello@doko.example.test", images=40, dashboard="logistics",
)

SERVICES = [
    ("Doko Fulfilment", "fulfilment", "We store your stock, pack every order and deliver door to door, with cash on delivery."),
    ("Doko Express", "express", "A van at your door within the hour for urgent deliveries inside the city."),
    ("Truck Hire", "truck-hire", "A dedicated truck, from a 1-ton pick-up to a 20-ton trailer, to anywhere in Nepal."),
    ("Doko Freight", "freight", "Shared trucks between our hubs for regular city-to-city freight at a lower price."),
    ("Doko Business", "business", "A logistics plan built around one company: routes, people and reports."),
    ("Home & Office Moving", "moving", "Packing, loading, moving and setting up again, for a fixed quote."),
    ("International Parcels", "international", "Documents and parcels from Nepal to 150+ countries through our partners."),
]
REGIONS = {"Kathmandu Valley": 14, "Koshi": 34, "Madhesh": 24, "Bagmati": 22, "Gandaki": 18, "Lumbini": 36, "Karnali": 10, "Sudurpashchim": 22}
BRANCH_TYPES = ["Branch office", "Delivery hub", "Freight office", "Fulfilment centre"]
CLIENTS = ["Kalpana Fashion", "Mithila Spices", "Trishuli Water", "Gorkha Gadgets", "Nilo Books", "Sagarmatha Tea", "Bagmati Bikes",
           "Pahadi Organics", "Rara Furniture", "Phewa Pharma", "Janaki Textiles", "Tara Toys"]


def _header(spec):
    sub = "".join(f'<a href="/services/{slug}">{n}</a>' for n, slug, _ in SERVICES)
    return f"""<header class="site-header"><div class="wrap site-header__in">
  <a href="/" class="site-header__logo"><span class="site-header__mark" aria-hidden="true">{spec['mark']}</span>{spec['name']}</a>
  <button class="site-header__toggle" aria-expanded="false" aria-controls="site-nav">Menu</button>
  <nav id="site-nav" class="site-header__nav" aria-label="Main">
    <div class="nav-drop"><button class="nav-drop__btn" aria-expanded="false">Services</button><div class="nav-drop__menu"><a href="/services">All services</a>{sub}</div></div>
    <a href="/locations">Locations</a><a href="/technology">Technology</a><a href="/impact">Impact</a><a href="/careers">Careers</a>
    <a href="/contact">Contact</a><a href="/track" class="site-header__cta">Track</a>
  </nav>
</div></header>"""


DROP_CSS = """.nav-drop{position:relative}.nav-drop__btn{font:inherit;font-weight:600;color:var(--muted);background:none;border:0;padding:.5rem .8rem;border-radius:999px;cursor:pointer}
.nav-drop__btn::after{content:" ▾";font-size:.8em}.nav-drop__btn:hover,.nav-drop.is-open .nav-drop__btn{background:var(--soft);color:var(--ink)}
.nav-drop__menu{display:none;position:absolute;top:calc(100% + 6px);left:0;min-width:240px;background:#fff;border:1px solid var(--line);border-radius:14px;padding:8px;box-shadow:0 20px 40px -20px rgba(0,0,0,.3)}
.nav-drop.is-open .nav-drop__menu{display:grid}.nav-drop__menu a{border-radius:10px!important}
@media (hover:hover) and (min-width:821px){.nav-drop:hover .nav-drop__menu,.nav-drop:focus-within .nav-drop__menu{display:grid}}
@media (max-width:820px){.nav-drop__menu{position:static;box-shadow:none;border:0;padding:0 0 0 12px}}"""
DROP_JS = """document.querySelectorAll('.nav-drop').forEach(function(d){var b=d.querySelector('.nav-drop__btn');b.addEventListener('click',function(){var o=d.classList.toggle('is-open');b.setAttribute('aria-expanded',o)});
document.addEventListener('click',function(e){if(!d.contains(e.target)){d.classList.remove('is-open');b.setAttribute('aria-expanded','false')}})});"""

FOOTER = """<footer class="site-footer"><div class="wrap site-footer__grid">
  <div><p class="site-footer__brand">%(name)s</p><p>%(tagline)s</p><p>%(address)s<br><a href="tel:%(phone)s">%(phone)s</a> · <a href="mailto:%(email)s">%(email)s</a></p></div>
  <div><h4>Company</h4><ul><li><a href="/about">About us</a></li><li><a href="/about#team">Leadership</a></li><li><a href="/impact">Impact</a></li><li><a href="/careers">Careers</a></li></ul></div>
  <div><h4>Services</h4><ul>%(svc)s</ul></div>
  <div><h4>Read</h4><ul><li><a href="/blog">Blog</a></li><li><a href="/#faq">FAQ</a></li><li><a href="/locations">Branches</a></li><li><a href="/track">Track a parcel</a></li></ul></div>
</div><div class="wrap site-footer__legal">© <span data-year></span> %(name)s · <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a></div></footer>"""

PAGE_CSS = """.logos{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin-top:20px}.logos span{padding:.6rem 1.1rem;border:1px solid var(--line);border-radius:999px;font-weight:700;color:var(--muted);background:#fff}
.tags{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}.split{display:grid;gap:40px;grid-template-columns:1fr 1fr;align-items:center}.split img{border-radius:20px;width:100%;height:auto}
.feat{padding:22px;border:1px solid var(--line);border-radius:var(--radius);background:#fff}.feat b{display:grid;place-items:center;width:42px;height:42px;border-radius:12px;background:var(--soft);color:var(--accent);margin-bottom:10px}
.ticks{list-style:none;padding:0;display:grid;gap:8px}.ticks li::before{content:"✓ ";color:var(--accent);font-weight:800}
.app{border-radius:24px;padding:clamp(28px,5vw,56px);background:linear-gradient(135deg,var(--accent),#0b2a7a);color:#fff}.app .lead{color:#dfe6ff}.app .btn{background:#fff;color:var(--ink)}
@media (max-width:820px){.split{grid-template-columns:1fr}}"""

BRANCH_CODE = '''# Public branch finder: region and type filters, text search, pages of 24.
q = request["query"]
where = {"public": True}
if q.get("province"):
    where["province"] = str(q["province"])[:40]
if q.get("type"):
    where["type"] = str(q["type"])[:40]
if q.get("q"):
    where["branch__icontains"] = str(q["q"])[:40]
try:
    page = max(1, min(100, int(q.get("page", 1))))
except ValueError:
    page = 1
loc = data["locations"]
total = loc.count(**where)
rows = loc.find(order=["province", "branch"], limit=24, offset=(page - 1) * 24, **where)
result = {"total": total, "page": page, "more": page * 24 < total,
          "items": [{"branch": r["branch"], "province": r["province"], "district": (r.get("type") or "") + " · " + (r.get("district") or ""),
                     "phone": r.get("phone") or "", "hub": bool(r.get("hub"))} for r in rows]}
'''


def build(spec, M, images):
    from apps.sitebuilder.formbuilder import clean_schema

    imgs = [m.pk for m in images]
    url = lambda i: images[i % len(images)].url  # noqa: E731

    def form(name, fields, **kw):
        slug = kw.pop("slug", slugify(name))
        f = M.SiteForm.objects.create(name=name, slug=slug, fields=[], **kw)
        f.fields = clean_schema(fields, form_ids=set(M.SiteForm.objects.values_list("id", flat=True)))
        f.save()
        return f

    def entries(f, rows, published=True, source="admin", spread=60, read_ratio=.6):
        M.FormEntry.objects.bulk_create([M.FormEntry(form=f, data=d, is_published=published(i) if callable(published) else published,
                                                     source=source, is_read=R.random() < read_ratio) for i, d in enumerate(rows)], batch_size=500)
        for pk in M.FormEntry.objects.filter(form=f).values_list("id", flat=True):
            M.FormEntry.objects.filter(pk=pk).update(created_at=days_ago(R.randint(0, spread)))
        return f

    def comp(slug, name, html, css="", js=""):
        c = M.Component(slug=slug, name=name, draft_html=html, draft_css=css, draft_js=js)
        c.save()
        c.publish("seed@example.test")

    def page(path, title, body, desc="", css="", js="", **kw):
        p = M.Page.objects.filter(path=path).first() or M.Page(path=path)
        p.title, p.description = title, desc or spec["tagline"]
        p.draft_html, p.draft_css, p.draft_js = S.page_doc(body), PAGE_CSS + css, js
        for k, v in kw.items():
            setattr(p, k, v)
        p.save()
        p.publish("seed@example.test")
        return p

    def lead(i):
        n = person()
        return {"name": n, "email": S.email_of(n, i), "phone": phone()}

    # ---- shared components
    comp("site-header", "Site header", _header(spec), S.THEME_CSS % spec + S.HEADER_CSS + DROP_CSS, S.HEADER_JS + DROP_JS)
    svc_links = "".join(f'<li><a href="/services/{slug}">{n}</a></li>' for n, slug, _ in SERVICES)
    comp("site-footer", "Site footer", FOOTER % {**spec, "svc": svc_links}, S.FOOTER_CSS, S.FOOTER_JS)
    comp("feed-loader", "List loader", "", "", S.FEED_JS)

    # ---- data
    svc = form("Services", [F("Name", required=True, public=True), F("Slug", "slug", required=True, unique=True, public=True),
                            F("Summary", "textarea", public=True), F("Body", "richtext", public=True), F("Image", "image", public=True),
                            F("Position", "number", public=True, integer=True)], public_entries=True, accept_submissions=False,
               list_options={"ordering": ["position"]})
    entries(svc, [{"name": n, "slug": slug, "summary": s, "image": imgs[(i % 10) + 1], "position": i + 1, "body": (
        f"<p>{s}</p><img src=\"{url(i + 1)}\" alt=\"\"><h2>How it works</h2><p>Book online, in the app or by phone. Every hand-over is scanned, "
        "and you and your customer get an SMS at each step.</p><h2>Who it's for</h2><p>Online sellers, shops, factories and offices of any size. "
        "Volume customers get monthly rates and a named account manager.</p><ul><li>Pick-up from your door</li><li>Live tracking</li>"
        "<li>Cash on delivery settled twice a week</li><li>Returns handled for you</li></ul>")} for i, (n, slug, s) in enumerate(SERVICES)])

    loc = form("Locations", [F("Branch", required=True, public=True), F("Province", "select", options=list(REGIONS), public=True, required=True),
                             F("Type", "select", options=BRANCH_TYPES, public=True), F("District", public=True),
                             F("Phone", "phone", public=True), F("Hub", "checkbox", public=True)], public_entries=True, accept_submissions=False)
    rows = [{"branch": "Head office, Sinamangal", "province": "Kathmandu Valley", "type": "Branch office", "district": "Kathmandu", "phone": spec["phone"], "hub": True},
            {"branch": "Fulfilment centre, Balkumari", "province": "Kathmandu Valley", "type": "Fulfilment centre", "district": "Lalitpur", "phone": "01-5000124", "hub": True},
            {"branch": "Freight yard, Balaju", "province": "Kathmandu Valley", "type": "Freight office", "district": "Kathmandu", "phone": "01-5000125", "hub": True}]
    for prov, n in REGIONS.items():
        for j in range(n - (3 if prov == "Kathmandu Valley" else 0)):
            city = R.choice(CITIES)
            rows.append({"branch": f"{city} {['Chowk', 'Bazaar', 'Road', 'Tole', 'Gate', 'Line'][j % 6]} {j + 1}", "province": prov,
                         "type": BRANCH_TYPES[0] if j % 4 else BRANCH_TYPES[1], "district": city, "phone": phone(), "hub": j % 4 == 0})
    entries(loc, rows)

    statuses = ["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Delivered", "Delivered", "Returned"]
    ship = form("Shipments", [F("Tracking code", required=True, unique=True), F("Status", "select", required=True,
                              options=["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Returned"]),
                              F("From", required=True), F("To", required=True), F("Receiver", required=True), F("Receiver phone", "phone"),
                              F("COD amount", "number"), F("Updated", "date")], accept_submissions=False)
    entries(ship, [{"tracking_code": f"DK{200000 + i}", "status": R.choice(statuses), "from": R.choice(CITIES[:4]), "to": R.choice(CITIES),
                    "receiver": person(), "receiver_phone": phone(), "cod_amount": R.choice([0, 0, 650, 1100, 2400, 4999]),
                    "updated": str(date.today() - timedelta(days=R.randint(0, 20)))} for i in range(2000)], spread=90)

    enquiry_services = ["Express delivery (van, same day)", "Parcel delivery inside the valley", "Parcel delivery outside the valley",
                        "Vehicle hire", "Full truck load", "Warehousing", "Home or office moving"]
    enq = form("Business enquiries", [F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone", required=True),
                                      F("Location", required=True), F("Services", "checkboxes", options=enquiry_services),
                                      F("Anything else?", "textarea", key="requirement")],
               accept_submissions=True, submit_label="Send", slug="enquiries")
    entries(enq, [{**lead(i), "location": R.choice(CITIES), "services": R.sample(enquiry_services, R.randint(1, 3)),
                   "requirement": R.choice(["About 500 parcels a month", "Daily pick-up from Kalanki", "", "Need a warehouse quote"])}
                  for i in range(160)], published=False, source="website", read_ratio=.5)

    jobs = form("Job applications", [F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone", required=True),
                                     F("Position", "select", options=["Rider", "Hub associate", "Truck driver", "Customer care", "Software engineer"], required=True),
                                     F("CV", "file"), F("Why Doko?", "textarea", key="why")], accept_submissions=True, submit_label="Apply")
    entries(jobs, [{**lead(i), "position": R.choice(["Rider", "Rider", "Hub associate", "Customer care", "Software engineer"]),
                    "why": "I want steady work close to home."} for i in range(70)], published=False, source="website")

    griev = form("Grievances", [F("Your name"), F("Phone or email"), F("About", "select", required=True,
                                options=["Delivery or service", "Safety", "Environment", "Workplace conduct", "Other"]),
                                F("What happened?", "textarea", required=True, key="what_happened"), F("Stay anonymous", "checkbox")],
                 accept_submissions=True, submit_label="Send in confidence")
    entries(griev, [{"about": R.choice(["Delivery or service", "Safety", "Other"]), "what_happened": "A rider drove too fast in our lane.",
                     "stay_anonymous": True} for _ in range(6)], published=False, source="website")

    cats = form("Blog categories", [F("Name", required=True, public=True), F("Slug", "slug", unique=True, public=True)],
                public_entries=True, accept_submissions=False)
    entries(cats, [{"name": n, "slug": slugify(n)} for n in ["Seller tips", "News", "Life at Doko"]])
    cat_ids = list(M.FormEntry.objects.filter(form=cats).values_list("id", flat=True))
    blog = form("Blog posts", [F("Title", required=True, public=True), F("Slug", "slug", required=True, unique=True, public=True),
                               F("Summary", "textarea", public=True), F("Body", "richtext", public=True), F("Cover", "image", public=True),
                               F("Category", "link", target=cats.pk, public=True), F("Published on", "date", public=True)],
                public_entries=True, accept_submissions=False, list_options={"ordering": ["-published_on"]})
    titles = ["Getting ready for the festival rush", "Packing glass and ceramics safely", "New hub opens in Itahari",
              "Cash on delivery, step by step", "Selling on social media: a delivery checklist", "A day with our Pokhara riders",
              "How we cut late deliveries by a third", "Road safety week at Doko"]
    entries(blog, [{"title": t, "slug": slugify(t), "summary": f"{t}: what we learned and what you can do.", "cover": imgs[(i % 12) + 4],
                    "category": cat_ids[i % 3], "published_on": str(date.today() - timedelta(days=i * 9)),
                    "body": f"<p>{t}. Here is what thousands of deliveries have taught us.</p><img src=\"{url(i + 4)}\" alt=\"\">"
                            "<h2>The short version</h2><p>Plan ahead, label clearly and check the receiver's phone number.</p>"} for i, t in enumerate(titles)])

    M.Algorithm.objects.create(name="Track a parcel", slug="track", login_required=False, code=S.TRACK_CODE)
    M.Algorithm.objects.create(name="Find a branch", slug="branches", login_required=False, code=BRANCH_CODE)
    M.Algorithm.objects.create(name="Shipment report", slug="shipment-report", login_required=True, code=S.REPORT_CODE)

    # ---- pages
    faq = [("What does Doko do?", "Door-to-door parcels, vans and trucks on demand, city-to-city freight, warehousing and moving, for businesses and people."),
           ("Which places do you deliver to?", "All 77 districts, through 180 branches and hubs."),
           ("Do you collect cash on delivery?", "Yes. Riders collect from your customer and we settle into your bank account twice a week."),
           ("I sell on Facebook and TikTok. Can I use Doko?", "Yes. Fulfilment covers pick-up, COD, tracking and returns, with no minimum volume."),
           ("Do you have warehouses?", "A 25,000 sq ft fulfilment centre in Balkumari, monitored around the clock."),
           ("How do I track a parcel?", "Enter the code from your SMS on the Track page.")]
    features = [("Hubs everywhere", "Offices, hubs and warehouses in 180 places, so pick-ups are close to you."),
                ("Live tracking", "Every scan from pick-up to doorstep shows up for you and your customer."),
                ("Our own software", "Routing, rider apps and seller dashboards we build and run ourselves."),
                ("Seven years on the road", "Lessons from millions of deliveries for sellers, SMEs and large firms.")]
    page("/", spec["name"], f"""
<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Courier · Freight · Warehousing</span>
<h1>Moving Nepal's businesses, district by district</h1><p class="lead">Door-to-door delivery, vans and trucks on demand, freight and warehousing,
reaching 3,500+ places in all 77 districts.</p>
<div class="actions"><a class="btn" href="/contact">Get started</a><a class="btn btn--ghost" href="/track">Track your parcel</a></div></div>
<img src="{url(0)}" alt="A rider loading parcels into a van" width="640" height="480"></div></section>
<section><div class="wrap" style="text-align:center"><h2>3 million+ orders delivered for sellers, brands, factories and offices</h2>
<div class="logos">{"".join(f"<span>{c}</span>" for c in CLIENTS)}</div></div></section>
<section class="soft"><div class="wrap"><span class="eyebrow">Our services</span><h2>Built for every kind of delivery</h2><p class="lead">From one parcel to a full truck.</p>
<div class="grid" data-feed="services" data-limit="7" data-title="name" data-text="summary" data-img="image" data-link="/services/{{slug}}"></div></div></section>
<section><div class="wrap split"><img src="{url(2)}" alt="" width="640" height="400"><div><span class="eyebrow">About Doko</span><h2>Logistics, rebuilt around software</h2>
<p class="lead">First mile to last, inside cities and between them, run on systems we write ourselves.</p>
<div class="tags">{"".join(f'<span class="pill">{t}</span>' for t in ["E-commerce", "Retail", "Manufacturing", "Construction", "Pharma", "Parcels"])}</div>
<a class="btn btn--ghost" href="/about">Learn more</a></div></div></section>
<section class="soft"><div class="wrap"><h2>Numbers that grow your business</h2>{stats_html([("3M+", "orders delivered"), ("3,500+", "places served"), ("6K", "delivery partners"), ("25K", "sq ft of warehousing")])}</div></section>
<section><div class="wrap"><h2>What our customers say</h2>{quotes_html([
    ("Two years with Doko and our parcels arrive on time. Their team picks up the phone.", "Operations lead, Gorkha Gadgets"),
    ("Our returns used to be chaos. Now they come back sorted, with a report.", "Founder, Kalpana Fashion"),
    ("Fair prices and quick replies. We moved all our outside-valley orders to them.", "Manager, Sagarmatha Tea")])}</div></section>
<section class="soft"><div class="wrap"><span class="eyebrow">Why Doko</span><h2>Network, software and experience working together</h2>
<div class="grid">{"".join(f'<div class="feat"><b>0{i + 1}</b><h3>{t}</h3><p>{d}</p></div>' for i, (t, d) in enumerate(features))}</div>
<div class="actions"><a class="btn btn--ghost" href="/technology">Our technology</a></div></div></section>
<section><div class="wrap split"><div><span class="eyebrow">Coverage</span><h2>Delivering in all 77 districts</h2>
<p class="lead">3,500+ places through 180 branches and hubs: the valley, Pokhara, Chitwan, Butwal, Biratnagar, Dharan, Birgunj, Nepalgunj, Dhangadhi, and the hills and mountains between.</p>
<ul class="ticks"><li>Cash on delivery</li><li>Live tracking</li><li>Returns handled</li><li>Pick-up from your door</li></ul>
<a class="btn" href="/locations">See all branches</a></div>{stats_html([("3,500+", "places"), ("180", "branches & hubs"), ("77", "districts")])}</div></section>
<section class="soft" id="faq"><div class="wrap"><h2>Frequently asked questions</h2>{faq_html(faq)}</div></section>
<section><div class="wrap"><div class="app"><h2>Delivery in your pocket</h2><p class="lead">Book, track and find a branch in the Doko app.</p>
<div class="actions"><a class="btn" href="/contact">App Store (coming soon)</a><a class="btn" href="/contact">Google Play (coming soon)</a></div></div></div></section>
<section><div class="wrap"><h2>From the blog</h2><div class="grid" data-feed="blog-posts" data-limit="3" data-title="title" data-text="summary" data-img="cover" data-tag="category" data-link="/blog/{{slug}}"></div></div></section>""",
         schema_type="Organization")

    founders = [("Bimala Karki", "Co-founder & Managing Director", "We started with three riders and one idea: anyone in Nepal should be able to send anything, anywhere, from a phone, and know what it costs."),
                ("Sanjay Pradhan", "Co-founder & Chair", "A logistics company is its people: riders, drivers, hub teams and customers. We grow when they do.")]
    values = [("Customers first", "We keep our promises and tell the truth when we can't."), ("Respect", "For every colleague, partner and road user."),
              ("Ownership", "Each parcel has a name next to it."), ("Better every day", "We fix the process, not just the problem."), ("Quality", "Done right, the first time.")]
    page("/about", "About us", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">About us</span><h1>Logistics, rebuilt around software</h1>
<p class="lead">Doko started in 2019 with three riders in Kathmandu. Today we run parcels, vans, trucks up to 20 tons and warehouses across Nepal.</p></div>
<img src="{url(3)}" alt="" width="640" height="480"></div></section>
<section id="team"><div class="wrap"><h2>A word from our founders</h2><div class="grid">{"".join(f'<figure class="quote"><p>“{q}”</p><cite>{n}, {r}</cite></figure>' for n, r, q in founders)}</div></div></section>
<section class="soft"><div class="wrap"><h2>What we value</h2><div class="grid">{"".join(f'<div class="feat"><h3>{t}</h3><p>{d}</p></div>' for t, d in values)}</div></div></section>
<section><div class="wrap"><h2>Where to find us</h2><div class="grid">
<div class="feat"><h3>Head office</h3><p>Sinamangal, Kathmandu<br>{spec['phone']}</p></div><div class="feat"><h3>Fulfilment centre</h3><p>Balkumari, Lalitpur<br>01-5000124</p></div>
<div class="feat"><h3>Freight yard</h3><p>Balaju, Kathmandu<br>01-5000125</p></div></div>
<div class="actions"><a class="btn" href="/contact">Contact us</a><a class="btn btn--ghost" href="/locations">Branches outside the valley</a></div></div></section>""")

    page("/services", "Services", """<section class="hero"><div class="wrap"><span class="eyebrow">Services</span><h1>One partner for every delivery</h1>
<p class="lead">Pick what you need, or ask us to combine them.</p></div></section>
<section><div class="wrap"><div class="grid" data-feed="services" data-limit="20" data-title="name" data-text="summary" data-img="image" data-link="/services/{slug}"></div></div></section>""")
    page("/services/*", "Service", """<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Service</span><h1>{{ entry.name }}</h1>
<p class="lead">{{ entry.summary }}</p><div class="actions"><a class="btn" href="/contact">Ask for a quote</a><a class="btn btn--ghost" href="/services">All services</a></div></div>
<x-if entry="image"><img src="{{ entry.image }}" alt="{{ entry.name }}"></x-if></div></section><section><div class="wrap prose">{{ entry.body }}</div></section>""",
         source_form=svc, source_field="slug", schema_type="Service")

    regions = "".join(f"<option>{p}</option>" for p in REGIONS)
    types = "".join(f"<option>{t}</option>" for t in BRANCH_TYPES)
    page("/locations", "Branches across Nepal", f"""<section class="hero"><div class="wrap"><span class="eyebrow">Our presence</span><h1>We deliver to 3,500+ places across Nepal</h1>
{stats_html([("180", "branches & hubs"), ("3,500+", "places"), ("77", "districts"), ("7", "provinces")])}</div></section>
<section><div class="wrap"><form class="branch-find" role="search"><label>Region <select name="province"><option value="">All of Nepal</option>{regions}</select></label>
<label>Type <select name="type"><option value="">Any</option>{types}</select></label><label>Search <input name="q" placeholder="Town or branch"></label></form>
<p class="branch-count" aria-live="polite"></p><ul class="branch-list grid"></ul><button class="btn btn--ghost branch-more" hidden>Show more</button>
<p class="lead" style="margin-top:32px">Not on the list? <a href="/contact">Ask us to cover your area.</a></p></div></section>""",
         css=""".branch-find{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}.branch-find label{display:grid;gap:4px;font-weight:700;font-size:.85rem}
.branch-find select,.branch-find input{padding:.7rem;border:1px solid var(--line);border-radius:12px;font:inherit;min-width:200px}
.branch-list{list-style:none;padding:0}.branch-list li{padding:16px;border:1px solid var(--line);border-radius:14px;display:grid;gap:2px}""",
         js=S.BRANCH_JS.replace("'&q='", "'&type='+encodeURIComponent(f.elements.type.value)+'&q='"))

    page("/track", "Track your parcel", """<section class="hero"><div class="wrap" style="max-width:640px"><span class="eyebrow">Tracking</span><h1>Track your parcel</h1>
<p class="lead">Enter the tracking code from the SMS we sent when your parcel was booked, for example DK200042.</p>
<form class="track-form"><label for="code" class="sr">Tracking code</label><input id="code" name="code" required placeholder="DK200042" autocomplete="off">
<button class="btn">Track</button></form><div class="track-result" aria-live="polite"></div></div></section>""",
         css=""".track-form{display:flex;gap:10px;margin-top:20px}.track-form input{flex:1;padding:.9rem 1rem;border:2px solid var(--line);border-radius:999px;font:inherit;text-transform:uppercase}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}.track-result{margin-top:24px}.track-card{padding:22px;border-radius:18px;background:#fff;border:1px solid var(--line)}
.track-steps{display:flex;gap:6px;margin-top:14px}.track-steps span{flex:1;height:8px;border-radius:9px;background:var(--line)}.track-steps span.on{background:var(--accent)}""",
         js=S.TRACK_JS)

    page("/technology", "Technology", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Technology</span><h1>Software that knows Nepal's roads</h1>
<p class="lead">Routing, rider apps, hub scanning and seller dashboards, built by our own team in Kathmandu.</p></div><img src="{url(5)}" alt=""></div></section>
<section><div class="wrap grid">{"".join(f'<div class="feat"><b>0{i + 1}</b><h3>{t}</h3><p>{d}</p></div>' for i, (t, d) in enumerate([
    ("Scan every hand-over", "Nothing moves without a scan, so nothing goes missing."), ("Plan the route", "Riders get the shortest route that respects delivery windows."),
    ("Tell the customer", "SMS at each step, in Nepali or English."), ("Seller dashboard", "Book, print labels, see COD and download reports.")]))}</div></section>""")

    page("/impact", "Impact", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Impact</span><h1>Delivering responsibly</h1>
<p class="lead">Our impact team looks after the environment, our people and everyone's safety on the road.</p></div><img src="{url(6)}" alt=""></div></section>
<section><div class="wrap split"><div><h2>Environment and social management</h2><p>We assess environmental and social risks before opening a hub or a route, and review them every year.</p>
<ul class="ticks"><li>Understand the risks</li><li>Manage them better</li><li>Share what works</li></ul></div>
<div><h2>Health and safety</h2><ul class="ticks"><li>Rider and driver safety training</li><li>Hazard checks at every hub</li><li>Helmets, jackets and insurance</li>
<li>Occupational health support</li><li>Emergency drills</li></ul></div></div></section>
<section class="soft"><div class="wrap"><h2>Our policies</h2><div class="tags">{"".join(f'<span class="pill">{p}</span>' for p in [
    "Supply chain", "Waste", "Emergency response", "Incident investigation", "Stakeholder engagement", "Air and noise", "Road safety",
    "Vehicle maintenance", "Warehouse safety", "Anti-harassment", "Period leave"])}</div></div></section>
<section><div class="wrap split"><div><h2>Raise a concern</h2><p class="lead">Anyone can tell us about a problem: customers, neighbours, riders or staff.
You can stay anonymous. Environmental and safety concerns go to our impact lead; everything else to our stakeholder officer.</p></div>
<div><x-form name="grievances"></x-form></div></div></section>""")

    page("/careers", "Careers", """<section class="hero"><div class="wrap"><span class="eyebrow">Careers</span><h1>Move Nepal with us</h1>
<p class="lead">Riders, drivers, hub teams, customer care and engineers. Fair pay, insurance and training from day one.</p></div></section>
<section><div class="wrap" style="max-width:640px"><x-form name="job-applications"></x-form></div></section>""")

    offices = [("Kathmandu", "Balkumari"), ("Pokhara", "Prithvi Chowk"), ("Chitwan", "Bharatpur-10"), ("Butwal", "Traffic Chowk")]
    page("/contact", "Contact", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Reach us</span><h1>Make Doko your logistics partner</h1>
<p class="lead">Fill in this short form and we'll call you back within one working day.</p>
<p><b>Enquiries</b><br><a href="mailto:{spec['email']}">{spec['email']}</a></p><p><b>Customer care</b><br>{spec['phone']} · 01-5000126</p><p><b>Head office</b><br>{spec['address']}</p></div>
<div id="contact-form"><x-form name="enquiries"></x-form></div></div></section>
<section class="soft"><div class="wrap"><h2>Visit us</h2><div class="grid">{"".join(
    f'<a class="card" href="/locations"><img src="{url(7 + i)}" alt="" width="640" height="400"><div class="card__body"><h3>{c}</h3><p class="card__meta">{a}</p></div></a>'
    for i, (c, a) in enumerate(offices))}</div></div></section>""", schema_type="ContactPage")

    page("/blog", "Blog", """<section class="hero"><div class="wrap"><span class="eyebrow">Blog</span><h1>News, tips and stories</h1></div></section>
<section><div class="wrap"><div class="grid" data-feed="blog-posts" data-limit="12" data-title="title" data-text="summary" data-img="cover" data-tag="category" data-link="/blog/{slug}"></div></div></section>""")
    page("/blog/*", "Blog post", """<article><section class="hero"><div class="wrap prose"><span class="pill">{{ entry.category }}</span><h1>{{ entry.title }}</h1>
<p class="lead">{{ entry.summary }}</p><p class="card__meta">{{ entry.published_on|date }}</p></div></section>
<section><div class="wrap prose"><x-if entry="cover"><img src="{{ entry.cover }}" alt=""></x-if>{{ entry.body }}</div></section></article>""",
         source_form=blog, source_field="slug", schema_type="BlogPosting")
    for path, title in [("/privacy", "Privacy policy"), ("/terms", "Terms and conditions")]:
        page(path, title, f"""<section><div class="wrap prose"><h1>{title}</h1><p>This is a test site. This page stands in for the real {title.lower()}.</p></div></section>""")
    page("/not-found", "Page not found", """<section class="hero"><div class="wrap" style="text-align:center"><h1>We couldn't find that page</h1>
<p class="lead" style="margin-inline:auto">It may have moved. Try the home page or track a parcel.</p><div class="actions" style="justify-content:center">
<a class="btn" href="/">Home</a><a class="btn btn--ghost" href="/track">Track</a></div></div></section>""", noindex=True)


class Command(BaseCommand):
    help = "LOCAL ONLY: register the Doko Logistics test tenant (courier-style site with made-up content)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Drop and recreate this one test site.")

    def handle(self, reset=False, **o):
        import os

        if not settings.DEBUG or os.environ.get("APP_ENV", "local") != "local":
            raise CommandError("seed_courier_site runs only on a local machine (DEBUG on, APP_ENV=local).")
        from apps.billing.models import Plan
        from apps.tenants import services
        from apps.tenants.models import Tenant

        spec = SPEC
        plans = Plan.objects.filter(is_active=True).order_by("pk")
        plan = plans.filter(duration_unit="year").first() or plans.first()
        if not plan:
            raise CommandError("Create a plan in the portal first.")
        existing = Tenant.objects.filter(schema_name=services.schema_for(spec["sub"])).first()
        if existing and not reset:
            self.stdout.write(f"  {spec['sub']}: exists, skipped (use --reset to recreate)")
            return
        if existing:
            client = existing.client
            existing.delete(force_drop=True)
            if client and not client.sites.exists():
                client.delete()
        pw = secrets.token_urlsafe(14)
        email = f"owner@{spec['sub']}.example.test"
        tenant = services.create_tenant(
            site={"name": spec["name"], "subdomain": spec["sub"]},
            client={"name": spec["name"], "email": spec["email"], "phone": spec["phone"], "address": spec["address"], "notes": "Test site (seed_courier_site)"},
            contacts=[{"name": "Bimala Karki", "phone": "9800000001", "position": "Managing Director"}], custom_domains=[], plan=plan,
            starts_on=timezone.localdate(), owner={"email": email, "password": pw, "full_name": "Bimala Karki"})
        services.save_login(tenant, f"editor@{spec['sub']}.example.test", pw + "e", "Site editor")
        with schema_context(tenant.schema_name):
            self.fill(spec)
        connection.set_schema_to_public()
        S.Command().write_credentials([(spec, email, pw)])
        self.stdout.write(self.style.SUCCESS(f"Registered http://{spec['sub']}.localhost:8000 (owner {email}). Password is in LOCAL_CREDENTIALS.md."))

    def fill(self, spec):
        from apps.sitebuilder import dashboard as dash
        from apps.sitebuilder import models as M
        from apps.sitebuilder.history import acting_as

        with acting_as("setup: seed_courier_site"):
            c1, c2 = S.hex_rgb(spec["accent"]), S.hex_rgb(spec["accent2"])
            images = []
            for i in range(spec["images"]):
                t = f"{spec['name']} photo {i + 1}"
                m = M.MediaFile(title=t, slug=M.MediaFile.unique_slug(t), ext=".png", name=f"photo-{i + 1}.png", content_type="image/png",
                                uploaded_by="seed@example.test")
                data = S.png(320, 200, c1 if i % 2 else c2, c2 if i % 2 else c1, f"{spec['sub']}{i}")
                m.size = len(data)
                m.file.save(f"photo-{i + 1}.png", ContentFile(data), save=False)
                m.save()
                images.append(m)
            build(spec, M, images)
            cfg = M.SiteSettings.load()
            cfg.coming_soon = False  # new sites start as "coming soon"; this one is live
            cfg.dashboard_mode = "custom"
            cfg.dashboard = dash.clean(S.DASHBOARDS["logistics"], list(M.SiteForm.objects.values_list("slug", flat=True)))
            cfg.save()
            seo = M.SeoSettings.load()
            seo.site_name, seo.title_suffix, seo.description = spec["name"], f" | {spec['name']}", spec["tagline"]
            seo.share_image, seo.logo = images[0], images[1]
            seo.phone, seo.email, seo.street, seo.city, seo.country = spec["phone"], spec["email"], "Sinamangal", "Kathmandu", "NP"
            seo.llms_enabled, seo.llms_summary = True, spec["tagline"]
            seo.save()
        self.stdout.write(f"  {spec['sub']}: {M.SiteForm.objects.count()} forms, {M.FormEntry.objects.count()} entries, {M.Page.objects.count()} pages")

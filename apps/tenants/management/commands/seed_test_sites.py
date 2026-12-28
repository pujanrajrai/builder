"""LOCAL ONLY: create 10 realistic test sites (different sectors) with data, pages,
components, algorithms, SEO, files and dashboards, to test the builder end to end.

    ./scripts/local.sh manage seed_test_sites            # create the ones that are missing
    ./scripts/local.sh manage seed_test_sites --reset    # drop and recreate these 10 only

Logins (owner@<subdomain>.example.test, random passwords) go to LOCAL_CREDENTIALS.md,
which is git-ignored. All names, copy and pictures are made up.
"""
import json
import random
import secrets
import struct
import zlib
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone
from django_tenants.utils import schema_context

R = random.Random(2026)
FIRST = ["Aarati", "Bikash", "Sita", "Ramesh", "Pooja", "Suman", "Anita", "Dipesh", "Kabita", "Rajan", "Sabina", "Nabin",
         "Gita", "Prakash", "Manisha", "Sujan", "Rita", "Kiran", "Asmita", "Bishal", "Sarita", "Rohan", "Laxmi", "Anil"]
LAST = ["Shrestha", "Gurung", "Thapa", "Maharjan", "Rai", "Tamang", "Karki", "Adhikari", "Joshi", "Magar", "Bhandari",
        "Sharma", "Pradhan", "Limbu", "Shakya", "Bajracharya", "Khadka", "Poudel"]
CITIES = ["Kathmandu", "Lalitpur", "Bhaktapur", "Pokhara", "Chitwan", "Butwal", "Biratnagar", "Dharan", "Hetauda",
          "Nepalgunj", "Dhangadhi", "Birgunj", "Janakpur", "Itahari", "Damak", "Tansen"]


def person():
    return f"{R.choice(FIRST)} {R.choice(LAST)}"


def phone():
    return f"98{R.randint(40, 69)}{R.randint(100000, 999999)}"


def email_of(name, n):
    return f"{name.lower().replace(' ', '.')}{n}@example.test"


def slugify(s):
    import re

    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def days_ago(n):
    return timezone.now() - timedelta(days=n, hours=R.randint(0, 23), minutes=R.randint(0, 59))


# ---------------------------------------------------------------- pictures (no Pillow needed)
def png(w, h, c1, c2, seed):
    """A soft two-colour gradient with a few circles: a stand-in for a photo."""
    rnd = random.Random(seed)
    blobs = [(rnd.randint(0, w), rnd.randint(0, h), rnd.randint(h // 6, h // 2)) for _ in range(3)]
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            t = (x / w + y / h) / 2
            px = [int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)]
            for bx, by, br in blobs:
                if (x - bx) ** 2 + (y - by) ** 2 < br * br:
                    px = [min(255, v + 28) for v in px]
            row += bytes(px)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- shared theme
THEME_CSS = """
:root{--accent:%(accent)s;--accent-2:%(accent2)s;--ink:#14161a;--muted:#5b6170;--line:#e6e8ee;--bg:#fff;--soft:%(soft)s;
--radius:16px;--font:%(font)s;--display:%(display)s}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;font:16px/1.6 var(--font);color:var(--ink);background:var(--bg)}
img{max-width:100%%;display:block}a{color:inherit}
.wrap{width:min(1160px,100%% - 40px);margin-inline:auto}
.btn{display:inline-flex;align-items:center;gap:.5rem;padding:.8rem 1.3rem;border-radius:999px;background:var(--accent);color:#fff;
font-weight:700;text-decoration:none;border:0;cursor:pointer;transition:transform .15s,box-shadow .15s}
.btn:hover{transform:translateY(-1px);box-shadow:0 8px 24px -8px var(--accent)}.btn:focus-visible{outline:3px solid var(--accent-2);outline-offset:3px}
.btn--ghost{background:transparent;color:var(--ink);box-shadow:inset 0 0 0 2px var(--line)}
.eyebrow{display:inline-block;font-size:.8rem;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
h1,h2,h3{font-family:var(--display);line-height:1.15;letter-spacing:-.01em;margin:.2em 0 .4em}
h1{font-size:clamp(2.1rem,5vw,3.6rem)}h2{font-size:clamp(1.6rem,3.4vw,2.4rem)}h3{font-size:1.15rem}
.lead{font-size:1.15rem;color:var(--muted);max-width:60ch}
section{padding:clamp(48px,8vw,96px) 0}.soft{background:var(--soft)}
.grid{display:grid;gap:20px;grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.card{background:#fff;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;display:flex;flex-direction:column;
text-decoration:none;transition:transform .2s,box-shadow .2s}.card:hover{transform:translateY(-3px);box-shadow:0 18px 40px -22px rgba(0,0,0,.35)}
.card img{aspect-ratio:16/10;object-fit:cover;width:100%%;height:auto;background:var(--soft)}.card__body .pill{justify-self:start}.card__body{padding:18px 20px 22px;display:grid;gap:6px}
.card__meta{font-size:.85rem;color:var(--muted)}.card__price{font-weight:800;color:var(--accent)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:16px}
.stat{padding:22px;border-radius:var(--radius);background:#fff;border:1px solid var(--line)}.stat b{display:block;font-size:2.2rem;font-family:var(--display);color:var(--accent)}
.faq details{border-bottom:1px solid var(--line);padding:16px 0}.faq summary{cursor:pointer;font-weight:700;list-style:none}.faq summary::after{content:"+";float:right;color:var(--accent)}
.faq details[open] summary::after{content:"–"}.faq p{color:var(--muted);margin:.6em 0 0}
.quote{padding:24px;border-radius:var(--radius);background:#fff;border:1px solid var(--line)}.quote p{margin:0 0 12px}.quote cite{font-style:normal;font-weight:700;color:var(--muted)}
.hero{padding:clamp(56px,10vw,120px) 0;background:radial-gradient(1200px 500px at 85%% -10%%,var(--soft),transparent),linear-gradient(180deg,#fff,var(--soft))}
.hero__grid{display:grid;gap:40px;align-items:center;grid-template-columns:1.1fr .9fr}.hero__grid img{border-radius:24px;aspect-ratio:4/3;object-fit:cover;width:100%%;height:auto;box-shadow:0 30px 60px -30px rgba(0,0,0,.4)}
.actions{display:flex;flex-wrap:wrap;gap:12px;margin-top:24px}
.prose{max-width:72ch}.prose img{border-radius:12px}.prose h2{margin-top:1.6em}
.pill{display:inline-block;padding:.2rem .7rem;border-radius:999px;background:var(--soft);color:var(--accent);font-weight:700;font-size:.8rem}
.empty{padding:40px;text-align:center;color:var(--muted);border:2px dashed var(--line);border-radius:var(--radius)}
.skeleton{min-height:260px;border-radius:var(--radius);background:linear-gradient(90deg,var(--soft),#fff,var(--soft));background-size:200%% 100%%;animation:sk 1.2s infinite}
@keyframes sk{to{background-position:-200%% 0}}
.bf-form{--bf-accent:var(--accent);--bf-radius:12px}
@media (max-width:820px){.hero__grid{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

HEADER_HTML = """<header class="site-header"><div class="wrap site-header__in">
  <a href="/" class="site-header__logo"><span class="site-header__mark" aria-hidden="true">%(mark)s</span>%(name)s</a>
  <button class="site-header__toggle" aria-expanded="false" aria-controls="site-nav">Menu</button>
  <nav id="site-nav" class="site-header__nav" aria-label="Main">%(nav)s</nav>
</div></header>"""
HEADER_CSS = """.site-header{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.88);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.site-header__in{display:flex;align-items:center;gap:20px;min-height:68px}.site-header__logo{display:flex;align-items:center;gap:10px;font-weight:800;text-decoration:none;font-size:1.1rem}
.site-header__mark{display:grid;place-items:center;width:36px;height:36px;border-radius:10px;background:var(--accent);color:#fff}
.site-header__nav{margin-left:auto;display:flex;gap:4px;flex-wrap:wrap}.site-header__nav a{padding:.5rem .8rem;border-radius:999px;text-decoration:none;font-weight:600;color:var(--muted)}
.site-header__nav a:hover,.site-header__nav a[aria-current]{color:var(--ink);background:var(--soft)}.site-header__nav a.site-header__cta{background:var(--accent);color:#fff}
.site-header__toggle{display:none;margin-left:auto;border:1px solid var(--line);background:#fff;border-radius:999px;padding:.45rem .9rem;font-weight:700}
@media (max-width:820px){.site-header__toggle{display:block}.site-header__nav{display:none;position:absolute;inset:68px 0 auto;background:#fff;flex-direction:column;padding:12px 20px;border-bottom:1px solid var(--line)}
.site-header__nav.is-open{display:flex}}"""
HEADER_JS = """document.querySelectorAll('.site-header').forEach(function(h){var b=h.querySelector('.site-header__toggle'),n=h.querySelector('.site-header__nav');if(!b||!n)return;
b.addEventListener('click',function(){var o=n.classList.toggle('is-open');b.setAttribute('aria-expanded',o)});
n.querySelectorAll('a').forEach(function(a){if(a.getAttribute('href')===location.pathname)a.setAttribute('aria-current','page')})});"""

FOOTER_HTML = """<footer class="site-footer"><div class="wrap site-footer__grid">
  <div><p class="site-footer__brand">%(name)s</p><p>%(tagline)s</p><p>%(address)s<br><a href="tel:%(phone)s">%(phone)s</a> · <a href="mailto:%(email)s">%(email)s</a></p></div>
  %(cols)s
</div><div class="wrap site-footer__legal">© <span data-year></span> %(name)s. All rights reserved.</div></footer>"""
FOOTER_CSS = """.site-footer{background:#101317;color:#c9cdd6;padding:56px 0 24px;margin-top:0}.site-footer a{color:#fff;text-decoration:none}.site-footer a:hover{text-decoration:underline}
.site-footer__grid{display:grid;gap:32px;grid-template-columns:2fr repeat(auto-fit,minmax(150px,1fr))}.site-footer__brand{font-weight:800;color:#fff;font-size:1.2rem}
.site-footer h4{color:#fff;margin:0 0 10px}.site-footer ul{list-style:none;padding:0;margin:0;display:grid;gap:6px}
.site-footer__legal{border-top:1px solid #262b33;margin-top:32px;padding-top:18px;font-size:.85rem}"""
FOOTER_JS = """document.querySelectorAll('.site-footer [data-year]').forEach(function(y){y.textContent=new Date().getFullYear()});"""

# One small loader for every list on every page: <div data-feed="form-id" data-limit="6" …>
FEED_JS = r"""(function(){
function val(e,k){var v=e[k];if(v==null)return'';if(typeof v==='object'&&!Array.isArray(v))return v.url||v.label||'';if(Array.isArray(v))return v.map(function(x){return x.label||x}).join(', ');return String(v)}
function card(box,e){var a=document.createElement(box.dataset.link?'a':'div');a.className='card';if(box.dataset.link)a.href=box.dataset.link.replace('{slug}',encodeURIComponent(val(e,'slug'))).replace('{id}',e.id);
var img=box.dataset.img&&val(e,box.dataset.img);if(img){var i=document.createElement('img');i.src=img;i.alt='';i.loading='lazy';i.width=640;i.height=400;a.appendChild(i)}
var b=document.createElement('div');b.className='card__body';if(box.dataset.tag&&val(e,box.dataset.tag)){var t=document.createElement('span');t.className='pill';t.textContent=val(e,box.dataset.tag);b.appendChild(t)}
var h=document.createElement('h3');h.textContent=val(e,box.dataset.title||'title');b.appendChild(h);
if(box.dataset.text){var p=document.createElement('p');p.className='card__meta';p.textContent=val(e,box.dataset.text).slice(0,160);b.appendChild(p)}
if(box.dataset.price&&val(e,box.dataset.price)){var pr=document.createElement('span');pr.className='card__price';pr.textContent=(box.dataset.prefix||'')+Number(val(e,box.dataset.price)).toLocaleString();b.appendChild(pr)}
a.appendChild(b);return a}
document.querySelectorAll('[data-feed]').forEach(function(box){var u='/forms/'+box.dataset.feed+'/entries.json?limit='+(box.dataset.limit||6)+(box.dataset.query?'&'+box.dataset.query:'');
box.innerHTML='<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>';
fetch(u).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){box.textContent='';if(!d.entries.length){var em=document.createElement('p');em.className='empty';em.textContent=box.dataset.empty||'Nothing here yet.';box.appendChild(em);return}
d.entries.forEach(function(e){box.appendChild(card(box,e))})}).catch(function(){box.textContent='';var em=document.createElement('p');em.className='empty';em.textContent='Could not load this list. Please refresh.';box.appendChild(em)})})})();"""


def faq_html(items):
    return '<div class="faq">' + "".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in items) + "</div>"


def stats_html(items):
    return '<div class="stats">' + "".join(f'<div class="stat"><b>{n}</b>{t}</div>' for n, t in items) + "</div>"


def quotes_html(items):
    return '<div class="grid">' + "".join(f'<figure class="quote"><p>“{q}”</p><cite>{w}</cite></figure>' for q, w in items) + "</div>"


def page_doc(body):
    return '<x-component name="site-header"></x-component>\n<main>\n' + body + '\n</main>\n<x-component name="site-footer"></x-component>\n<x-component name="feed-loader"></x-component>'


# ---------------------------------------------------------------- the 10 sites
def F(label, type="text", **kw):
    return {"label": label, "type": type, **kw}


SITES = []


def site(**kw):
    SITES.append(kw)
    return kw


# 1. Logistics, modelled on a national courier network (structure only; all copy is original)
LOG_SERVICES = [
    ("Door-to-door delivery", "Pick-up from your shop, delivery to any address in Nepal, with cash on delivery."),
    ("E-commerce fulfilment", "We store your stock, pack orders the same day and handle returns."),
    ("On-demand vehicles", "Bikes, vans and pick-ups booked by the hour for anything that can't wait."),
    ("Full-truck freight", "Dedicated trucks between cities and to the border points, tracked live."),
    ("Warehousing", "Racked, insured space in the valley with daily stock reports."),
    ("House & office moving", "Packing, loading and setting up again, with a fixed quote."),
    ("International shipping", "Documents and parcels to 200+ countries through our partners."),
]
PROVINCES = ["Koshi", "Madhesh", "Bagmati", "Gandaki", "Lumbini", "Karnali", "Sudurpashchim"]
site(sub="gati-logistics", name="Gati Logistics", sector="Logistics", accent="#e4572e", accent2="#ffb347", soft="#fff3ee",
     font="'Inter',system-ui,sans-serif", display="'Inter',system-ui,sans-serif", mark="G", mode="live",
     tagline="Deliveries to every district of Nepal, tracked from pick-up to doorstep.",
     address="Tinkune, Kathmandu 44600", phone="01-5970000", email="hello@gati.example.test",
     nav=[("/services", "Services"), ("/locations", "Locations"), ("/technology", "Technology"), ("/blog", "Blog"),
          ("/careers", "Careers"), ("/contact", "Contact"), ("/track", "Track")],
     images=48, dashboard="logistics")
site(sub="kathmandu-bakery", name="Kathmandu Bakery Co.", sector="Food & drink", accent="#b5651d", accent2="#f2c14e", soft="#fbf3e8",
     font="'Georgia',serif", display="'Georgia',serif", mark="K", mode="live",
     tagline="Sourdough, cakes and coffee, baked every morning in Jhamsikhel.", address="Jhamsikhel, Lalitpur",
     phone="01-5520011", email="hello@bakery.example.test",
     nav=[("/menu", "Menu"), ("/cakes", "Custom cakes"), ("/about", "Our story"), ("/order", "Order")], images=14, dashboard="orders")
site(sub="pokhara-treks", name="Pokhara Treks & Expeditions", sector="Travel", accent="#0f766e", accent2="#5eead4", soft="#ecfdf9",
     font="system-ui,sans-serif", display="'Trebuchet MS',system-ui,sans-serif", mark="P", mode="live",
     tagline="Small-group treks in the Annapurna and beyond, with licensed local guides.", address="Lakeside-6, Pokhara",
     phone="061-460000", email="trek@pokhara.example.test",
     nav=[("/treks", "Treks"), ("/guides", "Guides"), ("/reviews", "Reviews"), ("/book", "Book")], images=20, dashboard="default")
site(sub="lalitpur-dental", name="Lalitpur Dental Care", sector="Health", accent="#2563eb", accent2="#93c5fd", soft="#eef4ff",
     font="system-ui,sans-serif", display="system-ui,sans-serif", mark="L", mode="live",
     tagline="Gentle, modern dentistry for the whole family.", address="Pulchowk, Lalitpur", phone="01-5544000",
     email="care@dental.example.test", nav=[("/treatments", "Treatments"), ("/doctors", "Doctors"), ("/appointment", "Book a visit")],
     images=10, dashboard="clinic")
site(sub="everest-realty", name="Everest Realty", sector="Real estate", accent="#7c3aed", accent2="#c4b5fd", soft="#f5f1ff",
     font="system-ui,sans-serif", display="'Palatino Linotype',serif", mark="E", mode="live",
     tagline="Homes, apartments and land across the valley, checked and priced fairly.", address="Baluwatar, Kathmandu",
     phone="01-4410000", email="homes@realty.example.test",
     nav=[("/properties", "Properties"), ("/agents", "Agents"), ("/sell", "Sell with us")], images=30, dashboard="default")
site(sub="himal-tech-news", name="Himal Tech News", sector="Media", accent="#dc2626", accent2="#fca5a5", soft="#fff1f1",
     font="system-ui,sans-serif", display="'Georgia',serif", mark="H", mode="live",
     tagline="Technology, startups and the internet in Nepal, explained.", address="New Baneshwor, Kathmandu",
     phone="01-4780000", email="desk@htn.example.test",
     nav=[("/news", "Latest"), ("/topics", "Topics"), ("/newsletter", "Newsletter"), ("/tip", "Send a tip")], images=36, dashboard="media")
site(sub="bhaktapur-crafts", name="Bhaktapur Crafts", sector="Retail", accent="#9a3412", accent2="#fdba74", soft="#fff5ed",
     font="'Georgia',serif", display="'Georgia',serif", mark="B", mode="expired",
     tagline="Hand-made pottery, wood carving and thangka from Bhaktapur's artisans.", address="Pottery Square, Bhaktapur",
     phone="01-6610000", email="shop@crafts.example.test", nav=[("/shop", "Shop"), ("/artisans", "Artisans"), ("/enquire", "Enquire")],
     images=24, dashboard="default")
site(sub="chitwan-lodge", name="Chitwan Jungle Lodge", sector="Hospitality", accent="#3f6212", accent2="#bef264", soft="#f5fbe8",
     font="system-ui,sans-serif", display="'Trebuchet MS',sans-serif", mark="C", mode="live",
     tagline="Riverside cottages and guided safaris at the edge of Chitwan National Park.", address="Sauraha, Chitwan",
     phone="056-580000", email="stay@lodge.example.test", nav=[("/rooms", "Rooms"), ("/safaris", "Safaris"), ("/reserve", "Reserve")],
     images=16, dashboard="bookings")
site(sub="annapurna-school", name="Annapurna Secondary School", sector="Education", accent="#1d4ed8", accent2="#fde047", soft="#eff6ff",
     font="system-ui,sans-serif", display="system-ui,sans-serif", mark="A", mode="expiring",
     tagline="Grade 1 to 12, science and management, since 1998.", address="Bagar, Pokhara", phone="061-520000",
     email="office@school.example.test", nav=[("/notices", "Notices"), ("/events", "Events"), ("/admissions", "Admissions")],
     images=12, dashboard="school")
site(sub="thamel-fitness", name="Thamel Fitness Club", sector="Fitness", accent="#ea580c", accent2="#facc15", soft="#fff7ed",
     font="system-ui,sans-serif", display="'Impact','Arial Black',sans-serif", mark="T", mode="coming_soon",
     tagline="Strength, yoga and HIIT classes in the heart of Thamel.", address="Thamel, Kathmandu", phone="01-4700000",
     email="join@fitness.example.test", nav=[("/classes", "Classes"), ("/trainers", "Trainers"), ("/join", "Join")],
     images=10, dashboard="empty")


# ---------------------------------------------------------------- per-site content
def rich(paragraphs, img=None):
    out = []
    for i, p in enumerate(paragraphs):
        if i == 1:
            out.append(f"<h2>{p[0]}</h2>")
            p = p[1]
        out.append(f"<p>{p}</p>")
        if img and i == 0:
            out.append(f'<img src="{img}" alt="">')
    out.append("<ul><li>Clear prices before you pay</li><li>Friendly local team</li><li>Help in Nepali and English</li></ul>")
    return "".join(out)


def build(spec, M, images, log):
    """Forms, entries, pages and components for one site. Runs inside the site's schema."""
    from apps.sitebuilder.formbuilder import clean_schema

    sub = spec["sub"]
    imgs = [m.pk for m in images]
    pic = lambda: R.choice(imgs)  # noqa: E731

    def form(name, fields, **kw):
        slug = kw.pop("slug", slugify(name))
        f = M.SiteForm.objects.create(name=name, slug=slug, fields=[], **kw)
        ids = set(M.SiteForm.objects.values_list("id", flat=True))
        f.fields = clean_schema(fields, form_ids=ids)
        f.save()
        return f

    def entries(f, rows, published=True, source="admin", spread=60, read_ratio=.6):
        objs = []
        for i, data in enumerate(rows):
            objs.append(M.FormEntry(form=f, data=data, is_published=published if not callable(published) else published(i),
                                    source=source, is_read=R.random() < read_ratio))
        M.FormEntry.objects.bulk_create(objs, batch_size=500)
        # spread over time so charts and "this week" numbers look real
        for e in M.FormEntry.objects.filter(form=f).only("id"):
            M.FormEntry.objects.filter(pk=e.pk).update(created_at=days_ago(R.randint(0, spread)))
        return f

    def comp(slug, name, html, css="", js=""):
        c = M.Component(slug=slug, name=name, draft_html=html, draft_css=css, draft_js=js)
        c.save()
        c.publish("seed@example.test")

    def page(path, title, body, desc="", css="", js="", publish=True, **kw):
        p = M.Page.objects.filter(path=path).first() or M.Page(path=path)
        p.title, p.description = title, desc or spec["tagline"]
        p.draft_html, p.draft_css, p.draft_js = page_doc(body), css, js
        for k, v in kw.items():
            setattr(p, k, v)
        p.save()
        if publish:
            p.publish("seed@example.test")
        return p

    # components every site shares
    theme = THEME_CSS % spec
    nav = "".join(f'<a href="{u}"{" class=site-header__cta" if i == len(spec["nav"]) - 1 else ""}>{t}</a>' for i, (u, t) in enumerate(spec["nav"]))
    comp("site-header", "Site header", HEADER_HTML % {**spec, "nav": nav}, theme + HEADER_CSS, HEADER_JS)
    cols = '<div><h4>Explore</h4><ul>' + "".join(f'<li><a href="{u}">{t}</a></li>' for u, t in spec["nav"]) + "</ul></div>"
    comp("site-footer", "Site footer", FOOTER_HTML % {**spec, "cols": cols}, FOOTER_CSS, FOOTER_JS)
    comp("feed-loader", "List loader", "", "", FEED_JS)

    hero_img = images[0].url
    contact_fields = [F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone"), F("Message", "textarea", required=True)]

    def visitors(f, n, maker, spread=45):
        entries(f, [maker(i) for i in range(n)], published=False, source="website", spread=spread, read_ratio=.5)

    def contact_maker(i):
        n = person()
        return {"name": n, "email": email_of(n, i), "phone": phone(), "message": R.choice([
            "Could you send me your price list?", "Are you open on Saturdays?", "I'd like to talk about a bulk order.",
            "Do you deliver outside the valley?", "Please call me back after 5pm.", "What are your opening hours during Dashain?"])}

    kind = spec["sector"]
    # ================================================================== Logistics
    if kind == "Logistics":
        svc = form("Services", [F("Name", required=True, public=True), F("Slug", "slug", required=True, unique=True, public=True),
                                F("Summary", "textarea", public=True), F("Body", "richtext", public=True), F("Image", "image", public=True),
                                F("Position", "number", public=True, integer=True)], public_entries=True, accept_submissions=False,
                   list_options={"ordering": ["position"]})
        entries(svc, [{"name": n, "slug": slugify(n), "summary": s, "body": rich([s, ("How it works", "Book online or call us. "
                       "A rider collects within hours, every hand-over is scanned, and you get an SMS at each step."),
                       "Prices depend on weight and distance; volume sellers get monthly rates."], images[(i % 8) + 1].url),
                       "image": imgs[(i % 8) + 1], "position": i + 1} for i, (n, s) in enumerate(LOG_SERVICES)])
        loc = form("Locations", [F("Branch", required=True, public=True), F("Province", "select", options=PROVINCES, public=True, required=True),
                                 F("District", public=True), F("Phone", "phone", public=True), F("Hub", "checkbox", public=True)],
                   public_entries=True, accept_submissions=False)
        counts = {"Koshi": 40, "Madhesh": 28, "Bagmati": 38, "Gandaki": 19, "Lumbini": 40, "Karnali": 12, "Sudurpashchim": 28}
        rows = []
        for prov, n in counts.items():
            for j in range(n):
                city = R.choice(CITIES)
                rows.append({"branch": f"{city} {['Chowk', 'Bazaar', 'Road', 'Tole', 'Gate'][j % 5]} {j + 1}", "province": prov,
                             "district": city, "phone": phone(), "hub": j % 9 == 0})
        entries(loc, rows)
        ship = form("Shipments", [F("Tracking code", required=True, unique=True), F("Status", "select", required=True,
                                  options=["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Returned"]),
                                  F("From", required=True), F("To", required=True), F("Receiver", required=True),
                                  F("Receiver phone", "phone"), F("COD amount", "number"), F("Updated", "date")],
                    accept_submissions=False)
        statuses = ["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Delivered", "Delivered", "Returned"]
        entries(ship, [{"tracking_code": f"GT{100000 + i}", "status": R.choice(statuses), "from": R.choice(CITIES[:4]),
                        "to": R.choice(CITIES), "receiver": person(), "receiver_phone": phone(),
                        "cod_amount": R.choice([0, 0, 850, 1200, 2450, 3999]),
                        "updated": str(date.today() - timedelta(days=R.randint(0, 20)))} for i in range(1500)], spread=90)
        enq = form("Business enquiries", [F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone", required=True),
                                          F("Services", "checkboxes", options=[s for s, _ in LOG_SERVICES]), F("Location", required=True),
                                          F("Requirement", "textarea")], accept_submissions=True, submit_label="Request a call back",
                   slug="enquiries")
        visitors(enq, 140, lambda i: {**{k: v for k, v in contact_maker(i).items() if k != "message"},
                                      "services": R.sample([s for s, _ in LOG_SERVICES], R.randint(1, 3)), "location": R.choice(CITIES),
                                      "requirement": R.choice(["About 300 parcels a month", "Daily pick-up from Kalimati", "", "Need a warehouse quote"])})
        cats = form("Blog categories", [F("Name", required=True, public=True), F("Slug", "slug", unique=True, public=True)],
                    public_entries=True, accept_submissions=False)
        entries(cats, [{"name": n, "slug": slugify(n)} for n in ["Seller tips", "Company news", "Guides"]])
        cat_ids = list(M.FormEntry.objects.filter(form=cats).values_list("id", flat=True))
        blog = form("Blog posts", [F("Title", required=True, public=True), F("Slug", "slug", required=True, unique=True, public=True),
                                   F("Summary", "textarea", public=True), F("Body", "richtext", public=True), F("Cover", "image", public=True),
                                   F("Category", "link", target=cats.pk, public=True), F("Published on", "date", public=True)],
                    public_entries=True, accept_submissions=False, list_options={"ordering": ["-published_on"]})
        titles = ["How to pack fragile items for courier", "Cash on delivery: what sellers should know", "Our new hub in Butwal",
                  "Same-day delivery inside the valley", "Five ways to cut return rates", "Shipping during Dashain and Tihar",
                  "What happens to your parcel at the hub", "Choosing the right box size", "Meet our rider of the month",
                  "Selling on social media: delivery basics", "Customs paperwork made simple", "Why tracking codes matter"]
        entries(blog, [{"title": t, "slug": slugify(t), "summary": f"A short guide: {t.lower()}.", "body": rich([
            f"{t}. Here is what we have learned from thousands of deliveries.", ("The short version", "Plan ahead, label clearly and keep the receiver's phone number right."),
            "Questions? Our team is happy to help."], images[R.randint(1, len(images) - 1)].url), "cover": pic(),
            "category": R.choice(cat_ids), "published_on": str(date.today() - timedelta(days=i * 6))} for i, t in enumerate(titles)],
            published=lambda i: i != 3)
        jobs = form("Job applications", [F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone", required=True),
                                         F("Position", "select", options=["Rider", "Hub operator", "Customer care", "Software engineer"], required=True),
                                         F("Why us", "textarea")], accept_submissions=True, submit_label="Apply")
        visitors(jobs, 60, lambda i: {**{k: v for k, v in contact_maker(i).items() if k != "message"},
                                      "position": R.choice(["Rider", "Rider", "Hub operator", "Customer care", "Software engineer"]), "why_us": "I like the work."})

        M.Algorithm.objects.create(name="Track a parcel", slug="track", login_required=False, code=TRACK_CODE)
        M.Algorithm.objects.create(name="Find a branch", slug="branches", login_required=False, code=BRANCH_CODE)
        M.Algorithm.objects.create(name="Shipment report", slug="shipment-report", login_required=True, code=REPORT_CODE)

        page("/", spec["name"], f"""
<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Courier · Freight · Warehousing</span>
<h1>Deliveries to every corner of Nepal</h1><p class="lead">{spec['tagline']} Online sellers, brands and businesses send with us every day.</p>
<div class="actions"><a class="btn" href="/contact">Get started</a><a class="btn btn--ghost" href="/track">Track your parcel</a></div></div>
<img src="{hero_img}" alt="A delivery rider loading parcels" width="640" height="480"></div></section>
<section><div class="wrap"><span class="eyebrow">What we do</span><h2>Services for every kind of shipment</h2>
<div class="grid" data-feed="services" data-limit="7" data-title="name" data-text="summary" data-img="image" data-link="/services/{{slug}}"></div></div></section>
<section class="soft"><div class="wrap">{stats_html([("2M+", "parcels delivered"), ("205", "branches"), ("77", "districts covered"), ("6,000", "riders and partners")])}</div></section>
<section><div class="wrap"><h2>What our customers say</h2>{quotes_html([("Our returns dropped by half after we switched.", "Online fashion store, Kathmandu"),
("They picked up 400 orders on the first day without a single mistake.", "Electronics seller, Butwal"), ("Tracking is clear and the riders call before they arrive.", "Home bakery, Lalitpur")])}</div></section>
<section class="soft"><div class="wrap"><h2>Questions</h2>{faq_html([("How do I send a parcel?", "Request a pick-up on the contact page or call us. A rider comes the same day."),
("Do you collect cash on delivery?", "Yes. We pay COD into your bank account twice a week."), ("Which places do you cover?", "All 77 districts through 205 branches."),
("How do I track?", "Enter the code from your SMS on the Track page."), ("Can you store my stock?", "Yes, ask about warehousing."), ("What can't I send?", "Cash, weapons, liquids over 1 litre and anything illegal.")])}</div></section>
<section><div class="wrap"><h2>From the blog</h2><div class="grid" data-feed="blog-posts" data-limit="3" data-title="title" data-text="summary" data-img="cover" data-tag="category" data-link="/blog/{{slug}}"></div></div></section>""",
             schema_type="Organization")
        page("/services", "Services", """<section class="hero"><div class="wrap"><span class="eyebrow">Services</span><h1>One partner for every delivery</h1></div></section>
<section><div class="wrap"><div class="grid" data-feed="services" data-limit="20" data-title="name" data-text="summary" data-img="image" data-link="/services/{slug}"></div></div></section>""")
        page("/services/*", "Service", """<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Service</span><h1>{{ entry.name }}</h1>
<p class="lead">{{ entry.summary }}</p><div class="actions"><a class="btn" href="/contact">Ask for a quote</a></div></div>
<x-if entry="image"><img src="{{ entry.image }}" alt="{{ entry.name }}"></x-if></div></section><section><div class="wrap prose">{{ entry.body }}</div></section>""",
             source_form=svc, source_field="slug", schema_type="Service")
        page("/locations", "Our branches", """<section class="hero"><div class="wrap"><span class="eyebrow">Coverage</span><h1>205 branches, 77 districts</h1>
<p class="lead">Find the branch nearest to you.</p></div></section>
<section><div class="wrap"><form class="branch-find" role="search"><label>Province <select name="province"><option value="">All of Nepal</option>""" +
             "".join(f"<option>{p}</option>" for p in PROVINCES) + """</select></label><label>Search <input name="q" placeholder="Town or branch"></label></form>
<p class="branch-count" aria-live="polite"></p><ul class="branch-list grid"></ul><button class="btn btn--ghost branch-more" hidden>Show more</button></div></section>""",
             css=""".branch-find{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}.branch-find label{display:grid;gap:4px;font-weight:700;font-size:.85rem}
.branch-find select,.branch-find input{padding:.7rem;border:1px solid var(--line);border-radius:12px;font:inherit;min-width:220px}
.branch-list{list-style:none;padding:0}.branch-list li{padding:16px;border:1px solid var(--line);border-radius:14px}.branch-list b{display:block}""",
             js=BRANCH_JS)
        page("/track", "Track your parcel", """<section class="hero"><div class="wrap" style="max-width:640px"><span class="eyebrow">Tracking</span><h1>Where is my parcel?</h1>
<p class="lead">Enter the tracking code from your SMS, for example GT100042.</p>
<form class="track-form"><label for="code" class="sr">Tracking code</label><input id="code" name="code" required placeholder="GT100042" autocomplete="off">
<button class="btn">Track</button></form><div class="track-result" aria-live="polite"></div></div></section>""",
             css=""".track-form{display:flex;gap:10px;margin-top:20px}.track-form input{flex:1;padding:.9rem 1rem;border:2px solid var(--line);border-radius:999px;font:inherit;text-transform:uppercase}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}.track-result{margin-top:24px}.track-card{padding:22px;border-radius:18px;background:#fff;border:1px solid var(--line)}
.track-steps{display:flex;gap:6px;margin-top:14px}.track-steps span{flex:1;height:8px;border-radius:9px;background:var(--line)}.track-steps span.on{background:var(--accent)}""",
             js=TRACK_JS)
        page("/technology", "Technology", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Technology</span><h1>Built in Nepal, for Nepal's roads</h1>
<p class="lead">Route planning, rider apps and live tracking we write ourselves.</p></div><img src="{images[2].url}" alt=""></div></section>
<section><div class="wrap grid">{"".join(f'<div class="stat"><b>0{i + 1}</b><h3>{t}</h3><p>{d}</p></div>' for i, (t, d) in enumerate([("Scan everything", "Every hand-over is scanned, so nothing is lost."), ("Plan the route", "Riders get the shortest route that respects time windows."), ("Tell the customer", "SMS at every step, in Nepali or English.")]))}</div></section>""")
        page("/blog", "Blog", """<section class="hero"><div class="wrap"><span class="eyebrow">Blog</span><h1>Tips and news for sellers</h1></div></section>
<section><div class="wrap"><div class="grid" data-feed="blog-posts" data-limit="12" data-title="title" data-text="summary" data-img="cover" data-tag="category" data-link="/blog/{slug}"></div></div></section>""")
        page("/blog/*", "Blog post", """<article><section class="hero"><div class="wrap prose"><span class="pill">{{ entry.category }}</span><h1>{{ entry.title }}</h1>
<p class="lead">{{ entry.summary }}</p><p class="card__meta">{{ entry.published_on|date }}</p></div></section>
<section><div class="wrap prose"><x-if entry="cover"><img src="{{ entry.cover }}" alt=""></x-if>{{ entry.body }}</div></section></article>""",
             source_form=blog, source_field="slug", schema_type="BlogPosting")
        page("/careers", "Careers", """<section class="hero"><div class="wrap"><span class="eyebrow">Careers</span><h1>Join 6,000 people moving Nepal</h1></div></section>
<section><div class="wrap" style="max-width:640px"><x-form name="job-applications"></x-form></div></section>""")
        page("/contact", "Contact", f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">Contact</span><h1>Let's talk about your deliveries</h1>
<p class="lead">Tell us what you send and where. We call back within one working day.</p><p><b>Customer care</b><br>{spec['phone']}<br>{spec['email']}<br>{spec['address']}</p></div>
<div><x-form name="enquiries"></x-form></div></div></section>""", schema_type="ContactPage")
        page("/old-pricing", "Old pricing", "<section><div class='wrap'><h1>Old pricing</h1></div></section>").trash("seed@example.test")

    # ================================================================== the other sectors: a catalogue + detail page + a form
    else:
        C = CATALOGUE[kind]
        fields = [F(C["title_label"], required=True, public=True, key="title"), F("Slug", "slug", required=True, unique=True, public=True),
                  F("Summary", "textarea", public=True), F("Details", "richtext", public=True), F("Photo", "image", public=True)]
        fields += C.get("extra", [])
        cat = form(C["name"], fields, public_entries=True, accept_submissions=False, slug=C["slug"])
        rows = []
        for i in range(C["count"]):
            t = C["titles"][i % len(C["titles"])] + (f" {i // len(C['titles']) + 1}" if i >= len(C["titles"]) else "")
            row = {"title": t, "slug": slugify(t), "summary": C["summary"](t), "photo": pic(),
                   "details": rich([C["summary"](t), ("What's included", C["included"]), "Ask us anything: we reply the same day."], images[R.randint(1, len(images) - 1)].url)}
            row.update(C["row"](i))
            rows.append(row)
        entries(cat, rows, published=lambda i: i % 7 != 6)
        people = form(C["people"], [F("Name", required=True, public=True), F("Role", public=True), F("Bio", "textarea", public=True),
                                    F("Photo", "image", public=True)], public_entries=True, accept_submissions=False)
        entries(people, [{"name": person(), "role": R.choice(C["roles"]), "bio": "Ten years of experience and a love for the job.", "photo": pic()}
                         for _ in range(C.get("people_count", 6))])
        lead = form(C["lead"], C["lead_fields"], accept_submissions=True, submit_label=C["cta"], slug=C["lead_slug"])
        visitors(lead, C["leads"], lambda i: C["lead_row"](i, contact_maker(i)), spread=C.get("spread", 45))
        contact = form("Contact", contact_fields, accept_submissions=True)
        visitors(contact, R.randint(15, 60), contact_maker)
        if C.get("reviews"):
            rev = form("Reviews", [F("Name", required=True, public=True), F("Rating", "number", public=True, min_value=1, max_value=5, integer=True),
                                   F("Review", "textarea", public=True, required=True)], public_entries=True, accept_submissions=True)
            entries(rev, [{"name": person(), "rating": R.choice([5, 5, 5, 4, 4, 3]), "review": R.choice(C["reviews"])} for _ in range(40)],
                    published=lambda i: i % 4 != 0, source="website")

        link = f"/{C['path']}/{{slug}}"
        page("/", spec["name"], f"""
<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">{spec['sector']}</span><h1>{C['headline']}</h1><p class="lead">{spec['tagline']}</p>
<div class="actions"><a class="btn" href="{spec['nav'][-1][0]}">{C['cta']}</a><a class="btn btn--ghost" href="/{C['path']}">{C['browse']}</a></div></div>
<img src="{hero_img}" alt="" width="640" height="480"></div></section>
<section><div class="wrap"><span class="eyebrow">Featured</span><h2>{C['featured']}</h2>
<div class="grid" data-feed="{C['slug']}" data-limit="6" data-title="title" data-text="summary" data-img="photo" data-price="{C.get('price', '')}" data-prefix="Rs " data-tag="{C.get('tag', '')}" data-link="{link}"></div></div></section>
<section class="soft"><div class="wrap">{stats_html(C['stats'])}</div></section>
<section><div class="wrap"><h2>Meet the team</h2><div class="grid" data-feed="{slugify(C['people'])}" data-limit="6" data-title="name" data-text="role" data-img="photo"></div></div></section>
<section class="soft"><div class="wrap"><h2>Questions</h2>{faq_html(C['faq'])}</div></section>""", schema_type=C.get("schema", ""))
        page(f"/{C['path']}", C["name"], f"""<section class="hero"><div class="wrap"><span class="eyebrow">{C['name']}</span><h1>{C['browse']}</h1></div></section>
<section><div class="wrap"><div class="grid" data-feed="{C['slug']}" data-limit="100" data-title="title" data-text="summary" data-img="photo" data-price="{C.get('price', '')}" data-prefix="Rs " data-tag="{C.get('tag', '')}" data-link="{link}"></div></div></section>""")
        page(f"/{C['path']}/*", C["title_label"], f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">{C['name']}</span><h1>{{{{ entry.title }}}}</h1>
<p class="lead">{{{{ entry.summary }}}}</p>{C.get('detail_extra', '')}<div class="actions"><a class="btn" href="{spec['nav'][-1][0]}">{C['cta']}</a></div></div>
<x-if entry="photo"><img src="{{{{ entry.photo }}}}" alt="{{{{ entry.title }}}}"></x-if></div></section><section><div class="wrap prose">{{{{ entry.details }}}}</div></section>""",
             source_form=cat, source_field="slug", schema_type=C.get("item_schema", ""))
        for u, t in spec["nav"][1:-1]:
            page(u, t, f"""<section class="hero"><div class="wrap"><span class="eyebrow">{spec['name']}</span><h1>{t}</h1><p class="lead">{spec['tagline']}</p></div></section>
<section><div class="wrap grid" data-feed="{slugify(C['people'])}" data-limit="12" data-title="name" data-text="bio" data-img="photo"></div></section>""")
        page(spec["nav"][-1][0], spec["nav"][-1][1], f"""<section class="hero"><div class="wrap hero__grid"><div><span class="eyebrow">{C['cta']}</span><h1>{C['cta_headline']}</h1>
<p class="lead">We reply within one working day.</p><p><b>{spec['phone']}</b><br>{spec['email']}<br>{spec['address']}</p></div><div><x-form name="{C['lead_slug']}"></x-form></div></div></section>""",
             schema_type="ContactPage")
        page("/contact", "Contact", f"""<section><div class="wrap" style="max-width:640px"><h1>Contact us</h1><x-form name="contact"></x-form></div></section>""", schema_type="ContactPage")
        if C.get("reviews"):
            page("/reviews", "Reviews", """<section><div class="wrap"><h1>What guests say</h1><div class="grid" data-feed="reviews" data-limit="30" data-title="name" data-text="review" data-price="rating" data-prefix="★ "></div>
<h2>Leave a review</h2><div style="max-width:560px"><x-form name="reviews"></x-form></div></div></section>""")
        page("/draft-offers", "Offers (draft)", "<section><div class='wrap'><h1>Offers coming soon</h1></div></section>", publish=False)
    log(f"  {sub}: {M.SiteForm.objects.count()} forms, {M.FormEntry.objects.count()} entries, {M.Page.objects.count()} pages")


TRACK_CODE = '''# Public: returns only the status of one shipment, never the receiver's details.
code = str(request["query"].get("code", "")).strip().upper()[:20]
steps = ["Picked up", "In transit", "At hub", "Out for delivery", "Delivered"]
if not code:
    result = {"error": "Enter a tracking code."}
else:
    rows = data["shipments"].find(tracking_code=code, limit=1)
    if not rows:
        result = {"error": "We couldn't find " + code + ". Check the code in your SMS."}
    else:
        s = rows[0]
        result = {"code": code, "status": s["status"], "from": s["from"], "to": s["to"], "updated": s.get("updated") or "",
                  "step": steps.index(s["status"]) + 1 if s["status"] in steps else 0, "steps": len(steps)}
'''
BRANCH_CODE = '''# Public branch finder: province filter, text search, pages of 24.
q = request["query"]
where = {"public": True}
if q.get("province"):
    where["province"] = str(q["province"])[:40]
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
          "items": [{"branch": r["branch"], "province": r["province"], "district": r.get("district") or "", "phone": r.get("phone") or "",
                     "hub": bool(r.get("hub"))} for r in rows]}
'''
REPORT_CODE = '''# Signed-in only: shipments per status.
counts = {}
for s in ["Picked up", "In transit", "At hub", "Out for delivery", "Delivered", "Returned"]:
    counts[s] = data["shipments"].count(status=s)
result = counts
'''
TRACK_JS = r"""(function(){var f=document.querySelector('.track-form'),out=document.querySelector('.track-result');if(!f)return;
function show(code){out.textContent='Looking…';fetch('/run/track/?code='+encodeURIComponent(code)).then(function(r){return r.json()}).then(function(d){var r=d.result||d;out.textContent='';
var c=document.createElement('div');c.className='track-card';if(r.error){c.textContent=r.error;out.appendChild(c);return}
var h=document.createElement('h2');h.textContent=r.status;var p=document.createElement('p');p.textContent=r.code+' · '+r.from+' → '+r.to+(r.updated?' · updated '+r.updated:'');
var s=document.createElement('div');s.className='track-steps';for(var i=1;i<=r.steps;i++){var b=document.createElement('span');if(i<=r.step)b.className='on';s.appendChild(b)}
c.append(h,p,s);out.appendChild(c)}).catch(function(){out.textContent='Tracking is unavailable right now. Please try again.'})}
f.addEventListener('submit',function(e){e.preventDefault();var v=f.code.value.trim();history.replaceState(null,'','?code='+encodeURIComponent(v));show(v)});
var q=new URLSearchParams(location.search).get('code');if(q){f.code.value=q;show(q)}})();"""
BRANCH_JS = r"""(function(){var f=document.querySelector('.branch-find'),list=document.querySelector('.branch-list'),count=document.querySelector('.branch-count'),more=document.querySelector('.branch-more');if(!f)return;
var page=1,t;function load(reset){if(reset){page=1;list.textContent=''}var u='/run/branches/?page='+page+'&province='+encodeURIComponent(f.province.value)+'&q='+encodeURIComponent(f.q.value);
fetch(u).then(function(r){return r.json()}).then(function(d){var r=d.result||d;count.textContent=r.total+' branch'+(r.total===1?'':'es');
r.items.forEach(function(b){var li=document.createElement('li'),n=document.createElement('b');n.textContent=b.branch+(b.hub?' · Hub':'');var m=document.createElement('span');m.textContent=b.district+', '+b.province+' ';
var a=document.createElement('a');a.href='tel:'+b.phone;a.textContent=b.phone;li.append(n,m,a);list.appendChild(li)});
if(!r.items.length&&page===1){var e=document.createElement('li');e.className='empty';e.textContent='No branch matches. Try another town.';list.appendChild(e)}more.hidden=!r.more})}
f.addEventListener('change',function(){load(true)});f.q.addEventListener('input',function(){clearTimeout(t);t=setTimeout(function(){load(true)},300)});
f.addEventListener('submit',function(e){e.preventDefault()});more.addEventListener('click',function(){page++;load(false)});load(true)})();"""


def _lead(fields_keep, **extra):
    def make(i, c):
        row = {k: c[k] for k in fields_keep if k in c}
        row.update({k: (v(i) if callable(v) else v) for k, v in extra.items()})
        return row
    return make


CATALOGUE = {
    "Food & drink": dict(name="Menu", slug="menu", path="menu", title_label="Item", count=34, people="Bakers", roles=["Head baker", "Pastry chef", "Barista"],
        titles=["Country sourdough", "Butter croissant", "Pain au chocolat", "Cinnamon roll", "Chocolate fudge cake", "Carrot cake", "Banana bread",
                "Black forest cake", "Masala chai", "Flat white", "Lemon tart", "Multigrain loaf", "Almond croissant", "Cheese danish", "Apple pie", "Brownie"],
        summary=lambda t: f"{t}, baked fresh this morning.", included="Made with local flour, butter from Nuwakot and no preservatives.",
        extra=[F("Price", "number", public=True), F("Category", "select", options=["Bread", "Pastry", "Cake", "Drinks"], public=True),
               F("Vegan", "checkbox", public=True)],
        row=lambda i: {"price": R.choice([120, 180, 240, 350, 1450, 1800]), "category": R.choice(["Bread", "Pastry", "Cake", "Drinks"]), "vegan": i % 5 == 0},
        price="price", tag="category", headline="Fresh bread, every morning", browse="See the menu", featured="Today's favourites", cta="Order",
        cta_headline="Order for pick-up or delivery", lead="Orders", lead_slug="orders", leads=320, spread=30,
        lead_fields=[F("Name", required=True), F("Phone", "phone", required=True), F("Items", "textarea", required=True),
                     F("Pick-up date", "date", required=True), F("Delivery", "checkbox"), F("Address")],
        lead_row=_lead(["name", "phone"], items=lambda i: R.choice(["2 sourdough, 6 croissants", "1 chocolate cake (2 lb)", "12 cinnamon rolls"]),
                       pick_up_date=lambda i: str(date.today() + timedelta(days=R.randint(0, 5))), delivery=lambda i: i % 3 == 0, address=lambda i: R.choice(CITIES[:3])),
        stats=[("16", "breads and cakes daily"), ("6am", "doors open"), ("4.9★", "from 900 reviews")],
        faq=[("Do you make custom cakes?", "Yes, order two days ahead."), ("Is anything gluten-free?", "Our almond cake and macarons.")], schema="Bakery"),
    "Travel": dict(name="Treks", slug="treks", path="treks", title_label="Trek", count=18, people="Guides", roles=["Lead guide", "Assistant guide", "Porter lead"],
        titles=["Annapurna Base Camp", "Poon Hill", "Mardi Himal", "Annapurna Circuit", "Ghandruk village walk", "Khopra Ridge", "Upper Mustang",
                "Tilicho Lake", "Nar Phu valley"],
        summary=lambda t: f"{t}: a guided trek with tea-house stays.", included="Permits, a licensed guide, porters, lodges and all meals on the trail.",
        extra=[F("Days", "number", public=True, integer=True), F("Price", "number", public=True), F("Grade", "select", options=["Easy", "Moderate", "Hard"], public=True),
               F("Max altitude", "number", public=True), F("Start date", "date", public=True)],
        row=lambda i: {"days": R.randint(3, 18), "price": R.choice([38000, 65000, 95000, 140000]), "grade": R.choice(["Easy", "Moderate", "Hard"]),
                       "max_altitude": R.choice([3210, 4130, 4480, 5416]), "start_date": str(date.today() + timedelta(days=R.randint(10, 120)))},
        price="price", tag="grade", headline="Walk the Annapurnas with people who live here", browse="All treks", featured="Popular treks", cta="Book",
        detail_extra='<p><span class="pill">{{ entry.days }} days</span> <span class="pill">{{ entry.grade }}</span> <span class="pill">up to {{ entry.max_altitude }} m</span></p>',
        cta_headline="Book your trek", lead="Bookings", lead_slug="bookings", leads=180,
        lead_fields=[F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone"),
                     F("Trek", "select", options=["Annapurna Base Camp", "Poon Hill", "Mardi Himal", "Annapurna Circuit"], required=True),
                     F("Group size", "number", integer=True, min_value=1, max_value=20), F("Start date", "date"), F("Notes", "textarea")],
        lead_row=_lead(["name", "email", "phone"], trek=lambda i: R.choice(["Annapurna Base Camp", "Poon Hill", "Mardi Himal", "Annapurna Circuit"]),
                       group_size=lambda i: R.randint(1, 8), start_date=lambda i: str(date.today() + timedelta(days=R.randint(5, 90))), notes=""),
        reviews=["The best two weeks of my life.", "Our guide knew every village.", "Well organised, great food.", "Hard but worth every step."],
        stats=[("1,200+", "trekkers a year"), ("18", "routes"), ("100%", "licensed guides")],
        faq=[("Do I need a permit?", "Yes, we arrange ACAP and TIMS for you."), ("When is the best season?", "October–November and March–May.")],
        item_schema="Product", schema="TravelAgency"),
    "Health": dict(name="Treatments", slug="treatments", path="treatments", title_label="Treatment", count=12, people="Doctors",
        roles=["Dentist", "Orthodontist", "Dental hygienist"], titles=["Check-up and cleaning", "Fillings", "Root canal", "Braces", "Clear aligners",
        "Teeth whitening", "Implants", "Crowns and bridges", "Children's dentistry", "Wisdom tooth removal", "Gum treatment", "Dentures"],
        summary=lambda t: f"{t}, done gently and explained clearly.", included="An exam, an X-ray if needed, and a written plan with the price.",
        extra=[F("From price", "number", public=True), F("Duration minutes", "number", public=True, integer=True)],
        row=lambda i: {"from_price": R.choice([800, 1500, 4500, 12000, 85000]), "duration_minutes": R.choice([30, 45, 60, 90])},
        price="from_price", headline="Gentle care for healthy smiles", browse="All treatments", featured="Treatments", cta="Book a visit",
        cta_headline="Book an appointment", lead="Appointments", lead_slug="appointments", leads=420, spread=60,
        lead_fields=[F("Name", required=True), F("Phone", "phone", required=True), F("Email", "email"),
                     F("Reason", "select", options=["Check-up", "Pain", "Braces", "Whitening", "Other"], required=True),
                     F("Preferred date", "date", required=True), F("Time", "select", options=["Morning", "Afternoon", "Evening"]),
                     F("First visit", "checkbox"), F("Notes", "textarea")],
        lead_row=_lead(["name", "phone", "email"], reason=lambda i: R.choice(["Check-up", "Pain", "Braces", "Whitening", "Other"]),
                       preferred_date=lambda i: str(date.today() + timedelta(days=R.randint(0, 20))), time=lambda i: R.choice(["Morning", "Afternoon", "Evening"]),
                       first_visit=lambda i: i % 2 == 0, notes=""),
        stats=[("12", "years in Pulchowk"), ("4", "dentists"), ("9,000+", "patients")],
        faq=[("Do you take insurance?", "Yes, most major insurers."), ("Is a root canal painful?", "With modern anaesthesia it feels like a filling.")],
        schema="Dentist", people_count=4),
    "Real estate": dict(name="Properties", slug="properties", path="properties", title_label="Property", count=260, people="Agents",
        roles=["Senior agent", "Agent", "Valuer"], titles=["3BHK house in Budhanilkantha", "2BHK apartment in Sanepa", "Land in Bhaisepati",
        "Bungalow in Bhaisepati", "Studio flat in Jhamsikhel", "Commercial space in New Road", "4BHK house in Imadol", "Plot in Tokha",
        "Penthouse in Lazimpat", "Family home in Kirtipur"],
        summary=lambda t: f"{t}, checked papers and a fair price.", included="Lalpurja checked, road access confirmed, and a viewing at a time that suits you.",
        extra=[F("Price", "number", public=True), F("Type", "select", options=["House", "Apartment", "Land", "Commercial"], public=True),
               F("For", "select", options=["Sale", "Rent"], public=True), F("Bedrooms", "number", public=True, integer=True),
               F("Area aana", "number", public=True), F("Location", public=True), F("Featured", "checkbox", public=True)],
        row=lambda i: {"price": R.choice([45000, 120000, 9500000, 18500000, 32000000, 65000000]), "type": R.choice(["House", "Apartment", "Land", "Commercial"]),
                       "for": R.choice(["Sale", "Sale", "Rent"]), "bedrooms": R.randint(0, 6), "area_aana": R.choice([2.5, 4, 5.5, 8, 12]),
                       "location": R.choice(CITIES[:3]), "featured": i % 11 == 0},
        price="price", tag="type", headline="Find your place in the valley", browse="All properties", featured="New listings", cta="Sell with us",
        cta_headline="Sell or rent out your property", lead="Seller requests", lead_slug="seller-requests", leads=90,
        lead_fields=[F("Name", required=True), F("Phone", "phone", required=True), F("Email", "email"), F("Property type", "select",
                     options=["House", "Apartment", "Land", "Commercial"], required=True), F("Location", required=True),
                     F("Asking price", "number"), F("Details", "textarea")],
        lead_row=_lead(["name", "phone", "email"], property_type=lambda i: R.choice(["House", "Apartment", "Land"]), location=lambda i: R.choice(CITIES[:3]),
                       asking_price=lambda i: R.choice([12000000, 25000000]), details=""),
        stats=[("260", "listings"), ("1,400", "homes sold"), ("15", "years")],
        faq=[("Do you charge buyers?", "No, our fee is paid by the seller."), ("Can you value my land?", "Yes, free within the valley.")],
        schema="RealEstateAgent"),
    "Media": dict(name="Articles", slug="articles", path="news", title_label="Headline", count=1200, people="Writers", roles=["Editor", "Reporter", "Columnist"],
        titles=["Nepal's fintech apps pass 10 million users", "What the new IT bill means for startups", "Inside Kathmandu's first AI meetup",
                "Fibre internet reaches Karnali", "How local developers build for low bandwidth", "Digital payments during Dashain",
                "A guide to buying a used laptop", "Startups to watch this year", "Why data centres are coming to Nepal", "The rise of Nepali podcasts"],
        summary=lambda t: f"{t}: our reporters explain.", included="Interviews, numbers and what it means for you.",
        extra=[F("Topic", "select", options=["Startups", "Policy", "Gadgets", "Internet", "Fintech"], public=True),
               F("Published on", "date", public=True), F("Breaking", "checkbox", public=True)],
        row=lambda i: {"topic": R.choice(["Startups", "Policy", "Gadgets", "Internet", "Fintech"]), "published_on": str(date.today() - timedelta(days=i // 4)), "breaking": i < 2},
        tag="topic", headline="Tech news from Nepal, every day", browse="Latest stories", featured="Top stories", cta="Send a tip",
        cta_headline="Send us a tip", lead="Tips", lead_slug="tips", leads=75,
        lead_fields=[F("Name"), F("Email", "email"), F("Tip", "textarea", required=True), F("Can we contact you", "checkbox")],
        lead_row=_lead(["name", "email"], tip=lambda i: "There's a new app launching next week.", can_we_contact_you=lambda i: i % 2 == 0),
        stats=[("1,200", "stories"), ("80k", "readers a month"), ("12", "writers")],
        faq=[("Can I write for you?", "Yes, send a pitch through the tip form."), ("Do you take sponsored posts?", "Only clearly labelled ones.")],
        item_schema="NewsArticle", schema="NewsMediaOrganization", people_count=12),
    "Retail": dict(name="Products", slug="products", path="shop", title_label="Product", count=72, people="Artisans", roles=["Potter", "Wood carver", "Thangka painter"],
        titles=["Terracotta water jug", "Carved peacock window", "Singing bowl", "Hand-painted mandala thangka", "Clay tea set", "Wooden mask", "Brass oil lamp", "Pottery planter"],
        summary=lambda t: f"{t}, made by hand in Bhaktapur.", included="Wrapped for travel and shipped worldwide.",
        extra=[F("Price", "number", public=True), F("In stock", "checkbox", public=True), F("Material", "select", options=["Clay", "Wood", "Brass", "Cotton"], public=True)],
        row=lambda i: {"price": R.choice([900, 2500, 6500, 18000, 45000]), "in_stock": i % 6 != 0, "material": R.choice(["Clay", "Wood", "Brass", "Cotton"])},
        price="price", tag="material", headline="Made by hand in Bhaktapur", browse="Shop all", featured="New in the shop", cta="Enquire",
        cta_headline="Ask about a piece", lead="Enquiries", lead_slug="enquiries", leads=110,
        lead_fields=[F("Name", required=True), F("Email", "email", required=True), F("Country"), F("Product"), F("Message", "textarea", required=True)],
        lead_row=_lead(["name", "email", "message"], country=lambda i: R.choice(["Nepal", "USA", "Germany", "Japan"]), product=lambda i: "Singing bowl"),
        stats=[("40", "artisans"), ("3", "generations"), ("60", "countries shipped")], faq=[("Do you ship abroad?", "Yes, by DHL.")], schema="Store"),
    "Hospitality": dict(name="Rooms", slug="rooms", path="rooms", title_label="Room", count=8, people="Naturalists", roles=["Naturalist", "Safari guide", "Bird expert"],
        titles=["Riverside cottage", "Family suite", "Treehouse", "Garden room", "Deluxe tent", "Honeymoon cottage", "Budget twin", "Group bunkhouse"],
        summary=lambda t: f"{t} with a view of the Rapti river.", included="Breakfast, a jungle walk and canoe ride with every stay.",
        extra=[F("Price per night", "number", public=True), F("Sleeps", "number", public=True, integer=True)],
        row=lambda i: {"price_per_night": R.choice([4500, 7500, 12000, 18000]), "sleeps": R.randint(2, 6)},
        price="price_per_night", headline="Wake up to rhinos at the river", browse="Our rooms", featured="Rooms and cottages", cta="Reserve",
        cta_headline="Reserve your stay", lead="Reservations", lead_slug="reservations", leads=260, spread=40,
        lead_fields=[F("Name", required=True), F("Email", "email", required=True), F("Phone", "phone"), F("Check in", "date", required=True),
                     F("Nights", "number", integer=True, min_value=1, max_value=30), F("Guests", "number", integer=True), F("Safari", "checkboxes",
                     options=["Jeep safari", "Canoe ride", "Bird watching", "Tharu cultural show"])],
        lead_row=_lead(["name", "email", "phone"], check_in=lambda i: str(date.today() + timedelta(days=R.randint(1, 60))), nights=lambda i: R.randint(1, 4),
                       guests=lambda i: R.randint(1, 5), safari=lambda i: R.sample(["Jeep safari", "Canoe ride", "Bird watching", "Tharu cultural show"], 2)),
        reviews=["We saw two rhinos from the cottage!", "Lovely staff and food.", "The jeep safari was amazing."],
        stats=[("8", "rooms"), ("540", "bird species"), ("4.8★", "guest rating")], faq=[("How do I get there?", "We pick you up from Bharatpur airport.")],
        schema="LodgingBusiness", item_schema="Product"),
    "Education": dict(name="Notices", slug="notices", path="notices", title_label="Notice", count=90, people="Teachers", roles=["Principal", "Science teacher", "Maths teacher", "Coordinator"],
        titles=["Admission open for the new session", "Grade 10 pre-board exam schedule", "Holiday notice for Tihar", "Parent-teacher meeting",
                "Science fair results", "Sports week schedule", "Scholarship applications", "Uniform guidelines"],
        summary=lambda t: f"{t}. Please read the details.", included="Dates, times and what students need to bring.",
        extra=[F("Published on", "date", public=True), F("Category", "select", options=["Admission", "Exam", "Holiday", "Event"], public=True),
               F("Attachment", "file", public=True)],
        row=lambda i: {"published_on": str(date.today() - timedelta(days=i * 3)), "category": R.choice(["Admission", "Exam", "Holiday", "Event"])},
        tag="category", headline="Learning that prepares for life", browse="All notices", featured="Latest notices", cta="Apply",
        cta_headline="Apply for admission", lead="Admissions", lead_slug="admissions", leads=150,
        lead_fields=[F("Student name", required=True), F("Parent name", required=True), F("Phone", "phone", required=True),
                     F("Grade", "select", options=[f"Grade {g}" for g in range(1, 13)], required=True), F("Stream", "select", options=["Science", "Management", "Not yet"]),
                     F("Previous school")],
        lead_row=lambda i, c: {"student_name": person(), "parent_name": c["name"], "phone": c["phone"], "grade": f"Grade {R.randint(1, 12)}",
                               "stream": R.choice(["Science", "Management", "Not yet"]), "previous_school": "Shree Janapriya School"},
        stats=[("1,400", "students"), ("98%", "SEE pass rate"), ("26", "years")], faq=[("Is there a bus?", "Yes, on six routes.")],
        schema="School", people_count=10),
    "Fitness": dict(name="Classes", slug="classes", path="classes", title_label="Class", count=14, people="Trainers", roles=["Strength coach", "Yoga teacher", "HIIT coach"],
        titles=["Morning yoga", "HIIT 45", "Strength basics", "Spin", "Boxing", "Pilates", "Mobility"],
        summary=lambda t: f"{t} for every level.", included="Mats, weights and a towel.",
        extra=[F("Day", "select", options=["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], public=True),
               F("Time", public=True), F("Spots", "number", public=True, integer=True)],
        row=lambda i: {"day": R.choice(["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]), "time": R.choice(["6:00", "7:30", "17:30", "19:00"]), "spots": R.randint(8, 20)},
        tag="day", headline="Get stronger in Thamel", browse="Class timetable", featured="This week", cta="Join", cta_headline="Become a member",
        lead="Memberships", lead_slug="memberships", leads=40,
        lead_fields=[F("Name", required=True), F("Phone", "phone", required=True), F("Email", "email"), F("Plan", "select", options=["Monthly", "Quarterly", "Yearly"], required=True)],
        lead_row=_lead(["name", "phone", "email"], plan=lambda i: R.choice(["Monthly", "Quarterly", "Yearly"])),
        stats=[("7", "class types"), ("5", "trainers")], faq=[("Is there a free trial?", "Yes, your first class is free.")], schema="ExerciseGym", people_count=5),
}

DASHBOARDS = {
    "logistics": [
        {"type": "stat", "title": "New enquiries this week", "form": "enquiries", "period": "7d", "color": "rose"},
        {"type": "stat", "title": "Unread enquiries", "form": "enquiries", "period": "all", "filter": "unread", "color": "amber"},
        {"type": "stat", "title": "Applications this month", "form": "job-applications", "period": "30d", "color": "emerald"},
        {"type": "chart", "title": "Enquiries per day", "form": "enquiries", "days": 30, "color": "rose", "size": "two_thirds"},
        {"type": "links", "title": "Shortcuts", "links": [{"label": "Shipments", "url": "/admin/data/"}, {"label": "Track page", "url": "/track"},
                                                          {"label": "SEO", "url": "/admin/seo/"}]},
        {"type": "recent", "title": "Latest enquiries", "form": "enquiries", "limit": 8, "size": "half"},
        {"type": "recent", "title": "Latest applications", "form": "job-applications", "limit": 8, "size": "half"},
        {"type": "html", "title": "Live branches by province", "size": "full", "height": 260, "html": """<div id="b" style="display:flex;gap:10px;flex-wrap:wrap;padding:16px">Loading…</div>
<script>fetch('/forms/locations/entries.json?limit=100').then(r=>r.json()).then(d=>{const c={};d.entries.forEach(e=>c[e.province]=(c[e.province]||0)+1);
const b=document.getElementById('b');b.textContent='';Object.entries(c).forEach(([p,n])=>{const x=document.createElement('div');x.style.cssText='padding:14px 18px;border-radius:12px;background:#fff3ee;min-width:130px';
x.innerHTML='<b style="font-size:24px;color:#e4572e"></b><br><span></span>';x.querySelector('b').textContent=n;x.querySelector('span').textContent=p;b.appendChild(x)})}).catch(()=>{document.getElementById('b').textContent='Could not load'});</script>"""},
        {"type": "pages"}, {"type": "plan"},
        {"type": "note", "title": "Team note", "text": "Dashain rush: add two riders per hub from next week.\nCheck COD payouts every Tuesday.", "color": "amber"},
    ],
    "orders": [{"type": "stat", "title": "Orders today", "form": "orders", "period": "today", "color": "amber"},
               {"type": "stat", "title": "Orders this week", "form": "orders", "period": "7d"},
               {"type": "stat", "title": "Unread", "form": "orders", "period": "all", "filter": "unread", "color": "rose"},
               {"type": "chart", "title": "Orders, last 14 days", "form": "orders", "days": 14, "color": "amber", "size": "full"},
               {"type": "recent", "title": "New orders", "form": "orders", "limit": 10, "size": "full"}],
    "clinic": [{"type": "stat", "title": "Appointment requests (7 days)", "form": "appointments", "period": "7d", "size": "half"},
               {"type": "stat", "title": "Still to call back", "form": "appointments", "period": "all", "filter": "unread", "color": "rose", "size": "half"},
               {"type": "recent", "title": "Requests", "form": "appointments", "limit": 12, "size": "two_thirds"},
               {"type": "note", "title": "Reminder", "text": "Confirm every appointment by phone the day before.", "color": "sky"},
               {"type": "chart", "form": "appointments", "days": 90, "size": "full"}],
    "media": [{"type": "stat", "title": "Tips this month", "form": "tips", "period": "30d", "color": "rose"},
              {"type": "stat", "title": "Articles", "form": "articles", "period": "all", "color": "stone"},
              {"type": "stat", "title": "Public articles", "form": "articles", "period": "all", "filter": "public"},
              {"type": "recent", "title": "Latest tips", "form": "tips", "limit": 5, "size": "full"}],
    "bookings": [{"type": "website"}, {"type": "stat", "title": "Reservations (7 days)", "form": "reservations", "period": "7d", "color": "emerald", "size": "third"},
                 {"type": "chart", "title": "Reservations", "form": "reservations", "days": 30, "color": "emerald", "size": "full"},
                 {"type": "recent", "form": "reservations", "limit": 6, "size": "half"}, {"type": "recent", "form": "reviews", "limit": 6, "size": "half"}],
    "school": [{"type": "plan"}, {"type": "stat", "title": "Admission applications", "form": "admissions", "period": "30d", "size": "two_thirds"},
               {"type": "recent", "form": "admissions", "limit": 10, "size": "full"}],
    "empty": [],
}


class Command(BaseCommand):
    help = "LOCAL ONLY: create 10 realistic test sites with data (see the module docstring)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Drop and recreate these 10 test sites (only these).")
        parser.add_argument("--only", help="Comma-separated subdomains to seed.")

    def handle(self, reset=False, only=None, **o):
        import os

        if not settings.DEBUG or os.environ.get("APP_ENV", "local") != "local":
            raise CommandError("seed_test_sites runs only on a local machine (DEBUG on, APP_ENV=local).")
        from apps.billing.models import Plan
        from apps.tenants import services
        from apps.tenants.models import Tenant

        plans = Plan.objects.filter(is_active=True).order_by("pk")
        plan = plans.filter(duration_unit="month", duration_value=3).first() or plans.first()
        if not plan:
            raise CommandError("Create a plan in the portal first.")
        wanted = set(only.split(",")) if only else None
        creds = []
        for spec in SITES:
            sub = spec["sub"]
            if wanted and sub not in wanted:
                continue
            schema = services.schema_for(sub)
            existing = Tenant.objects.filter(schema_name=schema).first()
            if existing and not reset:
                self.stdout.write(f"  {sub}: exists, skipped (use --reset to recreate)")
                continue
            if existing:
                client = existing.client
                existing.delete(force_drop=True)
                if client and not client.sites.exists():
                    client.delete()
            starts = timezone.localdate() - {"expired": timedelta(days=400), "expiring": timedelta(days=plan_days(plan) - 5)}.get(spec["mode"], timedelta(0))
            pw = secrets.token_urlsafe(14)
            email = f"owner@{sub}.example.test"
            tenant = services.create_tenant(
                site={"name": spec["name"], "subdomain": sub},
                client={"name": spec["name"], "email": spec["email"], "phone": spec["phone"], "address": spec["address"], "notes": "Test site (seed_test_sites)"},
                contacts=[{"name": person(), "phone": phone(), "position": "Owner"}], custom_domains=[], plan=plan, starts_on=starts,
                owner={"email": email, "password": pw, "full_name": person()})
            services.save_login(tenant, f"editor@{sub}.example.test", pw + "e", "Site editor")
            with schema_context(tenant.schema_name):
                self.fill(spec)
            connection.set_schema_to_public()
            creds.append((spec, email, pw))
        if creds:
            self.write_credentials(creds)
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(creds)} site(s). Logins are in LOCAL_CREDENTIALS.md."))

    def fill(self, spec):
        from apps.sitebuilder import models as M
        from apps.sitebuilder.history import acting_as

        with acting_as("setup: seed_test_sites"):
            c1, c2 = hex_rgb(spec["accent"]), hex_rgb(spec["accent2"])
            images = []
            for i in range(spec["images"]):
                t = f"{spec['name']} photo {i + 1}"
                m = M.MediaFile(title=t, slug=M.MediaFile.unique_slug(t), ext=".png", name=f"photo-{i + 1}.png", content_type="image/png",
                                uploaded_by="seed@example.test")
                data = png(320, 200, c1 if i % 2 else c2, c2 if i % 2 else c1, f"{spec['sub']}{i}")
                m.size = len(data)
                m.file.save(f"photo-{i + 1}.png", ContentFile(data), save=False)
                m.save()
                images.append(m)
            build(spec, M, images, self.stdout.write)
            cfg = M.SiteSettings.load()
            cfg.coming_soon = spec["mode"] == "coming_soon"
            design = DASHBOARDS.get(spec["dashboard"])
            if design is not None:
                from apps.sitebuilder import dashboard as dash

                cfg.dashboard_mode = "custom"
                cfg.dashboard = dash.clean(design, list(M.SiteForm.objects.values_list("slug", flat=True)))
            cfg.save()
            seo = M.SeoSettings.load()
            seo.site_name, seo.title_suffix, seo.description = spec["name"], f" | {spec['name']}", spec["tagline"]
            seo.share_image, seo.logo = images[0], images[1]
            seo.phone, seo.email, seo.street, seo.city, seo.country = spec["phone"], spec["email"], spec["address"].split(",")[0], spec["address"].split(",")[-1].strip(), "NP"
            seo.llms_enabled = True
            seo.llms_summary = spec["tagline"]
            seo.save()

    def write_credentials(self, creds):
        path = Path(settings.BASE_DIR) / "LOCAL_CREDENTIALS.md"
        text = path.read_text() if path.exists() else "# Local credentials\n"
        start, end = "<!-- seed_test_sites -->", "<!-- /seed_test_sites -->"
        old = {}
        if start in text:
            block = text[text.index(start):text.index(end) + len(end)]
            for line in block.splitlines():
                if line.startswith("| http"):
                    cells = [c.strip(" `") for c in line.strip("|").split("|")]
                    old[cells[0]] = line
            text = text.replace(block, "").rstrip() + "\n"
        port = "8000"
        for spec, email, pw in creds:
            url = f"http://{spec['sub']}.localhost:{port}"
            old[url] = f"| {url} | {spec['sector']} | `{email}` | `{pw}` | `editor@{spec['sub']}.example.test` / `{pw}e` | {spec['mode']} |"
        rows = [old[k] for k in sorted(old)]
        block = "\n".join([start, "## Test sites (seed_test_sites)", "",
                           "LOCAL ONLY. Created by `manage.py seed_test_sites`. Recreate with `--reset` (new passwords). Site sign-in is email + password (no code).", "",
                           "| Site | Sector | Owner | Password | Editor | State |", "|---|---|---|---|---|---|", *rows, end])
        path.write_text(text.rstrip() + "\n\n" + block + "\n")


def plan_days(plan):
    unit = {"day": 1, "week": 7, "month": 30, "year": 365}.get(getattr(plan, "duration_unit", "month"), 30)
    return int(getattr(plan, "duration_value", 1) or 1) * unit

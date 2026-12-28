"""Starter content every new site gets, in plain HTML + CSS + JS so owners can
change every bit of it: a Coming soon page (live by default) and a Home page."""
from html import escape

COMING_SOON_HTML = """<div class="cs">
  <div class="cs-bg" aria-hidden="true">
    <span class="blob blob-1"></span>
    <span class="blob blob-2"></span>
    <span class="grid"></span>
  </div>

  <header class="cs-top">
    <span class="mark">{initials}</span>
    <span class="name">{name}</span>
  </header>

  <main class="cs-main">
    <span class="pill"><i></i>Launching soon</span>
    <h1>{name}</h1>
    <p>Our new website is being crafted right now. We can't wait to show you what we've been working on.</p>
  </main>

  <footer class="cs-foot">
    <span>&copy; <span data-year></span> {name}</span>
    <span>Website by Builder</span>
  </footer>
</div>
"""

COMING_SOON_CSS = """* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
body {
  font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: #1c1917;
  background: #fafaf9;
  -webkit-font-smoothing: antialiased;
}

.cs { position: relative; isolation: isolate; min-height: 100%; display: flex; flex-direction: column; overflow: hidden; }

/* background */
.cs-bg { position: absolute; inset: 0; z-index: -1; pointer-events: none; }
.blob { position: absolute; border-radius: 50%; filter: blur(64px); opacity: .7; }
.blob-1 { width: 40rem; height: 40rem; top: -12rem; left: 50%; transform: translateX(-50%);
  background: linear-gradient(45deg, #c7d2fe, #e0f2fe, #fef3c7); }
.blob-2 { width: 28rem; height: 28rem; bottom: -10rem; right: -6rem; opacity: .6;
  background: linear-gradient(45deg, #ffe4e6, #e0e7ff); }
.grid { position: absolute; inset: 0;
  background-image: linear-gradient(to right, rgba(28,25,23,.05) 1px, transparent 1px),
                    linear-gradient(to bottom, rgba(28,25,23,.05) 1px, transparent 1px);
  background-size: 56px 56px;
  mask-image: radial-gradient(ellipse at center, #000 35%, transparent 75%); }

/* header */
.cs-top { width: 100%; max-width: 72rem; margin: 0 auto; padding: 24px; display: flex; align-items: center; gap: 12px; }
.mark { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px;
  background: #1c1917; color: #fff; font-weight: 700; font-size: 14px; letter-spacing: .03em; }
.name { font-weight: 600; letter-spacing: -.01em; }

/* hero */
.cs-main { flex: 1; width: 100%; max-width: 48rem; margin: 0 auto; padding: 80px 24px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
.pill { display: inline-flex; align-items: center; gap: 8px; padding: 6px 16px; border-radius: 999px;
  border: 1px solid #c7d2fe; background: rgba(255,255,255,.8); color: #4338ca; font-size: 14px; font-weight: 500; }
.pill i { width: 8px; height: 8px; border-radius: 50%; background: #6366f1; animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 0%, 100% { box-shadow: 0 0 0 0 rgba(99,102,241,.5); } 50% { box-shadow: 0 0 0 6px rgba(99,102,241,0); } }
.cs-main h1 { margin: 32px 0 0; font-size: clamp(44px, 8vw, 72px); line-height: 1.05; font-weight: 600; letter-spacing: -.03em; text-wrap: balance; }
.cs-main p { margin: 24px 0 0; max-width: 36rem; font-size: clamp(17px, 2.2vw, 20px); line-height: 1.6; color: #57534e; text-wrap: pretty; }

/* footer */
.cs-foot { width: 100%; max-width: 72rem; margin: 0 auto; padding: 32px 24px; display: flex; flex-wrap: wrap;
  justify-content: space-between; gap: 8px; font-size: 14px; color: #78716c; }
"""

SHARED_JS = """// Keep the copyright year current.
document.querySelectorAll("[data-year]").forEach((el) => {
  el.textContent = new Date().getFullYear();
});
"""


HOME_HTML = """<header class="nav">
  <a href="/" class="brand"><span class="mark">{initials}</span>{name}</a>
  <nav><a href="#about">About</a><a href="#services">Services</a><a href="#contact" class="btn">Contact us</a></nav>
</header>

<section class="hero">
  <p class="eyebrow">Welcome to {name}</p>
  <h1>Write a headline that says what you do.</h1>
  <p class="lead">Use this space for one or two sentences about your business and why people choose you.</p>
  <div class="actions"><a href="#contact" class="btn">Get in touch</a><a href="#services" class="btn btn-ghost">Our services</a></div>
</section>

<section id="services" class="cards">
  <article><h3>Service one</h3><p>Describe what you offer and who it helps.</p></article>
  <article><h3>Service two</h3><p>Describe what you offer and who it helps.</p></article>
  <article><h3>Service three</h3><p>Describe what you offer and who it helps.</p></article>
</section>

<section id="about" class="about">
  <h2>About us</h2>
  <p>Tell your story: when you started, what you believe in and what makes you different.</p>
</section>

<section id="contact" class="contact">
  <h2>Let's talk</h2>
  <p>Add your phone number, email and address here.</p>
</section>

<footer class="foot"><span>&copy; <span data-year></span> {name}</span></footer>
"""

HOME_CSS = """* { box-sizing: border-box; }
body { margin: 0; font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: #1c1917; background: #fff; -webkit-font-smoothing: antialiased; line-height: 1.6; }
a { color: inherit; text-decoration: none; }
section, .nav, .foot { max-width: 72rem; margin: 0 auto; padding-left: 24px; padding-right: 24px; }

.nav { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding-top: 20px; padding-bottom: 20px; }
.brand { display: flex; align-items: center; gap: 10px; font-weight: 600; }
.mark { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; background: #1c1917; color: #fff; font-size: 13px; font-weight: 700; }
.nav nav { display: flex; align-items: center; gap: 24px; font-size: 15px; color: #57534e; }

.btn { display: inline-block; padding: 10px 18px; border-radius: 10px; background: #1c1917; color: #fff !important; font-weight: 600; font-size: 15px; }
.btn-ghost { background: transparent; color: #1c1917 !important; box-shadow: inset 0 0 0 1px #d6d3d1; }

.hero { padding-top: 96px; padding-bottom: 96px; text-align: center; }
.eyebrow { margin: 0; color: #4f46e5; font-weight: 600; font-size: 14px; letter-spacing: .04em; text-transform: uppercase; }
.hero h1 { margin: 16px auto 0; max-width: 46rem; font-size: clamp(38px, 6vw, 60px); line-height: 1.1; letter-spacing: -.03em; text-wrap: balance; }
.lead { margin: 20px auto 0; max-width: 36rem; font-size: 19px; color: #57534e; }
.actions { margin-top: 32px; display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }

.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px; padding-bottom: 80px; }
.cards article { padding: 28px; border-radius: 16px; background: #fafaf9; border: 1px solid #e7e5e4; }
.cards h3 { margin: 0 0 8px; font-size: 18px; }
.cards p { margin: 0; color: #57534e; }

.about, .contact { padding-top: 64px; padding-bottom: 64px; text-align: center; }
.about h2, .contact h2 { margin: 0; font-size: 32px; letter-spacing: -.02em; }
.about p, .contact p { margin: 12px auto 0; max-width: 40rem; color: #57534e; font-size: 17px; }
.contact { background: #fafaf9; border-radius: 24px; margin-bottom: 64px; }

.foot { padding-top: 32px; padding-bottom: 32px; border-top: 1px solid #e7e5e4; font-size: 14px; color: #78716c; }

@media (max-width: 640px) { .nav nav a:not(.btn) { display: none; } }
"""


def initials_for(name):
    words = [w for w in name.split() if w[:1].isalnum()]
    return ("".join(w[0] for w in words[:2]) or name[:1]).upper()


def _fmt(html, site_name):
    return html.format(name=escape(site_name), initials=escape(initials_for(site_name)))


def _create_published(**fields):
    from django.utils import timezone

    from .models import Page

    page = Page.objects.create(
        draft_html=fields["html"], draft_css=fields["css"], draft_js=fields["js"],
        published_at=timezone.now(), **fields)
    return page


def ensure_system_pages(site_name):
    """Every site has a Home page and a Coming soon page (and its settings row)."""
    from .models import Page, SiteSettings

    SiteSettings.load()
    if not Page.objects.filter(role=Page.ROLE_COMING_SOON).exists():
        _create_published(
            role=Page.ROLE_COMING_SOON, path="", title=site_name, is_published=True,
            description=f"{site_name}: our new website is coming soon.",
            html=_fmt(COMING_SOON_HTML, site_name), css=COMING_SOON_CSS, js=SHARED_JS)
    if not Page.objects.filter(role=Page.ROLE_HOME).exists():
        existing = Page.objects.filter(path="/").first()
        if existing:  # adopt a page already living at "/"
            existing.role, existing.is_published = Page.ROLE_HOME, True
            existing.save(update_fields=["role", "is_published"])
        else:
            _create_published(
                role=Page.ROLE_HOME, path="/", title=site_name, is_published=True,
                description=f"Welcome to {site_name}.",
                html=_fmt(HOME_HTML, site_name), css=HOME_CSS, js=SHARED_JS)


ensure_landing_page = ensure_system_pages  # old name

"""How a site appears in search engines and AI assistants.

- meta(): the <head> of every page: title, description, canonical, robots, Open Graph /
  X cards, verification codes, favicon and JSON-LD structured data.
- Entry pages: a page at "/blogs/*" linked to a form (Page.source_form) is rendered on
  the server for each address /blogs/<slug>: {{ entry.title }} tokens and
  <x-if entry="cover_image">…</x-if> blocks are filled in before the page is sent, so
  search engines and AI crawlers read the real post. Only published entries of forms
  that show entries publicly, and only fields marked public, are ever used.
- robots.txt, sitemap.xml and llms.txt, built from the live pages and entries.
- audit(): the SEO checklist on the admin's SEO page.

Owner HTML is never run through Django's template engine: tokens are plain regex
substitutions with escaped values (see rendering.py for the same rule)."""
import json
import re
from datetime import date
from html import escape as _esc

from .formbuilder import LINK_TYPES, MEDIA_TYPES, Lookup, clean_html, display, ftype, html_to_text

TITLE_MAX, DESC_MAX = 60, 160
SITEMAP_MAX = 50_000
LLMS_MAX = 500
SLUG_OK = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

TOKEN_RE = re.compile(
    r"\{\{\s*entry\.([a-z][a-z0-9_]*)(?:\.(title|url))?\s*(?:\|\s*(date|text))?\s*\}\}")
IF_RE = re.compile(r'<x-if\s+entry\s*=\s*["\'](!?)([a-z][a-z0-9_]*)["\']\s*>(.*?)</x-if\s*>', re.I | re.S)

# robots.txt: who is who (2026). Each group only gets rules when the owner says no.
AI_SEARCH_BOTS = ["OAI-SearchBot", "ChatGPT-User", "Claude-SearchBot", "Claude-User", "PerplexityBot",
                  "Perplexity-User", "DuckAssistBot"]
AI_TRAINING_BOTS = ["GPTBot", "ClaudeBot", "anthropic-ai", "Google-Extended", "Applebot-Extended", "CCBot",
                    "Meta-ExternalAgent", "Bytespider", "Amazonbot", "cohere-ai"]
PRIVATE_PATHS = ["/admin/", "/run/", "/forms/"]
ROBOTS_LINE = re.compile(r"^\s*(#.*|(user-agent|allow|disallow|crawl-delay|sitemap|host)\s*:.*)?\s*$", re.I)
VERIFY_RE = re.compile(r"^[A-Za-z0-9_\-=.:+/]{4,120}$")


def esc(value):
    return _esc(str(value or ""), quote=True)


def nice_date(value):
    try:
        d = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return ""
    return f"{d.day} {d.strftime('%B %Y')}"


def clip(text, n):
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= n:
        return text
    cut = text[:n - 1].rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:-") + "…"


# ---------------------------------------------------------------- base URL
def base_url(request):
    """The site's main address: canonical links always use the primary domain."""
    if request is None:
        return ""
    tenant = getattr(request, "tenant", None)
    host = request.get_host()
    if tenant is not None:
        d = tenant.domains.order_by("-is_primary", "kind", "domain").first()
        if d is not None:
            port = request.get_port()
            host = d.domain + ("" if port in ("80", "443") else f":{port}")
    return f"{request.scheme}://{host}"


def absolute(base, url):
    if not url:
        return ""
    return url if url.startswith(("http://", "https://")) else base + url


# ---------------------------------------------------------------- entry pages
def wildcard_parent(page):
    return page.path[:-2] if page.path.endswith("/*") else None


def entry_url(page, entry):
    slug = str(entry.data.get(page.source_field) or "")
    return f"{wildcard_parent(page)}/{slug}" if SLUG_OK.match(slug) else None


def public_fields(site_form):
    return [f for f in site_form.active_fields if f.get("public")]


def slug_fields(site_form):
    """Fields an address can be matched by: slug (or short text) fields that are public."""
    return [f for f in public_fields(site_form) if ftype(f) in ("slug", "text")]


def find_entry(page, slug, owner=False):
    """The entry /blogs/<slug> shows, or None. Visitors only get published entries of public forms."""
    form = page.source_form
    if form is None or not page.source_field or not SLUG_OK.match(slug or ""):
        return None
    if not any(f["key"] == page.source_field for f in slug_fields(form)):
        return None
    qs = form.entries.filter(**{f"data__{page.source_field}": slug})
    if not owner:
        if not form.public_entries:
            return None
        qs = qs.filter(is_published=True)
    return qs.order_by("-is_published", "-created_at").first()


def entry_is_public(entry):
    return entry.is_published and entry.form.public_entries


class EntryValues:
    """The public fields of one entry, as HTML (for the page) and as plain text (for <head>)."""

    def __init__(self, entry, page=None, lookup=None):
        self.entry, self.page = entry, page
        self.lookup = lookup or Lookup(public=True)
        self.fields = {f["key"]: f for f in public_fields(entry.form)}

    def file(self, value):
        return self.lookup.files().get(value) if isinstance(value, int) else None

    def get(self, key, part=None, flt=None, html=False):
        e = self.entry
        if key == "id":
            return str(e.pk)
        if key == "url":
            return (entry_url(self.page, e) or "") if self.page else ""
        if key in ("created_at", "updated_at"):
            v = getattr(e, key)
            return nice_date(v) if flt == "date" else v.isoformat()
        f = self.fields.get(key)
        if f is None:
            return ""
        t, v = ftype(f), e.data.get(key)
        if v in (None, "", []):
            return ""
        if t in MEDIA_TYPES:
            m = self.file(v)
            if m is None:
                return ""
            return m.title if part == "title" else m.url
        if t == "link":
            return self.lookup.choices(f.get("target")).get(v, "") if isinstance(v, int) else ""
        if t == "links":
            names = self.lookup.choices(f.get("target"))
            return ", ".join(names[x] for x in (v if isinstance(v, list) else []) if x in names)
        if t == "richtext":
            return clean_html(v) if html and flt != "text" else html_to_text(v)
        if t == "date" and flt == "date":
            return nice_date(v)
        if t == "checkbox":
            return "Yes" if v is True else ""
        return display(v)

    def truthy(self, key):
        return bool(self.get(key))

    def fill(self, html):
        """Fill tokens in page HTML. Inside a tag (an attribute) values are always escaped text."""
        if not html:
            return html
        html = IF_RE.sub(lambda m: m.group(3) if self.truthy(m.group(2)) != bool(m.group(1)) else "", html)
        out, last = [], 0
        for m in TOKEN_RE.finditer(html):
            before = html[last:m.start()]
            out.append(before)
            head = html[:m.start()]
            in_tag = head.rfind("<") > head.rfind(">")
            key, part, flt = m.group(1), m.group(2), m.group(3)
            f = self.fields.get(key)
            if f is not None and ftype(f) == "richtext" and not in_tag and flt != "text":
                out.append(self.get(key, part, flt, html=True))  # cleaned when saved, and again here
            else:
                out.append(esc(self.get(key, part, flt)))
            last = m.end()
        out.append(html[last:])
        return "".join(out)

    def fill_text(self, text):
        """Fill tokens in a title or description: plain text."""
        if not text:
            return ""
        text = IF_RE.sub(lambda m: m.group(3) if self.truthy(m.group(2)) != bool(m.group(1)) else "", text)
        return TOKEN_RE.sub(lambda m: self.get(m.group(1), m.group(2), m.group(3) or "text"), text).strip()

    # what the head uses when the owner set nothing
    def title(self):
        for f in self.fields.values():
            if ftype(f) == "text":
                return self.get(f["key"])
        return f"#{self.entry.pk}"

    def summary(self):
        for kind in ("textarea", "richtext"):
            for f in self.fields.values():
                if ftype(f) == kind and self.get(f["key"]):
                    return clip(self.get(f["key"], flt="text"), DESC_MAX)
        return ""

    def image(self):
        for f in self.fields.values():
            if ftype(f) == "image":
                m = self.file(self.entry.data.get(f["key"]))
                if m is not None and m.is_image:
                    return m
        return None

    def published(self):
        for f in self.fields.values():
            if ftype(f) == "date" and self.entry.data.get(f["key"]):
                return str(self.entry.data[f["key"]])[:10]
        return self.entry.created_at.date().isoformat()

    def tokens(self):
        """{token: value} for the editor's live preview."""
        out = {"id": self.get("id"), "url": self.get("url")}
        for key, f in self.fields.items():
            out[key] = self.get(key, html=True)
            if ftype(f) in MEDIA_TYPES:
                out[key + ".title"] = self.get(key, "title")
            if ftype(f) in ("date",):
                out[key + "|date"] = self.get(key, flt="date")
            if ftype(f) == "richtext":
                out[key + "|text"] = self.get(key, flt="text")
        return out


def sample_entry(page):
    """The newest public entry, to preview an entry page with."""
    form = page.source_form if page is not None else None
    if form is None or not page.source_field:
        return None
    for e in form.entries.filter(is_published=True)[:20]:
        if entry_url(page, e):
            return e
    return form.entries.first()


# ---------------------------------------------------------------- <head>
def page_title(page, cfg, values=None):
    """(title, came_from_owner_seo_title)."""
    seo = (values.entry.seo or {}) if values else {}
    if seo.get("title"):
        return seo["title"].strip(), True
    if page.seo_title:
        t = values.fill_text(page.seo_title) if values else page.seo_title.strip()
        if t:
            return t, True
    base = values.title() if values else page.title
    suffix = cfg.title_suffix if cfg else ""
    brand = (suffix or "").strip(" |-–—·:")
    if brand and brand.lower() not in base.lower():  # "… | New York Cargo Nepal" already says it
        base = base.rstrip() + suffix
    return base, False


def page_description(page, cfg, values=None):
    seo = (values.entry.seo or {}) if values else {}
    if seo.get("description"):
        return seo["description"].strip()
    if values:
        d = values.fill_text(page.description) if "{{" in (page.description or "") else ""
        return clip(d or values.summary() or page.description or (cfg.description if cfg else ""), 300)
    return page.description or (cfg.description if cfg else "")


def page_image(page, cfg, values=None, lookup=None):
    seo = (values.entry.seo or {}) if values else {}
    files = (values.lookup if values else (lookup or Lookup(public=True))).files()
    if seo.get("image") and files.get(seo["image"]):
        return files[seo["image"]]
    if values and values.image():
        return values.image()
    if page.share_image_id and files.get(page.share_image_id):
        return files[page.share_image_id]
    if cfg and cfg.share_image_id and files.get(cfg.share_image_id):
        return files[cfg.share_image_id]
    if cfg and cfg.logo_id:  # better than a bare link: networks show it as a small square
        return files.get(cfg.logo_id)
    return None


def site_icon(cfg, files=None):
    """(url, type, is_picture) of the site's browser icon: the favicon, else the logo, else a letter icon
    made from the site's name (/favicon.svg). There is always one, so tabs and Google never show a blank."""
    files = files if files is not None else Lookup(public=True).files()
    for fid in (cfg.favicon_id, cfg.logo_id):
        f = files.get(fid) if fid else None
        if f is not None:
            return f.url, f.content_type, True
    return "/favicon.svg", "image/svg+xml", False


LETTER_COLOURS = ("#4f46e5", "#0f766e", "#b45309", "#be123c", "#7c3aed", "#0369a1", "#15803d", "#c2410c")


def letter_icon(name, colour=None):
    """A square SVG icon: the first letter of the site's name on a coloured, rounded tile."""
    import hashlib
    from xml.sax.saxutils import escape

    letter = next((c for c in (name or "") if c.isalnum()), "•").upper()
    if not colour:
        colour = LETTER_COLOURS[hashlib.sha1((name or "").encode()).digest()[0] % len(LETTER_COLOURS)]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="14" fill="{escape(colour)}"/>'
            '<text x="32" y="32" dy=".35em" text-anchor="middle" fill="#fff" '
            'font-family="ui-sans-serif,-apple-system,Segoe UI,Roboto,sans-serif" font-size="36" font-weight="700">'
            f'{escape(letter)}</text></svg>')


ARTICLE_TYPES = ("Article", "BlogPosting", "NewsArticle")


def _org(cfg, name, base, files):
    kind = cfg.business_type or "Organization"
    org = {"@type": kind, "@id": base + "/#org", "name": name, "url": base + "/"}
    logo = files.get(cfg.logo_id) if cfg.logo_id else None
    if logo is not None:
        org["image" if kind == "Person" else "logo"] = base + logo.url
    if kind != "Person":
        for k, v in (("telephone", cfg.phone), ("email", cfg.email)):
            if v:
                org[k] = v
        addr = {k: v for k, v in (("streetAddress", cfg.street), ("addressLocality", cfg.city),
                                  ("addressRegion", cfg.region), ("postalCode", cfg.postal_code),
                                  ("addressCountry", cfg.country)) if v}
        if addr:
            org["address"] = {"@type": "PostalAddress", **addr}
        if cfg.opening_hours and kind not in ("Organization", "NGO", "EducationalOrganization"):
            org["openingHours"] = [h.strip() for h in cfg.opening_hours.split(",") if h.strip()]
    if cfg.social_list:
        org["sameAs"] = cfg.social_list
    return org


def _breadcrumbs(page, base, title, url):
    """Home › parent pages that exist › this page."""
    from .models import Page

    parts = [p for p in page.path.split("/") if p and p != "*"]
    upto = len(parts) + 1 if page.path.endswith("/*") else len(parts)
    parents = ["/" + "/".join(parts[:i]) for i in range(1, upto)]
    known = {p.path: p for p in Page.objects.filter(path__in=parents, is_published=True).exclude(published_at=None)}
    items = [("Home", base + "/")] + [(known[p].title.split(" | ")[0], base + p) for p in parents if p in known]
    items.append((title.split(" | ")[0], url))
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def meta(page, request=None, entry=None, owner_note=None, cfg=None):
    """Everything sites/page.html puts in <head>."""
    from .models import SeoSettings

    cfg = cfg or SeoSettings.load()
    lookup = Lookup(public=True)
    values = EntryValues(entry, page, lookup) if entry is not None else None
    base = base_url(request)
    url = ""
    if request is not None:
        url = base + ((entry_url(page, entry) if entry is not None else None) or page.path or "/")
    title, _ = page_title(page, cfg, values)
    description = clip(page_description(page, cfg, values), 300)
    image = page_image(page, cfg, values, lookup)
    image_url = absolute(base, image.url) if image is not None else ""

    hidden = bool(not cfg.search_engines or page.noindex or owner_note or not getattr(page, "is_published", True)
                  or (entry is not None and ((entry.seo or {}).get("noindex") or not entry_is_public(entry))))
    is_home = getattr(page, "role", "") == "home" or page.path == "/"
    kind = page.schema_type or ("BlogPosting" if entry is not None else "WebPage")
    files = lookup.files()
    favicon_url, favicon_type, favicon_picture = site_icon(cfg, files)
    tenant = getattr(request, "tenant", None)
    site_name = cfg.site_name or (tenant.name if tenant is not None else "")

    jsonld = ""
    if request is not None and site_name and not hidden:
        org = _org(cfg, site_name, base, files)
        graph = [org]
        if is_home:
            graph.append({"@type": "WebSite", "@id": base + "/#website", "name": site_name, "url": base + "/",
                          "inLanguage": cfg.language or "en", "publisher": {"@id": org["@id"]}})
        node = {"@type": kind, "@id": url + "#main", "url": url, "name": title, "inLanguage": cfg.language or "en"}
        if description:
            node["description"] = description
        if image_url:
            node["image"] = image_url
        if kind in ARTICLE_TYPES:
            node["headline"] = clip(values.title() if values else page.title.split(" | ")[0], 110)
            node["mainEntityOfPage"] = url
            published = values.published() if values else (page.published_at.date().isoformat() if page.published_at else "")
            if published:
                node["datePublished"] = published
            node["dateModified"] = (entry.updated_at if entry is not None else page.updated_at).isoformat()
            node["author"] = node["publisher"] = {"@id": org["@id"]}
        elif kind == "Service":
            node["provider"] = {"@id": org["@id"]}
        else:
            node["isPartOf"] = ({"@id": base + "/#website"} if is_home
                                else {"@type": "WebSite", "name": site_name, "url": base + "/"})
        graph.append(node)
        if not is_home:
            graph.append(_breadcrumbs(page, base, title, url))
        jsonld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False,
                            separators=(",", ":"))
        jsonld = jsonld.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    return {
        "title": title, "description": description, "canonical": url,
        "robots": "noindex, nofollow" if hidden else "index, follow, max-image-preview:large",
        "lang": cfg.language or "en", "site_name": site_name,
        "og_type": "article" if kind in ARTICLE_TYPES else "website",
        "image": image_url,
        "image_alt": (values.title() if values else "") or (image.title if image is not None else ""),
        "image_type": image.content_type if image is not None else "",
        "twitter_card": "summary_large_image" if image_url and getattr(image, "id", None) != cfg.logo_id else "summary",
        "favicon": favicon_url, "favicon_type": favicon_type, "favicon_picture": favicon_picture,
        "verify": [(n, v) for n, v in (("google-site-verification", cfg.google_verification),
                                       ("msvalidate.01", cfg.bing_verification),
                                       ("yandex-verification", cfg.yandex_verification)) if v],
        "jsonld": jsonld, "llms": cfg.llms_enabled,
        "published": values.published() if values else "",
        "modified": entry.updated_at.isoformat() if entry is not None else "",
    }


# ---------------------------------------------------------------- crawlable lists
def live_pages():
    """Pages a visitor can open, without the "/x/*" templates."""
    from .models import Page

    return [p for p in Page.objects.exclude(published_at=None).filter(is_published=True)
            .exclude(role=Page.ROLE_COMING_SOON).select_related("source_form").order_by("path")
            if not p.path.endswith("/*")]


def entry_pages():
    from .models import Page

    return [p for p in Page.objects.exclude(published_at=None).filter(is_published=True, path__endswith="/*")
            .exclude(source_form=None).select_related("source_form")
            if p.source_field and p.source_form.public_entries]


def public_entries(page, limit=SITEMAP_MAX):
    """(url, entry) for every public entry the page shows."""
    out = []
    for e in page.source_form.entries.filter(is_published=True).order_by("-created_at")[:limit]:
        u = entry_url(page, e)
        if u:
            out.append((u, e))
    return out


def robots_txt(request):
    from .models import SeoSettings

    cfg = SeoSettings.load()
    lines = ["User-agent: *"]
    if not cfg.search_engines:
        lines.append("Disallow: /")
    else:
        lines += [f"Disallow: {p}" for p in PRIVATE_PATHS]
    for allowed, bots, why in ((cfg.ai_search, AI_SEARCH_BOTS, "AI assistants that search and cite websites"),
                               (cfg.ai_training, AI_TRAINING_BOTS, "AI model training")):
        if not allowed and cfg.search_engines:
            lines += ["", f"# {why}: not allowed"] + [f"User-agent: {b}" for b in bots] + ["Disallow: /"]
    extra = [ln.rstrip() for ln in cfg.robots_extra.splitlines() if ROBOTS_LINE.match(ln)]
    if any(x.strip() for x in extra):
        lines += [""] + extra
    lines += ["", f"Sitemap: {base_url(request)}/sitemap.xml"]
    return "\n".join(lines) + "\n"


def sitemap_xml(request):
    from .models import SeoSettings, SiteSettings

    cfg = SeoSettings.load()
    base = base_url(request)
    urls = []
    if cfg.search_engines:
        pages = live_pages()
        if SiteSettings.load().coming_soon:
            pages = []
            urls.append((base + "/", None))
        for p in pages:
            if not p.noindex:
                urls.append((base + p.path, p.updated_at))
        if not SiteSettings.load().coming_soon:
            for p in entry_pages():
                if p.noindex:
                    continue
                for u, e in public_entries(p):
                    if not (e.seo or {}).get("noindex"):
                        urls.append((base + u, e.updated_at))
    seen, rows = set(), []
    for loc, mod in urls[:SITEMAP_MAX]:
        if loc in seen:
            continue
        seen.add(loc)
        rows.append(f"  <url><loc>{esc(loc)}</loc>" + (f"<lastmod>{mod.date().isoformat()}</lastmod>" if mod else "") + "</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + ("\n" if rows else "") + "</urlset>\n")


def _md(text):
    return re.sub(r"[\[\]\n]", " ", text or "").strip()


def llms_txt(request):
    """https://llmstxt.org: a plain summary of the site for AI assistants. None if switched off."""
    from .models import SeoSettings, SiteSettings

    cfg = SeoSettings.load()
    if not cfg.llms_enabled:
        return None
    base = base_url(request)
    name = cfg.site_name or request.tenant.name
    out = [f"# {_md(name)}", ""]
    summary = cfg.llms_summary.strip() or cfg.description.strip()
    if summary:
        out += ["> " + " ".join(summary.split()), ""]
    contact = [x for x in (cfg.phone and f"Phone: {cfg.phone}", cfg.email and f"Email: {cfg.email}",
                           ", ".join(v for v in (cfg.street, cfg.city, cfg.region, cfg.postal_code, cfg.country) if v)
                           and "Address: " + ", ".join(v for v in (cfg.street, cfg.city, cfg.region, cfg.postal_code, cfg.country) if v),
                           cfg.opening_hours and f"Opening hours: {cfg.opening_hours}") if x]
    if contact:
        out += [f"- {c}" for c in contact] + [""]
    if cfg.llms_extra.strip():
        out += [cfg.llms_extra.strip(), ""]
    if SiteSettings.load().coming_soon:
        out += ["This website is coming soon.", ""]
        return "\n".join(out)
    lookup = Lookup(public=True)
    pages = [p for p in live_pages() if not p.noindex]
    if pages:
        out.append("## Pages")
        for p in pages:
            desc = page_description(p, cfg)
            title, _ = page_title(p, None)
            out.append(f"- [{_md(title)}]({base}{p.path})" + (f": {_md(desc)}" if desc else ""))
        out.append("")
    for p in entry_pages():
        if p.noindex:
            continue
        items = [(u, e) for u, e in public_entries(p, LLMS_MAX) if not (e.seo or {}).get("noindex")]
        if not items:
            continue
        out.append(f"## {_md(p.source_form.name)}")
        for u, e in items:
            v = EntryValues(e, p, lookup)
            desc = (e.seo or {}).get("description") or v.summary()
            out.append(f"- [{_md((e.seo or {}).get('title') or v.title())}]({base}{u})" + (f": {_md(desc)}" if desc else ""))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- the admin's checklist
def audit(cfg):
    """[(level, where, message, link)]: level is "fix" or "tip"."""
    from django.urls import reverse

    from .models import Page, SiteSettings

    out = []
    seo_url = reverse("siteadmin:seo")
    if not cfg.search_engines:
        out.append(("fix", "Whole site", "Search engines are asked not to show your site.", seo_url))
    if SiteSettings.load().coming_soon:
        out.append(("tip", "Whole site", "Coming soon is live: search engines only see that page.", reverse("siteadmin:pages")))
    if not cfg.site_name:
        out.append(("fix", "Whole site", "Add your brand name.", seo_url))
    if not cfg.description:
        out.append(("tip", "Whole site", "Add a default description.", seo_url))
    if not cfg.share_image_id:
        out.append(("tip", "Whole site", "Add a default share image (1200 × 630 px) so shared links get a big picture. Until then your logo is used, if you have one.", seo_url))
    if not cfg.favicon_id:
        out.append(("tip", "Whole site", "Add a favicon: Google shows it next to your results. Until then your logo, or your first letter, is used.", seo_url))
    if not (cfg.phone or cfg.email or cfg.city):
        out.append(("tip", "Whole site", "Add business details: Google and AI assistants use them to answer “where”, “when” and “how to contact”.", seo_url))
    if cfg.llms_enabled and not cfg.llms_summary:
        out.append(("tip", "Whole site", "Write a short summary for AI assistants.", seo_url))
    if not cfg.google_verification:
        out.append(("tip", "Whole site", "Connect Google Search Console to see how people find you.", seo_url))

    titles = {}
    for p in Page.objects.exclude(role=Page.ROLE_COMING_SOON).order_by("path"):
        link = reverse("siteadmin:page_edit", args=[p.pk])
        if not p.ever_published or not p.is_published or p.path == "/not-found":
            continue
        if p.path.endswith("/*"):
            if not p.source_form_id:
                out.append(("fix", p.path, "Its content loads with JavaScript, so search engines may not see it. "
                            "Link it to a form (Shows entries from) to send each post ready-made.", link))
            continue
        if p.noindex:
            out.append(("tip", p.path, "Hidden from search engines.", link))
            continue
        title, _ = page_title(p, cfg)
        titles.setdefault(title.lower(), []).append(p.path)
        if len(title) > TITLE_MAX:
            out.append(("tip", p.path, f"Title is {len(title)} characters; Google shows about {TITLE_MAX}.", link))
        if not p.description:
            out.append(("fix", p.path, "No description: Google will pick some text from the page.", link))
        elif len(p.description) > DESC_MAX:
            out.append(("tip", p.path, f"Description is {len(p.description)} characters; Google shows about {DESC_MAX}.", link))
        elif len(p.description) < 50:
            out.append(("tip", p.path, "Description is very short.", link))
    for t, paths in titles.items():
        if len(paths) > 1:
            out.append(("fix", ", ".join(paths), "These pages have the same title.", None))

    lookup = Lookup(public=True)
    for p in entry_pages():
        for u, e in public_entries(p, 1000):
            if (e.seo or {}).get("noindex"):
                continue
            v = EntryValues(e, p, lookup)
            link = reverse("siteadmin:entry_edit", args=[e.form_id, e.pk])
            title, _ = page_title(p, cfg, v)
            if len(title) > TITLE_MAX + 10:
                out.append(("tip", u, f"Title is {len(title)} characters; set a shorter SEO title.", link))
            if not page_description(p, cfg, v):
                out.append(("fix", u, "No description or summary.", link))
            if page_image(p, cfg, v, lookup) is None:
                out.append(("tip", u, "No image for social media.", link))
    return out

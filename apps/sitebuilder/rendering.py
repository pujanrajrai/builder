"""Turns a Page (+ the components it uses) into one HTML document.

Owner content is NEVER run through Django's template engine (that would let
page authors execute template code on the server). Components are expanded
with a plain regex, with loop and depth protection."""
import re

COMPONENT_RE = re.compile(
    r'<x-component\s+name\s*=\s*["\']([a-z0-9][a-z0-9_-]*)["\']\s*(?:/>|>\s*</x-component\s*>)', re.I
)
MAX_DEPTH = 5
FORM_RE = re.compile(
    r'<x-form\s+name\s*=\s*["\']([a-z0-9][a-z0-9_-]*)["\']\s*(?:/>|>(.*?)</x-form\s*>)', re.I | re.S
)


def expand_forms(html):
    """Replace <x-form name="…"> with the real form. Returns (html, used?)."""
    slugs = {m[0].lower() for m in FORM_RE.findall(html)}
    if not slugs:
        return html, False
    from .formbuilder import render_public
    from .models import SiteForm

    forms = {f.slug: f for f in SiteForm.objects.filter(slug__in=slugs)}

    def sub(m):
        f = forms.get(m.group(1).lower())
        return str(render_public(f, m.group(2))) if f else f"<!-- form '{m.group(1).lower()}' not found -->"

    return FORM_RE.sub(sub, html), True


PUBLIC_KEY_RE = re.compile(
    r'<x-public-key\s+secret\s*=\s*["\']([a-z0-9_-]+)["\']\s+field\s*=\s*["\']([a-z0-9_-]+)["\']\s*(?:/>|>\s*</x-public-key\s*>)', re.I
)


def expand_public_keys(html):
    """Replace <x-public-key secret="esewa" field="merchant_id"> with that PUBLIC value (escaped).
    Private values never come out here: they are encrypted and only server code reads them."""
    if "<x-public-key" not in html.lower():
        return html
    from django.utils.html import escape

    from .secrets import public_values

    values = public_values()

    def sub(m):
        v = values.get((m.group(1).lower(), m.group(2).lower()))
        return escape(v) if v is not None else f"<!-- public key '{m.group(1).lower()}.{m.group(2).lower()}' not found -->"

    return PUBLIC_KEY_RE.sub(sub, html)


def _safe_style(css):
    return css.replace("</style", "<\\/style")


def _safe_script(js):
    return js.replace("</script", "<\\/script")


def expand(html, components):
    """Replace component tags with their HTML. Returns (html, slugs used in order)."""
    used = []

    def run(text, stack):
        def sub(match):
            slug = match.group(1).lower()
            comp = components.get(slug)
            if comp is None:
                return f"<!-- component '{slug}' not found -->"
            if slug in stack or len(stack) >= MAX_DEPTH:
                return f"<!-- component '{slug}' skipped: it includes itself -->"
            if slug not in used:
                used.append(slug)
            return run(comp["html"], stack + (slug,))

        return COMPONENT_RE.sub(sub, text or "")

    return run(html, ()), used


def components_map(queryset, draft=False):
    if draft:
        return {c.slug: {"html": c.draft_html, "css": c.draft_css, "js": c.draft_js} for c in queryset}
    # Never-published components render as nothing on the live site.
    return {c.slug: ({"html": c.html, "css": c.css, "js": c.js} if c.ever_published else {"html": "", "css": "", "js": ""})
            for c in queryset}


def render_page(page, components, draft=False):
    """Returns the parts the sites/page.html template needs."""
    html, css_own, js_own = ((page.draft_html, page.draft_css, page.draft_js) if draft
                             else (page.html, page.css, page.js))
    body, used = expand(html, components)
    body, has_form = expand_forms(body)
    body = expand_public_keys(body)
    css = "\n".join(_safe_style(components[s]["css"]) for s in used if components[s]["css"].strip())
    js = [_safe_script(components[s]["js"]) for s in used if components[s]["js"].strip()]
    if has_form:  # defaults first so page/component CSS can override them
        from .formbuilder import FORM_CSS, FORM_JS

        css = f"{FORM_CSS}\n{css}"
        js.insert(0, FORM_JS)
    if css_own.strip():
        css = f"{css}\n{_safe_style(css_own)}" if css else _safe_style(css_own)
    if js_own.strip():
        js.append(_safe_script(js_own))
    return {"body": body, "css": css, "scripts": js, "used": used}


def preview_document(obj, kind):
    """Full HTML of the draft (with draft components), for owner previews."""
    from django.template.loader import render_to_string

    from .models import Component

    comps = components_map(Component.objects.all(), draft=True)
    if kind == "component":
        comps.pop(obj.slug, None)
        comps[obj.slug] = {"html": obj.draft_html, "css": obj.draft_css, "js": obj.draft_js}

        class _P:  # a page that just holds the component
            title, description, is_published = obj.name, "", True
            draft_html, draft_css, draft_js = f'<x-component name="{obj.slug}"></x-component>', "", ""

        obj = _P()
    parts = render_page(obj, comps, draft=True)
    if kind == "page" and getattr(obj, "source_form_id", None) and obj.path.endswith("/*"):
        from .seo import EntryValues, sample_entry

        entry = sample_entry(obj)  # an entry page: show it with a real entry
        if entry is not None:
            parts["body"] = EntryValues(entry, obj).fill(parts["body"])
    return render_to_string("sites/page.html", {"page": obj, "owner_note": None, **parts})


def live_document(request):
    """Full HTML of what a visitor sees at "/" right now (live versions only), for the dashboard."""
    from django.template.loader import render_to_string

    from apps.core.views import site_context

    from .models import Component, Page, SiteSettings

    if SiteSettings.load().coming_soon:
        page = Page.objects.filter(role=Page.ROLE_COMING_SOON).first()
        if page is None:
            return render_to_string("sites/coming_soon.html", site_context(request), request=request)
    else:
        page = Page.objects.filter(path="/").first()
        if page is None or not page.ever_published or not page.is_published:
            return render_to_string("sites/not_found.html", site_context(request), request=request)
    parts = render_page(page, components_map(Component.objects.all()))
    return render_to_string("sites/page.html", {"page": page, "owner_note": None, **parts})

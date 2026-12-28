"""Prompts an AI agent can be given to build this site's pages and components.

The text is plain so it can be pasted into any assistant. The editor adds the
current (possibly unsaved) code at copy time."""
from .models import Component, MediaFile, Page, SiteForm

RULES = """# How this website builder works

You are helping build the website "{site}" ({url}) on a website builder where
every page and every component is plain HTML, CSS and JavaScript.

## What a page is
- A page has an address (path), a title and a search description. These are set
  in the builder's form fields, not in your code.
- A page's HTML is the content of <body> only. Do NOT write <!DOCTYPE>, <html>,
  <head>, <body>, <title> or <meta> tags.
- A page's CSS goes in its own box: do NOT wrap it in <style>.
- A page's JavaScript goes in its own box: do NOT wrap it in <script>. It runs at
  the end of <body>, after the HTML exists, so no DOMContentLoaded is needed.
- Every page is a complete, standalone document: nothing is shared between pages
  except components.

## Components (reusable blocks)
- A component is a block (header, footer, pricing table, contact section…) with
  its own HTML, CSS and JavaScript, built once and used on many pages.
- Insert one in a page's (or another component's) HTML with exactly:
  <x-component name="component-id"></x-component>
- Its CSS and JS are added to the page automatically, once, wherever it is used.
  Never copy a component's code into a page.
- Components may include other components (not themselves).
- CSS is global on the page. Prefix every class in a component with its id
  (e.g. .site-header, .site-header__logo) so styles never clash.
- A component's JS must work wherever it is placed: look up its own elements
  with document.querySelectorAll('.component-id') and do nothing if missing.

## Forms (contact, enquiries, blog posts, services…)
- Forms (their fields) are created in the builder's Forms section; never write
  your own <form> that posts somewhere, and never collect data with JavaScript.
- Ready-made layout:  <x-form name="form-id"></x-form>
- Your own layout: put the inputs inside the tag. Each input's name="" must be
  a field key listed below; placeholders, classes and layout are yours:
    <x-form name="contact-us">
      <div class="grid"><input name="name" placeholder="Your name" required>
      <input type="email" name="email" placeholder="Email" required></div>
      <textarea name="message"></textarea>
      <button>Send message</button>
    </x-form>
  Do not add <form>, action or method; sending, spam protection, error
  messages (placed after each input) and the success message are added for you.
  <x-field name="key"></x-field> inside the tag drops in that field's ready-made
  input; use it for linked fields (ForeignKey / ManyToManyField), whose options
  come from another form's entries.
- ImageField / FileField are chosen in the admin and never appear on website forms.
- Ready-made layout classes: .bf-form, .bf-fields, .bf-field, .bf-label,
  .bf-input, .bf-choices, .bf-choice, .bf-error, .bf-submit, .bf-success.
  Custom properties on .bf-form: --bf-accent, --bf-border, --bf-radius.
- After a successful send the form fires a "bf:sent" event (bubbles).
- Entries are private. Some forms publish selected entries (blog posts,
  services, categories…) as read-only JSON at /forms/<form-id>/entries.json:
  {{"total", "limit", "offset", "fields": [{{"key", "label", "type"}}],
    "entries": [{{"id", "created_at", <key>: value}}]}}
  Values by type: text → "…"; RichTextField → safe HTML string; number → 12;
  BooleanField → true/false; MultipleChoiceField → ["…"];
  ForeignKey → {{"id", "label"}} or null; ManyToManyField → [{{"id", "label"}}];
  ImageField / FileField → {{"url", "title", "type"}} or null.
  Filters on public fields: ?id=5, ?slug=my-post, ?category=3 (a ForeignKey's
  entry id), ?tags=7 (ManyToManyField), ?status=Published; paging ?limit=20&offset=20
  (limit max 100). Order: the form's own `ordering` (its class Admin) by default, or
  ?order=position / ?order=-position on a public field (also created_at, updated_at);
  default newest first. Blog list: fetch the posts feed; post page: ?slug=… from the URL;
  category page: ?category=<id>.
- Show entries by fetching the feed in the page's JS and building HTML with
  textContent / createElement. Only RichTextField values may go in innerHTML
  (they are cleaned on the server); never put other values in innerHTML.
- Use only forms listed below as "public feed", and only their listed fields.

## Files (images, fonts, documents)
- Uploaded files have permanent links like /files/hero-banner.jpg.
- Use only the links listed under "Files you can use". Use them as-is
  (root-relative): <img src="/files/x.jpg">, url("/files/x.jpg"), "/files/x.jpg".
- If you need an image that isn't listed, use a neutral CSS placeholder and,
  after your code, list the files to upload with a suggested name for each.

## Links between pages
- Link with root-relative paths: <a href="/about-us">. Use only existing pages
  (listed below) or say which new pages should be created, with their paths.
- Addresses are lowercase letters, numbers and hyphens: /about-us, /services/web-design.
- /admin, /files, /static, /media and /health are reserved by the platform.

## Quality bar
- Mobile-first and responsive (looks right from 360px phones to wide desktops).
- Semantic HTML (header, nav, main, section, footer, h1 once per page, lists),
  accessible: alt text on images, labels on inputs, visible focus, good contrast,
  buttons for actions and links for navigation.
- Fast: no frameworks or build steps, modern CSS (flex, grid, custom properties,
  clamp), vanilla JavaScript, loading="lazy" plus width/height on images.
- Clean, professional design with consistent spacing, type scale and colours.
  Define colours and fonts as CSS custom properties on :root.
- Real, sensible copy for the business. Never lorem ipsum.

## Never
- Server-side or template code: no {{{{ }}}}, {{% %}}, PHP or similar. It is not executed.
- External scripts, stylesheets, fonts or trackers (CDNs, analytics, pixels)
  unless the site owner explicitly asks for them.
- Forms that send data to third-party services, or that ask for passwords or
  payment details.
- document.write, eval, inline on*="..." handlers, or code that reads or
  changes cookies.
- Code that targets the builder's admin pages or anything outside this page.

## How to reply
Reply with exactly three fenced code blocks, in this order, ready to paste into
the builder's tabs (leave a block empty if not needed):

```html
...
```
```css
...
```
```js
...
```

Then, only if needed, a short list: files to upload, new components or pages to
create (with ids/paths), and anything the owner must fill in (phone, address).
"""


def _inventory(site_url):
    pages = Page.objects.exclude(role=Page.ROLE_COMING_SOON)
    lines = ["## This site right now", "", "### Pages"]
    for p in pages:
        state = "published" if p.is_published else "draft"
        lines.append(f"- {p.path}  \"{p.title}\"  ({'home page, ' if p.is_home else ''}{state})")
    lines += ["", "### Components you can insert"]
    comps = Component.objects.all()
    lines += [f'- {c.tag}  ({c.name})' for c in comps] or ["- (none yet)"]
    lines += ["", "### Forms you can place"]
    forms_ = SiteForm.objects.all()
    slugs = {x.pk: x.slug for x in forms_}
    for f in forms_:
        flags = []
        if not f.accept_submissions:
            flags.append("admin-only: visitors can't submit")
        if f.public_entries:
            pub = ", ".join(x["key"] for x in f.active_fields if x.get("public")) or "no public fields"
            flags.append(f"public feed {f.feed_url} with fields: {pub}")
        fields = ", ".join(_field_code(x, slugs) for x in f.active_fields)
        lines.append(f'- {f.tag}  "{f.name}"  fields: {fields}' + (f"  [{'; '.join(flags)}]" if flags else ""))
    if not forms_:
        lines.append("- (none yet: ask the owner to create one in Forms)")
    lines += ["", "### Files you can use"]
    files = MediaFile.objects.all()[:300]
    lines += [f"- {f.url}  \"{f.title}\"" for f in files] or ["- (none yet)"]
    return "\n".join(lines)


def site_prompt(site_name, site_url):
    from apps.portal.errorlog import prompt_section

    return RULES.format(site=site_name, url=site_url or "this site") + "\n" + _inventory(site_url) + prompt_section()


def editor_prompt(site_name, site_url, kind, obj):
    """Header for the editor's AI button. The JS appends the current code."""
    base = site_prompt(site_name, site_url)
    if kind == "component":
        target = ("# Your task: a component\n\n"
                  "Build or improve the component described below. Remember: prefix its classes "
                  "with its id, and its JS must work on any page it is placed on.")
    elif obj is not None and obj.is_coming_soon:
        target = ("# Your task: the Coming soon page\n\n"
                  "This page is shown on every address while the site is being built. Keep it a "
                  "single, self-contained screen: no links to other pages and no components "
                  "unless asked.")
    elif obj is not None and obj.is_home:
        target = "# Your task: the Home page (/)\n\nBuild or improve the site's home page."
    else:
        target = "# Your task: a page\n\nBuild or improve the page described below."
    return f"{base}\n\n{target}\n"


def _field_code(f, slugs):
    """A field the way the builder's Code tab writes it, e.g. category=ForeignKey("blog-categories")."""
    from .formbuilder import CODE_NAMES, ftype

    t = ftype(f)
    name = "IntegerField" if t == "number" and f.get("integer") else CODE_NAMES.get(t, t)
    args = [f'"{slugs.get(f.get("target"), "?")}"'] if t in ("link", "links") else []
    if f.get("options"):
        args.append("choices=" + repr(f["options"]))
    args += [k for k in ("required", "unique", "public") if f.get(k)]
    return f'{f["key"]}={name}({", ".join(args)})'

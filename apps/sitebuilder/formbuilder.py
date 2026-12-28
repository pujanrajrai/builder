"""Form builder engine.

One generic model serves every kind of form: contact, blog posts, blog
categories, services… A form's `fields` is a list of dicts:

    {"key": "category", "label": "Category", "type": "link", "required": true,
     "public": true, "options": [], "target": 3, "deleted": false}

    key      the input's name="" and where the value is stored. Never changes.
    type     one of FIELD_TYPES below.
    options  the choices of a Dropdown / Multiple choice.
    target   for Link to one / Link to many: the id of the form whose entries
             you pick from (a "Blog posts" form links to "Blog categories").
    public   may appear on the website, and only if the form shows entries
             publicly and the entry is published.
    unique   no two entries may have the same value (e.g. a blog post slug).
    max_length, min_value, max_value, integer, default   like Django.

What FormEntry.data stores per type:
    text, long text, slug, email, phone, web address, dropdown   "text"
    rich text                                              cleaned HTML
    number                                                 12 or 12.5
    date                                                   "2026-12-24"
    yes/no                                                 true / false
    multiple choice                                        ["a", "b"]
    link to one, image, file                               id (or "")
    link to many                                           [ids]
"""
import hashlib
import html as html_lib
import re
from decimal import Decimal

import nh3
from django import forms
from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.html import escape, format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.text import slugify

# (type, name in the admin, Django-style name in the Code tab)
TYPES = [
    ("text", "Short text", "CharField"),
    ("textarea", "Long text", "TextField"),
    ("richtext", "Rich text", "RichTextField"),
    ("slug", "Slug", "SlugField"),
    ("number", "Number", "DecimalField"),
    ("email", "Email", "EmailField"),
    ("phone", "Phone", "PhoneField"),
    ("url", "Web address", "URLField"),
    ("date", "Date", "DateField"),
    ("checkbox", "Yes / No", "BooleanField"),
    ("select", "Dropdown", "ChoiceField"),
    ("checkboxes", "Multiple choice", "MultipleChoiceField"),
    ("link", "Link to one (ForeignKey)", "ForeignKey"),
    ("links", "Link to many (ManyToMany)", "ManyToManyField"),
    ("image", "Image", "ImageField"),
    ("file", "File", "FileField"),
]
FIELD_TYPES = [(k, label) for k, label, _ in TYPES]
CODE_NAMES = {k: name for k, _, name in TYPES}
TYPE_KEYS = {k for k, _, _ in TYPES}
UNIQUE_TYPES = {"text", "slug", "email", "phone", "url", "number", "date", "select", "link"}
LENGTH_TYPES = {"text": 500, "slug": 200, "textarea": 20000}
LEGACY_TYPES = {"radio": "select"}
CHOICE_TYPES = {"select", "checkboxes"}
LINK_TYPES = {"link", "links"}
MEDIA_TYPES = {"image", "file"}  # picked from Files, so admin only
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
RESERVED_KEYS = {"hp_website", "ts", "csrfmiddlewaretoken", "id", "limit", "offset"}
MAX_FIELDS = 100  # a full air waybill has about 70
PHONE = RegexValidator(r"^[0-9+()\-.\s]{5,25}$", "Enter a valid phone number.")


class SchemaError(ValueError):
    pass


def ftype(f):
    return LEGACY_TYPES.get(f.get("type"), f.get("type"))


def key_from_label(label):
    key = slugify(label).replace("-", "_")[:40].strip("_") or "field"
    return key if key[0].isalpha() else f"f_{key}"[:40]


def clean_schema(raw, previous=None, form_ids=None):
    """Validate what the builder sends. Removed fields are kept (marked deleted)
    so the answers already saved in entries stay readable."""
    if not isinstance(raw, list):
        raise SchemaError("Invalid form fields.")
    old = {f["key"]: f for f in previous or []}
    out, seen = [], set()
    for item in raw[:MAX_FIELDS]:
        if not isinstance(item, dict):
            raise SchemaError("Invalid field.")
        label = str(item.get("label", "")).strip()[:120]
        if not label:
            raise SchemaError("Every field needs a label.")
        t = LEGACY_TYPES.get(item.get("type"), item.get("type"))
        if t not in TYPE_KEYS:
            raise SchemaError(f"“{label}”: unknown field type.")
        key = str(item.get("key") or key_from_label(label)).strip().lower()
        if not KEY_RE.match(key) or key in RESERVED_KEYS:
            raise SchemaError(f"“{label}”: the name “{key}” can't be used. Start with a letter; use a-z, 0-9 and _.")
        if key in seen:
            raise SchemaError(f"Two fields use the name “{key}”. Each must be unique.")
        seen.add(key)
        field = {"key": key, "label": label, "type": t, "required": bool(item.get("required")),
                 "public": bool(item.get("public")), "options": [], "target": None, "deleted": False}
        if t in CHOICE_TYPES:
            opts = item.get("options") or []
            if isinstance(opts, str):
                opts = opts.splitlines()
            opts = list(dict.fromkeys(str(o).strip()[:150] for o in opts if str(o).strip()))[:100]
            if not opts:
                raise SchemaError(f"“{label}”: add at least one option.")
            field["options"] = opts
        if item.get("unique"):
            if t not in UNIQUE_TYPES:
                raise SchemaError(f"“{label}”: unique can't be used on this type of field.")
            field["unique"] = True
        if t in LENGTH_TYPES and item.get("max_length") not in (None, ""):
            n = _num(item.get("max_length"), label, "max_length")
            if not 1 <= n <= LENGTH_TYPES[t] or n != int(n):
                raise SchemaError(f"“{label}”: max_length must be a whole number from 1 to {LENGTH_TYPES[t]}.")
            field["max_length"] = int(n)
        if t == "number":
            for bound in ("min_value", "max_value"):
                if item.get(bound) not in (None, ""):
                    field[bound] = _num(item.get(bound), label, bound)
            if "min_value" in field and "max_value" in field and field["min_value"] > field["max_value"]:
                raise SchemaError(f"“{label}”: min_value is bigger than max_value.")
            if item.get("integer"):
                field["integer"] = True
        if item.get("default") not in (None, "") and t not in LINK_TYPES | MEDIA_TYPES:
            d = item.get("default")
            if t == "checkbox":
                d = d is True or str(d).lower() in ("true", "1", "yes")
            elif t == "number":
                d = _num(d, label, "default")
            elif t == "checkboxes":
                d = [x for x in (d if isinstance(d, list) else [d]) if x in field["options"]]
            else:
                d = str(d)[:500]
                if t == "select" and d not in field["options"]:
                    raise SchemaError(f"“{label}”: default “{d}” isn't one of the choices.")
            field["default"] = d
        if t in LINK_TYPES:
            try:
                target = int(item.get("target"))
            except (TypeError, ValueError):
                target = None
            if target is None or (form_ids is not None and target not in form_ids):
                raise SchemaError(f"“{label}”: choose the form it links to.")
            field["target"] = target
        out.append(field)
    for key, f in old.items():
        if key not in seen:
            out.append({**f, "deleted": True})
    return out


# ---------------------------------------------------------------- Data table options
# Like Django's ModelAdmin, written under the fields in the form's code:
#     class Admin:
#         list_display = ["title", "category", "created_at"]
#         list_filter = ["status", "category"]
#         search_fields = ["title", "body"]
#         ordering = ["-created_at"]
#         list_per_page = 25
META_COLUMNS = {"id": "ID", "created_at": "Received", "updated_at": "Updated", "source": "From", "is_published": "Public"}
FILTER_TYPES = {"select", "checkbox", "checkboxes", "link", "links"}
SEARCH_TYPES = {"text", "textarea", "richtext", "slug", "email", "phone", "url", "select"}
SORT_TYPES = {"text", "slug", "email", "phone", "url", "number", "date", "select", "checkbox"}
ADMIN_OPTIONS = ("list_display", "list_filter", "search_fields", "ordering", "list_per_page")
PAGE_SIZES = (10, 20, 50, 100)


def clean_admin(raw, fields):
    """Validate the `class Admin:` options against the form's fields."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise SchemaError("Invalid Admin options.")
    active = {f["key"]: f for f in fields if not f.get("deleted")}
    out = {}
    for name in raw:
        if name not in ADMIN_OPTIONS:
            raise SchemaError(f"Admin: unknown option “{name}”. Use {', '.join(ADMIN_OPTIONS)}.")

    def keys(name, allowed, meta=()):
        v = raw.get(name)
        if v is None:
            return None
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise SchemaError(f"Admin: {name} must be a list of field names.")
        result = []
        for k in v:
            bare = k.lstrip("-") if name == "ordering" else k
            if bare in meta:
                result.append(k)
                continue
            if bare not in active:
                raise SchemaError(f"Admin: {name} uses “{bare}”, which isn't a field.")
            if allowed is not None and ftype(active[bare]) not in allowed:
                raise SchemaError(f"Admin: “{bare}” can't be used in {name}.")
            result.append(k)
        return list(dict.fromkeys(result))

    for name, allowed, meta, limit in [("list_display", None, META_COLUMNS, 10),
                                       ("list_filter", FILTER_TYPES, ("source", "is_published"), 6),
                                       ("search_fields", SEARCH_TYPES, (), 10),
                                       ("ordering", SORT_TYPES, ("id", "created_at", "updated_at"), 2)]:
        v = keys(name, allowed, meta)
        if v is not None:
            if len(v) > limit:
                raise SchemaError(f"Admin: {name} can have at most {limit} names.")
            out[name] = v
    if raw.get("list_per_page") not in (None, ""):
        n = raw["list_per_page"]
        if not isinstance(n, int) or isinstance(n, bool) or n not in PAGE_SIZES:
            raise SchemaError("Admin: list_per_page must be 10, 20, 50 or 100.")
        out["list_per_page"] = n
    return out


def _num(v, label, name):
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise SchemaError(f"“{label}”: {name} must be a number.")
    return int(n) if n == int(n) else n


# ---------------------------------------------------------------- rich text
RICH_TAGS = {"p", "br", "strong", "b", "em", "i", "u", "s", "h2", "h3", "h4", "ul", "ol", "li",
             "blockquote", "a", "img", "hr", "code", "pre", "figure", "figcaption",
             "table", "thead", "tbody", "tr", "th", "td"}
_ALIGN = {"style"}  # only text-align survives (filter_style_properties)
RICH_ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "width", "height"},
              "p": _ALIGN, "h2": _ALIGN, "h3": _ALIGN, "h4": _ALIGN, "li": _ALIGN, "blockquote": _ALIGN,
              "th": {"style", "colspan", "rowspan"}, "td": {"style", "colspan", "rowspan"}}
_BLOCK_END = re.compile(r"</(p|h[1-6]|li|blockquote|pre|figure)>|<br\s*/?>", re.I)


def clean_html(value):
    """Only safe formatting survives: no scripts, styles, events or javascript: links."""
    return nh3.clean(str(value or ""), tags=RICH_TAGS, attributes=RICH_ATTRS,
                     tag_attribute_values={"a": {"target": {"_blank"}}},
                     filter_style_properties={"text-align"},
                     url_schemes={"http", "https", "mailto", "tel"}, link_rel="noopener noreferrer")


def text_to_html(text):
    """Visitors send plain text: escape it and keep their paragraphs."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", str(text or "").replace("\r", "")) if p.strip()]
    return "".join(f"<p>{escape(p).replace(chr(10), '<br>')}</p>" for p in paras)


def html_to_text(value):
    text = _BLOCK_END.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", html_lib.unescape(nh3.clean(text, tags=set()))).strip()


class RichTextField(forms.CharField):
    def __init__(self, *, from_visitor=False, **kw):
        self.from_visitor = from_visitor
        super().__init__(max_length=200_000, widget=forms.Textarea, **kw)

    def clean(self, value):
        value = super().clean(value)
        if not value:
            return ""
        out = text_to_html(value) if self.from_visitor else clean_html(value)
        if not html_to_text(out) and "<img" not in out:
            if self.required:
                raise ValidationError(self.error_messages["required"], code="required")
            return ""
        return out


# ---------------------------------------------------------------- links + files
class Lookup:
    """Names of linked entries and files, loaded once per request.

    public=True only sees what the website may see: entries of forms that show
    entries publicly, only published ones, named by their first public field."""

    def __init__(self, public=False):
        self.public = public
        self._forms, self._choices, self._files = {}, {}, None

    def form(self, form_id):
        if form_id not in self._forms:
            from .models import SiteForm

            self._forms[form_id] = SiteForm.objects.filter(pk=form_id).first() if form_id else None
        return self._forms[form_id]

    def choices(self, form_id):
        """{entry id: name} you can pick in a link to this form."""
        if form_id not in self._choices:
            target, out = self.form(form_id), {}
            if target is not None and (target.public_entries or not self.public):
                named = [f for f in target.active_fields if ftype(f) not in LINK_TYPES | MEDIA_TYPES
                         and (f.get("public") or not self.public)]
                key = named[0]["key"] if named else None
                qs = target.entries.filter(is_published=True) if self.public else target.entries.all()
                for e in qs.only("id", "data")[:2000]:
                    out[e.pk] = (html_to_text(display(e.data.get(key))) if key else "")[:150] or f"#{e.pk}"
            self._choices[form_id] = dict(sorted(out.items(), key=lambda kv: kv[1].lower()))
        return self._choices[form_id]

    def files(self):
        if self._files is None:
            from .models import MediaFile

            self._files = {m.pk: m for m in MediaFile.objects.all()}
        return self._files

    def show(self, f, value):
        """Plain text for admin screens and exports."""
        t = ftype(f)
        if value in (None, "", []):
            return ""
        if t == "link":
            return self.choices(f.get("target")).get(value, f"#{value} (removed)") if isinstance(value, int) else str(value)
        if t == "links" and isinstance(value, list):
            names = self.choices(f.get("target"))
            return ", ".join(names.get(v, f"#{v} (removed)") for v in value if isinstance(v, int))
        if t in MEDIA_TYPES:
            m = self.files().get(value) if isinstance(value, int) else None
            return m.title if m else "(file removed)"
        if t == "richtext":
            return html_to_text(value)
        return display(value)

    def public_value(self, f, value):
        """The value as the public feed shows it."""
        t = ftype(f)
        if t == "link":
            name = self.choices(f.get("target")).get(value) if isinstance(value, int) else None
            return {"id": value, "label": name} if name is not None else None
        if t == "links":
            names = self.choices(f.get("target"))
            return [{"id": v, "label": names[v]} for v in (value if isinstance(value, list) else []) if v in names]
        if t in MEDIA_TYPES:
            m = self.files().get(value) if isinstance(value, int) else None
            return {"url": m.url, "title": m.title, "type": m.content_type} if m else None
        if t == "richtext":
            return clean_html(value)
        return value


def links_to(site_form):
    """[(other form, field)] that link to this form."""
    from .models import SiteForm

    return [(other, f) for other in SiteForm.objects.all() for f in other.active_fields
            if ftype(f) in LINK_TYPES and f.get("target") == site_form.pk]


def entry_uses(site_form, entry_id):
    """How many entries (in any form) link to this entry."""
    n = 0
    for other, f in links_to(site_form):
        where = ({f"data__{f['key']}": entry_id} if ftype(f) == "link"
                 else {f"data__{f['key']}__contains": [entry_id]})
        n += other.entries.filter(**where).exclude(pk=entry_id).count()
    return n


# ---------------------------------------------------------------- validation
def _django_field(f, visitor, lookup):
    """A Django form field for one of our fields, or None if it isn't offered
    here (files on the website; links with nothing the website may show)."""
    common = {"required": bool(f.get("required")), "label": f["label"]}
    t = ftype(f)
    if t == "text":
        return forms.CharField(max_length=f.get("max_length") or 500, **common)
    if t == "slug":
        return forms.SlugField(max_length=f.get("max_length") or 200, **common)
    if t == "textarea":
        return forms.CharField(max_length=f.get("max_length") or 20000, widget=forms.Textarea, **common)
    if t == "richtext":
        return RichTextField(from_visitor=visitor, **common)
    if t == "email":
        return forms.EmailField(max_length=254, **common)
    if t == "phone":
        return forms.CharField(max_length=25, validators=[PHONE], **common)
    if t == "number":
        lo, hi = f.get("min_value"), f.get("max_value")
        if f.get("integer"):
            return forms.IntegerField(min_value=lo, max_value=hi, **common)
        return forms.DecimalField(max_digits=18, decimal_places=6, min_value=None if lo is None else Decimal(str(lo)),
                                  max_value=None if hi is None else Decimal(str(hi)), **common)
    if t == "url":
        return forms.URLField(max_length=500, assume_scheme="https", **common)
    if t == "date":
        return forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **common)
    if t == "checkbox":
        return forms.BooleanField(**common)
    if t in CHOICE_TYPES:
        choices = [(o, o) for o in f.get("options", [])]
        if t == "select":
            return forms.ChoiceField(choices=[("", "Choose…")] + choices, **common)
        return forms.MultipleChoiceField(choices=choices, **common)
    if t in LINK_TYPES:
        choices = list(lookup.choices(f.get("target")).items())
        if visitor and not choices:
            return None
        if t == "link":
            return forms.TypedChoiceField(choices=[("", "Choose…")] + choices, coerce=int, empty_value="", **common)
        return forms.TypedMultipleChoiceField(choices=choices, coerce=int, **common)
    if t in MEDIA_TYPES:
        if visitor:
            return None
        files = [m for m in lookup.files().values() if t == "file" or m.is_image]
        return forms.TypedChoiceField(choices=[("", "None")] + [(m.pk, m.title) for m in files],
                                      coerce=int, empty_value="", **common)
    raise ValueError(t)


def build_form(site_form, data=None, initial=None, visitor=False, lookup=None, entry_id=None):
    """A Django form for this SiteForm. visitor=True: what the website may submit.
    entry_id: the entry being edited (so `unique` doesn't clash with itself)."""
    lookup = lookup or Lookup(public=visitor)
    fields = {}
    for f in site_form.active_fields:
        field = _django_field(f, visitor, lookup)
        if field is not None:
            fields[f["key"]] = field
    if initial is None and data is None and not visitor:  # new entry in the admin: defaults
        initial = {f["key"]: f["default"] for f in site_form.active_fields if "default" in f}
    unique = [f for f in site_form.active_fields if f.get("unique") and f["key"] in fields]
    defaults = {f["key"]: f["default"] for f in site_form.active_fields
                if "default" in f and ftype(f) not in ("checkbox", "checkboxes")}  # unticked boxes are absent too

    def clean(self):
        cleaned = forms.Form.clean(self)
        # website forms built in custom HTML may leave a field out: use its default
        if visitor and data is not None:
            for key, value in defaults.items():
                if key in fields and key not in data:
                    cleaned[key] = value
                    self._errors.pop(key, None)
        for f in unique:
            value = to_json({f["key"]: cleaned.get(f["key"])})[f["key"]]
            if value in ("", None):
                continue
            clash = site_form.entries.filter(**{f"data__{f['key']}": value})
            if entry_id:
                clash = clash.exclude(pk=entry_id)
            if clash.exists():
                self.add_error(f["key"], f"Another entry already uses this {f['label'].lower()}.")
        return cleaned

    form = type("EntryForm", (forms.Form,), {**fields, "clean": clean})(data=data, initial=initial)
    form.lookup = lookup
    return form


def options_for(bound, f, lookup):
    """[{value, label, selected, url}] for choice-like fields in the admin."""
    if not hasattr(bound.field, "choices"):
        return []
    v = bound.value()
    picked = {str(x) for x in (v if isinstance(v, (list, tuple)) else [] if v in (None, "") else [v])}
    files = lookup.files() if ftype(f) in MEDIA_TYPES else {}
    out = []
    for value, label in bound.field.choices:
        if str(value) == "":
            continue
        m = files.get(value)
        out.append({"value": str(value), "label": label, "selected": str(value) in picked,
                    "url": m.url if m else "", "image": bool(m and m.is_image)})
    return out


def to_json(cleaned):
    out = {}
    for k, v in cleaned.items():
        if isinstance(v, Decimal):
            v = int(v) if v == v.to_integral_value() else float(v)
        elif hasattr(v, "isoformat"):
            v = v.isoformat()
        elif v is None:
            v = ""
        out[k] = v
    return out


def display(value):
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    if isinstance(value, list):
        return ", ".join(str(x) for x in value)
    return "" if value is None else str(value)


# ---------------------------------------------------------------- spam guards
def form_token():
    return signing.TimestampSigner(salt="sitebuilder.form").sign("ok")


def token_ok(token, min_age=2, max_age=60 * 60 * 24):
    signer = signing.TimestampSigner(salt="sitebuilder.form")
    try:
        signer.unsign(token, max_age=max_age)
    except signing.BadSignature:
        return False
    try:  # submitted faster than a human can type → bot
        signer.unsign(token, max_age=min_age)
        return False
    except signing.SignatureExpired:
        return True


def ip_hash(ip):
    return hashlib.sha256(f"{settings.SECRET_KEY}:{ip}".encode()).hexdigest() if ip else ""


# ---------------------------------------------------------------- public HTML
def _input(f, fid, lookup):
    """The default input for a field on the website ("" if not offered there)."""
    t, key = ftype(f), f["key"]
    req = mark_safe(" required") if f.get("required") else ""
    if t in MEDIA_TYPES:
        return ""
    if t in ("textarea", "richtext"):
        return format_html('<textarea class="bf-input" id="{}" name="{}" rows="5"{}></textarea>', fid, key, req)
    if t in CHOICE_TYPES or t in LINK_TYPES:
        if t in LINK_TYPES:
            opts = list(lookup.choices(f.get("target")).items())
            if not opts:
                return ""
        else:
            opts = [(o, o) for o in f["options"]]
        if t in ("select", "link"):
            items = format_html_join("", '<option value="{}">{}</option>', opts)
            return format_html('<select class="bf-input" id="{}" name="{}"{}><option value="">Choose…</option>{}</select>',
                               fid, key, req, items)
        items = format_html_join("", '<label class="bf-choice"><input type="checkbox" name="{}" value="{}"> <span>{}</span></label>',
                                 ((key, v, label) for v, label in opts))
        return format_html('<div class="bf-choices" role="group" aria-labelledby="{}-label">{}</div>', fid, items)
    if t == "checkbox":
        return format_html('<label class="bf-choice"><input type="checkbox" id="{}" name="{}" value="on"{}> <span>{}</span></label>',
                           fid, key, req, f["label"])
    html_type = {"text": "text", "slug": "text", "email": "email", "phone": "tel", "number": "number", "url": "url", "date": "date"}[t]
    extra = mark_safe(' step="any"') if t == "number" else ""
    auto = {"email": "email", "phone": "tel", "url": "url"}.get(t) or ("name" if key in ("name", "full_name") else "")
    ac = format_html(' autocomplete="{}"', auto) if auto else ""
    return format_html('<input class="bf-input" type="{}" id="{}" name="{}"{}{}{}>', html_type, fid, key, req, extra, ac)


_FORM_TAGS = re.compile(r"</?form\b[^>]*>", re.I)
_HAS_SUBMIT = re.compile(r"<button(?![^>]*type\s*=\s*[\"']?(?:button|reset))[^>]*>|<input[^>]*type\s*=\s*[\"']?submit", re.I)
FIELD_TAG = re.compile(r'<x-field\s+name\s*=\s*["\']([a-z][a-z0-9_]*)["\']\s*(?:/>|>\s*</x-field\s*>)', re.I)


def field_inputs(site_form, lookup=None):
    """{key: default input HTML}, used for <x-field name="…"> inside custom HTML."""
    lookup = lookup or Lookup(public=True)
    return {f["key"]: str(_input(f, f"bf-{site_form.slug}-{f['key']}", lookup)) for f in site_form.active_fields}


def render_public(site_form, inner=None, lookup=None):
    """HTML for <x-form name="…"> on the live site.

    Empty tag: the builder lays the form out. With HTML inside: that HTML is the
    layout (inputs named after the fields; <x-field name="…"> drops in a field's
    default input, handy for linked dropdowns). Either way the server validates."""
    lookup = lookup or Lookup(public=True)
    uid = f"bf-{site_form.slug}"
    if not site_form.accept_submissions:
        return format_html('<!-- form “{}” is not accepting submissions -->', site_form.slug)
    if inner is not None and inner.strip():
        inputs = field_inputs(site_form, lookup)
        body = FIELD_TAG.sub(lambda m: inputs.get(m.group(1).lower(), ""), _FORM_TAGS.sub("", inner))
        body = mark_safe(body)  # owner HTML, like the rest of the page
        button = "" if _HAS_SUBMIT.search(inner) else format_html('<button class="bf-submit" type="submit">{}</button>', site_form.submit_label)
        custom = mark_safe(" data-bf-custom")
    else:
        rows = []
        for f in site_form.active_fields:
            fid = f"{uid}-{f['key']}"
            control = _input(f, fid, lookup)
            if not control:
                continue
            star = mark_safe(' <span class="bf-req" aria-hidden="true">*</span>') if f.get("required") else ""
            label = "" if ftype(f) == "checkbox" else format_html(
                '<label class="bf-label" id="{}-label" for="{}">{}{}</label>', fid, fid, f["label"], star)
            rows.append(format_html(
                '<div class="bf-field bf-{}" data-field="{}">{}{}<p class="bf-error" data-error-for="{}" hidden></p></div>',
                ftype(f), f["key"], label, control, f["key"]))
        body = format_html('<div class="bf-fields">{}</div>', mark_safe("".join(rows)))
        button = format_html('<button class="bf-submit" type="submit">{}</button>', site_form.submit_label)
        custom = ""
    return format_html(
        '<form class="bf-form" id="{uid}" method="post" action="/forms/{slug}/submit" data-bf{custom} novalidate>'
        '<div class="bf-hp" aria-hidden="true"><label>Leave this empty <input type="text" name="hp_website" tabindex="-1" autocomplete="off"></label></div>'
        '<input type="hidden" name="ts" value="{ts}">'
        '{body}'
        '<p class="bf-status" role="status" aria-live="polite" hidden></p>'
        '{button}'
        '<p class="bf-success" data-success hidden>{success}</p>'
        '</form>',
        uid=uid, slug=site_form.slug, custom=custom, ts=form_token(), body=body,
        button=button, success=site_form.success_message)


FORM_CSS = """
/* Form builder defaults: override any .bf-* class in your page CSS. */
.bf-form{--bf-accent:#1c1917;--bf-border:#d6d3d1;--bf-radius:10px;display:grid;gap:16px;max-width:640px;font:inherit}
.bf-fields{display:grid;gap:16px}
.bf-field{display:grid;gap:6px}
.bf-label{font-weight:600;font-size:.95em}.bf-req{color:#dc2626}
.bf-input{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid var(--bf-border);border-radius:var(--bf-radius);background:#fff;color:inherit;font:inherit}
.bf-input:focus{outline:2px solid var(--bf-accent);outline-offset:1px;border-color:var(--bf-accent)}
.bf-choices{display:grid;gap:8px}.bf-choice{display:flex;gap:8px;align-items:center;cursor:pointer}
.bf-error{margin:0;font-size:.85em;color:#dc2626}
.bf-invalid .bf-input,.bf-form [aria-invalid=true]{border-color:#dc2626}
.bf-submit{justify-self:start;padding:11px 20px;border:0;border-radius:var(--bf-radius);background:var(--bf-accent);color:#fff;font:inherit;font-weight:600;cursor:pointer}
.bf-submit[disabled]{opacity:.6;cursor:wait}
.bf-status{margin:0;color:#dc2626}.bf-success{margin:0;padding:14px 16px;border-radius:var(--bf-radius);background:#ecfdf5;color:#065f46;font-weight:500}
.bf-hp{position:absolute!important;left:-10000px!important;width:1px;height:1px;overflow:hidden}
.bf-form [hidden],.bf-form[hidden]{display:none!important}
"""

FORM_JS = """
document.querySelectorAll("form[data-bf]").forEach(function (form) {
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var btn = form.querySelector('button:not([type=button]):not([type=reset]), input[type=submit]'), status = form.querySelector(".bf-status");
    form.querySelectorAll(".bf-error").forEach(function (p) { p.hidden = true; p.textContent = ""; });
    form.querySelectorAll("[aria-invalid]").forEach(function (el) { el.removeAttribute("aria-invalid"); });
    form.querySelectorAll(".bf-invalid").forEach(function (d) { d.classList.remove("bf-invalid"); });
    status.hidden = true; btn.disabled = true;
    fetch(form.action, { method: "POST", body: new FormData(form), headers: { "Accept": "application/json" } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        btn.disabled = false;
        if (res.ok) {
          Array.prototype.forEach.call(form.children, function (el) { if (!el.matches("[data-success],.bf-hp,input[type=hidden]")) el.hidden = true; });
          var s = form.querySelector("[data-success]"); s.textContent = res.d.message || s.textContent; s.hidden = false;
          form.dispatchEvent(new CustomEvent("bf:sent", { bubbles: true, detail: res.d }));
          return;
        }
        var errs = res.d.errors || {}, first = null;
        Object.keys(errs).forEach(function (k) {
          var input = form.querySelector('[name="' + k + '"]'), p = form.querySelector('[data-error-for="' + k + '"]');
          if (!p && input) {  // custom HTML: put the message right after the input (or its group)
            p = document.createElement("p"); p.className = "bf-error"; p.setAttribute("data-error-for", k);
            var anchor = input.closest("label") || input; anchor.insertAdjacentElement("afterend", p);
          }
          if (p) { p.textContent = errs[k].join(" "); p.hidden = false; if (p.parentNode.classList.contains("bf-field")) p.parentNode.classList.add("bf-invalid"); }
          if (input) { input.setAttribute("aria-invalid", "true"); first = first || input; }
          else if (!p) { status.textContent = errs[k].join(" "); status.hidden = false; }
        });
        if (res.d.message) { status.textContent = res.d.message; status.hidden = false; }
        if (first) first.focus();
      })
      .catch(function () { btn.disabled = false; status.textContent = "Couldn't send. Please check your connection and try again."; status.hidden = false; });
  });
});
"""




# ---------------------------------------------------------------- public feed
FEED_MAX = 100


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def feed_order(site_form, fields, wanted=None):
    """Sorting of the public feed: ?order=position / ?order=-position (a public, sortable field,
    or created_at / updated_at), else the form's own `ordering`, else newest first.
    Private fields are never used, so sorting can't reveal them."""
    public = {f["key"]: f for f in fields if ftype(f) in SORT_TYPES}

    def one(key):
        key = (key or "").strip()
        bare, desc = key.lstrip("-"), "-" if key.startswith("-") else ""
        if bare in ("created_at", "updated_at"):
            return f"{desc}{bare}"
        if bare in public:
            return f"{desc}data__{bare}"
        return None

    if wanted:
        picked = one(wanted)
        return [picked] if picked else ["-created_at"]
    order = [x for x in (one(k) for k in (site_form.list_options or {}).get("ordering", [])) if x]
    return order or ["-created_at"]


def public_feed(site_form, params=None):
    """Published entries, public fields only. None unless the form allows it.

    Filters (public fields only):  ?id=5   ?slug=my-post   ?category=3 (link: entry id)
    ?tags=7 (links)   ?status=Draft (dropdown/text)   ?featured=yes (yes/no)
    Paging: ?limit=20&offset=40 (limit at most 100).
    Order: the form's `ordering`, or ?order=position / ?order=-position (public fields only)."""
    if not site_form.public_entries:
        return None
    params = params or {}
    lookup = Lookup(public=True)
    fields = [f for f in site_form.active_fields if f.get("public")]
    qs = site_form.entries.filter(is_published=True)
    if params.get("id") not in (None, ""):
        n = _int(params.get("id"))
        qs = qs.filter(pk=n) if n is not None else qs.none()
    for f in fields:
        raw, key, t = params.get(f["key"]), f["key"], ftype(f)
        if raw in (None, ""):
            continue
        if t in LINK_TYPES:
            n = _int(raw)
            if n is None:
                qs = qs.none()
            else:
                qs = qs.filter(**({f"data__{key}": n} if t == "link" else {f"data__{key}__contains": [n]}))
        elif t == "checkboxes":
            qs = qs.filter(**{f"data__{key}__contains": [raw]})
        elif t == "checkbox":
            qs = qs.filter(**{f"data__{key}": raw.lower() in ("1", "true", "yes", "on")})
        elif t in ("text", "slug", "select", "email", "phone", "url", "date"):
            qs = qs.filter(**{f"data__{key}": raw})
    qs = qs.order_by(*feed_order(site_form, fields, params.get("order")), "-id")
    total = qs.count()
    limit = min(max(_int(params.get("limit")) or FEED_MAX, 1), FEED_MAX)
    offset = max(_int(params.get("offset")) or 0, 0)
    items = [{"id": e.pk, "created_at": e.created_at.isoformat(),
              **{f["key"]: lookup.public_value(f, e.data.get(f["key"], "")) for f in fields}}
             for e in qs[offset:offset + limit]]
    return {"form": site_form.slug, "total": total, "limit": limit, "offset": offset,
            "fields": [{"key": f["key"], "label": f["label"], "type": ftype(f)} for f in fields],
            "entries": items}

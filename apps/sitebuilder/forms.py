import os

from django import forms
from django.conf import settings
from django.utils.text import slugify

from .models import (FILE_SLUG_RE, MAX_CODE, Algorithm, Component, DashComponent, DashPage, MediaFile, Page,
                     SeoSettings, SiteForm, normalize_path)

CODE_ATTRS = {"spellcheck": "false", "autocomplete": "off", "autocapitalize": "off", "wrap": "off"}


def code_field(lang):
    return forms.CharField(required=False, max_length=MAX_CODE, strip=False,
                           widget=forms.Textarea(attrs={**CODE_ATTRS, "data-lang": lang}))


class DraftCodeMixin:
    """html/css/js form fields read from and write to the draft_* columns."""

    def _init_code(self):
        if self.instance.pk and not self.is_bound:
            for f in ("html", "css", "js"):
                self.initial[f] = getattr(self.instance, f"draft_{f}")

    def save(self, commit=True):
        obj = super().save(commit=False)
        for f in ("html", "css", "js"):
            setattr(obj, f"draft_{f}", self.cleaned_data.get(f, ""))
        if commit:
            obj.save()
        return obj


def image_files():
    return MediaFile.objects.filter(ext__in=MediaFile.IMAGE_EXTS).order_by("title")


class ImageChoice(forms.ModelChoiceField):
    """Picked in the admin's image picker pop-up (static/js/mediapicker.js)."""

    widget = forms.Select(attrs={"data-media-pick": "", "data-media-type": "images"})

    def label_from_instance(self, obj):
        return obj.title


class PageForm(DraftCodeMixin, forms.ModelForm):
    html = code_field("html")
    css = code_field("css")
    js = code_field("js")

    class Meta:
        model = Page
        fields = ["title", "path", "description", "seo_title", "share_image", "noindex", "schema_type",
                  "source_form", "source_field"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "About us"}),
            "path": forms.TextInput(attrs={"placeholder": "/about-us", "spellcheck": "false"}),
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "One or two sentences about this page, for Google and social media"}),
            "seo_title": forms.TextInput(attrs={"placeholder": "Same as the page title"}),
        }
        labels = {"description": "Description"}
        help_texts = {"description": "Shown under the title in Google. About 150 characters."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_code()
        self.fields["share_image"] = ImageChoice(image_files(), required=False, empty_label="Site default",
                                                 label="Share image", help_text=Page._meta.get_field("share_image").help_text)
        self.fields["source_form"].queryset = SiteForm.objects.all()
        self.fields["source_form"].empty_label = "Nothing: the page's own script fills it"
        self.fields["source_field"].required = False
        if self.instance.pk and self.instance.ever_published and not self.instance.is_system:
            self.fields["path"].help_text = ("Changing it moves the page as soon as you save, even as a draft: "
                                             "the old address stops working.")
        if self.instance.pk and self.instance.is_system:
            self.fields["path"].disabled = True
            self.fields["path"].help_text = (
                "Your home page. Its address can't change." if self.instance.is_home
                else "While it's live, visitors see it on every address.")

    def clean_path(self):
        if self.instance.pk and self.instance.is_system:
            return self.instance.path
        path = normalize_path(self.cleaned_data["path"])
        self.instance.path = path  # so model validation checks the normalised value
        if Page.objects.filter(path=path).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"Another page already uses {path}.")
        return path

    def clean(self):
        from .seo import slug_fields

        data = super().clean()
        form, key = data.get("source_form"), data.get("source_field") or ""
        path = data.get("path") or self.instance.path or ""
        if form is None or not path.endswith("/*"):
            data["source_form"], data["source_field"] = None, ""
            return data
        keys = [f["key"] for f in slug_fields(form)]
        if not keys:
            self.add_error("source_form", f"“{form.name}” needs a public Slug field to match addresses by.")
        elif key not in keys:
            data["source_field"] = keys[0] if not key else key
            if data["source_field"] not in keys:
                self.add_error("source_field", "Pick one of the form's public slug or text fields.")
        if not form.public_entries:
            self.add_error("source_form", f"Turn on “Show entries publicly” in “{form.name}” first: "
                                          "only entries you make public are shown.")
        return data


class DashPageForm(DraftCodeMixin, forms.ModelForm):
    """A page of the site's own dashboard (dashboard builder)."""
    html = code_field("html")
    css = code_field("css")
    js = code_field("js")

    class Meta:
        model = DashPage
        fields = ["title", "path", "algorithm", "use_layout", "in_menu", "icon"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Shipments"}),
            "path": forms.TextInput(attrs={"placeholder": "/shipments", "spellcheck": "false"}),
            "icon": forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_code()
        self.fields["icon"].required = False
        self.fields["algorithm"].queryset = Algorithm.objects.filter(is_active=True)
        self.fields["algorithm"].empty_label = "Nothing: the page's own script loads its data"

    def clean_path(self):
        path = (self.cleaned_data.get("path") or "").strip().lower()
        path = "/" + path.strip("/") if path.strip("/") else "/"
        self.instance.path = path
        if DashPage.all_objects.filter(path=path).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"Another dashboard page already uses {path}.")
        return path

    def clean_icon(self):
        from .adminui import icon_ok

        return icon_ok(self.cleaned_data.get("icon")) or "grid"


class DashComponentForm(DraftCodeMixin, forms.ModelForm):
    html = code_field("html")
    css = code_field("css")
    js = code_field("js")

    class Meta:
        model = DashComponent
        fields = ["name", "slug"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Sidebar"}),
            "slug": forms.TextInput(attrs={"placeholder": "sidebar", "spellcheck": "false"}),
        }
        labels = {"slug": "Component ID"}
        help_texts = {"slug": "“layout” is special: it wraps every page, which goes where it has <x-page></x-page>."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_code()

    def clean_slug(self):
        slug = slugify(self.cleaned_data["slug"])
        if not slug:
            raise forms.ValidationError("Use letters, numbers and hyphens.")
        if DashComponent.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another dashboard component already uses this ID.")
        return slug


class ComponentForm(DraftCodeMixin, forms.ModelForm):
    html = code_field("html")
    css = code_field("css")
    js = code_field("js")

    class Meta:
        model = Component
        fields = ["name", "slug"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Site header"}),
            "slug": forms.TextInput(attrs={"placeholder": "site-header", "spellcheck": "false"}),
        }
        labels = {"slug": "Component ID"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_code()

    def clean_slug(self):
        slug = slugify(self.cleaned_data["slug"])
        if not slug:
            raise forms.ValidationError("Use letters, numbers and hyphens.")
        if Component.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another component already uses this ID.")
        return slug


def validate_upload(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in settings.SITE_UPLOAD_EXTENSIONS:
        return f"{f.name}: this file type isn't allowed."
    if f.size > settings.SITE_UPLOAD_MAX_BYTES:
        return f"{f.name}: larger than {settings.SITE_UPLOAD_MAX_BYTES // (1024 * 1024)} MB."
    if f.size == 0:
        return f"{f.name}: the file is empty."
    return None


class FileDetailsForm(forms.ModelForm):
    replace = forms.FileField(required=False, label="Replace file",
                              help_text="Upload a new version. The link stays the same, so every page updates.")

    class Meta:
        model = MediaFile
        fields = ["title", "slug"]
        widgets = {"slug": forms.TextInput(attrs={"spellcheck": "false"})}

    def clean_slug(self):
        slug = slugify(self.cleaned_data["slug"])[:100]
        if not FILE_SLUG_RE.match(slug or ""):
            raise forms.ValidationError("Use lowercase letters, numbers and hyphens.")
        if MediaFile.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another file already uses this link.")
        return slug

    def clean_replace(self):
        f = self.cleaned_data.get("replace")
        if f:
            err = validate_upload(f)
            if err:
                raise forms.ValidationError(err)
            if os.path.splitext(f.name)[1].lower() != self.instance.ext:
                raise forms.ValidationError(f"Upload a {self.instance.ext} file so the link keeps working.")
        return f


class SeoSettingsForm(forms.ModelForm):
    class Meta:
        model = SeoSettings
        exclude = ["updated_at"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "robots_extra": forms.Textarea(attrs={"rows": 4, "spellcheck": "false",
                                                  "placeholder": "User-agent: SomeBot\nDisallow: /"}),
            "social_links": forms.Textarea(attrs={"rows": 4, "spellcheck": "false",
                                                  "placeholder": "https://www.facebook.com/yourpage"}),
            "llms_summary": forms.Textarea(attrs={"rows": 4}),
            "llms_extra": forms.Textarea(attrs={"rows": 8, "spellcheck": "false"}),
        }

    VERIFY = ("google_verification", "bing_verification", "yandex_verification")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("share_image", "favicon", "logo"):
            f = SeoSettings._meta.get_field(name)
            self.fields[name] = ImageChoice(image_files(), required=False, empty_label="None",
                                            label=f.verbose_name.capitalize(), help_text=f.help_text)
        for name in self.VERIFY:
            self.fields[name].widget.attrs.update(spellcheck="false", placeholder="Paste the code or the whole meta tag")

    def _verify(self, name):
        import re

        from .seo import VERIFY_RE

        value = (self.cleaned_data.get(name) or "").strip()
        m = re.search(r'content\s*=\s*["\']([^"\']+)["\']', value)  # they pasted the whole <meta> tag
        value = (m.group(1) if m else value).strip()
        if value and not VERIFY_RE.match(value):
            raise forms.ValidationError("That doesn't look like a verification code.")
        return value

    def clean_google_verification(self):
        return self._verify("google_verification")

    def clean_bing_verification(self):
        return self._verify("bing_verification")

    def clean_yandex_verification(self):
        return self._verify("yandex_verification")

    def clean_language(self):
        import re

        v = (self.cleaned_data.get("language") or "en").strip()
        if not re.match(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$", v):
            raise forms.ValidationError("Use a language code like en, ne or en-US.")
        return v

    def clean_robots_extra(self):
        from .seo import ROBOTS_LINE

        value = self.cleaned_data.get("robots_extra") or ""
        bad = [ln for ln in value.splitlines() if not ROBOTS_LINE.match(ln)]
        if bad:
            raise forms.ValidationError(f"Not a robots.txt rule: “{bad[0][:60]}”. Use User-agent, Allow, Disallow, "
                                        "Crawl-delay or Sitemap lines.")
        return value.strip()

    def clean_social_links(self):
        from django.core.validators import URLValidator

        lines = [ln.strip() for ln in (self.cleaned_data.get("social_links") or "").splitlines() if ln.strip()]
        check = URLValidator(schemes=["http", "https"])
        for ln in lines:
            try:
                check(ln)
            except forms.ValidationError:
                raise forms.ValidationError(f"Not a web address: “{ln[:80]}”. One link per line.")
        return "\n".join(lines[:20])

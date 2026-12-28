"""A site's own content. Lives in each tenant's schema (TENANT_APPS)."""
import os
import re
import uuid

from django.core.exceptions import ValidationError
from django.db import connection, models
from django.utils import timezone
from django.utils.text import get_valid_filename

# "/blogs/*" is a page for every address one level below /blogs that has no page of its own
PATH_RE = re.compile(r"^/(?:[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*(?:/\*)?)?$")
RESERVED_PREFIXES = ("/admin", "/static", "/media", "/health", "/files", "/forms", "/run")
MAX_CODE = 300_000  # characters per HTML/CSS/JS field


def normalize_path(value):
    value = (value or "").strip().lower()
    if not value.startswith("/"):
        value = "/" + value
    value = re.sub(r"/+", "/", value)
    return value.rstrip("/") or "/"


def validate_page_path(value):
    if not PATH_RE.match(value):
        raise ValidationError("Use lowercase letters, numbers and hyphens, like /about-us or /services/web-design. "
                              "End with /* (like /blogs/*) for one page that shows every address under it.")
    if any(value == p or value.startswith(p + "/") for p in RESERVED_PREFIXES):
        raise ValidationError(f"{value} is reserved by the platform.")


class DraftContent(models.Model):
    """html/css/js are what visitors get. Edits go to draft_*; Publish copies
    them over (and keeps a Revision), so saving never changes the live site."""

    draft_html = models.TextField(blank=True)
    draft_css = models.TextField(blank=True)
    draft_js = models.TextField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def ever_published(self):
        return self.published_at is not None

    @property
    def has_changes(self):
        return (not self.ever_published or self.draft_html != self.html
                or self.draft_css != self.css or self.draft_js != self.js)

    def publish(self, user_email=""):
        from django.utils import timezone

        self.html, self.css, self.js = self.draft_html, self.draft_css, self.draft_js
        self.published_at = timezone.now()
        self.save()
        Revision.record(self, user_email)

    def discard_changes(self):
        self.draft_html, self.draft_css, self.draft_js = self.html, self.css, self.js
        self.save()


class LivePages(models.Manager):
    """Pages not in the Trash. Page.objects is this; Page.all_objects includes the Trash."""

    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


TRASH_PREFIX = "~trash/"  # a trashed page's address, so its own address is free again (never a real URL)


class Page(DraftContent):
    ROLE_PAGE = ""
    ROLE_HOME = "home"
    ROLE_COMING_SOON = "coming_soon"
    ROLES = [(ROLE_PAGE, "Page"), (ROLE_HOME, "Home page"), (ROLE_COMING_SOON, "Coming soon page")]

    title = models.CharField(max_length=150)
    # The coming-soon page has no address of its own (path ""): while it is
    # live, visitors see it on "/" and every other address redirects to "/".
    path = models.CharField(max_length=200, unique=True, validators=[validate_page_path], blank=True,
                            help_text="The page's address, e.g. /about-us. The home page is /.")
    role = models.CharField(max_length=20, choices=ROLES, default=ROLE_PAGE, blank=True, db_index=True)
    description = models.CharField(max_length=300, blank=True, help_text="Shown in search results.")
    # ---- SEO (live as soon as it's saved: it is about the page, not its design)
    SCHEMA_TYPES = [("", "Web page"), ("AboutPage", "About page"), ("ContactPage", "Contact page"),
                    ("CollectionPage", "List of posts or products"), ("Article", "Article"),
                    ("BlogPosting", "Blog post"), ("NewsArticle", "News article"), ("Service", "Service")]
    seo_title = models.CharField("SEO title", max_length=200, blank=True,
                                 help_text="The blue link in Google. Empty: the page title.")
    share_image = models.ForeignKey("MediaFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                    help_text="Shown when the page is shared on Facebook, WhatsApp, LinkedIn, X…")
    noindex = models.BooleanField("Hide from search engines", default=False)
    schema_type = models.CharField("This page is", max_length=30, choices=SCHEMA_TYPES, blank=True)
    # A "/blogs/*" page can show one entry per address: /blogs/<the entry's slug>
    source_form = models.ForeignKey("SiteForm", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                    verbose_name="Shows entries from")
    source_field = models.CharField("Matched by", max_length=60, blank=True)
    html = models.TextField(blank=True)
    css = models.TextField(blank=True)
    js = models.TextField(blank=True)
    is_published = models.BooleanField(default=True, help_text="Drafts are only visible to you.")
    # Trash: a deleted page keeps everything (and its versions) until it is deleted forever
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_by = models.CharField(max_length=254, blank=True)
    trashed_path = models.CharField(max_length=200, blank=True)  # its address before it went to the Trash
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LivePages()
    all_objects = models.Manager()

    class Meta:
        ordering = ["path"]
        base_manager_name = "all_objects"

    def __str__(self):
        return f"{self.title} ({self.path})"

    @property
    def is_home(self):
        return self.role == self.ROLE_HOME

    @property
    def is_coming_soon(self):
        return self.role == self.ROLE_COMING_SOON

    @property
    def is_system(self):
        return self.role in (self.ROLE_HOME, self.ROLE_COMING_SOON)

    @property
    def in_trash(self):
        return self.deleted_at is not None

    def trash(self, by=""):
        """Move to the Trash: off the site, address freed, everything kept."""
        self.trashed_path = self.path
        self.path = f"{TRASH_PREFIX}{self.pk}"
        self.deleted_at = timezone.now()
        self.deleted_by = by[:254]
        self.save()

    def restore_from_trash(self):
        """Back with its old address; if another page took it meanwhile, as <address>-restored(-2…).
        Returns the address it got."""
        wanted = self.trashed_path or f"/restored-page-{self.pk}"
        path, n = wanted, 1
        while Page.all_objects.filter(path=path).exclude(pk=self.pk).exists():
            path = f"{wanted}-restored" + (f"-{n}" if n > 1 else "")
            n += 1
        self.path, self.trashed_path, self.deleted_at, self.deleted_by = path, "", None, ""
        self.save()
        return path


class Revision(models.Model):
    """A published version of a page or component, for History / restore."""

    KEEP = 30
    kind = models.CharField(max_length=20)  # "page" | "component" | "dpage" | "dcomponent"
    object_id = models.PositiveBigIntegerField()
    label = models.CharField(max_length=150)
    html = models.TextField(blank=True)
    css = models.TextField(blank=True)
    js = models.TextField(blank=True)
    created_by = models.CharField(max_length=254, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["kind", "object_id", "-created_at"])]

    @staticmethod
    def kind_of(obj):
        if isinstance(obj, DashPage):
            return "dpage"
        if isinstance(obj, DashComponent):
            return "dcomponent"
        return "component" if isinstance(obj, Component) else "page"

    @classmethod
    def for_object(cls, obj):
        return cls.objects.filter(kind=cls.kind_of(obj), object_id=obj.pk)

    @classmethod
    def record(cls, obj, user_email=""):
        cls.objects.create(kind=cls.kind_of(obj), object_id=obj.pk,
                           label=getattr(obj, "title", None) or obj.name,
                           html=obj.html, css=obj.css, js=obj.js, created_by=user_email[:254])
        old = cls.for_object(obj).values_list("pk", flat=True)[cls.KEEP:]
        cls.objects.filter(pk__in=list(old)).delete()


class SiteSettings(models.Model):
    """One row per site (schema)."""

    coming_soon = models.BooleanField(
        default=True, help_text="On: visitors see the Coming soon page. Off: your Home page is live.")
    # The built-in admin's home: the platform's default, or the owner's own widgets (see sitebuilder/dashboard.py)
    DASHBOARD_DEFAULT, DASHBOARD_CUSTOM = "default", "custom"
    dashboard_mode = models.CharField(max_length=10, default=DASHBOARD_DEFAULT,
                                      choices=[(DASHBOARD_DEFAULT, "Default"), (DASHBOARD_CUSTOM, "My own design")])
    dashboard = models.JSONField(default=list, blank=True)
    # The site's own dashboard (DashPage + DashComponent, see sitebuilder/dashpages.py): on, it is what
    # everyone sees at /admin/. The builders stay built in, so broken code never locks anyone out.
    own_dashboard = models.BooleanField(default=False)
    # Settings of the old menu & look designers: only read once, to write the starter code (dash_starter.py)
    admin_menu = models.JSONField(default=dict, blank=True)
    admin_theme = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class SeoSettings(models.Model):
    """How the whole site appears in Google, other search engines and AI assistants. One row."""

    BUSINESS_TYPES = [("Organization", "Company or organization"), ("LocalBusiness", "Local business"),
                      ("Store", "Shop"), ("Restaurant", "Restaurant or café"), ("ProfessionalService", "Professional service"),
                      ("TravelAgency", "Travel agency"), ("EducationalOrganization", "School or training"),
                      ("MedicalBusiness", "Clinic or health"), ("NGO", "Non-profit"), ("Person", "A person")]

    site_name = models.CharField(max_length=120, blank=True, help_text="Your brand, as search results should show it.")
    title_suffix = models.CharField("Add to every title", max_length=60, blank=True,
                                    help_text="Like “ | Your Brand”. Skipped on titles that already have it, and on SEO titles you write.")
    description = models.CharField("Default description", max_length=300, blank=True,
                                   help_text="Used on pages that have no description of their own.")
    share_image = models.ForeignKey("MediaFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                    verbose_name="Default share image",
                                    help_text="1200 × 630 px works best. Used when a page has none.")
    favicon = models.ForeignKey("MediaFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                help_text="The small icon in the browser tab and in Google. Square, 512 × 512 px.")
    language = models.CharField(max_length=10, default="en", help_text="Like en, ne, en-US.")

    search_engines = models.BooleanField("Show my site in search engines", default=True)
    ai_search = models.BooleanField("Let AI assistants find and cite my site", default=True,
                                    help_text="ChatGPT search, Claude, Perplexity: they answer questions with a link to you.")
    ai_training = models.BooleanField("Let AI companies learn from my site", default=True,
                                      help_text="GPTBot, ClaudeBot, Google-Extended, Common Crawl… Off asks them not to.")
    robots_extra = models.TextField("Extra robots.txt rules", blank=True, max_length=3000)
    google_verification = models.CharField("Google Search Console", max_length=120, blank=True)
    bing_verification = models.CharField("Bing Webmaster Tools", max_length=120, blank=True)
    yandex_verification = models.CharField("Yandex Webmaster", max_length=120, blank=True)

    business_type = models.CharField("Type", max_length=40, choices=BUSINESS_TYPES, default="Organization")
    logo = models.ForeignKey("MediaFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    street = models.CharField("Street address", max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    region = models.CharField("State / province", max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=60, blank=True)
    opening_hours = models.CharField(max_length=200, blank=True, help_text="Like Mo-Fr 09:00-18:00, Sa 10:00-14:00")
    social_links = models.TextField("Social profiles", blank=True, max_length=3000,
                                    help_text="One link per line: Facebook, Instagram, LinkedIn, YouTube, Google Maps…")

    llms_enabled = models.BooleanField("Publish llms.txt", default=True)
    llms_summary = models.TextField("About your business, for AI", blank=True, max_length=2000,
                                    help_text="A few plain sentences: who you are, what you offer, where, for whom.")
    llms_extra = models.TextField("More for AI (Markdown)", blank=True, max_length=20000,
                                  help_text="Prices, policies, FAQs: anything an assistant should get right.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "SEO settings"

    def __str__(self):
        return "SEO settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def social_list(self):
        return [u.strip() for u in self.social_links.splitlines() if u.strip().startswith(("http://", "https://"))][:20]


class Component(DraftContent):
    """Reusable block. Pages include it with <x-component name="slug"></x-component>."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=60, unique=True,
                            help_text="Used to insert it: <x-component name=\"slug\"></x-component>")
    html = models.TextField(blank=True)
    css = models.TextField(blank=True)
    js = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def tag(self):
        return f'<x-component name="{self.slug}"></x-component>'


DASH_PATH_RE = r"^/([a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*)?$"


def validate_dash_path(value):
    import re

    if not re.match(DASH_PATH_RE, value or ""):
        raise ValidationError("Use lowercase letters, numbers and hyphens, like /shipments or /reports/monthly. / is the home.")


class DashPage(DraftContent):
    """A page of the site's own dashboard, at /admin/d/<path> (/ is /admin/), built like a website page.

    The whole dashboard (layout + page) runs in ONE sandboxed, full-screen frame: no access to the
    admin, its cookies or its session. Data comes only through the bridge (adminapi.py: hard limits)
    and through the page's algorithm, which runs on the server before the page is shown."""

    title = models.CharField(max_length=150)
    path = models.CharField(max_length=200, unique=True, validators=[validate_dash_path],
                            help_text="Its address in your dashboard, like /shipments. / is the home.")
    algorithm = models.ForeignKey("Algorithm", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                  verbose_name="Runs first",
                                  help_text="Runs on the server before the page is shown. What it returns is {{ data }}: "
                                            "use it to decide what to show.")
    use_layout = models.BooleanField("Use the layout", default=True,
                                     help_text="Shows the page inside your layout component (sidebar, top bar…).")
    in_menu = models.BooleanField("List in {{ pages }}", default=True,
                                  help_text="Your sidebar can list these pages: <x-for each=\"pages\" as=\"p\">.")
    icon = models.CharField(max_length=40, blank=True, default="grid")
    html = models.TextField(blank=True)
    css = models.TextField(blank=True)
    js = models.TextField(blank=True)
    is_published = models.BooleanField(default=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_by = models.CharField(max_length=254, blank=True)
    trashed_path = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LivePages()
    all_objects = models.Manager()

    class Meta:
        ordering = ["path"]
        base_manager_name = "all_objects"

    def __str__(self):
        return f"{self.title} ({self.path})"

    @property
    def name(self):
        return self.title

    @property
    def is_home(self):
        return self.path == "/"

    @property
    def is_system(self):
        return False

    @property
    def in_trash(self):
        return self.deleted_at is not None

    def get_absolute_url(self):
        return "/admin/" if self.path == "/" else f"/admin/d{self.path}"

    def trash(self, by=""):
        self.trashed_path = self.path
        self.path = f"{TRASH_PREFIX}{self.pk}"
        self.deleted_at = timezone.now()
        self.deleted_by = by[:254]
        self.save()

    def restore_from_trash(self):
        wanted = self.trashed_path or f"/restored-{self.pk}"
        path, n = wanted, 1
        while DashPage.all_objects.filter(path=path).exclude(pk=self.pk).exists():
            path = f"{wanted.rstrip('/') or '/home'}-restored" + (f"-{n}" if n > 1 else "")
            n += 1
        self.path, self.trashed_path, self.deleted_at, self.deleted_by = path, "", None, ""
        self.save()
        return path


class DashComponent(DraftContent):
    """A reusable part of the dashboard: <x-component name="slug"></x-component> in dashboard pages.
    The one named "layout" wraps every page (where it has <x-page></x-page>)."""

    LAYOUT = "layout"
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=60, unique=True,
                            help_text="Used to insert it: <x-component name=\"slug\"></x-component>")
    html = models.TextField(blank=True)
    css = models.TextField(blank=True)
    js = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def tag(self):
        return f'<x-component name="{self.slug}"></x-component>'


class UsageCounter(models.Model):
    """Rate limits that hold across all server processes: one row per (what, who, time window).
    See adminapi.take(). Old rows are deleted as new windows start."""
    key = models.CharField(max_length=200)
    window = models.BigIntegerField()  # the window's start, in seconds since 1970
    n = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["key", "window"], name="usage_counter_key_window")]


def media_upload_to(instance, filename):
    # Per-site folder; random prefix so names never collide or get guessed.
    name = get_valid_filename(os.path.basename(filename))[-120:] or "file"
    return f"{connection.schema_name}/files/{uuid.uuid4().hex[:10]}-{name}"


FILE_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class MediaFile(models.Model):
    """An uploaded file. Visitors and pages reach it at its permanent link,
    /files/<slug><ext> (e.g. /files/hero-banner.jpg), never at the storage path,
    so the file can be renamed or replaced without breaking pages."""

    IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".ico"}

    file = models.FileField(upload_to=media_upload_to, max_length=300)
    title = models.CharField("File name", max_length=150, help_text="A name that makes it easy to find later.")
    slug = models.SlugField("Link", max_length=100, unique=True,
                            help_text="The file's address. Pages that use it break if you change it.")
    ext = models.CharField(max_length=10)
    name = models.CharField("Original file name", max_length=255)
    size = models.PositiveBigIntegerField(default=0)
    content_type = models.CharField(max_length=100, blank=True)
    uploaded_by = models.CharField(max_length=254, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title

    @property
    def is_image(self):
        return self.ext in self.IMAGE_EXTS

    @property
    def filename(self):
        return f"{self.slug}{self.ext}"

    @property
    def url(self):
        return f"/files/{self.filename}"

    @classmethod
    def unique_slug(cls, text, exclude_pk=None):
        from django.utils.text import slugify

        base = slugify(text)[:90].strip("-") or "file"
        slug, n = base, 2
        qs = cls.objects.exclude(pk=exclude_pk) if exclude_pk else cls.objects.all()
        while qs.filter(slug=slug).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug


def private_upload_to(instance, filename):
    # Outside every public link: only PrivateFile's own view (signed-in team) ever hands it out.
    ext = os.path.splitext(filename)[1].lower()[:6]
    return f"{connection.schema_name}/private/{uuid.uuid4().hex}{ext}"


class PrivateFile(models.Model):
    """A file only the site's signed-in team can open (ID scans, signed papers…), at
    /admin/private/<id>/. Uploaded from the dashboard with admin.upload(); there is no public link."""

    TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".pdf": "application/pdf"}
    MAX_SIZE = 5 * 1024 * 1024

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.FileField(upload_to=private_upload_to, max_length=300)
    name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size = models.PositiveBigIntegerField(default=0)
    uploaded_by = models.CharField(max_length=254, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.name

    @property
    def url(self):
        return f"/admin/private/{self.id.hex}/"

    @classmethod
    def sniff(cls, head):
        """The real type from the first bytes (never trust the name or the browser)."""
        if head[:3] == b"\xff\xd8\xff":
            return ".jpg"
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return ".png"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return ".webp"
        if head[:5] == b"%PDF-":
            return ".pdf"
        return None


def title_from_filename(filename):
    stem = os.path.splitext(os.path.basename(filename))[0]
    return re.sub(r"[-_]+", " ", stem).strip().capitalize()[:150] or "File"


class SiteForm(models.Model):
    """A form the owner builds (contact, blog post, service, testimonial…).

    Field definitions live in `fields` (validated by formbuilder.clean_schema);
    every submission is one FormEntry whose `data` is keyed by field key."""

    name = models.CharField(max_length=120)
    slug = models.SlugField("Form ID", max_length=60, unique=True,
                            help_text='Used to place it on a page: <x-form name="form-id"></x-form>')
    description = models.CharField(max_length=300, blank=True)
    fields = models.JSONField(default=list, blank=True)
    # How the admin's Data table lists entries, like Django's ModelAdmin:
    # {"list_display": [...], "list_filter": [...], "search_fields": [...],
    #  "ordering": ["-created_at"], "list_per_page": 50}
    list_options = models.JSONField(default=dict, blank=True)
    accept_submissions = models.BooleanField(
        "Accept submissions from the website", default=True,
        help_text="Off: the form is admin-only; visitors can't send it.")
    public_entries = models.BooleanField(
        "Show entries publicly", default=False,
        help_text="On: entries you publish appear in a public feed (only fields marked public).")
    submit_label = models.CharField(max_length=60, default="Send")
    success_message = models.CharField(max_length=300, default="Thank you! We'll get back to you soon.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def tag(self):
        return f'<x-form name="{self.slug}"></x-form>'

    @property
    def active_fields(self):
        return [f for f in self.fields if not f.get("deleted")]

    @property
    def feed_url(self):
        return f"/forms/{self.slug}/entries.json"


class FormEntry(models.Model):
    SOURCE_WEBSITE = "website"
    SOURCE_ADMIN = "admin"
    SOURCES = [(SOURCE_WEBSITE, "Website"), (SOURCE_ADMIN, "Admin")]

    form = models.ForeignKey(SiteForm, on_delete=models.CASCADE, related_name="entries")
    data = models.JSONField(default=dict)
    source = models.CharField(max_length=10, choices=SOURCES, default=SOURCE_WEBSITE)
    is_read = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False, help_text="Shown in the public feed (if the form allows it).")
    ip_hash = models.CharField(max_length=64, blank=True, db_index=True)  # never the raw IP
    page = models.CharField(max_length=300, blank=True)  # where it was sent from
    created_by = models.CharField(max_length=254, blank=True)
    # {"title", "description", "image" (file id), "noindex"}: for entries a page shows (see Page.source_form)
    seo = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "form entries"

    def __str__(self):
        return f"{self.form.name} #{self.pk}"


class ChangeLog(models.Model):
    """One change to the site's content (see history.py). Kept so it can be undone."""
    CREATE, UPDATE, DELETE, RESTORE = "create", "update", "delete", "restore"
    ACTIONS = [(CREATE, "Created"), (UPDATE, "Edited"), (DELETE, "Deleted"), (RESTORE, "Restored")]
    MODELS = [("entry", "Entry"), ("form", "Form"), ("page", "Page"), ("component", "Component"), ("algorithm", "Algorithm"), ("seo", "SEO settings"),
              ("secret", "Secret")]

    model = models.CharField(max_length=20, choices=MODELS)
    object_id = models.BigIntegerField()
    label = models.CharField(max_length=200, blank=True)
    action = models.CharField(max_length=10, choices=ACTIONS)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    actor = models.CharField(max_length=120)  # owner's email, "website visitor", "algorithm:<slug>", …
    batch = models.CharField(max_length=32, db_index=True)  # one request or one algorithm run
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["model", "object_id"]), models.Index(fields=["actor", "action", "created_at"])]

    def __str__(self):
        return f"{self.get_action_display()} {self.model} #{self.object_id}"

    @property
    def changed_keys(self):
        """For edits: which entry fields / columns changed."""
        if not (self.before and self.after):
            return []
        if self.model == "entry":
            b, a = self.before.get("data") or {}, self.after.get("data") or {}
            keys = [k for k in sorted(set(b) | set(a)) if b.get(k) != a.get(k)]
            if self.before.get("is_published") != self.after.get("is_published"):
                keys.append("public")
            return keys
        skip = {"updated_at", "is_read"}
        return [k for k in self.after if k not in skip and self.before.get(k) != self.after.get(k)]


class Algorithm(models.Model):
    """Owner-written Python, run in the sandbox container, reachable at /run/<slug>/."""
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80, unique=True)
    code = models.TextField(blank=True)
    login_required = models.BooleanField(
        default=True, help_text="Only signed-in admins of this site can run it. Off: anyone visiting the site can.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AlgorithmRun(models.Model):
    """A short log of runs: for the editor, and to rate-limit visitors."""
    algorithm = models.ForeignKey(Algorithm, on_delete=models.CASCADE, related_name="runs")
    ok = models.BooleanField(default=False)
    error = models.CharField(max_length=500, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    ops = models.PositiveIntegerField(default=0)
    by = models.CharField(max_length=120, blank=True)  # email, or "visitor"
    ip_hash = models.CharField(max_length=64, blank=True, db_index=True)
    batch = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-id"]


class Secret(models.Model):
    """A named group of keys for one service or purpose (payments, SMS, email, maps…), see secrets.py.

    Its fields are write-only: a private value is encrypted when saved and can never be read back
    on any screen. Only server code reads it, with secrets.get_secret(code, key)."""
    name = models.CharField(max_length=120)
    code = models.SlugField(max_length=80, unique=True, help_text="How code finds it, e.g. esewa")
    description = models.CharField(max_length=300, blank=True)
    created_by = models.CharField(max_length=254, blank=True)
    updated_by = models.CharField(max_length=254, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SecretField(models.Model):
    """One key of a secret. Public: plain text, may be shown on the website (a site key,
    a publishable key). Private: only `ciphertext` is stored, plus a hint (last 4 characters)."""
    secret = models.ForeignKey(Secret, on_delete=models.CASCADE, related_name="fields")
    uid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)  # binds the ciphertext to this row
    key = models.SlugField(max_length=80, help_text="e.g. merchant_id, secret_key")
    is_public = models.BooleanField(default=False)
    public_value = models.TextField(blank=True)
    ciphertext = models.TextField(blank=True)
    hint = models.CharField(max_length=12, blank=True)
    updated_by = models.CharField(max_length=254, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["secret", "key"], name="secret_field_unique_key")]

    def __str__(self):
        return f"{self.secret.code}.{self.key}"

    @property
    def masked(self):
        """What screens show instead of the value."""
        if self.is_public:
            return self.public_value
        return f"••••••••{self.hint}" if self.ciphertext else ""

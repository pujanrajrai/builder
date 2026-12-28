"""Regression tests for bugs found on a live site (one class per bug)."""
from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base


class Common(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})

    def page(self, path, html="<p>x</p>", publish=True, **kw):
        with schema_context(SCHEMA):
            p = self.models().Page(path=path, title=kw.pop("title", path), draft_html=html, **kw)
            p.save()
            if publish:
                p.publish()
            return p


class NewEntryWithSeoPanelTests(Common):
    """1. "Add entry" crashed for forms shown by a /x/* page (seo_box.auto was {})."""

    def test_new_entry_page_renders_and_saves_for_linked_and_unlinked_forms(self):
        f = self.make_posts(1)
        self.page("/blogs/*", "<h1>{{ entry.title }}</h1>", source_form_id=f.pk, source_field="slug")
        self.make_form()
        with schema_context(SCHEMA):
            contact = self.models().SiteForm.objects.get(slug="contact-us")
        r = self.site("get", f"/admin/forms/{f.pk}/entries/new/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["seo_box"]["auto"], {"title": "", "description": ""})
        self.assertFalse(r.context["seo_box"]["custom"])
        self.assertEqual(self.site("get", f"/admin/forms/{contact.pk}/entries/new/").status_code, 200)
        r = self.site("post", f"/admin/forms/{f.pk}/entries/new/",
                      {"title": "Fresh", "slug": "fresh", "views": "1", "body": "<p>B</p>",
                       "author_email": "a@example.test", "seo-title": "Fresh SEO"})
        self.assertEqual(r.status_code, 302)
        with schema_context(SCHEMA):
            e = self.models().FormEntry.objects.get(data__slug="fresh")
            self.assertEqual(e.seo, {"title": "Fresh SEO"})
        # an invalid new entry re-renders (not a crash)
        r = self.site("post", f"/admin/forms/{f.pk}/entries/new/", {"title": "", "seo-title": "x"})
        self.assertEqual(r.status_code, 200)


class HiddenPageFallsThroughToWildcardTests(Common):
    """2. An unpublished /services/warehousing blocked the /services/* page for that address."""

    def test_exact_published_exact_unpublished_and_no_match(self):
        f = self.make_posts(3)  # post-1, post-3 public
        self.page("/blogs/*", "<p>FROM ENTRY {{ entry.title }}</p>", source_form_id=f.pk, source_field="slug")
        self.page("/blogs/post-3", "<p>OWN PAGE</p>")                        # exact page, published
        self.page("/blogs/post-1", "<p>HIDDEN OWN PAGE</p>", publish=False)   # exact page, never published
        hidden = self.page("/blogs/hidden", "<p>HIDDEN</p>")
        with schema_context(SCHEMA):
            hidden.is_published = False
            hidden.save()
        for who in ("visitor", "admin"):  # admins see what visitors see
            with self.subTest(who=who):
                if who == "visitor":
                    self.site("post", "/admin/logout/")
                else:
                    self.login()
                self.assertContains(self.site("get", "/blogs/post-3"), "OWN PAGE")
                r = self.site("get", "/blogs/post-1")
                self.assertContains(r, "FROM ENTRY Post 1")
                self.assertNotContains(r, "HIDDEN OWN PAGE")
                self.assertEqual(self.site("get", "/blogs/hidden").status_code, 404)  # hidden, no entry
                self.assertEqual(self.site("get", "/blogs/nothing-here").status_code, 404)
        # the owner still opens a hidden page through Preview
        self.assertContains(self.site("get", f"/admin/page/{hidden.pk}/preview/"), "HIDDEN")


class PreviewCanLoadPublicDataTests(Common):
    """3. The sandboxed preview (opaque origin) couldn't read feeds, visitor algorithms or fonts."""

    def test_public_reads_allow_any_origin_without_credentials(self):
        from django.core.files.base import ContentFile

        self.make_posts(1)
        r = self.site("get", "/forms/blog-posts/entries.json")
        self.assertEqual(r["Access-Control-Allow-Origin"], "*")
        self.assertFalse(r.has_header("Access-Control-Allow-Credentials"))
        with schema_context(SCHEMA):
            m = self.models().MediaFile(title="Font", slug="site-font", ext=".woff2", name="f.woff2", size=4,
                                        content_type="font/woff2")
            m.file.save("f.woff2", ContentFile(b"wOF2"), save=False)
            m.save()
        r = self.site("get", "/files/site-font.woff2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Access-Control-Allow-Origin"], "*")
        self.assertFalse(r.has_header("Access-Control-Allow-Credentials"))

    def test_opaque_origin_never_acts_as_the_signed_in_admin(self):
        from unittest import mock

        with schema_context(SCHEMA):
            A = self.models().Algorithm
            A.objects.create(name="Private", slug="private", code="result = 1", login_required=True)
            A.objects.create(name="Open", slug="open", code="result = request['logged_in']", login_required=False)
        fake = lambda slug, code, info, **kw: {"ok": True, "result": info["logged_in"], "ms": 1, "ops": 0, "batch": ""}
        with mock.patch("apps.sitebuilder.algorithms.execute", side_effect=fake), \
                self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            get = lambda path, **h: self.client.get(path, HTTP_HOST=self.HOST, REMOTE_ADDR="10.1.1.1", **h)
            # signed in (session cookie present), but the request comes from the sandboxed preview
            self.assertEqual(get("/run/private/", HTTP_ORIGIN="null").status_code, 401)
            r = get("/run/open/", HTTP_ORIGIN="null")
            self.assertEqual((r.status_code, r.json()["result"]), (200, False))
            self.assertEqual(r["Access-Control-Allow-Origin"], "*")
            self.assertFalse(r.has_header("Access-Control-Allow-Credentials"))
            # the admin's own requests still work as the admin, and admin-only results are not shared
            r = get("/run/private/")
            self.assertEqual(r.status_code, 200)
            self.assertFalse(r.has_header("Access-Control-Allow-Origin"))


class FeedOrderingTests(Common):
    """4. /forms/<id>/entries.json ignored the form's ordering."""

    def test_feed_uses_form_ordering_and_order_param_on_public_fields_only(self):
        with schema_context(SCHEMA):
            m = self.models()
            f = m.SiteForm.objects.create(name="Services", slug="services", public_entries=True, fields=[
                {"key": "name", "label": "Name", "type": "text", "public": True},
                {"key": "position", "label": "Position", "type": "number", "public": True},
                {"key": "secret", "label": "Secret", "type": "number"}],
                list_options={"ordering": ["position"]})
            for name, pos, secret in (("B", 2, 1), ("C", 3, 3), ("A", 1, 2)):  # created B, C, A
                m.FormEntry.objects.create(form=f, data={"name": name, "position": pos, "secret": secret},
                                           is_published=True, source="admin")
        names = lambda q="": [e["name"] for e in self.site("get", "/forms/services/entries.json" + q).json()["entries"]]
        self.assertEqual(names(), ["A", "B", "C"])                 # the form's ordering
        self.assertEqual(names("?order=-position"), ["C", "B", "A"])
        self.assertEqual(names("?order=name"), ["A", "B", "C"])
        self.assertEqual(names("?order=-created_at"), ["A", "C", "B"])
        self.assertEqual(names("?order=secret"), ["A", "C", "B"])  # private field: ignored (newest first)
        self.assertEqual(names("?order=-secret"), ["A", "C", "B"])


class AddressChangeIsClearTests(Common):
    """5. Save draft moved a page to its new address while saying visitors still see the live version."""

    def test_changing_the_address_says_it_is_live(self):
        p = self.page("/old-address", "<p>PAGE</p>", title="Page")
        r = self.site("get", f"/admin/pages/{p.pk}/")
        self.assertIn("as soon as you save", r.context["form"].fields["path"].help_text)
        r = self.site("post", f"/admin/pages/{p.pk}/", {"title": "Page", "path": "/new-address", "html": "<p>PAGE</p>",
                                                       "css": "", "js": "", "description": "", "_continue": "1"})
        msgs = [str(m) for m in r.wsgi_request._messages]
        self.assertTrue(any("/new-address now, for visitors too" in m and "/old-address no longer works" in m for m in msgs))
        self.assertFalse(any("Visitors still see the live version" in m for m in msgs))
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/new-address"), "PAGE")
        self.assertEqual(self.site("get", "/old-address").status_code, 404)


class AlgorithmFailureIsNotServerErrorTests(Common):
    """A failing or slow owner algorithm answers 422/504 with a friendly message, never a 500."""

    def call(self, out, signed_in=False):
        from unittest import mock

        with schema_context(SCHEMA):
            self.models().Algorithm.objects.get_or_create(slug="slow", defaults={"name": "Slow", "code": "result = 1",
                                                                                  "login_required": False})
        self.site("post", "/admin/logout/")
        if signed_in:
            self.login()
        with mock.patch("apps.sitebuilder.algorithms.execute", return_value=out):
            return self.site("get", "/run/slow/")

    def test_timeout_is_504(self):
        r = self.call({"ok": False, "error": "Stopped: took longer than 10 seconds.", "ms": 10000})
        self.assertEqual(r.status_code, 504)
        self.assertEqual(r.json()["error"], "This took too long. Please try again.")

    def test_code_error_is_422_and_details_only_for_the_owner(self):
        r = self.call({"ok": False, "error": "MemoryError (line 1)"})
        self.assertEqual((r.status_code, r.json()["error"]), (422, "Something went wrong."))
        r = self.call({"ok": False, "error": "MemoryError (line 1)"}, signed_in=True)
        self.assertEqual((r.status_code, r.json()["error"]), (422, "MemoryError (line 1)"))

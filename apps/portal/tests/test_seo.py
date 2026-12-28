"""SEO: page and post metadata, server-rendered entry pages, robots.txt, sitemap.xml, llms.txt,
the admin's SEO settings, and that nothing private ever reaches a crawler."""
import json
import re

from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base


class SeoBase(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})

    def m(self):
        return self.models()

    def page(self, path, html="<p>x</p>", **kw):
        with schema_context(SCHEMA):
            p = self.m().Page(path=path, title=kw.pop("title", path), draft_html=html, **kw)
            p.save()
            p.publish()
            return p

    def blog(self):
        """Posts form (public), an entry page at /blogs/* linked to it, and three posts."""
        f = self.make_posts(3)  # post-1 and post-3 public, post-2 not
        html = ('<h1 class="t">{{ entry.title }}</h1><img alt="{{ entry.title }}">'
                '<div class="b">{{ entry.body }}</div><p class="secret">[{{ entry.author_email }}]</p>'
                '<x-if entry="views"><p>VIEWS</p></x-if><x-if entry="!body"><p>NO BODY</p></x-if>'
                '<a href="{{ entry.url }}">self</a>')
        p = self.page("/blogs/*", html, title="Post", source_form_id=f.pk, source_field="slug", schema_type="BlogPosting")
        return f, p

    def entry(self, slug):
        with schema_context(SCHEMA):
            return self.m().FormEntry.objects.get(data__slug=slug)

    def head(self, resp):
        html = resp.content.decode()
        return html[:html.index("</head>")]

    def meta_content(self, resp, attr, name):
        m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', self.head(resp))
        return m.group(1) if m else None

    def jsonld(self, resp):
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', resp.content.decode(), re.S)
        return json.loads(m.group(1)) if m else None


class EntryPageTests(SeoBase):
    def test_posts_are_sent_ready_made_with_only_public_fields(self):
        self.blog()
        with schema_context(SCHEMA):
            e = self.m().FormEntry.objects.get(data__slug="post-1")
            e.data = {**e.data, "title": 'Tea & "Coffee" <script>alert(1)</script>',
                      "body": '<p>Good <b>body</b></p><script>alert(2)</script><img src=x onerror="alert(3)">'}
            e.save()
        self.site("post", "/admin/logout/")
        r = self.site("get", "/blogs/post-1")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        # text is escaped everywhere, including inside attributes
        self.assertIn('<h1 class="t">Tea &amp; &quot;Coffee&quot; &lt;script&gt;alert(1)&lt;/script&gt;</h1>', html)
        self.assertIn('alt="Tea &amp; &quot;Coffee&quot; &lt;script&gt;', html)
        # rich text comes through as cleaned HTML
        self.assertIn("<p>Good <b>body</b></p>", html)
        self.assertNotIn("alert(2)", html)
        self.assertNotIn("onerror", html)
        # a field that isn't public is never filled in
        self.assertIn('<p class="secret">[]</p>', html)
        self.assertNotIn("a@example.test", html)
        # views is not public: x-if treats it as empty; body is there so "!body" is hidden
        self.assertNotIn("VIEWS", html)
        self.assertNotIn("NO BODY", html)
        self.assertIn('href="/blogs/post-1"', html)
        self.assertNotIn("{{", html)
        self.assertNotIn("x-if", html)
        # <head> comes from the entry
        self.assertIn("<title>Tea &amp; &quot;Coffee&quot; &lt;script&gt;alert(1)&lt;/script&gt;</title>", html)
        self.assertEqual(self.meta_content(r, "name", "robots"), "index, follow, max-image-preview:large")
        self.assertEqual(self.meta_content(r, "property", "og:type"), "article")
        data = self.jsonld(r)
        self.assertIn("BlogPosting", [n["@type"] for n in data["@graph"]])
        self.assertNotIn("</script", html[html.index("application/ld+json"):html.index("</head>")].split("</script>")[0])

    def test_unknown_unpublished_and_private_posts_are_real_404s(self):
        f, _ = self.blog()
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/blogs/post-2").status_code, 404)   # not published
        self.assertEqual(self.site("get", "/blogs/nope").status_code, 404)
        with schema_context(SCHEMA):
            f.public_entries = False
            f.save()
        self.assertEqual(self.site("get", "/blogs/post-1").status_code, 404)  # the form no longer shows entries

    def test_owner_previews_unpublished_posts_but_they_are_noindex(self):
        self.blog()
        r = self.site("get", "/blogs/post-2")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Post 2")
        self.assertContains(r, "Not public: only you can see this entry")
        self.assertEqual(self.meta_content(r, "name", "robots"), "noindex, nofollow")

    def test_entry_seo_overrides(self):
        self.blog()
        with schema_context(SCHEMA):
            e = self.m().FormEntry.objects.get(data__slug="post-1")
            e.seo = {"title": "Custom title", "description": "Custom description", "noindex": True}
            e.save()
        self.site("post", "/admin/logout/")
        r = self.site("get", "/blogs/post-1")
        self.assertContains(r, "<title>Custom title</title>")
        self.assertEqual(self.meta_content(r, "name", "description"), "Custom description")
        self.assertEqual(self.meta_content(r, "name", "robots"), "noindex, nofollow")
        self.assertIsNone(self.jsonld(r))
        self.assertNotIn("/blogs/post-1", self.site("get", "/sitemap.xml").content.decode())

    def test_page_seo_title_can_use_tokens(self):
        _, p = self.blog()
        with schema_context(SCHEMA):
            p.seo_title = "{{ entry.title }} - read it"
            p.description = "All about {{ entry.title }}."
            p.save()
        r = self.site("get", "/blogs/post-1")
        self.assertContains(r, "<title>Post 1 - read it</title>")
        self.assertEqual(self.meta_content(r, "name", "description"), "All about Post 1.")

    def test_draft_preview_shows_a_real_post(self):
        _, p = self.blog()
        r = self.site("get", f"/admin/page/{p.pk}/preview/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Post 3", r.context["doc"])  # newest public post
        self.assertNotIn("{{ entry.title }}", r.context["doc"])


class HeadTests(SeoBase):
    def test_title_suffix_description_canonical(self):
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.site_name, cfg.title_suffix, cfg.description = "Acme Bakery", " | Acme Bakery", "Fresh bread daily."
            cfg.save()
        self.page("/about", title="About us")
        self.page("/menu", title="Our menu at Acme Bakery Kathmandu")
        self.page("/own", title="Own", seo_title="Exactly this", description="Own description")
        self.site("post", "/admin/logout/")
        r = self.site("get", "/about")
        self.assertContains(r, "<title>About us | Acme Bakery</title>")
        self.assertEqual(self.meta_content(r, "name", "description"), "Fresh bread daily.")
        self.assertContains(r, f'<link rel="canonical" href="http://{self.HOST}/about">')
        self.assertContains(self.site("get", "/menu"), "<title>Our menu at Acme Bakery Kathmandu</title>")  # brand already there
        r = self.site("get", "/own")
        self.assertContains(r, "<title>Exactly this</title>")
        self.assertEqual(self.meta_content(r, "name", "description"), "Own description")
        crumbs = [n for n in self.jsonld(r)["@graph"] if n["@type"] == "BreadcrumbList"][0]
        self.assertEqual(crumbs["itemListElement"][0]["name"], "Home")

    def test_hidden_pages_and_hidden_site(self):
        self.page("/secret", noindex=True)
        self.page("/open")
        self.site("post", "/admin/logout/")
        self.assertEqual(self.meta_content(self.site("get", "/secret"), "name", "robots"), "noindex, nofollow")
        self.assertEqual(self.meta_content(self.site("get", "/open"), "name", "robots"), "index, follow, max-image-preview:large")
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.search_engines = False
            cfg.save()
        self.assertEqual(self.meta_content(self.site("get", "/open"), "name", "robots"), "noindex, nofollow")
        robots = self.site("get", "/robots.txt").content.decode()
        self.assertIn("User-agent: *\nDisallow: /\n", robots)
        self.assertNotIn("<url>", self.site("get", "/sitemap.xml").content.decode())

    def test_structured_data_cannot_break_out_of_its_script(self):
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.site_name = "Evil </script><script>alert(1)</script>"
            cfg.phone = "+977 1 234"
            cfg.save()
        self.page("/x", title="X")
        html = self.site("get", "/x").content.decode()
        block = html[html.index("application/ld+json"):]
        block = block[:block.index("</script>")]
        self.assertNotIn("<script>", block)
        self.assertIn("\\u003c/script\\u003e", block)

    def test_verification_tags_and_favicon(self):
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.google_verification = "abc123_XYZ"
            cfg.save()
        self.page("/x")
        r = self.site("get", "/x")
        self.assertContains(r, '<meta name="google-site-verification" content="abc123_XYZ">')


class CrawlerFilesTests(SeoBase):
    def test_robots_txt(self):
        r = self.site("get", "/robots.txt")
        self.assertEqual(r["Content-Type"], "text/plain; charset=utf-8")
        body = r.content.decode()
        self.assertIn("Disallow: /admin/", body)
        self.assertIn(f"Sitemap: http://{self.HOST}/sitemap.xml", body)
        self.assertNotIn("GPTBot", body)  # allowed by default
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.ai_training = False
            cfg.robots_extra = "User-agent: BadBot\nDisallow: /"
            cfg.save()
        body = self.site("get", "/robots.txt").content.decode()
        self.assertIn("User-agent: GPTBot", body)
        self.assertIn("User-agent: ClaudeBot", body)
        self.assertNotIn("User-agent: OAI-SearchBot", body)  # AI search still allowed
        self.assertIn("User-agent: BadBot", body)

    def test_sitemap_lists_live_pages_and_public_posts_only(self):
        self.blog()
        self.page("/about")
        self.page("/hidden-from-google", noindex=True)
        with schema_context(SCHEMA):
            draft = self.m().Page(path="/draft", title="Draft", draft_html="x")
            draft.save()  # never published
        body = self.site("get", "/sitemap.xml").content.decode()
        self.assertIn(f"<loc>http://{self.HOST}/about</loc>", body)
        self.assertIn("/blogs/post-1</loc>", body)
        self.assertIn("/blogs/post-3</loc>", body)
        for missing in ("/blogs/post-2<", "/hidden-from-google", "/draft", "/blogs/*", "*"):
            self.assertNotIn(missing, body)
        # coming soon: only the home address
        self.site("post", "/admin/pages/live/", {"live": "coming_soon"})
        body = self.site("get", "/sitemap.xml").content.decode()
        self.assertEqual(body.count("<url>"), 1)

    def test_llms_txt(self):
        self.blog()
        self.page("/about", title="About us", description="Who we are")
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            cfg.site_name, cfg.llms_summary, cfg.phone = "Acme Bakery", "We bake bread in Kathmandu.", "+977 1 111"
            cfg.save()
        body = self.site("get", "/llms.txt").content.decode()
        self.assertTrue(body.startswith("# Acme Bakery\n\n> We bake bread in Kathmandu."))
        self.assertIn(f"- [About us](http://{self.HOST}/about): Who we are", body)
        self.assertIn("## Blog posts", body)
        self.assertIn("[Post 1]", body)
        self.assertNotIn("Post 2", body)
        self.assertNotIn("a@example.test", body)
        with schema_context(SCHEMA):
            cfg.llms_enabled = False
            cfg.save()
        self.assertEqual(self.site("get", "/llms.txt").status_code, 404)

    def test_custom_not_found_page(self):
        self.page("/not-found", "<h1>Lost? Try the menu</h1>", title="Not found", noindex=True)
        self.site("post", "/admin/logout/")
        r = self.site("get", "/no-such-page")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "Lost? Try the menu", status_code=404)
        self.assertEqual(self.meta_content(r, "name", "robots"), "noindex, nofollow")
        self.assertNotIn("/not-found", self.site("get", "/sitemap.xml").content.decode())


class SeoAdminTests(SeoBase):
    def test_settings_page_saves_and_validates(self):
        r = self.site("get", "/admin/seo/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "SEO check")
        good = {"site_name": "Acme", "title_suffix": " | Acme", "description": "Bread.", "language": "en",
                "search_engines": "on", "ai_search": "on", "llms_enabled": "on", "business_type": "LocalBusiness",
                "google_verification": '<meta name="google-site-verification" content="Tok_en-123" />',
                "social_links": "https://facebook.com/acme\n\n https://instagram.com/acme ", "robots_extra": ""}
        r = self.site("post", "/admin/seo/", good)
        self.assertEqual(r.status_code, 302)
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            self.assertEqual(cfg.google_verification, "Tok_en-123")  # the code, taken out of the pasted tag
            self.assertFalse(cfg.ai_training)
            self.assertEqual(cfg.social_list, ["https://facebook.com/acme", "https://instagram.com/acme"])
            log = self.m().ChangeLog.objects.filter(model="seo").order_by("id").last()
            self.assertEqual(log.label, "SEO settings")
        for field, value in (("robots_extra", "rm -rf /"), ("social_links", "javascript:alert(1)"),
                             ("google_verification", '"><script>'), ("language", "english!")):
            with self.subTest(field=field):
                r = self.site("post", "/admin/seo/", {**good, field: value})
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.context["form"].errors.get(field))
        # undo from History
        self.site("post", "/admin/seo/", {**good, "site_name": "Changed"})
        with schema_context(SCHEMA):
            log = self.m().ChangeLog.objects.filter(model="seo").order_by("id").last()
        self.site("post", f"/admin/history/{log.pk}/undo/")
        with schema_context(SCHEMA):
            self.assertEqual(self.m().SeoSettings.load().site_name, "Acme")

    def page_post(self, page, **extra):
        data = {"title": page.title, "path": page.path, "description": "", "seo_title": "", "html": page.draft_html,
                "css": "", "js": "", "schema_type": "", "share_image": "", "source_form": "", "source_field": ""}
        data.update(extra)
        return self.site("post", f"/admin/pages/{page.pk}/", data)

    def test_page_editor_seo_and_content_source(self):
        f = self.make_posts(1)
        about = self.page("/about", title="About")
        r = self.site("get", f"/admin/pages/{about.pk}/")
        self.assertContains(r, "SEO title")
        self.assertEqual(self.page_post(about, seo_title="About Acme", description="We bake.", noindex="on",
                                        schema_type="AboutPage").status_code, 302)
        with schema_context(SCHEMA):
            about.refresh_from_db()
            self.assertEqual((about.seo_title, about.description, about.noindex, about.schema_type),
                             ("About Acme", "We bake.", True, "AboutPage"))
        # a normal page can't be linked to a form
        self.page_post(about, source_form=str(f.pk), source_field="slug")
        with schema_context(SCHEMA):
            about.refresh_from_db()
            self.assertIsNone(about.source_form_id)
        # an entry page can; a form that doesn't show entries publicly is refused
        wild = self.page("/blogs/*", title="Post")
        self.assertEqual(self.page_post(wild, source_form=str(f.pk), source_field="slug").status_code, 302)
        with schema_context(SCHEMA):
            wild.refresh_from_db()
            self.assertEqual((wild.source_form_id, wild.source_field), (f.pk, "slug"))
            f.public_entries = False
            f.save()
        r = self.page_post(wild, source_form=str(f.pk), source_field="slug")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors.get("source_form"))
        # a field that isn't a public slug/text field can't match addresses
        with schema_context(SCHEMA):
            f.public_entries = True
            f.save()
        r = self.page_post(wild, source_form=str(f.pk), source_field="author_email")
        self.assertTrue(r.context["form"].errors.get("source_field"))

    def test_entry_editor_seo(self):
        f, _ = self.blog()
        e = self.entry("post-1")
        url = f"/admin/forms/{f.pk}/entries/{e.pk}/edit/"
        r = self.site("get", url)
        self.assertEqual(r.context["seo_box"]["base"], "/blogs/")
        base = {"title": "Post 1", "slug": "post-1", "views": "10", "body": "<p>Hi</p>", "author_email": "a@example.test",
                "_publish_field": "1", "is_published": "on"}
        r = self.site("post", url, {**base, "seo-title": "Better title", "seo-description": "  Short   and clear. ",
                                    "seo-noindex": "on"})
        self.assertEqual(r.status_code, 302)
        e = self.entry("post-1")
        self.assertEqual(e.seo, {"title": "Better title", "description": "Short and clear.", "noindex": True})
        r = self.site("post", url, {**base, "seo-image": "999"})
        self.assertEqual(r.status_code, 200)  # not one of the site's images
        self.site("post", url, base)
        self.assertEqual(self.entry("post-1").seo, {})
        # forms that no page shows don't get the panel
        self.make_form()
        with schema_context(SCHEMA):
            other = self.m().SiteForm.objects.get(slug="contact-us")
        self.assertIsNone(self.site("get", f"/admin/forms/{other.pk}/entries/new/").context["seo_box"])

    def test_seo_check_lists_problems(self):
        self.page("/a", title="Same")
        self.page("/b", title="Same", description="x" * 200)
        self.page("/js/*", title="JS")
        checks = self.site("get", "/admin/seo/").context["checks"]
        text = " ".join(c[2] for c in checks)
        self.assertIn("same title", text)
        self.assertIn("characters", text)
        self.assertIn("No description", text)
        self.assertIn("JavaScript", text)


class IconAndShareTests(SeoBase):
    """Every public page has a browser icon and, when there is any picture, a share image."""

    def media(self, slug):
        with schema_context(SCHEMA):
            f = self.m().MediaFile(title=slug.title(), slug=slug, ext=".png", name=f"{slug}.png", size=3,
                                   content_type="image/png")
            f.file.name = f"x/{slug}.png"
            f.save()
            return f

    def cfg(self, **kw):
        with schema_context(SCHEMA):
            cfg = self.m().SeoSettings.load()
            for k, v in kw.items():
                setattr(cfg, k, v)
            cfg.save()

    def test_letter_icon_until_a_favicon_or_logo(self):
        self.cfg(site_name="Acme <Bakery>")
        self.page("/x")
        self.site("post", "/admin/logout/")
        r = self.site("get", "/x")
        self.assertContains(r, '<link rel="icon" href="/favicon.svg" type="image/svg+xml">')
        self.assertNotContains(r, "apple-touch-icon")  # iPhones can't use an SVG one
        self.assertEqual(self.site("get", "/favicon.ico")["Location"], "/favicon.svg")
        svg = self.site("get", "/favicon.svg")
        self.assertEqual(svg["Content-Type"], "image/svg+xml")
        self.assertIn(">A</text>", svg.content.decode())
        self.assertNotIn("<Bakery>", svg.content.decode())
        self.assertEqual(self.site("head", "/favicon.svg").status_code, 200)
        self.assertContains(self.site("get", "/admin/login/"), '<link rel="icon" href="/favicon.ico">')
        self.assertContains(self.site("get", "/no-such-page", ), '<link rel="icon" href="/favicon.ico">', status_code=404)

    def test_logo_then_favicon(self):
        logo, fav = self.media("logo-pic"), self.media("fav-pic")
        self.cfg(logo_id=logo.pk)
        self.page("/x")
        self.site("post", "/admin/logout/")
        r = self.site("get", "/x")
        self.assertContains(r, '<link rel="icon" href="/files/logo-pic.png" type="image/png">')
        self.assertContains(r, '<link rel="apple-touch-icon" href="/files/logo-pic.png">')
        self.assertEqual(self.site("get", "/favicon.ico")["Location"], "/files/logo-pic.png")
        self.cfg(favicon_id=fav.pk)
        self.assertContains(self.site("get", "/x"), '<link rel="icon" href="/files/fav-pic.png" type="image/png">')

    def test_share_image_falls_back_to_logo_then_uses_the_real_one(self):
        logo, share, own = self.media("logo-pic"), self.media("share-pic"), self.media("own-pic")
        self.page("/x")
        self.page("/own", share_image_id=own.pk)
        self.site("post", "/admin/logout/")
        r = self.site("get", "/x")
        self.assertIsNone(self.meta_content(r, "property", "og:image"))
        self.assertEqual(self.meta_content(r, "name", "twitter:card"), "summary")
        self.cfg(logo_id=logo.pk)
        r = self.site("get", "/x")
        self.assertEqual(self.meta_content(r, "property", "og:image"), f"http://{self.HOST}/files/logo-pic.png")
        self.assertEqual(self.meta_content(r, "name", "twitter:card"), "summary")  # a logo is a small square
        self.cfg(share_image_id=share.pk)
        r = self.site("get", "/x")
        self.assertEqual(self.meta_content(r, "property", "og:image"), f"http://{self.HOST}/files/share-pic.png")
        self.assertEqual(self.meta_content(r, "name", "twitter:image"), f"http://{self.HOST}/files/share-pic.png")
        self.assertEqual(self.meta_content(r, "property", "og:image:type"), "image/png")
        self.assertEqual(self.meta_content(r, "name", "twitter:card"), "summary_large_image")
        self.assertEqual(self.meta_content(self.site("get", "/own"), "property", "og:image"),
                         f"http://{self.HOST}/files/own-pic.png")

    def test_admin_previews(self):
        share = self.media("share-pic")
        self.cfg(share_image_id=share.pk)
        html = self.site("get", "/admin/seo/").content.decode().split('<div id="djDebug"')[0]
        self.assertIn("data-share-card", html)
        self.assertIn('src="/files/share-pic.png"', html)
        self.assertIn("data-serp-favicon", html)
        p = self.page("/x")
        html = self.site("get", f"/admin/pages/{p.pk}/").content.decode().split('<div id="djDebug"')[0]
        self.assertIn("data-share-card", html)
        self.assertIn('data-image-fallback="/files/share-pic.png"', html)

"""Dashboard builder: the site's dashboard built like its website, as raw code.

Dashboard pages and components (HTML, CSS, JS), the layout that wraps every page, the template
language filled in on the server ({{ }}, <x-for>, <x-if>, <x-icon>), algorithms that decide what a
page shows, the sealed full-screen frame, the data bridge and its limits, the starter code, safe
mode, the switch, and the AI prompts."""
import json
from unittest import mock

from django.test import Client
from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base
from .test_sites import STRONG


class AdminBuilderBase(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.posts = self.make_posts(4)

    def cfg(self):
        with schema_context(SCHEMA):
            return self.models().SiteSettings.load()

    def page(self, url):
        """The page's HTML, without the debug toolbar (it repeats the request's data)."""
        return self.site("get", url).content.decode().split('<div id="djDebug"')[0]

    def api(self, body, client=None, raw=None, **headers):
        client = client or self.client
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            r = client.post("/admin/api/data/", raw if raw is not None else json.dumps(body),
                            content_type="application/json", HTTP_HOST=self.HOST, REMOTE_ADDR="10.1.1.1", **headers)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, None

    def make_page(self, path="/board", publish=True, **kw):
        data = {"title": "Posts board", "path": path, "icon": "board", "in_menu": "on", "use_layout": "on",
                "html": "<h1>{{ page.title }}</h1><p>Hi {{ user.email }}</p>", "css": "h1{color:var(--accent)}", "js": ""}
        data.update(kw)
        data = {k: v for k, v in data.items() if v is not None}
        if publish:
            data["_publish"] = "1"
        r = self.site("post", "/admin/dashboard-builder/pages/new/", data)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        with schema_context(SCHEMA):
            return self.models().DashPage.objects.get(path=data["path"])

    def make_component(self, slug, html, publish=True, name=None):
        data = {"name": name or slug.title(), "slug": slug, "html": html, "css": "", "js": ""}
        if publish:
            data["_publish"] = "1"
        r = self.site("post", "/admin/dashboard-builder/components/new/", data)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)

    def doc(self, url):
        """What the dashboard shows at url: the document inside its sealed frame."""
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            r = self.client.get(url, HTTP_HOST=self.HOST, HTTP_X_DASH_DOC="1")
        self.assertEqual(r.status_code, 200, url)
        return r.json()["doc"]

    def render(self, html, **ctx):
        from apps.sitebuilder import dashpages

        return dashpages.render_template(html, ctx)


class MenuTests(AdminBuilderBase):
    def test_dashboard_builder_sits_right_below_the_website_builder(self):
        html = self.page("/admin/")
        web, dash, account = html.index("Website Builder"), html.index("Dashboard Builder"), html.index(">Account<")
        self.assertLess(web, dash)
        self.assertLess(dash, account)
        for url in ("/admin/dashboard-builder/", "/admin/dashboard-builder/pages/", "/admin/dashboard-builder/components/",
                    "/admin/dashboard/design/"):
            self.assertIn(f'href="{url}"', html)
            self.assertEqual(self.site("get", url).status_code, 200, url)
        for url in ("/admin/dashboard-builder/pages/new/", "/admin/dashboard-builder/components/new/",
                    "/admin/dashboard-builder/pages/trash/"):
            self.assertEqual(self.site("get", url).status_code, 200, url)

    def test_signed_out_gets_nothing(self):
        self.site("post", "/admin/logout/")
        for url in ("/admin/dashboard-builder/", "/admin/dashboard-builder/pages/", "/admin/d/", "/admin/d/x", "/admin/s/x/"):
            self.assertRedirects(self.site("get", url), "/admin/login/", fetch_redirect_response=False)
        self.assertEqual(self.site("post", "/admin/dashboard-builder/preview/", {})["Location"][:13], "/admin/login/")
        status, _ = self.api({"op": "forms"})
        self.assertEqual(status, 302)


class TemplateTests(AdminBuilderBase):
    def test_values_are_always_escaped_and_filters_work(self):
        html, err = self.render("<b>{{ x }}</b>{{ n|number }} {{ missing|default:\"—\" }} {{ name|initials }} {{ xs|count }} {{ y|yesno }}",
                                x="<script>alert(1)</script>", n=12345, name="Gati Logistics", xs=[1, 2], y=True)
        self.assertEqual(err, "")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("12,345 — GL 2 Yes", html)
        html, _ = self.render("{{ d|json }}", d={"a": "</script>"})
        self.assertNotIn("</script>", html)

    def test_for_and_if(self):
        src = ('<x-for each="items" as="i"><x-if test="i.n > 1">{{ i.name }}{{ loop.index }}<x-else>-</x-if>'
               '<x-if test="loop.last">!</x-if></x-for><x-if test="!items">none</x-if>'
               '<x-if test="mode == \'late\'">L</x-if><x-for each="d" as="kv">{{ kv.key }}={{ kv.value }}</x-for>')
        html, err = self.render(src, items=[{"name": "a", "n": 1}, {"name": "b", "n": 2}], mode="late", d={"k": 1})
        self.assertEqual(err, "")
        self.assertEqual(html, "-b2!Lk=1")
        html, _ = self.render('<x-if test="items">yes<x-else>no</x-if>', items=[])
        self.assertEqual(html, "no")

    def test_limits_and_mistakes_are_reported_not_crashed(self):
        from apps.sitebuilder import dashpages

        html, err = self.render('<x-for each="xs" as="x">{{ x }},</x-for>', xs=list(range(dashpages.MAX_LOOP + 50)))
        self.assertEqual(html.count(","), dashpages.MAX_LOOP)
        deep = '<x-if test="a">' * (dashpages.MAX_NESTING + 2) + "x" + "</x-if>" * (dashpages.MAX_NESTING + 2)
        html, err = self.render(deep, a=True)
        self.assertTrue(err)
        for bad in ('<x-if test="a">open', '<x-for each="xs" as="a b">x</x-for>', "</x-if>", '<x-if test="a ~ 1">x</x-if>'):
            html, err = self.render(bad, a=1, xs=[1])
            self.assertTrue(err, bad)
        self.assertEqual(self.render('<x-for each="xs">{{ item }}</x-for>', xs=[7])[0], "7")  # "as" defaults to item
        html, err = self.render("{{ a.__class__ }}{{ a._x }}", a={"_x": "secret"})
        self.assertNotIn("secret", html)
        self.assertNotIn("class", html)

    def test_icons(self):
        from apps.sitebuilder import dashpages

        html = dashpages.icons('<x-icon name="truck"></x-icon><x-icon name="🚚"/><x-icon name="nope"></x-icon>')
        self.assertIn("<svg", html)
        self.assertIn("🚚", html)
        self.assertNotIn("x-icon", html)


class DashPageTests(AdminBuilderBase):
    def test_a_page_is_built_wrapped_in_the_layout_and_shown_sealed(self):
        self.make_component("layout", "<!-- the page goes in x-page --><nav id=side>{{ site.name }}<x-for each=\"pages\" as=\"p\"><a href=\"{{ p.url }}\">{{ p.title }}</a></x-for></nav><main><x-page></x-page></main>")
        self.make_component("hello", "<em>Hello {{ user.first_name|default:\"you\" }}</em>")
        page = self.make_page(html='<h1>{{ page.title }}</h1><x-component name="hello"></x-component>')
        self.assertEqual(page.get_absolute_url(), "/admin/d/board")
        r = self.site("get", "/admin/d/board")
        html = r.content.decode().split('<div id="djDebug"')[0]
        self.assertIn("data-dash-frame", html)
        sandbox = html.split('sandbox="')[1].split('"')[0]
        self.assertIn("allow-scripts", sandbox)
        self.assertNotIn("allow-same-origin", sandbox)
        self.assertNotIn("allow-forms", sandbox)
        self.assertIn("allow-modals", sandbox)  # window.print() for labels
        self.assertIn("data-builder-pill", html)  # the way back to the builders, always there
        doc = self.doc("/admin/d/board")
        main = doc.split("<main>")[1]
        self.assertTrue(main.startswith("<h1>Posts board</h1><em>Hello"))
        self.assertIn('<a href="/admin/d/board">Posts board</a>', doc)
        self.assertIn("window.__ADMIN__", doc)
        # the page without the layout
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/", {"title": "Posts board", "path": "/board",
                  "html": "<h1>Bare</h1>", "css": "", "js": "", "icon": "board", "_publish": "1"})
        self.assertNotIn("id=side", self.doc("/admin/d/board"))

    def test_drafts_stay_private_until_publish(self):
        page = self.make_page(publish=False, html="<p>secret draft</p>")
        self.assertIn("Nothing here", self.doc("/admin/d/board"))
        self.assertIn("secret draft", self.doc("/admin/d/board?draft=1"))
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/", {"title": "Posts board", "path": "/board",
                  "html": "<p>now live</p>", "css": "", "js": "", "icon": "board", "use_layout": "on", "_publish": "1"})
        self.assertIn("now live", self.doc("/admin/d/board"))
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/", {"title": "Posts board", "path": "/board",
                  "html": "<p>next draft</p>", "css": "", "js": "", "icon": "board", "use_layout": "on"})
        self.assertIn("now live", self.doc("/admin/d/board"))
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/toggle/")
        self.assertIn("Nothing here", self.doc("/admin/d/board"))

    def test_algorithm_decides_what_the_page_shows(self):
        m = self.models()
        with schema_context(SCHEMA):
            algo = m.Algorithm.objects.create(name="Late", slug="late", code="result = {}", login_required=True)
        self.make_page(algorithm=str(algo.pk), html='<x-if test="data.late > 0"><b>{{ data.late }} late</b><x-else>All fine</x-if>')
        calls = []

        def fake(slug, code, info, **kw):
            calls.append((slug, info, kw))
            return {"ok": True, "result": {"late": 3}}

        with mock.patch("apps.sitebuilder.algorithms.execute", side_effect=fake):
            doc = self.doc("/admin/d/board?status=late")
        self.assertIn("<b>3 late</b>", doc)
        self.assertEqual(calls[0][0], "late")
        self.assertEqual(calls[0][1]["query"], {"status": "late"})
        self.assertFalse(calls[0][2]["dry_run"])
        with mock.patch("apps.sitebuilder.algorithms.execute", return_value={"ok": False, "error": "boom"}):
            doc = self.doc("/admin/d/board")
        self.assertIn("All fine", doc)
        self.assertIn("boom", doc)  # shown in the page, not a crash
        with mock.patch("apps.sitebuilder.algorithms.execute", side_effect=fake):
            self.doc("/admin/d/board?draft=1")
        self.assertTrue(calls[-1][2]["dry_run"])  # drafts run as a test

    def test_preview_builds_unsaved_code_on_the_server(self):
        page = self.make_page()
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            r = self.client.post("/admin/dashboard-builder/preview/", json.dumps(
                {"kind": "dpage", "pk": page.pk, "html": "<p>{{ user.email }} unsaved</p>", "css": "", "js": "", "use_layout": False}),
                content_type="application/json", HTTP_HOST=self.HOST)
        d = r.json()
        self.assertTrue(d["ok"])
        self.assertIn("owner@acme.test unsaved", d["doc"])
        with schema_context(SCHEMA):
            self.assertNotIn("unsaved", self.models().DashPage.objects.get(pk=page.pk).draft_html)

    def test_bad_values_are_refused(self):
        self.make_page()
        for path in ("/board", "/../x", "/a b", "/x?y=1", "/" + "a" * 200):
            r = self.site("post", "/admin/dashboard-builder/pages/new/", {"title": "x", "path": path, "html": "", "css": "", "js": "", "icon": "board"})
            self.assertEqual(r.status_code, 200, path)
        self.site("post", "/admin/dashboard-builder/pages/new/", {"title": "x", "path": "/ok", "html": "", "css": "", "js": "", "icon": "<svg onload=x>"})
        with schema_context(SCHEMA):
            self.assertEqual(self.models().DashPage.objects.get(path="/ok").icon, "grid")  # never stored as given

    def test_trash_restore_and_old_screen_addresses(self):
        page = self.make_page()
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/delete/")
        self.assertIn("Nothing here", self.doc("/admin/d/board"))
        self.assertContains(self.site("get", "/admin/dashboard-builder/pages/trash/"), "Posts board")
        self.site("post", f"/admin/dashboard-builder/pages/{page.pk}/restore/")
        self.assertIn("Posts board", self.doc("/admin/d/board"))
        self.assertRedirects(self.site("get", "/admin/s/board/"), "/admin/d/board", fetch_redirect_response=False)


class OwnDashboardTests(AdminBuilderBase):
    def test_switch_on_needs_a_published_home_and_then_replaces_the_admin(self):
        r = self.site("post", "/admin/dashboard-builder/", {"action": "on"})
        self.assertFalse(self.cfg().own_dashboard)
        self.make_page(path="/", title="Home", html="<h1>My own home</h1>")
        self.site("post", "/admin/dashboard-builder/", {"action": "on"})
        self.assertTrue(self.cfg().own_dashboard)
        r = self.site("get", "/admin/")
        self.assertIn("sites/admin/dash/host.html", [t.name for t in r.templates])
        self.assertIn("My own home", self.doc("/admin/"))
        # the builders stay built in
        self.assertEqual(self.site("get", "/admin/dashboard-builder/").status_code, 200)
        self.assertIn("My dashboard", self.page("/admin/pages/"))
        # the home can't be deleted while it is on
        with schema_context(SCHEMA):
            home = self.models().DashPage.objects.get(path="/")
        self.site("post", f"/admin/dashboard-builder/pages/{home.pk}/delete/")
        with schema_context(SCHEMA):
            self.assertTrue(self.models().DashPage.objects.filter(path="/").exists())
        self.site("post", "/admin/dashboard-builder/", {"action": "off"})
        self.assertNotIn("sites/admin/dash/host.html", [t.name for t in self.site("get", "/admin/").templates])

    def test_safe_mode_switches_it_off_for_this_person_only(self):
        self.make_page(path="/", title="Home", html="<h1>Broken</h1>")
        self.site("post", "/admin/dashboard-builder/", {"action": "on"})
        r = self.site("get", "/admin/?safe=1")
        self.assertIn("sites/admin/dashboard.html", [t.name for t in r.templates])
        self.assertContains(r, "Turn off safe mode")
        self.assertIn("sites/admin/dash/safe.html", [t.name for t in self.site("get", "/admin/d/").templates])
        self.assertTrue(self.cfg().own_dashboard)  # nothing was changed
        other = Client()
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            other.post("/admin/login/", {"email": "owner@acme.test", "password": STRONG}, HTTP_HOST=self.HOST)
            r = other.get("/admin/", HTTP_HOST=self.HOST)
        self.assertIn("sites/admin/dash/host.html", [t.name for t in r.templates])
        r = self.site("post", "/admin/dashboard-builder/safe-mode/", {"on": "0", "next": "/admin/?safe=1&x=2"})
        self.assertEqual(r["Location"], "/admin/?x=2")
        self.assertIn("sites/admin/dash/host.html", [t.name for t in self.site("get", "/admin/").templates])


class StarterTests(AdminBuilderBase):
    def test_starter_adds_only_what_is_missing_and_works(self):
        self.make_page(path="/", title="Mine", html="<p>keep me</p>")
        self.site("post", "/admin/dashboard-builder/", {"action": "starter"})
        m = self.models()
        with schema_context(SCHEMA):
            self.assertEqual(m.DashPage.objects.get(path="/").draft_html, "<p>keep me</p>")
            slugs = set(m.DashComponent.objects.values_list("slug", flat=True))
            self.assertTrue({"layout", "sidebar", "topbar", "data-table", "entry-editor", "stat-cards"} <= slugs)
            self.assertTrue(m.DashPage.objects.filter(path="/data").exists())
            self.assertFalse(m.DashComponent.objects.get(slug="layout").ever_published)  # drafts, for the owner to publish
            count = m.DashComponent.objects.count()
        self.site("post", "/admin/dashboard-builder/", {"action": "starter"})
        with schema_context(SCHEMA):
            self.assertEqual(m.DashComponent.objects.count(), count)
        doc = self.doc("/admin/d/data?draft=1&form=blog-posts")
        self.assertIn('data-form="blog-posts"', doc)
        self.assertIn("Blog posts", doc)
        self.assertNotIn('role="alert"', doc)


class BridgeLimitTests(AdminBuilderBase):
    def test_reads_are_this_sites_own_and_never_more_than_100(self):
        status, d = self.api({"op": "find", "form": "blog-posts", "limit": 2, "order": "views"})
        self.assertEqual(status, 200)
        self.assertEqual([e["title"] for e in d["result"]], ["Post 1", "Post 2"])
        self.assertIn("author_email", d["result"][0])  # private fields too: it's the signed-in team
        self.assertEqual(self.api({"op": "count", "form": "blog-posts", "where": {"views__gte": 30}})[1]["result"], 2)
        for bad in (10_000, 101):
            status, d = self.api({"op": "find", "form": "blog-posts", "limit": bad})
            self.assertEqual(status, 400)
            self.assertIn("At most 100", d["error"])
        status, d = self.api({"op": "find", "form": "blog-posts", "offset": 10**9})
        self.assertEqual(status, 400)
        for bad in ({"op": "drop"}, {"op": "find", "form": "nope"}, {"op": "find", "form": "blog-posts", "where": {"x__regex": "."}},
                    {"op": "find", "form": "blog-posts", "where": {f"title__{i}": 1 for i in range(11)}}, ["list"]):
            self.assertEqual(self.api(bad)[0], 400, bad)
        self.assertEqual(self.api(None, raw="{not json")[0], 400)

    def test_writes_are_validated_kept_in_history_and_undoable(self):
        status, d = self.api({"op": "create", "form": "blog-posts", "values": {"title": "From a screen", "slug": "from-screen"}})
        self.assertEqual(status, 200, d)
        new = d["result"]["id"]
        status, d = self.api({"op": "create", "form": "blog-posts", "values": {"slug": "no-title"}})
        self.assertEqual(status, 400)
        self.assertIn("Not saved", d["error"])
        status, d = self.api({"op": "update", "form": "blog-posts", "id": new, "values": {"views": "lots"}})
        self.assertEqual(status, 400)
        self.assertEqual(self.api({"op": "update", "form": "blog-posts", "id": new, "values": {"views": 7}})[0], 200)
        status, d = self.api({"op": "delete", "form": "blog-posts", "ids": [new]})
        self.assertEqual((status, d["result"]), (200, 1))
        with schema_context(SCHEMA):
            logs = list(self.models().ChangeLog.objects.filter(model="entry", object_id=new).order_by("id"))
        self.assertEqual([l.action for l in logs], ["create", "update", "delete"])
        self.assertTrue(all(l.actor == "owner@acme.test" for l in logs))

    def test_deletes_are_capped_per_call(self):
        status, d = self.api({"op": "delete", "form": "blog-posts", "ids": list(range(1, 12))})
        self.assertEqual(status, 400)
        self.assertIn("At most 10", d["error"])
        with schema_context(SCHEMA):
            self.assertEqual(self.models().FormEntry.objects.count(), 4)

    def test_per_person_limits_hold_however_the_code_asks(self):
        from apps.sitebuilder import adminapi

        with mock.patch.dict(adminapi.LIMITS, {"read": (5, 100, None), "write": (2, 100, 3), "delete": (1, 100, 5)}):
            codes = [self.api({"op": "count", "form": "blog-posts"})[0] for _ in range(7)]
            self.assertEqual(codes, [200] * 5 + [429] * 2)
            # failed calls count too (a broken loop is stopped as well)
            codes = [self.api({"op": "create", "form": "blog-posts", "values": {}})[0] for _ in range(3)]
            self.assertEqual(codes, [400, 400, 429])
            status, d = self.api({"op": "delete", "form": "blog-posts", "ids": [1, 2]})
            self.assertEqual(status, 429)
            self.assertIn("a minute per person", d["error"])

    def test_big_bodies_and_csrf_are_refused(self):
        status, d = self.api(None, raw=json.dumps({"op": "create", "form": "blog-posts", "values": {"title": "x" * 70_000}}))
        self.assertEqual(status, 413)
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.client.cookies  # same session, but no CSRF token: what another website could do
        self.assertEqual(self.api({"op": "forms"}, client=strict)[0], 403)

    def test_a_slow_query_is_stopped(self):
        from django.db.utils import OperationalError

        with mock.patch("apps.sitebuilder.adminapi.run_op", side_effect=OperationalError("canceling statement due to statement timeout")):
            status, d = self.api({"op": "count", "form": "blog-posts"})
        self.assertEqual(status, 504)
        self.assertIn("too long", d["error"])

    def test_signed_in_algorithm_runs_are_limited_per_person(self):
        from apps.sitebuilder import views_public

        m = self.models()
        with schema_context(SCHEMA):
            m.Algorithm.objects.create(name="Echo", slug="echo", code="result = 1", login_required=True)
        with mock.patch("apps.sitebuilder.algorithms.execute", return_value={"ok": True, "result": 1}), \
                mock.patch.object(views_public, "RUN_USER_LIMIT", 2):
            codes = [self.site("get", "/run/echo/").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class AiPromptTests(AdminBuilderBase):
    def prompt(self, url):
        return self.site("get", url).context["ai_prompt"]

    def test_pages_components_and_home_have_prompts_with_limits_and_this_sites_data(self):
        self.make_page()
        for url in ("/admin/dashboard-builder/pages/new/", "/admin/dashboard-builder/components/new/"):
            text = self.prompt(url)
            for part in ("admin.find(", "admin.create(", "admin.delete(", "at most 100 entries", "300 reads",
                         "<x-for", "<x-if", "<x-page></x-page>", "{{ data", "sealed", "Never load \"everything\"",
                         "while(true)", '"blog-posts"', "author_email", "/board", "```html"):
                self.assertIn(part, text, url)
        home = self.prompt("/admin/dashboard/design/")
        for part in ('"type": "stat"', '"type": "html"', "never poll faster", "```json"):
            self.assertIn(part, home)
        self.assertContains(self.site("get", "/admin/dashboard/design/"), "data-ai-card")


class ShipmentDashboardTests(AdminBuilderBase):
    """The courier dashboard (install_shipment_dashboard): adds only what is missing, then works."""

    def install(self, *args):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("install_shipment_dashboard", SCHEMA, *args, stdout=out)
        return out.getvalue()

    def test_installs_only_missing_parts_and_shows_pages(self):
        self.make_page(path="/", title="Mine", html="<p>keep me</p>")
        self.assertIn("form shipments", self.install("--switch-on"))
        m = self.models()
        with schema_context(SCHEMA):
            f = m.SiteForm.objects.get(slug="shipments")
            self.assertFalse(f.accept_submissions)  # never a public form
            self.assertFalse(f.public_entries)
            self.assertEqual(m.DashPage.objects.get(path="/").html, "<p>keep me</p>")
            self.assertTrue(m.Algorithm.objects.get(slug="create-shipment").login_required)
        self.assertIn("nothing (all there)", self.install())
        for path in ("/shipments", "/shipments/new", "/shipments/view?id=1", "/shipments/label?id=1", "/data",
                     "/data?form=blog-posts", "/data/entry?form=blog-posts&id=1"):
            doc = self.doc("/admin/d" + path)
            self.assertNotIn('<div role="alert" style=', doc, path)  # the engine's notes about mistakes
            self.assertNotIn("{{", doc.split("<body")[1], path)
        self.assertIn("data-barcode", self.doc("/admin/d/shipments/label?id=1"))

    def test_refuses_a_different_shipments_form(self):
        from django.core.management.base import CommandError

        m = self.models()
        with schema_context(SCHEMA):
            m.SiteForm.objects.create(name="Shipments", slug="shipments", fields=[{"key": "tracking", "label": "Tracking", "type": "text"}])
        with self.assertRaises(CommandError):
            self.install()
        with schema_context(SCHEMA):
            self.assertFalse(m.DashPage.objects.filter(path="/shipments").exists())

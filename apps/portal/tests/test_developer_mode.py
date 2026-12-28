"""Developer mode (the superadmin decides when a site's people may design), private files
(admin.upload), and the full shipment form whose dropdowns come from list forms."""
import re
import struct
import zlib
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from django_tenants.utils import schema_context

from apps.tenants.models import Tenant

from .test_admin_builder import AdminBuilderBase
from .test_algorithms import SCHEMA, needs_sandbox
from .test_sites import STRONG, URLS, public_tenant


def png(w=4, h=3):
    raw = b"".join(b"\x00" + b"\xcc\x22\x22" * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class DeveloperModeTests(AdminBuilderBase):
    DESIGN = ["/admin/pages/", "/admin/components/", "/admin/dashboard-builder/", "/admin/dashboard-builder/pages/",
              "/admin/forms/new/", "/admin/algorithms/", "/admin/seo/"]

    def set_mode(self, on, until=None):
        Tenant.objects.filter(schema_name=SCHEMA).update(developer_mode=on, developer_until=until)

    def test_sites_start_with_it_on(self):
        self.assertTrue(Tenant.objects.get(schema_name=SCHEMA).developer_on)
        for url in self.DESIGN:
            self.assertEqual(self.site("get", url).status_code, 200, url)
        self.assertIn("website builder", self.page("/admin/").lower())

    def test_off_blocks_every_design_screen_and_hides_its_links(self):
        self.set_mode(False)
        for url in self.DESIGN:
            r = self.site("get", url)
            self.assertEqual(r.status_code, 403, url)
            self.assertIn("Developer mode is off", r.content.decode(), url)
        # saving is refused too, not only the screens
        self.assertEqual(self.site("post", "/admin/dashboard-builder/pages/new/", {"title": "x", "path": "/x"}).status_code, 403)
        self.assertEqual(self.make_form().status_code, 403)
        home = re.sub(r"<!--.*?-->", "", self.page("/admin/"), flags=re.S)
        for text in ("website builder", "dashboard builder", "design dashboard"):
            self.assertNotIn(text, home.lower())
        for href in ('href="/admin/pages/"', 'href="/admin/dashboard-builder/', 'href="/admin/algorithms/"', 'href="/admin/seo/"'):
            self.assertNotIn(href, home)
        forms = self.page("/admin/forms/")
        self.assertNotIn("New form", forms)
        self.assertNotIn("Edit form", forms)
        # using the site still works: data, entries, history, files
        for url in ("/admin/", "/admin/data/", "/admin/forms/", "/admin/history/", "/admin/files/"):
            self.assertEqual(self.site("get", url).status_code, 200, url)
        status, body = self.api({"op": "find", "form": "blog-posts", "limit": 2})
        self.assertEqual((status, len(body["result"])), (200, 2))

    def test_off_hides_the_builder_from_the_own_dashboard(self):
        self.make_page(path="/", html='<x-if test="links.dashboard_builder"><a id="b" href="{{ links.dashboard_builder }}">B</a></x-if>ok')
        self.assertIn('id="b"', self.doc("/admin/d/"))
        self.set_mode(False)
        doc = self.doc("/admin/d/")
        self.assertIn("ok", doc)
        self.assertNotIn('id="b"', doc)
        host = self.page("/admin/d/")
        self.assertNotIn("Edit this page", host)
        self.assertNotIn("dashboard builder", host.lower())

    def test_off_with_its_own_dashboard_shows_only_that_dashboard(self):
        self.make_page(path="/", html="<p>own home</p>")
        with schema_context(SCHEMA):
            cfg = self.models().SiteSettings.load()
            cfg.own_dashboard = True
            cfg.save()
            form_id = self.models().SiteForm.objects.get(slug="blog-posts").pk
        self.set_mode(False)
        for url in ("/admin/data/", "/admin/forms/", "/admin/history/", "/admin/files/"):
            r = self.site("get", url)
            self.assertEqual((r.status_code, r.get("Location")), (302, "/admin/"), url)
        host = self.page("/admin/?safe=1")  # safe mode (the built-in admin) can't be switched on
        self.assertIn("data-dash-frame", host)
        self.assertNotIn("data-builder-pill", host)
        self.assertNotIn("Built-in admin", host)
        self.assertEqual(self.site("post", "/admin/dashboard-builder/safe-mode/", {"on": "1"}).status_code, 403)
        for url in (f"/admin/forms/{form_id}/entries/", f"/admin/forms/{form_id}/entries/new/"):  # entries too
            self.assertEqual(self.site("get", url).get("Location"), "/admin/", url)
        status, body = self.api({"op": "find", "form": "blog-posts", "limit": 1})  # the dashboard's own pages still read data
        self.assertEqual((status, len(body["result"])), (200, 1))
        self.set_mode(True)
        self.assertIn("data-builder-pill", self.page("/admin/"))

    def test_until_switches_itself_off(self):
        self.set_mode(True, timezone.now() + timedelta(hours=1))
        self.assertEqual(self.site("get", "/admin/pages/").status_code, 200)
        self.set_mode(True, timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.site("get", "/admin/pages/").status_code, 403)

    def test_off_undoes_entry_changes_but_never_design(self):
        m = self.models()
        with schema_context(SCHEMA):
            design = m.ChangeLog.objects.create(model="form", object_id=1, action="update", label="Blog posts", actor="x@example.test")
        self.set_mode(False)
        r = self.site("post", f"/admin/history/{design.pk}/undo/", {})
        self.assertEqual(r.status_code, 302)
        msgs = [str(x) for x in r.wsgi_request._messages]
        self.assertTrue(any("only changes to entries" in x for x in msgs), msgs)


@URLS
class PortalDeveloperModeTests(TransactionTestCase):
    def setUp(self):
        connection.set_schema_to_public()
        public_tenant()
        self.tenant = Tenant.objects.create(schema_name="dev_mode_t", name="Dev Mode Site")
        self.boss = get_user_model().objects.create_superuser("boss@example.test", STRONG)
        self.client.force_login(self.boss)

    def tearDown(self):
        connection.set_schema_to_public()
        for t in Tenant.objects.exclude(schema_name="public"):
            t.delete(force_drop=True)
        connection.set_schema_to_public()

    def post(self, **data):
        return self.client.post(reverse("portal:site_developer_mode", args=[self.tenant.pk]), data)

    def test_superadmin_switches_it(self):
        url = reverse("portal:site_detail", args=[self.tenant.pk])
        self.assertContains(self.client.get(url), "Developer mode")
        self.assertRedirects(self.post(mode="off"), url, fetch_redirect_response=False)
        self.tenant.refresh_from_db()
        self.assertFalse(self.tenant.developer_on)
        later = timezone.localtime() + timedelta(days=2)
        self.post(mode="until", until=later.strftime("%Y-%m-%dT%H:%M"))
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.developer_on)
        self.assertIsNotNone(self.tenant.developer_until)
        self.post(mode="until", until="2020-01-01T10:00")  # in the past: refused, nothing changes
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.developer_until > timezone.now())
        self.post(mode="on")
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.developer_on)
        self.assertIsNone(self.tenant.developer_until)

    def test_only_superadmins_and_only_post(self):
        self.assertEqual(self.client.get(reverse("portal:site_developer_mode", args=[self.tenant.pk])).status_code, 405)
        other = Client()
        r = other.post(reverse("portal:site_developer_mode", args=[self.tenant.pk]), {"mode": "off"})
        self.assertIn(r.status_code, (302, 403))
        self.tenant.refresh_from_db()
        self.assertTrue(self.tenant.developer_mode)


class PrivateFileTests(AdminBuilderBase):
    def upload(self, content, name="id.png", client=None):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client = client or self.client
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            r = client.post("/admin/api/upload/", {"file": SimpleUploadedFile(name, content, "image/png")}, HTTP_HOST=self.HOST)
        return r.status_code, r.json() if r.headers.get("Content-Type", "").startswith("application/json") else None

    def get(self, url, client=None):
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            return (client or self.client).get(url, HTTP_HOST=self.HOST)

    def tearDown(self):
        with schema_context(SCHEMA):
            for f in self.models().PrivateFile.objects.all():
                f.file.delete(save=False)
        super().tearDown()

    def test_upload_then_only_the_team_can_open_it(self):
        status, body = self.upload(png(), "passport front.png")
        self.assertEqual(status, 200, body)
        url = body["result"]["url"]
        self.assertRegex(url, r"^/admin/private/[0-9a-f]{32}/$")
        r = self.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertIn("no-store", r["Cache-Control"])
        self.assertIn("sandbox", r["Content-Security-Policy"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertIn(self.get(url, Client()).status_code, (302, 403))  # signed out
        self.assertEqual(self.get("/admin/private/" + "0" * 32 + "/").status_code, 404)

    def test_only_real_photos_and_pdfs_and_not_too_big(self):
        self.assertEqual(self.upload(b"<script>alert(1)</script>", "x.png")[0], 400)  # the content decides, not the name
        self.assertEqual(self.upload(png() + b"\0" * (5 * 1024 * 1024), "big.png")[0], 413)
        self.assertIn(self.upload(png(), client=Client())[0], (302, 403))


class FullShipmentFormTests(AdminBuilderBase):
    def install(self):
        from django.core.management import call_command

        call_command("install_shipment_dashboard", SCHEMA, "--switch-on", verbosity=0)

    def test_every_dropdown_comes_from_a_list_form(self):
        from apps.tenants.shipment_kit import COUNTRIES, FIELDS

        self.install()
        m = self.models()
        with schema_context(SCHEMA):
            ship = m.SiteForm.objects.get(slug="shipments")
            self.assertEqual(len(ship.fields), len(FIELDS))  # the whole air waybill, not cut at a limit
            self.assertFalse([f["key"] for f in ship.fields if f["type"] == "select" and f["key"] != "status"])
            lists = m.SiteForm.objects.get(slug="shipment-lists")
            kinds = set(lists.entries.values_list("data__kind", flat=True))
            self.assertTrue({"Company", "Hub", "Service", "Currency", "Incoterm", "Dividing factor"} <= kinds)
            self.assertEqual(m.SiteForm.objects.get(slug="countries").entries.count(), len(COUNTRIES))
            self.assertFalse(lists.accept_submissions or lists.public_entries)
            for path in ("/shipments", "/shipments/new"):  # no algorithm before these pages show: they open at once
                self.assertIsNone(m.DashPage.objects.get(path=path).algorithm, path)
        doc = self.doc("/admin/d/shipments/new")
        self.assertIn('data-list="currency"', doc)
        self.assertNotIn("<option>USD</option>", doc)  # filled from the lists, not typed into the page
        self.assertNotIn(".focus()", doc.split("addBox(false)")[1].split("\n")[0])  # opens at the top

    @needs_sandbox
    def test_the_create_algorithm_checks_values_against_the_lists(self):
        from apps.sitebuilder import algorithms as A

        self.install()
        m = self.models()
        body = {"company": "Acme Bakery", "billing_company": "Acme Bakery", "hub": "Kathmandu Hub", "service": "Air cargo",
                "currency": "USD", "content": "Tea", "shipment_value": "10",
                "shipper_name": "A", "shipper_company": "B", "shipper_address": "C", "shipper_country": "Nepal",
                "shipper_city": "K", "shipper_phone": "9800000000", "receiver_name": "D", "receiver_address": "E",
                "receiver_country": "Canada", "receiver_city": "T", "receiver_phone": "4165550100",
                "boxes": [{"l": 40, "b": 30, "h": 20, "actual": 3.2}]}

        def run(**change):
            with schema_context(SCHEMA):
                a = m.Algorithm.objects.get(slug="create-shipment")
                r = A.execute(a.slug, a.code, {"method": "POST", "query": {}, "body": {**body, **change}, "user": "owner@acme.test",
                                                "logged_in": True, "path": "/", "test": True}, "owner@acme.test", dry_run=True)
            return r.get("result") if r.get("ok") else r.get("error")

        self.assertEqual(run()["awb_no"], "1000001")
        self.assertIn("not in Shipment lists", run(currency="XYZ"))
        self.assertIn("not in Countries", run(receiver_country="Atlantis"))
        self.assertIn("Dividing factor", run(divisor=4321))
        self.assertIn("not valid", run(shipper_doc_front="nope"))
        self.assertEqual(run(custom_awb=True, awb_no="nyc-9")["awb_no"], "NYC-9")

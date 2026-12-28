from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django_tenants.utils import schema_context

from apps.billing.models import Plan, PlanItem, Subscription
from apps.billing.utils import add_months
from apps.tenants import services
from apps.tenants.forms import DomainFormSet, SiteForm
from apps.tenants.models import Domain, Tenant

URLS = override_settings(ROOT_URLCONF="config.urls.public", PORTAL_OTP_TO_CONSOLE=False)
STRONG = "Very-Strong-Passw0rd!"


def make_plan(**kw):
    defaults = dict(name="Business", price=Decimal("1000.00"), renewal_price=Decimal("400.00"), duration_value=1, duration_unit="month")
    defaults.update(kw)
    return Plan.objects.create(**defaults)


def public_tenant():
    t, _ = Tenant.objects.get_or_create(schema_name="public", defaults={"name": "Platform"})
    Domain.objects.get_or_create(domain="testserver", defaults={"tenant": t, "is_primary": True})
    return t


class PricingTests(TestCase):
    def test_percent_and_fixed_discount(self):
        p = Plan(price=Decimal("1000"), discount_type="percent", discount_value=Decimal("15"))
        self.assertEqual(p.final_price, Decimal("850.00"))
        p = Plan(price=Decimal("1000"), discount_type="fixed", discount_value=Decimal("250"))
        self.assertEqual(p.final_price, Decimal("750"))
        p = Plan(price=Decimal("1000"), discount_type="none", discount_value=Decimal("250"))
        self.assertEqual(p.final_price, Decimal("1000"))

    def test_month_math_clamps_to_month_end(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 11, 15), 3), date(2027, 2, 15))
        self.assertEqual(Plan(duration_value=1, duration_unit="year").end_date(date(2028, 2, 29)), date(2029, 2, 28))

    def test_first_year_then_monthly_maintenance(self):
        p = Plan(name="Biz", price=Decimal("20000"), renewal_price=Decimal("1000"), duration_value=1, duration_unit="year",
                 renewal_duration_value=1, renewal_duration_unit="month")
        self.assertEqual(p.end_date(date(2027, 1, 10)), date(2028, 1, 10))
        self.assertEqual(p.end_date(date(2027, 1, 10), renewal=True), date(2027, 2, 10))
        self.assertEqual((p.per_label, p.renewal_per_label), ("year", "month"))

    def test_plan_without_maintenance_repeats_first_term(self):
        p = Plan(name="Hosting", price=Decimal("1500"), renewal_price=Decimal("999"), has_maintenance=False,
                 duration_value=1, duration_unit="month", renewal_duration_value=1, renewal_duration_unit="year")
        self.assertEqual(p.recurring_price, Decimal("1500"))
        self.assertEqual(p.end_date(date(2027, 1, 10), renewal=True), date(2027, 2, 10))
        self.assertEqual(p.renewal_per_label, "month")


@URLS
class FormValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.public = public_tenant()

    def test_reserved_and_bad_subdomains(self):
        for bad in ["www", "admin", "1abc", "ab", "Has_Underscore", "trailing-", "dou--ble"]:
            form = SiteForm({"name": "X", "subdomain": bad})
            self.assertFalse(form.is_valid(), bad)

    def test_custom_domain_rules(self):
        Domain.objects.create(domain="taken.com", tenant=self.public, kind="custom")
        data = {"domains-TOTAL_FORMS": "4", "domains-INITIAL_FORMS": "0",
                "domains-0-domain": "https://Shop.Example.com/path", "domains-1-domain": "shop.example.com",
                "domains-2-domain": "taken.com", "domains-3-domain": "x.localhost"}
        fs = DomainFormSet(data, prefix="domains")
        self.assertFalse(fs.is_valid())
        self.assertEqual(fs.forms[0].cleaned_data["domain"], "shop.example.com")  # normalised
        self.assertIn("Listed twice.", fs.forms[1].errors["domain"])
        self.assertIn("Already connected to another site.", fs.forms[2].errors["domain"])
        self.assertIn("subdomain field", fs.forms[3].errors["domain"][0])


@URLS
class SiteLifecycleTests(TransactionTestCase):
    """Real schemas get created here, so this can't run inside one transaction."""

    def setUp(self):
        connection.set_schema_to_public()
        self.public = public_tenant()
        self.admin = get_user_model().objects.create_superuser("boss@example.com", STRONG)
        self.client.force_login(self.admin)
        self.plan = make_plan(discount_type="percent", discount_value=Decimal("10"))
        PlanItem.objects.create(plan=self.plan, text="10 pages")
        self.tenants = []

    def tearDown(self):
        # Requests leave the connection on the site's schema; the DB flush
        # between tests must run against public.
        connection.set_schema_to_public()
        for t in Tenant.objects.exclude(schema_name="public"):
            t.delete(force_drop=True)
        connection.set_schema_to_public()

    def payload(self, **over):
        data = {
            "site-name": "Acme Bakery", "site-subdomain": "acme-bakery",
            "domains-TOTAL_FORMS": "2", "domains-INITIAL_FORMS": "0", "domains-MIN_NUM_FORMS": "0", "domains-MAX_NUM_FORMS": "20",
            "domains-0-domain": "acmebakery.com", "domains-1-domain": "www.acmebakery.com",
            "client-name": "Acme Pvt Ltd", "client-email": "acc@acme.test", "client-phone": "", "client-address": "", "client-notes": "",
            "contacts-TOTAL_FORMS": "2", "contacts-INITIAL_FORMS": "0", "contacts-MIN_NUM_FORMS": "1", "contacts-MAX_NUM_FORMS": "20",
            "contacts-0-name": "Sita Sharma", "contacts-0-phone": "9800000000", "contacts-0-position": "Owner",
            "contacts-1-name": "Ram K", "contacts-1-phone": "9811111111", "contacts-1-position": "Marketing",
            "plan-plan": str(self.plan.pk), "plan-starts_on": timezone.localdate().isoformat(),
            "owner-email": "Owner@Acme.test", "owner-full_name": "Sita", "owner-password": STRONG,
        }
        data.update(over)
        return data

    def test_create_site_in_one_form(self):
        resp = self.client.post(reverse("portal:site_create"), self.payload())
        tenant = Tenant.objects.get(schema_name="acme_bakery")
        self.assertRedirects(resp, reverse("portal:site_detail", args=[tenant.pk]))
        self.assertEqual(tenant.subdomain.domain, "acme-bakery.localhost")
        self.assertEqual([d.domain for d in tenant.custom_domains], ["acmebakery.com", "www.acmebakery.com"])
        self.assertEqual([c.name for c in tenant.client.contacts.all()], ["Sita Sharma", "Ram K"])
        sub = tenant.current_subscription
        self.assertEqual((sub.kind, sub.final_price), ("initial", Decimal("900.00")))  # first-term minus 10%
        self.assertEqual(tenant.expires_on, self.plan.end_date(timezone.localdate()))
        with schema_context("acme_bakery"):
            owner = get_user_model().objects.get()
            self.assertEqual(owner.email, "owner@acme.test")
            self.assertTrue(owner.check_password(STRONG))
        # every page renders
        for name in ["site_detail", "site_edit"]:
            self.assertEqual(self.client.get(reverse(f"portal:{name}", args=[tenant.pk])).status_code, 200)
        for name in ["dashboard", "site_list", "site_create", "plan_list", "plan_create", "security"]:
            self.assertEqual(self.client.get(reverse(f"portal:{name}")).status_code, 200, name)

    def test_invalid_form_creates_nothing(self):
        resp = self.client.post(reverse("portal:site_create"), self.payload(**{"owner-password": "short"}))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Tenant.objects.filter(schema_name="acme_bakery").exists())

    def test_change_plan_cancels_old_and_issues_new(self):
        self.client.post(reverse("portal:site_create"), self.payload())
        tenant = Tenant.objects.get(schema_name="acme_bakery")
        old = tenant.current_subscription
        pro = make_plan(name="Pro", price=Decimal("3000"), duration_value=1, duration_unit="year")
        resp = self.client.post(reverse("portal:site_change_plan", args=[tenant.pk]), {
            "change-plan": pro.pk, "change-starts_on": timezone.localdate().isoformat(), "change-reason": "Upgrade",
            "change-charge": "renewal",
        })
        self.assertRedirects(resp, reverse("portal:site_detail", args=[tenant.pk]))
        old.refresh_from_db(); tenant.refresh_from_db()
        self.assertIsNotNone(old.cancelled_at)
        self.assertEqual(old.cancel_reason, "Upgrade")
        self.assertEqual(old.final_price, Decimal("900.00"))  # untouched
        self.assertEqual(tenant.plan, pro)
        self.assertEqual(tenant.current_subscription.plan_name, "Pro")
        self.assertEqual(tenant.current_subscription.final_price, Decimal("400.00"))  # Pro's renewal price
        self.assertEqual(Subscription.objects.filter(tenant=tenant).count(), 2)

    def test_expired_and_suspended_sites_stop_serving_on_all_domains(self):
        self.client.post(reverse("portal:site_create"), self.payload())
        tenant = Tenant.objects.get(schema_name="acme_bakery")
        for host in ["acme-bakery.localhost", "acmebakery.com"]:
            with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
                resp = self.client.get("/", HTTP_HOST=host)
                self.assertContains(resp, "Launching soon")  # new sites start on the default landing page
                self.assertContains(resp, "Acme Bakery")
        Tenant.objects.filter(pk=tenant.pk).update(expires_on=timezone.localdate())
        for host in ["acme-bakery.localhost", "acmebakery.com", "www.acmebakery.com"]:
            with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
                resp = self.client.get("/", HTTP_HOST=host)
                self.assertContains(resp, "temporarily unavailable", status_code=503)
        # renew brings it back, at the maintenance price
        connection.set_schema_to_public()
        self.client.force_login(self.admin)  # the test client shares one cookie jar across hosts
        self.client.post(reverse("portal:site_renew", args=[tenant.pk]))
        renewal = Subscription.objects.filter(tenant=tenant).order_by("-id").first()
        self.assertEqual((renewal.kind, renewal.final_price), ("renewal", Decimal("400.00")))
        self.assertEqual(renewal.ends_on, self.plan.end_date(renewal.starts_on, renewal=True))
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            self.assertEqual(self.client.get("/", HTTP_HOST="acmebakery.com").status_code, 200)
        services.set_suspended(Tenant.objects.get(pk=tenant.pk), True)
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            self.assertEqual(self.client.get("/", HTTP_HOST="acmebakery.com").status_code, 503)

    def test_edit_site_details_and_contacts(self):
        self.client.post(reverse("portal:site_create"), self.payload())
        tenant = Tenant.objects.get(schema_name="acme_bakery")
        data = {k: v for k, v in self.payload().items() if not k.startswith(("plan-", "owner-"))}
        data.update({"site-name": "Acme Cakes", "domains-TOTAL_FORMS": "1", "domains-0-domain": "acmecakes.com",
                     "contacts-TOTAL_FORMS": "2", "contacts-1-DELETE": "on"})
        resp = self.client.post(reverse("portal:site_edit", args=[tenant.pk]), data)
        self.assertRedirects(resp, reverse("portal:site_detail", args=[tenant.pk]))
        tenant.refresh_from_db()
        self.assertEqual(tenant.name, "Acme Cakes")
        self.assertEqual([d.domain for d in tenant.custom_domains], ["acmecakes.com"])
        self.assertEqual([c.name for c in tenant.client.contacts.all()], ["Sita Sharma"])

    def test_plan_with_subscriptions_cannot_be_deleted(self):
        self.client.post(reverse("portal:site_create"), self.payload())
        self.client.post(reverse("portal:plan_delete", args=[self.plan.pk]))
        self.assertTrue(Plan.objects.filter(pk=self.plan.pk).exists())


@URLS
class PlanFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        public_tenant()
        cls.admin = get_user_model().objects.create_superuser("boss@example.com", STRONG)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_create_plan_with_items(self):
        resp = self.client.post(reverse("portal:plan_create"), {
            "name": "Starter", "description": "For small shops", "price": "500", "renewal_price": "200", "discount_type": "fixed",
            "discount_value": "100", "duration_value": "3", "duration_unit": "month", "is_active": "on", "has_maintenance": "on",
            "renewal_duration_value": "1", "renewal_duration_unit": "month",
            "items-TOTAL_FORMS": "3", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "50",
            "items-0-text": "5 pages", "items-1-text": "SSL", "items-2-text": "Removed", "items-2-DELETE": "on",
        })
        self.assertRedirects(resp, reverse("portal:plan_list"))
        plan = Plan.objects.get(name="Starter")
        self.assertEqual(plan.final_price, Decimal("400"))
        self.assertEqual([i.text for i in plan.items.all()], ["5 pages", "SSL"])
        self.assertEqual(plan.duration_label, "3 months")

    def test_discount_cannot_exceed_price(self):
        resp = self.client.post(reverse("portal:plan_create"), {
            "name": "Bad", "price": "100", "renewal_price": "50", "discount_type": "fixed", "discount_value": "200",
            "duration_value": "1", "duration_unit": "month", "renewal_duration_value": "1", "renewal_duration_unit": "year",
            "items-TOTAL_FORMS": "0", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "50",
        })
        self.assertContains(resp, "can&#x27;t be more than the price")
        self.assertFalse(Plan.objects.filter(name="Bad").exists())


@URLS
class SiteAdminTests(TransactionTestCase):
    """The client's own dashboard on their domain: /admin/."""

    HOST = "acme-bakery.localhost"

    def setUp(self):
        connection.set_schema_to_public()
        public_tenant()
        self.plan = make_plan()
        self.tenant = services.create_tenant(
            site={"name": "Acme Bakery", "subdomain": "acme-bakery"},
            client={"name": "Acme", "email": "a@acme.test", "phone": "", "address": "", "notes": ""},
            contacts=[{"name": "Sita", "phone": "98", "position": ""}], custom_domains=[],
            plan=self.plan, starts_on=timezone.localdate(),
            owner={"email": "owner@acme.test", "password": STRONG, "full_name": "Sita"},
        )
        connection.set_schema_to_public()

    def tearDown(self):
        connection.set_schema_to_public()
        for t in Tenant.objects.exclude(schema_name="public"):
            t.delete(force_drop=True)
        connection.set_schema_to_public()

    def site(self, method, path, data=None):
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            fn = getattr(self.client, method)
            return fn(path, data or {}, HTTP_HOST=self.HOST, REMOTE_ADDR="10.1.1.1")

    def test_owner_signs_in_and_sees_dashboard(self):
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)
        self.assertContains(self.site("get", "/admin/login/"), "Sign in to your site")
        resp = self.site("post", "/admin/login/", {"email": "OWNER@acme.test", "password": STRONG})
        self.assertRedirects(resp, "/admin/", fetch_redirect_response=False)
        resp = self.site("get", "/admin/")
        self.assertContains(resp, "Welcome back, Sita")
        self.assertContains(resp, "Online")
        self.assertContains(resp, "acme-bakery.localhost")
        # sign out
        self.site("post", "/admin/logout/")
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)

    def test_wrong_password_and_account_lock(self):
        self.assertContains(self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": "nope"}),
                            "Invalid email or password.", status_code=401)
        for _ in range(4):
            self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": "nope"})
        resp = self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": STRONG})
        self.assertContains(resp, "Too many failed attempts", status_code=429)

    def test_platform_session_does_not_open_site_admin(self):
        admin = get_user_model().objects.create_superuser("boss@example.com", STRONG)
        self.client.force_login(admin)  # session lives in the public schema
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)

    def test_change_password(self):
        self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": STRONG})
        new = "Another-Strong-Pass-42"
        resp = self.site("post", "/admin/account/password/",
                         {"old_password": STRONG, "new_password1": new, "new_password2": new})
        self.assertRedirects(resp, "/admin/account/password/", fetch_redirect_response=False)
        with schema_context("acme_bakery"):
            self.assertTrue(get_user_model().objects.get().check_password(new))

    def test_offline_site_still_lets_owner_sign_in(self):
        Tenant.objects.filter(pk=self.tenant.pk).update(expires_on=timezone.localdate())
        self.assertEqual(self.site("get", "/").status_code, 503)
        self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": STRONG})
        resp = self.site("get", "/admin/")
        self.assertContains(resp, "Your website is offline.")


class WebsiteBuilderTests(SiteAdminTests):
    """Pages, components and files in the site admin, and how visitors see them."""

    def login(self):
        self.site("post", "/admin/login/", {"email": "owner@acme.test", "password": STRONG})

    def go_live(self):
        self.site("post", "/admin/pages/live/", {"live": "home"})

    def pages(self):
        from apps.sitebuilder.models import Page

        return Page

    def test_home_or_coming_soon_is_live_never_both(self):
        Page = self.pages()
        with schema_context("acme_bakery"):
            home = Page.objects.get(role="home")
            self.assertTrue(Page.objects.filter(role="coming_soon", path="").exists())
        # new site: visitors see Coming soon everywhere
        self.assertContains(self.site("get", "/"), "Launching soon")
        self.assertRedirects(self.site("get", "/anything"), "/", fetch_redirect_response=False)
        self.login()
        self.site("post", f"/admin/pages/{home.pk}/", {
            "title": "Acme Bakery", "description": "", "html": "<h1>Fresh bread daily</h1>",
            "css": "h1{color:red}", "js": "console.log(1)", "_publish": ""})
        # the owner sees the real Home page (with a note); visitors still see Coming soon
        resp = self.site("get", "/")
        self.assertContains(resp, "<h1>Fresh bread daily</h1>")
        self.assertContains(resp, "visitors don")
        self.go_live()
        self.site("post", "/admin/logout/")
        resp = self.site("get", "/")
        self.assertContains(resp, "<h1>Fresh bread daily</h1>")
        self.assertContains(resp, "h1{color:red}")
        self.assertNotContains(resp, "Launching soon")
        # and back
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "coming_soon"})
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/"), "Launching soon")
        # system pages can't be deleted or toggled
        self.login()
        with schema_context("acme_bakery"):
            cs = Page.objects.get(role="coming_soon")
        for pk in (home.pk, cs.pk):
            self.site("post", f"/admin/pages/{pk}/delete/")
            self.site("post", f"/admin/pages/{pk}/toggle/")
        with schema_context("acme_bakery"):
            self.assertEqual(Page.objects.filter(role__in=["home", "coming_soon"], is_published=True).count(), 2)

    def test_publish_toggle_from_pages_list(self):
        Page = self.pages()
        self.login()
        self.go_live()
        self.site("post", "/admin/pages/new/", {"title": "Team", "path": "/team", "html": "<p>team</p>", "css": "", "js": "", "_publish": ""})
        with schema_context("acme_bakery"):
            page = Page.objects.get(path="/team")
        self.assertContains(self.site("get", "/admin/pages/"), 'aria-checked="true"')
        self.site("post", f"/admin/pages/{page.pk}/toggle/")
        with schema_context("acme_bakery"):
            self.assertFalse(Page.objects.get(pk=page.pk).is_published)
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/team").status_code, 404)

    def test_pages_with_components_and_drafts(self):
        self.login()
        self.go_live()
        resp = self.site("post", "/admin/components/new/", {
            "name": "Site header", "slug": "site-header",
            "html": '<header>Menu <x-component name="logo"></x-component></header>', "css": ".hdr{}", "js": "", "_publish": ""})
        self.assertEqual(resp.status_code, 302)
        self.site("post", "/admin/components/new/", {"name": "Logo", "slug": "logo", "html": "<b>ACME</b>", "css": "", "js": "", "_publish": ""})
        resp = self.site("post", "/admin/pages/new/", {
            "title": "About us", "path": "About-Us/", "description": "Who we are", "is_published": "on",
            "html": '<x-component name="site-header"></x-component><p>Since 1990</p><x-component name="missing"></x-component>',
            "css": "", "js": "", "_publish": ""})
        self.assertEqual(resp.status_code, 302)
        resp = self.site("get", "/about-us")
        self.assertContains(resp, "<header>Menu <b>ACME</b></header><p>Since 1990</p>")
        self.assertContains(resp, ".hdr{}")
        self.assertContains(resp, "<title>About us</title>")
        self.assertEqual(self.site("get", "/about-us/").status_code, 301)
        for path, msg in [("/about-us", "Another page already uses"), ("/admin/x", "reserved"), ("/", "Another page already uses")]:
            resp = self.site("post", "/admin/pages/new/", {"title": "X", "path": path, "html": "", "css": "", "js": "", "_publish": ""})
            self.assertContains(resp, msg)
        self.site("post", "/admin/pages/new/", {"title": "Secret", "path": "/secret", "html": "<p>wip</p>", "css": "", "js": ""})
        # a saved-but-never-published page isn't on the site (even for the owner): use Preview
        self.assertEqual(self.site("get", "/secret").status_code, 404)
        with schema_context("acme_bakery"):
            secret = self.pages().objects.get(path="/secret")
        self.assertContains(self.site("get", f"/admin/page/{secret.pk}/preview/"), "&lt;p&gt;wip&lt;/p&gt;")
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/secret").status_code, 404)
        self.assertEqual(self.site("get", "/nope").status_code, 404)
        self.assertEqual(self.site("get", "/about-us").status_code, 200)

    def test_component_cannot_include_itself(self):
        self.login()
        self.site("post", "/admin/components/new/", {"name": "Loop", "slug": "loop", "html": 'a<x-component name="loop"></x-component>', "css": "", "js": "", "_publish": ""})
        self.site("post", "/admin/pages/new/", {"title": "L", "path": "/l", "is_published": "on", "html": '<x-component name="loop"></x-component>', "css": "", "js": "", "_publish": ""})
        self.assertContains(self.site("get", "/l"), "includes itself")

    def test_code_cannot_break_out_or_run_server_side(self):
        self.login()
        self.site("post", "/admin/pages/new/", {"title": "T", "path": "/t", "is_published": "on",
                                                "html": "{{ request.user.email }} {% now 'Y' %}",
                                                "css": "</style><script>alert(1)</script>", "js": "x='</script>'", "_publish": ""})
        resp = self.site("get", "/t")
        self.assertContains(resp, "{{ request.user.email }} {% now 'Y' %}")  # not a Django template
        self.assertNotContains(resp, "</style><script>alert(1)")
        self.assertContains(resp, "x='<\\/script>'")

    def test_files_have_names_and_permanent_links(self):
        import shutil, tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.sitebuilder.models import MediaFile

        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        png = lambda n: SimpleUploadedFile(n, b"\x89PNG\r\n\x1a\n" + b"0" * 100, content_type="image/png")
        self.login()
        with self.settings(MEDIA_ROOT=media):
            # one file + a name -> named, linked, and you land on its page
            resp = self.site("post", "/admin/files/", {"files": [png("IMG_0042.png")], "title": "Hero banner"})
            with schema_context("acme_bakery"):
                f = MediaFile.objects.get()
            self.assertEqual((f.title, f.url), ("Hero banner", "/files/hero-banner.png"))
            self.assertRedirects(resp, f"/admin/files/{f.pk}/", fetch_redirect_response=False)
            detail = self.site("get", f"/admin/files/{f.pk}/")
            self.assertContains(detail, '&lt;img src=&quot;/files/hero-banner.png&quot; alt=&quot;Hero banner&quot;&gt;')
            self.assertContains(detail, 'url(&quot;/files/hero-banner.png&quot;)')
            # the link works for visitors, with locked-down headers
            self.site("post", "/admin/logout/")
            resp = self.site("get", "/files/hero-banner.png")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("sandbox", resp["Content-Security-Policy"])
            self.assertEqual(self.site("get", "/files/nope.png").status_code, 404)
            self.assertEqual(self.site("get", "/media/" + f.file.name).status_code, 404)  # storage path isn't public
            self.login()
            # replace keeps the link; rename keeps the link unless the link is edited
            self.site("post", f"/admin/files/{f.pk}/", {"title": "Homepage hero", "slug": "hero-banner", "replace": png("new.png")})
            self.site("post", f"/admin/files/{f.pk}/", {"title": "X", "slug": "hero-banner", "replace": SimpleUploadedFile("a.jpg", b"jpg")})
            with schema_context("acme_bakery"):
                f.refresh_from_db()
            self.assertEqual((f.title, f.url, f.name), ("Homepage hero", "/files/hero-banner.png", "new.png"))
            # several at once + bad type; duplicates get unique links
            self.site("post", "/admin/files/", {"files": [png("hero-banner.png"), SimpleUploadedFile("evil.html", b"<script>")]})
            with schema_context("acme_bakery"):
                self.assertTrue(MediaFile.objects.filter(slug="hero-banner-2").exists())
            self.assertContains(self.site("get", "/admin/files/"), "this file type isn")
            self.assertContains(self.site("get", "/admin/files/?q=homepage"), "Homepage hero")
            self.site("post", f"/admin/files/{f.pk}/delete/")
            with schema_context("acme_bakery"):
                self.assertEqual(MediaFile.objects.count(), 1)

    def test_builder_requires_login(self):
        for url in ["/admin/pages/", "/admin/components/", "/admin/files/", "/admin/pages/new/"]:
            self.assertRedirects(self.site("get", url), "/admin/login/", fetch_redirect_response=False)


class AIPromptTests(SiteAdminTests):
    login = WebsiteBuilderTests.login

    def test_ai_prompt_page_and_editor(self):
        self.login()
        self.site("post", "/admin/components/new/", {"name": "Site header", "slug": "site-header", "html": "<header></header>", "css": "", "js": "", "_publish": ""})
        resp = self.site("get", "/admin/ai-prompt/")
        self.assertContains(resp, "How this website builder works")
        self.assertContains(resp, "&lt;x-component name=&quot;site-header&quot;&gt;")
        self.assertContains(resp, "{{ }}")  # rule text survives formatting
        self.assertContains(resp, "/ ")  # home page is listed
        with schema_context("acme_bakery"):
            from apps.sitebuilder.models import Page

            cs = Page.objects.get(role="coming_soon")
        resp = self.site("get", f"/admin/pages/{cs.pk}/")
        self.assertContains(resp, "ai-prompt-data")
        self.assertContains(resp, "Your task: the Coming soon page")
        self.assertContains(self.site("get", "/admin/components/new/"), "Your task: a component")
        self.site("post", "/admin/logout/")
        self.assertRedirects(self.site("get", "/admin/ai-prompt/"), "/admin/login/", fetch_redirect_response=False)



class DraftPublishTests(SiteAdminTests):
    """Saving never changes the live site; Publish does; History can restore."""

    login = WebsiteBuilderTests.login

    def test_save_draft_preview_publish_restore(self):
        from apps.sitebuilder.models import Component, Page, Revision

        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})
        with schema_context("acme_bakery"):
            home = Page.objects.get(role="home")
        url = f"/admin/pages/{home.pk}/"
        form = {"title": "Acme", "description": "", "css": "", "js": ""}
        self.site("post", url, {**form, "html": "<h1>v1</h1>", "_publish": ""})
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/"), "<h1>v1</h1>")
        self.login()
        # save a broken draft: the live site is untouched
        self.site("post", url, {**form, "html": "<h1>v2 broken", "_continue": ""})
        self.site("post", "/admin/logout/")
        resp = self.site("get", "/")
        self.assertContains(resp, "<h1>v1</h1>")
        self.assertNotContains(resp, "v2 broken")
        self.login()
        self.assertContains(self.site("get", url), "Changes not live")
        self.assertContains(self.site("get", f"/admin/page/{home.pk}/preview/"), "v2 broken")  # owner preview
        # discard goes back to live
        self.site("post", f"/admin/page/{home.pk}/discard/")
        with schema_context("acme_bakery"):
            home.refresh_from_db()
            self.assertEqual(home.draft_html, "<h1>v1</h1>")
        # publish v3, then restore v1 from history and publish it again
        self.site("post", url, {**form, "html": "<h1>v3</h1>", "_publish": ""})
        with schema_context("acme_bakery"):
            v1 = Revision.for_object(home).get(html="<h1>v1</h1>")
        self.site("post", f"/admin/page/{home.pk}/restore/{v1.pk}/")
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/"), "<h1>v3</h1>")  # restore alone doesn't go live
        self.login()
        self.site("post", f"/admin/page/{home.pk}/publish/")
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/"), "<h1>v1</h1>")
        # preview needs login
        self.assertRedirects(self.site("get", f"/admin/page/{home.pk}/preview/"), "/admin/login/", fetch_redirect_response=False)

    def test_component_drafts_dont_leak_to_live_pages(self):
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})
        self.site("post", "/admin/components/new/", {"name": "Banner", "slug": "banner", "html": "<b>sale</b>", "css": "", "js": "", "_publish": ""})
        self.site("post", "/admin/pages/new/", {"title": "Offers", "path": "/offers", "html": '<x-component name="banner"></x-component>', "css": "", "js": "", "_publish": ""})
        from apps.sitebuilder.models import Component

        with schema_context("acme_bakery"):
            banner = Component.objects.get(slug="banner")
        self.site("post", f"/admin/components/{banner.pk}/", {"name": "Banner", "slug": "banner", "html": "<b>NEW</b>", "css": "", "js": "", "_continue": ""})
        self.assertContains(self.site("get", "/offers"), "<b>sale</b>")
        self.assertContains(self.site("get", f"/admin/component/{banner.pk}/preview/"), "&lt;b&gt;NEW&lt;/b&gt;")
        self.site("post", f"/admin/component/{banner.pk}/publish/")
        self.assertContains(self.site("get", "/offers"), "<b>NEW</b>")

    def test_profile_shows_site_details(self):
        self.login()
        resp = self.site("get", "/admin/")
        self.assertContains(resp, "Visit site")
        self.assertContains(resp, "Contact people")
        self.assertContains(resp, "acme-bakery.localhost")


class FormBuilderTests(SiteAdminTests):
    """Form builder: one generic model, private entries, spam guards."""

    login = WebsiteBuilderTests.login
    CONTACT = [
        {"label": "Name", "type": "text", "required": True, "public": True},
        {"label": "Email", "type": "email", "required": True},
        {"label": "Topic", "type": "select", "options": ["Quote", "Support"]},
        {"label": "Message", "type": "textarea", "required": True, "public": True},
    ]

    def make_form(self, **settings_):
        import json

        data = {"name": "Contact us", "slug": "contact-us", "schema": json.dumps(self.CONTACT),
                "submit_label": "Send", "success_message": "Thanks!", "accept_submissions": "on", **settings_}
        return self.site("post", "/admin/forms/new/", {k: v for k, v in data.items() if v is not None})

    def submit(self, data, **headers):
        from unittest import mock

        with mock.patch("apps.sitebuilder.formbuilder.token_ok", return_value=True), \
                self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            return self.client.post("/forms/contact-us/submit", data, HTTP_HOST=self.HOST, REMOTE_ADDR="10.9.9.9",
                                    HTTP_ACCEPT="application/json", **headers)

    def entries(self):
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            return list(FormEntry.objects.all())

    def test_build_place_and_submit(self):
        self.login()
        resp = self.make_form()
        self.assertEqual(resp.status_code, 302)
        with schema_context("acme_bakery"):
            from apps.sitebuilder.models import SiteForm

            f = SiteForm.objects.get(slug="contact-us")
        self.assertEqual([x["key"] for x in f.fields], ["name", "email", "topic", "message"])
        # place it on a page
        self.site("post", "/admin/pages/live/", {"live": "home"})
        self.site("post", "/admin/pages/new/", {"title": "Contact", "path": "/contact", "css": "", "js": "",
                                                "html": '<h1>Hi</h1><x-form name="contact-us"></x-form>', "_publish": ""})
        self.site("post", "/admin/logout/")
        page = self.site("get", "/contact")
        self.assertContains(page, 'action="/forms/contact-us/submit"')
        self.assertContains(page, 'name="hp_website"')
        self.assertContains(page, ".bf-form{")  # default styles included
        # invalid → field errors, nothing stored
        resp = self.submit({"name": "", "email": "nope", "message": "x"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(set(resp.json()["errors"]), {"name", "email"})
        # valid → stored, extra fields dropped, IP hashed
        resp = self.submit({"name": "Sita", "email": "s@x.test", "topic": "Quote", "message": "Hello", "is_admin": "1"},
                           HTTP_ORIGIN="http://acme-bakery.localhost:8000")
        self.assertTrue(resp.json()["ok"])
        [e] = self.entries()
        self.assertEqual(e.data, {"name": "Sita", "email": "s@x.test", "topic": "Quote", "message": "Hello"})
        self.assertNotIn("10.9.9.9", e.ip_hash)
        self.assertEqual(len(e.ip_hash), 64)

    def test_spam_and_abuse_guards(self):
        from apps.sitebuilder import formbuilder

        self.login()
        self.make_form()
        ok = {"name": "A", "email": "a@x.test", "message": "m"}
        # honeypot: looks like success, stores nothing
        self.assertEqual(self.submit({**ok, "hp_website": "spam"}).status_code, 200)
        # another site posting to this form
        self.assertEqual(self.submit(ok, HTTP_ORIGIN="https://evil.example").status_code, 403)
        self.assertEqual(self.entries(), [])
        # rate limit: 5 per 10 minutes per visitor
        for _ in range(5):
            self.assertEqual(self.submit(ok).status_code, 200)
        self.assertEqual(self.submit(ok).status_code, 429)
        self.assertEqual(len(self.entries()), 5)
        # the signed timer: instant or forged tokens are rejected
        self.assertFalse(formbuilder.token_ok(formbuilder.form_token()))
        self.assertFalse(formbuilder.token_ok("forged"))

    def test_entries_are_private_unless_published(self):
        self.login()
        self.make_form()
        self.submit({"name": "Sita", "email": "secret@x.test", "message": "Great bakery"})
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/forms/contact-us/entries.json").status_code, 404)
        self.login()
        with schema_context("acme_bakery"):
            from apps.sitebuilder.models import SiteForm

            f = SiteForm.objects.get()
            f.public_entries = True
            f.save()
        [e] = self.entries()
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/forms/contact-us/entries.json").json()["entries"], [])  # not published yet
        self.login()
        self.site("post", f"/admin/forms/{f.pk}/entries/{e.pk}/publish/")
        self.site("post", "/admin/logout/")
        feed = self.site("get", "/forms/contact-us/entries.json").json()
        self.assertEqual([x["key"] for x in feed["fields"]], ["name", "message"])
        self.assertEqual(feed["entries"][0]["name"], "Sita")
        self.assertNotIn("secret@x.test", str(feed))  # email isn't a public field
        # the admin screens need a login
        for url in [f"/admin/forms/{f.pk}/entries/", f"/admin/forms/{f.pk}/entries/export.csv"]:
            self.assertRedirects(self.site("get", url), "/admin/login/", fetch_redirect_response=False)

    def test_admin_entries_edit_export_and_removed_fields(self):
        import json

        self.login()
        self.make_form()
        with schema_context("acme_bakery"):
            from apps.sitebuilder.models import SiteForm

            f = SiteForm.objects.get()
        resp = self.site("post", f"/admin/forms/{f.pk}/entries/new/", {"name": "=HYPERLINK(1)", "email": "a@x.test", "message": "Hi"})
        self.assertEqual(resp.status_code, 302)
        [e] = self.entries()
        self.assertEqual(e.source, "admin")
        csv_text = self.site("get", f"/admin/forms/{f.pk}/entries/export.csv").content.decode()
        self.assertIn("'=HYPERLINK(1)", csv_text)  # formula injection neutralised
        # remove the Message field: old answers stay, shown as a removed field
        fields = [x for x in f.fields if x["key"] != "message"]
        self.site("post", f"/admin/forms/{f.pk}/", {"name": "Contact us", "slug": "contact-us", "schema": json.dumps(fields),
                                                   "accept_submissions": "on"})
        with schema_context("acme_bakery"):
            f.refresh_from_db()
        self.assertTrue(next(x for x in f.fields if x["key"] == "message")["deleted"])
        resp = self.site("get", f"/admin/forms/{f.pk}/entries/{e.pk}/")
        self.assertContains(resp, "Removed fields")
        self.assertContains(resp, "Hi")
        # admin-only form: the website can't submit
        f.accept_submissions = False
        with schema_context("acme_bakery"):
            f.save()
        self.assertEqual(self.submit({"name": "x", "email": "a@x.test"}).status_code, 404)

    def test_schema_validation(self):
        from apps.sitebuilder.formbuilder import SchemaError, clean_schema

        for bad in [[{"label": "", "type": "text"}], [{"label": "A", "type": "html"}],
                    [{"label": "A", "type": "select", "options": []}],
                    [{"label": "A", "type": "text", "key": "x"}, {"label": "B", "type": "text", "key": "x"}],
                    [{"label": "A", "type": "text", "key": "hp_website"}]]:
            with self.assertRaises(SchemaError):
                clean_schema(bad)
        self.login()
        self.assertContains(self.site("get", "/admin/forms/new/?template=blog"), "cover_image")

    def test_custom_html_inside_x_form(self):
        self.login()
        self.make_form()
        self.site("post", "/admin/pages/live/", {"live": "home"})
        self.site("post", "/admin/pages/new/", {"title": "Contact", "path": "/contact", "css": "", "js": "", "_publish": "",
            "html": '<x-form name="contact-us"><input name="name" placeholder="Your name"><form action="https://evil.example"><textarea name="message"></textarea><button>Go</button></x-form>'})
        self.site("post", "/admin/logout/")
        page = self.site("get", "/contact").content.decode()
        self.assertIn('placeholder="Your name"', page)
        self.assertIn('action="/forms/contact-us/submit"', page)
        self.assertNotIn("evil.example", page)       # nested <form> tags are stripped
        self.assertNotIn('class="bf-submit"', page)  # owner's own button is used
        self.assertIn('name="hp_website"', page)     # spam guards still added
        self.assertEqual(self.submit({"name": "A", "email": "a@x.test", "message": "m"}).status_code, 200)


class FormRelationsTests(SiteAdminTests):
    """Django-style fields: ForeignKey / ManyToMany between forms, unique, rich text, files."""

    login = WebsiteBuilderTests.login

    def save_form(self, name, slug, fields, pk=None, **settings_):
        import json

        data = {"name": name, "slug": slug, "schema": json.dumps(fields), **settings_}
        resp = self.site("post", f"/admin/forms/{pk}/" if pk else "/admin/forms/new/", data)
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context.get("errors"))
        from apps.sitebuilder.models import SiteForm

        with schema_context("acme_bakery"):
            return SiteForm.objects.get(slug=slug)

    def add(self, form, data, expect=302):
        resp = self.site("post", f"/admin/forms/{form.pk}/entries/new/", data)
        self.assertEqual(resp.status_code, expect)
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            return FormEntry.objects.filter(form=form).first() if expect == 302 else resp

    def feed(self, slug, query=""):
        self.site("post", "/admin/logout/")
        resp = self.site("get", f"/forms/{slug}/entries.json{query}")
        self.login()
        return resp

    def setup_blog(self, cats_public=True):
        self.login()
        cats = self.save_form("Blog categories", "blog-categories", [
            {"key": "name", "label": "Name", "type": "text", "required": True, "public": True, "unique": True},
            {"key": "secret", "label": "Secret", "type": "text"}], **({"public_entries": "on"} if cats_public else {}))
        posts = self.save_form("Blog posts", "blog-posts", [
            {"key": "title", "label": "Title", "type": "text", "required": True, "public": True, "max_length": 20},
            {"key": "slug", "label": "Slug", "type": "slug", "required": True, "public": True, "unique": True},
            {"key": "body", "label": "Body", "type": "richtext", "public": True},
            {"key": "category", "label": "Category", "type": "link", "target": cats.pk, "public": True},
            {"key": "tags", "label": "Tags", "type": "links", "target": cats.pk, "public": True},
            {"key": "status", "label": "Status", "type": "select", "options": ["Draft", "Live"], "default": "Draft", "public": True},
        ], public_entries="on", accept_submissions="on")
        news = self.add(cats, {"name": "News", "secret": "s3cret", "is_published": "on"})
        return cats, posts, news

    def test_foreign_key_unique_and_feed(self):
        cats, posts, news = self.setup_blog()
        self.add(cats, {"name": "News"}, expect=200)  # unique
        resp = self.add(posts, {"title": "x" * 21, "slug": "Not a slug!", "status": "Draft"}, expect=200)
        self.assertContains(resp, "at most 20 characters")
        self.assertContains(resp, "valid “slug”")
        post = self.add(posts, {"title": "Hello", "slug": "hello", "category": news.pk, "tags": [news.pk], "status": "Live",
                                "body": '<p onclick="x()">Hi <script>alert(1)</script><a href="javascript:x">l</a></p>',
                                "is_published": "on"})
        self.assertEqual(post.data["category"], news.pk)
        self.assertEqual(post.data["tags"], [news.pk])
        self.assertNotIn("script", post.data["body"])
        self.assertNotIn("onclick", post.data["body"])
        self.assertNotIn("javascript", post.data["body"])
        self.add(posts, {"title": "Again", "slug": "hello", "status": "Draft"}, expect=200)  # unique slug
        feed = self.feed("blog-posts", f"?category={news.pk}").json()
        self.assertEqual(feed["total"], 1)
        e = feed["entries"][0]
        self.assertEqual(e["category"], {"id": news.pk, "label": "News"})
        self.assertEqual(e["tags"], [{"id": news.pk, "label": "News"}])
        self.assertEqual(self.feed("blog-posts", "?slug=hello").json()["total"], 1)
        self.assertEqual(self.feed("blog-posts", "?slug=nope").json()["total"], 0)
        self.assertEqual(self.feed("blog-posts", "?category=abc").json()["total"], 0)
        self.assertNotIn("s3cret", self.feed("blog-categories").content.decode())
        # navigate both ways in the admin
        view = self.site("get", f"/admin/forms/{posts.pk}/entries/{post.pk}/")
        self.assertContains(view, f'href="/admin/forms/{cats.pk}/entries/{news.pk}/"')  # category chip links to it
        self.assertContains(self.site("get", f"/admin/forms/{posts.pk}/entries/{post.pk}/edit/"), "Open “News”")
        page = self.site("get", f"/admin/forms/{cats.pk}/entries/{news.pk}/")
        self.assertContains(page, "Blog posts")
        self.assertContains(page, "Hello")
        self.assertContains(self.site("get", f"/admin/forms/{posts.pk}/entries/?category={news.pk}"), "Hello")
        # can't delete what's still linked (like on_delete=PROTECT)
        self.site("post", f"/admin/forms/{cats.pk}/entries/{news.pk}/delete/")
        self.site("post", f"/admin/forms/{cats.pk}/delete/")
        from apps.sitebuilder.models import FormEntry, SiteForm

        with schema_context("acme_bakery"):
            self.assertTrue(FormEntry.objects.filter(pk=news.pk).exists())
            self.assertTrue(SiteForm.objects.filter(pk=cats.pk).exists())

    def test_private_linked_names_stay_private(self):
        cats, posts, news = self.setup_blog(cats_public=False)
        self.add(posts, {"title": "Hi", "slug": "hi", "category": news.pk, "status": "Draft", "is_published": "on"})
        e = self.feed("blog-posts").json()["entries"][0]
        self.assertIsNone(e["category"])
        self.assertEqual(e["tags"], [])
        # the website form doesn't offer the private categories either
        self.site("post", "/admin/pages/live/", {"live": "home"})
        self.site("post", "/admin/pages/new/", {"title": "Write", "path": "/write", "css": "", "js": "", "_publish": "",
                                                "html": '<x-form name="blog-posts"></x-form>'})
        self.site("post", "/admin/logout/")
        page = self.site("get", "/write").content.decode()
        self.assertIn('name="title"', page)
        self.assertNotIn('name="category"', page)
        self.assertNotIn("News", page)

    def test_website_submission_rich_text_defaults_and_x_field(self):
        from unittest import mock

        cats, posts, news = self.setup_blog()
        self.site("post", "/admin/pages/live/", {"live": "home"})
        self.site("post", "/admin/pages/new/", {"title": "Write", "path": "/write", "css": "", "js": "", "_publish": "",
            "html": '<x-form name="blog-posts"><input name="title"><input name="slug"><textarea name="body"></textarea><x-field name="category"></x-field><button>Go</button></x-form>'})
        self.site("post", "/admin/logout/")
        page = self.site("get", "/write").content.decode()
        self.assertIn(f'<option value="{news.pk}">News</option>', page)  # <x-field> filled in
        with mock.patch("apps.sitebuilder.formbuilder.token_ok", return_value=True), \
                self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            resp = self.client.post("/forms/blog-posts/submit", {"title": "Mine", "slug": "mine", "category": news.pk,
                                    "body": "<b>hi</b>\n\nbye"}, HTTP_HOST=self.HOST, HTTP_ACCEPT="application/json")
        self.assertEqual(resp.status_code, 200, resp.content)
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            e = FormEntry.objects.get(data__slug="mine")
        self.assertEqual(e.data["body"], "<p>&lt;b&gt;hi&lt;/b&gt;</p><p>bye</p>")  # visitor text is escaped
        self.assertEqual(e.data["status"], "Draft")  # default for a field the HTML left out

    def test_image_field_and_schema_checks(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.sitebuilder.formbuilder import SchemaError, clean_schema

        self.login()
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
               b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")
        self.site("post", "/admin/files/", {"files": SimpleUploadedFile("hero.png", png, "image/png"), "title": "Hero"})
        from apps.sitebuilder.models import MediaFile

        with schema_context("acme_bakery"):
            img = MediaFile.objects.get()
        svc = self.save_form("Services", "services", [
            {"key": "name", "label": "Name", "type": "text", "public": True},
            {"key": "image", "label": "Image", "type": "image", "public": True},
            {"key": "price", "label": "Price", "type": "number", "integer": True, "min_value": 0, "public": True}],
            public_entries="on")
        self.add(svc, {"name": "Cake", "image": img.pk, "price": "-1"}, expect=200)  # min_value
        self.add(svc, {"name": "Cake", "image": img.pk, "price": "12", "is_published": "on"})
        e = self.feed("services").json()["entries"][0]
        self.assertEqual(e["image"]["url"], img.url)
        self.assertEqual(e["price"], 12)
        for bad in [[{"label": "C", "type": "link"}],  # no target
                    [{"label": "C", "type": "link", "target": 99999}],
                    [{"label": "B", "type": "richtext", "unique": True}],
                    [{"label": "S", "type": "select", "options": ["a"], "default": "z"}],
                    [{"label": "T", "type": "text", "max_length": 0}],
                    [{"label": "N", "type": "number", "min_value": 5, "max_value": 1}]]:
            with self.assertRaises(SchemaError, msg=bad):
                clean_schema(bad, form_ids={svc.pk})

    def test_data_section(self):
        cats, posts, news = self.setup_blog()
        page = self.site("get", "/admin/data/")
        self.assertContains(page, "Blog categories")
        self.assertContains(page, "News")  # latest entries
        self.assertContains(page, 'href="/admin/data/"')  # sidebar item
        self.site("post", "/admin/logout/")
        self.assertRedirects(self.site("get", "/admin/data/"), "/admin/login/", fetch_redirect_response=False)


    def test_data_table_crud(self):
        import json

        cats, posts, news = self.setup_blog()
        self.save_form("Blog posts", "blog-posts", posts.fields, pk=posts.pk, public_entries="on",
                       admin=json.dumps({"list_display": ["title", "slug", "status", "created_at"], "list_filter": ["status", "category"],
                                         "search_fields": ["title"], "ordering": ["title"], "list_per_page": 10}))
        url = f"/admin/forms/{posts.pk}/entries/"
        # add entries with Add entry (back to the table afterwards)
        for title, slug_, status in [("Banana", "banana", "Live"), ("Apple", "apple", "Draft"), ("Cherry", "cherry", "Live")]:
            resp = self.site("post", f"{url}new/", {"title": title, "slug": slug_, "status": status, "next": url})
            self.assertRedirects(resp, url, fetch_redirect_response=False)
        def table(query=""):  # only the table body (the debug toolbar repeats test source lines)
            return self.site("get", url + query).content.decode().split("<tbody", 1)[1].split("</tbody>", 1)[0]

        body = table()
        self.assertNotIn("data-quick-row", body)  # one way to add: the Add entry button
        self.assertLess(body.index("Apple"), body.index("Banana"))  # ordering = ["title"]
        body = table("?o=-title")
        self.assertLess(body.index("Cherry"), body.index("Banana"))
        self.assertNotIn("Banana", table("?status=Draft"))
        self.assertIn("Apple", table("?status=Draft"))
        self.assertIn("Cherry", table("?q=cher"))
        self.assertNotIn("Apple", table("?q=cher"))
        # an invalid entry shows the full form with errors
        self.assertContains(self.site("post", f"{url}new/", {"title": "", "slug": "x", "next": url}), "Please fix")
        # view, edit, bulk delete
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            ids = list(FormEntry.objects.filter(form=posts).values_list("pk", flat=True))
        self.assertContains(self.site("get", f"{url}{ids[0]}/"), "Edit")
        resp = self.site("post", f"{url}{ids[0]}/edit/", {"title": "Apricot", "slug": "apricot", "status": "Draft"})
        self.assertRedirects(resp, f"{url}{ids[0]}/", fetch_redirect_response=False)
        self.site("post", f"{url}bulk/", {"action": "delete", "ids": ids[:2]})
        with schema_context("acme_bakery"):
            self.assertEqual(FormEntry.objects.filter(form=posts).count(), 1)
        # Admin options are checked
        resp = self.site("post", f"/admin/forms/{posts.pk}/", {"name": "Blog posts", "slug": "blog-posts",
                         "schema": json.dumps(posts.fields), "admin": json.dumps({"list_display": ["nope"]})})
        self.assertContains(resp, "isn&#x27;t a field")


    def test_page_size(self):
        cats, posts, news = self.setup_blog()
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            FormEntry.objects.bulk_create([FormEntry(form=cats, data={"name": f"Cat {i:03}"}) for i in range(45)])
        url = f"/admin/forms/{cats.pk}/entries/"

        def rows(query=""):
            body = self.site("get", url + query).content.decode().split("<tbody", 1)[1].split("</tbody>", 1)[0]
            return body.count("data-check-row")

        self.assertEqual(rows(), 46)  # default 50: all on one page
        self.assertEqual(rows("?per=10"), 10)
        self.assertEqual(rows(), 10)  # remembered for this form
        self.assertContains(self.site("get", url + "?page=5"), "41–46")
        self.assertEqual(rows("?per=7"), 10)  # only 10 / 20 / 50 / 100 allowed
        self.assertEqual(rows("?per=100"), 46)


    def test_data_lists_empty_forms(self):
        self.login()
        self.save_form("Testimonials", "testimonials", [{"key": "name", "label": "Name", "type": "text"}])
        page = self.site("get", "/admin/data/")
        self.assertContains(page, "Testimonials")
        self.assertContains(page, "No entries yet")
        self.assertContains(self.site("get", "/admin/data/"), "/entries/")
        # listed in the sidebar too, and its empty table invites the first entry
        self.assertContains(self.site("get", "/admin/"), "Testimonials")
        from apps.sitebuilder.models import SiteForm

        with schema_context("acme_bakery"):
            t = SiteForm.objects.get(slug="testimonials")
        page = self.site("get", f"/admin/forms/{t.pk}/entries/").content.decode()
        nav = page.split('aria-label="Forms"', 1)[1].split("</ul>", 1)[0]
        self.assertIn("Testimonials", nav)
        body = page.split("<tbody", 1)[1].split("</tbody>", 1)[0]
        self.assertIn("No entries yet", body)
        self.assertIn(f"/admin/forms/{t.pk}/entries/new/", body)

    def test_blog_template_saves_and_typed_cells(self):
        import re

        self.login()
        cats = self.save_form("Categories", "categories", [{"key": "name", "label": "Name", "type": "text", "required": True}])
        self.add(cats, {"name": "News"})
        page = self.site("get", "/admin/forms/new/?template=blog").content.decode()
        schema = re.search(r'name="schema" value="([^"]*)"', page)
        self.assertTrue(schema, "blog template should prefill the schema")
        import html, json

        fields = json.loads(html.unescape(schema.group(1)))
        self.assertIn("category", [f["key"] for f in fields])
        blog = self.save_form("Blog posts", "blog-posts", fields,
                              admin=json.dumps({"list_display": ["title", "category", "published_on"]}))
        self.assertEqual(self.site("get", f"/admin/forms/{blog.pk}/entries/").status_code, 200)
        from apps.sitebuilder.models import FormEntry

        with schema_context("acme_bakery"):
            news = FormEntry.objects.get(form=cats)
            FormEntry.objects.create(form=blog, data={"title": "Hello", "slug": "hello", "category": news.pk,
                                                      "published_on": "2026-12-01"})
        body = self.site("get", f"/admin/forms/{blog.pk}/entries/").content.decode().split("<tbody", 1)[1].split("</tbody>", 1)[0]
        self.assertIn("Hello", body)
        self.assertIn(f"/admin/forms/{cats.pk}/entries/{news.pk}/", body)  # link chip opens the category
        self.assertIn("Dec 1, 2026", body)

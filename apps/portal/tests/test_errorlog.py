"""The error log: every 500 on a site is saved (page, error, time), site admins see it without
developer mode, the traceback stays with the platform, and the component editor bug that
caused a 500 (a filter argument that doesn't exist) stays fixed."""
from unittest import mock

from django.test import Client
from django_tenants.utils import schema_context

from apps.portal.models import ErrorLog
from apps.tenants.models import Tenant

from .test_algorithms import SCHEMA, Base


class ErrorLogTests(Base):
    def setUp(self):
        super().setUp()
        self.login()

    def page(self, url):
        return self.site("get", url).content.decode().split('<div id="djDebug"')[0]

    def crash(self, url="/admin/history/"):
        client = Client(raise_request_exception=False)
        client.cookies = self.client.cookies
        with mock.patch("apps.siteadmin.views_history.Paginator", side_effect=ValueError("boom 42")):
            with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
                return client.get(url, HTTP_HOST=self.HOST, REMOTE_ADDR="10.1.1.1")

    def test_a_500_is_saved_once_and_counted(self):
        self.assertEqual(self.crash().status_code, 500)
        self.assertEqual(self.crash().status_code, 500)
        e = ErrorLog.objects.get()
        self.assertEqual(e.tenant.schema_name, SCHEMA)
        self.assertEqual((e.kind, e.error_type, e.message, e.count), ("crash", "ValueError", "boom 42", 2))
        self.assertIn("/admin/history/", e.path)
        self.assertIn("apps/siteadmin/views_history.py", e.where)
        self.assertIn("Traceback", e.traceback)
        self.assertTrue(e.user)

    def test_site_admins_see_it_without_developer_mode_but_not_the_traceback(self):
        self.crash()
        Tenant.objects.filter(schema_name=SCHEMA).update(developer_mode=False)
        html = self.page("/admin/errors/")
        self.assertIn("boom 42", html)
        self.assertIn("For your AI assistant", html)
        self.assertNotIn("Traceback", html)
        self.assertNotIn("views_history.py", html)
        self.assertIn('href="/admin/errors/"', self.page("/admin/data/"))  # in the menu, with its count

    def test_mark_fixed_and_it_comes_back_if_it_happens_again(self):
        self.crash()
        e = ErrorLog.objects.get()
        self.site("post", f"/admin/errors/{e.pk}/fixed/", {})
        e.refresh_from_db()
        self.assertIsNotNone(e.resolved_at)
        self.crash()
        e.refresh_from_db()
        self.assertIsNone(e.resolved_at)
        self.assertEqual(e.count, 2)

    def test_other_sites_errors_are_not_shown(self):
        ErrorLog.objects.create(tenant=None, fingerprint="x", error_type="KeyError", message="platform only")
        self.assertNotIn("platform only", self.page("/admin/errors/"))
        self.assertEqual(self.site("post", f"/admin/errors/{ErrorLog.objects.get().pk}/fixed/", {}).status_code, 404)

    def test_open_errors_go_into_the_ai_prompt(self):
        self.crash()
        from apps.sitebuilder.ai_prompt import site_prompt

        with schema_context(SCHEMA):
            from django.db import connection

            connection.tenant = Tenant.objects.get(schema_name=SCHEMA)
            self.assertIn("boom 42", site_prompt("Acme", ""))

    def test_management_command_prints_tracebacks_as_json(self):
        import io
        import json

        from django.core.management import call_command

        self.crash()
        out = io.StringIO()
        call_command("errors", "--json", stdout=out)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["error"], "ValueError: boom 42")
        self.assertIn("Traceback", rows[0]["traceback"])

    def test_component_editor_opens(self):
        """It crashed: {{ obj.name|default:obj.title }} with a component, which has no title."""
        with schema_context(SCHEMA):
            from apps.sitebuilder.models import Component

            c = Component.objects.create(name="Site header", slug="site-header", draft_html="<p>x</p>")
        r = self.site("get", f"/admin/components/{c.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Site header", r.content.decode())

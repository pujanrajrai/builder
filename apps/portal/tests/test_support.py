"""Support access: the site's admin lets the platform's support in, for a time they choose."""
from datetime import timedelta

from django.test import Client
from django.utils import timezone
from django_tenants.utils import schema_context

from apps.portal import support
from apps.portal.models import SupportAccess
from apps.tenants.models import Tenant

from .test_algorithms import SCHEMA, Base

STAFF = "boss@platform.test"


class SupportAccessTests(Base):
    def setUp(self):
        super().setUp()
        self.tenant = Tenant.objects.get(schema_name=SCHEMA)

    def page(self, r):
        return r.content.decode().split('<div id="djDebug"')[0]

    def as_support(self, client=None):
        """A fresh browser following the portal's link into the site."""
        token = support.issue_ticket(self.tenant, STAFF)
        self.assertIsNotNone(token)
        self.client = client or Client()
        return self.site("get", f"/admin/support/{token}/")

    def test_nothing_works_until_the_site_turns_it_on(self):
        self.assertIsNone(support.issue_ticket(self.tenant, STAFF))
        r = self.site("get", "/admin/support/made-up-token/")
        self.assertRedirects(r, "/admin/login/", fetch_redirect_response=False)

    def test_site_admin_turns_it_on_and_support_comes_in_as_support(self):
        self.login()
        r = self.site("post", "/admin/account/support/", {"hours": "4"})
        self.assertEqual(r.status_code, 302)
        a = support.active_access(self.tenant)
        self.assertEqual(a.granted_by, "owner@acme.test")
        self.assertAlmostEqual((a.expires_at - timezone.now()).total_seconds(), 4 * 3600, delta=60)

        r = self.as_support()
        self.assertRedirects(r, "/admin/", fetch_redirect_response=False)
        home = self.page(self.site("get", "/admin/"))
        self.assertIn("Support session", home)
        self.assertIn(STAFF, home)
        self.assertNotIn("Support access</", home)  # can't change it themselves
        with schema_context(SCHEMA):
            from django.contrib.auth import get_user_model

            u = get_user_model().objects.get(email=support.support_email())
            self.assertFalse(u.has_usable_password())
        # support isn't listed as one of the site's logins, and its password can't be set
        from apps.tenants import services

        self.assertNotIn(support.support_email(), [x["email"] for x in services.list_logins(self.tenant)])
        with self.assertRaises(ValueError):
            services.save_login(self.tenant, support.support_email(), "Another-Strong-Pass-123", "")

    def test_ticket_works_once_and_only_for_a_minute(self):
        support.grant(self.tenant, "owner@acme.test", 1)
        token = support.issue_ticket(self.tenant, STAFF)
        self.client = Client()
        self.assertRedirects(self.site("get", f"/admin/support/{token}/"), "/admin/", fetch_redirect_response=False)
        self.client = Client()
        self.assertRedirects(self.site("get", f"/admin/support/{token}/"), "/admin/login/", fetch_redirect_response=False)
        old = support.issue_ticket(self.tenant, STAFF)
        self.tenant.support_visits.filter(started_at__isnull=True).update(ticket_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(self.site("get", f"/admin/support/{old}/"), "/admin/login/", fetch_redirect_response=False)

    def test_turning_it_off_ends_the_support_session_at_once(self):
        support.grant(self.tenant, "owner@acme.test", 24)
        self.as_support()
        self.assertEqual(self.site("get", "/admin/").status_code, 200)
        support.revoke(self.tenant, "owner@acme.test")
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)

    def test_it_ends_by_itself_when_the_time_is_up(self):
        support.grant(self.tenant, "owner@acme.test", 1)
        self.as_support()
        SupportAccess.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)

    def test_support_cant_change_passwords_or_support_access(self):
        support.grant(self.tenant, "owner@acme.test", 4)
        self.as_support()
        self.assertRedirects(self.site("get", "/admin/account/password/"), "/admin/", fetch_redirect_response=False)
        self.site("post", "/admin/account/support/", {"action": "off"})
        self.site("post", "/admin/account/support/", {"hours": "168"})
        a = support.active_access(self.tenant)
        self.assertIsNotNone(a)
        self.assertLess(a.expires_at, timezone.now() + timedelta(hours=5))

    def test_support_sees_secrets_like_the_site_admin_does_masked(self):
        from apps.sitebuilder import secrets as sec
        from apps.sitebuilder.models import Secret, SecretField

        key = "k1:" + "A" * 43 + "="
        with self.settings(SECRETS_KEYS=key), schema_context(SCHEMA):
            s = Secret.objects.create(name="Mail", code="mail")
            f = SecretField.objects.create(secret=s, key="password")
            sec.set_value(f, "super-secret-value-123456")
            f.save()
        Tenant.objects.filter(pk=self.tenant.pk).update(developer_mode=True, developer_until=None)
        support.grant(self.tenant, "owner@acme.test", 4)
        self.as_support()
        with self.settings(SECRETS_KEYS=key):
            html = self.page(self.site("get", f"/admin/secrets/{s.pk}/"))
        self.assertIn("3456", html)  # the same masked hint as the site's admin
        self.assertNotIn("super-secret-value", html)

    def test_changes_by_support_are_marked_in_history(self):
        support.grant(self.tenant, "owner@acme.test", 4)
        self.as_support()
        Tenant.objects.filter(pk=self.tenant.pk).update(developer_mode=True, developer_until=None)
        self.site("post", "/admin/secrets/new/", {"name": "Api", "code": "api", "field_id": [""], "field_key": ["token"],
                                                   "field_visibility": ["public"], "field_value": ["abc"]})
        with schema_context(SCHEMA):
            from apps.sitebuilder.models import ChangeLog

            self.assertEqual(ChangeLog.objects.filter(model="secret").first().actor, f"support: {STAFF}")

    def test_a_session_ends_with_its_own_grant_even_if_access_is_turned_on_again(self):
        support.grant(self.tenant, "owner@acme.test", 4)
        self.as_support()
        support.revoke(self.tenant, "owner@acme.test")
        support.grant(self.tenant, "owner@acme.test", 4)  # a new grant doesn't revive the old session
        self.assertRedirects(self.site("get", "/admin/"), "/admin/login/", fetch_redirect_response=False)

    def test_undo_by_support_is_marked_as_support(self):
        from apps.portal.support import actor

        req = type("R", (), {"support": {"by": STAFF}, "user": type("U", (), {"email": support.support_email()})()})()
        self.assertEqual(actor(req), f"support: {STAFF}")
        req.support = None
        self.assertEqual(actor(req), support.support_email())

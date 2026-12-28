import re

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.portal.models import IPBlock, LoginAttempt, OTPChallenge
from apps.tenants.models import Domain, Tenant

PASSWORD = "correct-horse-battery-staple"


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    ROOT_URLCONF="config.urls.public",  # reverse() outside a request: platform URLs
    PORTAL_OTP_TO_CONSOLE=False,  # test production behaviour
)
class PortalAuthTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        public = Tenant.objects.create(schema_name="public", name="Platform")
        Domain.objects.create(domain="testserver", tenant=public, is_primary=True)
        cls.admin = User.objects.create_superuser("boss@example.com", PASSWORD)
        cls.staff = User.objects.create_user("staff@example.com", PASSWORD, is_staff=True)

    def login(self, email="boss@example.com", password=PASSWORD, ip="10.0.0.1"):
        return self.client.post(reverse("portal:login"), {"email": email, "password": password}, REMOTE_ADDR=ip)

    def code_from_email(self):
        return re.search(r"code is: (\d{6})", mail.outbox[-1].body).group(1)

    def verify(self, code, ip="10.0.0.1"):
        return self.client.post(reverse("portal:verify"), {"code": code}, REMOTE_ADDR=ip)

    def wrong(self, code):
        return "000000" if code != "000000" else "111111"

    # --- happy path ---------------------------------------------------------
    def test_full_login_with_otp(self):
        resp = self.login()
        self.assertRedirects(resp, reverse("portal:verify"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["boss@example.com"])
        # Password alone does not authenticate.
        self.assertRedirects(self.client.get(reverse("portal:dashboard")), reverse("portal:login"))

        resp = self.verify(self.code_from_email())
        self.assertRedirects(resp, reverse("portal:dashboard"))
        self.assertEqual(self.client.get(reverse("portal:dashboard")).status_code, 200)

    def test_otp_is_single_use_and_stored_hashed(self):
        self.login()
        code = self.code_from_email()
        challenge = OTPChallenge.objects.get()
        self.assertNotIn(code, challenge.code_hash)
        self.verify(code)
        self.client.post(reverse("portal:logout"))
        # Replaying the code without a fresh password step does nothing.
        self.assertRedirects(self.verify(code), reverse("portal:login"))

    def test_landing_links_to_admin_login(self):
        resp = self.client.get("/")
        self.assertContains(resp, reverse("portal:login"))

    # --- password step ------------------------------------------------------
    def test_wrong_password_generic_error(self):
        resp = self.login(password="nope")
        self.assertContains(resp, "Invalid email or password.", status_code=401)
        self.assertEqual(len(mail.outbox), 0)

    def test_unknown_email_same_error(self):
        resp = self.login(email="ghost@example.com")
        self.assertContains(resp, "Invalid email or password.", status_code=401)

    def test_non_superuser_rejected(self):
        resp = self.login(email="staff@example.com")
        self.assertContains(resp, "Invalid email or password.", status_code=401)
        self.assertEqual(len(mail.outbox), 0)

    # --- OTP step -----------------------------------------------------------
    def test_wrong_otp_then_exhausted(self):
        self.login()
        bad = self.wrong(self.code_from_email())
        for _ in range(4):
            self.assertEqual(self.verify(bad).status_code, 401)
        # 5th wrong attempt kills the challenge and the pending session.
        self.assertRedirects(self.verify(bad), reverse("portal:login"))
        self.assertTrue(OTPChallenge.objects.get().invalidated)

    def test_resend_cooldown(self):
        self.login()
        resp = self.client.post(reverse("portal:resend"), REMOTE_ADDR="10.0.0.1")
        self.assertRedirects(resp, reverse("portal:verify"))
        self.assertEqual(len(mail.outbox), 1)  # throttled: no second email

    # --- brute force --------------------------------------------------------
    def test_ip_blocked_after_repeated_failures(self):
        ip = "203.0.113.9"
        # Spread across different emails so the account lock isn't what trips.
        for i in range(9):
            self.login(email=f"user{i}@example.com", password="x", ip=ip)
        resp = self.login(email="user9@example.com", password="x", ip=ip)
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(IPBlock.objects.filter(ip=ip).exists())
        # Even the correct password is now refused from that IP...
        self.assertEqual(self.login(ip=ip).status_code, 403)
        self.assertEqual(len(mail.outbox), 0)
        # ...but other IPs are unaffected.
        self.assertRedirects(self.login(ip="10.9.9.9"), reverse("portal:verify"))

    def test_account_locked_against_distributed_attack(self):
        for i in range(5):
            self.login(password="x", ip=f"198.51.100.{i}")
        resp = self.login(ip="10.0.0.50")  # correct password, fresh IP
        self.assertContains(resp, "Too many failed attempts", status_code=429)
        self.assertEqual(len(mail.outbox), 0)

    def test_otp_failures_count_toward_ip_block(self):
        ip = "192.0.2.77"
        blocked = False
        for _ in range(3):
            self.login(ip=ip)
            if not mail.outbox:
                break
            bad = self.wrong(self.code_from_email())
            for _ in range(5):
                if self.verify(bad, ip=ip).status_code == 403:
                    blocked = True
                    break
            if blocked:
                break
            OTPChallenge.objects.update(created_at="2000-01-01T00:00:00Z")  # skip resend cooldown
            LoginAttempt.objects.filter(email="boss@example.com", stage="otp").update(email="otp-noise")
        self.assertTrue(blocked or IPBlock.objects.filter(ip=ip).exists())

    def test_spoofed_forwarded_header_ignored(self):
        # No proxy header is trusted locally: X-Forwarded-For can't be used to rotate IPs.
        for i in range(10):
            self.client.post(reverse("portal:login"), {"email": f"u{i}@x.com", "password": "x"},
                             REMOTE_ADDR="203.0.113.50", HTTP_X_FORWARDED_FOR=f"1.2.3.{i}", HTTP_X_REAL_IP=f"5.6.7.{i}")
        self.assertTrue(IPBlock.objects.filter(ip="203.0.113.50").exists())

    def test_email_failure_shows_message_not_500(self):
        from unittest import mock
        with mock.patch("apps.portal.services.send_mail", side_effect=OSError("smtp down")):
            resp = self.login()
        self.assertContains(resp, "send your sign-in code right now", status_code=503)
        self.assertTrue(OTPChallenge.objects.get().invalidated)
        self.assertNotIn("portal_pending_auth", self.client.session)

    @override_settings(PORTAL_OTP_TO_CONSOLE=True)
    def test_local_console_otp_survives_email_failure(self):
        from unittest import mock
        with mock.patch("apps.portal.services.send_mail", side_effect=OSError("smtp down")), \
             mock.patch("builtins.print") as fake_print:
            resp = self.login()
        self.assertRedirects(resp, reverse("portal:verify"))
        printed = " ".join(str(a) for call in fake_print.call_args_list for a in call.args)
        code = re.search(r"OTP for boss@example.com: (\d{6})", printed).group(1)
        self.assertRedirects(self.verify(code), reverse("portal:dashboard"))

    # --- admin bypass -------------------------------------------------------
    def test_django_admin_login_routes_through_portal(self):
        from django.conf import settings
        resp = self.client.get(f"/{settings.ADMIN_URL}login/")
        self.assertRedirects(resp, reverse("portal:login"), fetch_redirect_response=False)
        resp = self.client.post(f"/{settings.ADMIN_URL}login/", {"username": "boss@example.com", "password": PASSWORD})
        self.assertRedirects(resp, reverse("portal:login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

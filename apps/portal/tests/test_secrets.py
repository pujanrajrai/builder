"""Secrets: write-only, encrypted payment keys. No screen, page, history row or the database itself
ever holds a private value in the clear; only server code reads it with get_secret()."""
import base64
import os

from django.db import connection
from django_tenants.utils import schema_context

from apps.tenants.models import Tenant

from .test_algorithms import SCHEMA, Base

KEY = "k1:" + base64.urlsafe_b64encode(os.urandom(32)).decode()
PRIVATE = "sk_live_9fA3-very-secret-value-7Q2z"


class SecretsTests(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self._keys = self.settings(SECRETS_KEYS=KEY)
        self._keys.enable()

    def tearDown(self):
        self._keys.disable()
        super().tearDown()

    def page(self, url):
        """The page's HTML, without the debug toolbar (it repeats the request's data)."""
        return self.site("get", url).content.decode().split('<div id="djDebug"')[0]

    def create(self, **extra):
        data = {"name": "eSewa", "code": "esewa", "description": "",
                "field_id": ["", ""], "field_key": ["merchant_id", "secret_key"],
                "field_visibility": ["public", "private"], "field_value": ["EPAYTEST", PRIVATE]}
        data.update(extra)
        return self.site("post", "/admin/secrets/new/", data)

    def secret(self):
        with schema_context(SCHEMA):
            return self.models().Secret.objects.prefetch_related("fields").get(code="esewa")

    def test_private_value_is_encrypted_and_never_shown(self):
        self.assertEqual(self.create().status_code, 302)
        s = self.secret()
        with schema_context(SCHEMA):
            f = s.fields.get(key="secret_key")
            self.assertNotIn(PRIVATE, f.ciphertext)
            self.assertEqual(f.public_value, "")
            self.assertEqual(f.hint, PRIVATE[-4:])
            with connection.cursor() as c:  # nowhere in the table, in any column
                c.execute("SELECT * FROM sitebuilder_secretfield")
                self.assertNotIn(PRIVATE, repr(c.fetchall()))
            from apps.sitebuilder.secrets import get_secret

            self.assertEqual(get_secret("esewa", "secret_key"), PRIVATE)
            self.assertEqual(get_secret("esewa", "merchant_id"), "EPAYTEST")
            log = self.models().ChangeLog.objects.get(model="secret")
            self.assertNotIn(PRIVATE, repr((log.before, log.after)))
            self.assertNotIn(f.ciphertext, repr((log.before, log.after)))
            self.assertEqual(log.actor, self.user_email())
        html = self.page(f"/admin/secrets/{s.pk}/") + self.page("/admin/secrets/") + self.page(f"/admin/history/{log.pk}/")
        self.assertNotIn(PRIVATE, html)
        self.assertNotIn(f.ciphertext, html)
        self.assertIn("EPAYTEST", html)

    def test_empty_keeps_value_and_new_value_replaces(self):
        self.create()
        s = self.secret()
        ids = [str(f.pk) for f in s.fields.all()]
        base = {"name": "eSewa", "code": "esewa", "field_id": ids, "field_key": ["merchant_id", "secret_key"],
                "field_visibility": ["public", "private"]}
        self.site("post", f"/admin/secrets/{s.pk}/", {**base, "field_value": ["EPAYTEST", ""]})
        from apps.sitebuilder.secrets import get_secret

        with schema_context(SCHEMA):
            self.assertEqual(get_secret("esewa", "secret_key"), PRIVATE)
        self.site("post", f"/admin/secrets/{s.pk}/", {**base, "field_value": ["EPAYTEST", "new-secret-0000000000"]})
        with schema_context(SCHEMA):
            self.assertEqual(get_secret("esewa", "secret_key"), "new-secret-0000000000")
            last = self.models().ChangeLog.objects.filter(model="secret").first()
            self.assertIn("secret_key", last.after["values changed"])

    def test_switching_to_public_empties_it_instead_of_revealing_it(self):
        self.create()
        s = self.secret()
        ids = [str(f.pk) for f in s.fields.all()]
        self.site("post", f"/admin/secrets/{s.pk}/", {"name": "eSewa", "code": "esewa", "field_id": ids,
                  "field_key": ["merchant_id", "secret_key"], "field_visibility": ["public", "public"],
                  "field_value": ["EPAYTEST", ""]})
        with schema_context(SCHEMA):
            f = self.models().SecretField.objects.get(key="secret_key")
            self.assertTrue(f.is_public)
            self.assertEqual((f.public_value, f.ciphertext), ("", ""))

    def test_ciphertext_does_not_decrypt_in_another_field_or_without_the_key(self):
        self.create()
        from apps.sitebuilder.secrets import SecretError, decrypt

        with schema_context(SCHEMA):
            f = self.models().SecretField.objects.get(key="secret_key")
            other = self.models().SecretField.objects.get(key="merchant_id")
            with self.assertRaises(SecretError):
                decrypt(f.ciphertext, other.uid)
            with self.settings(SECRETS_KEYS="k2:" + base64.urlsafe_b64encode(os.urandom(32)).decode()):
                with self.assertRaises(SecretError):
                    decrypt(f.ciphertext, f.uid)

    def test_pages_get_public_values_only(self):
        self.create()
        from apps.sitebuilder.rendering import expand_public_keys

        with schema_context(SCHEMA):
            out = expand_public_keys('<x-public-key secret="esewa" field="merchant_id"></x-public-key>|'
                                     '<x-public-key secret="esewa" field="secret_key"/>')
        self.assertTrue(out.startswith("EPAYTEST|"))
        self.assertNotIn(PRIVATE, out)

    def test_error_does_not_send_typed_private_values_back(self):
        r = self.create(name="")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(PRIVATE, r.content.decode().split('<div id="djDebug"')[0])

    def test_history_cannot_undo_a_secret(self):
        self.create()
        with schema_context(SCHEMA):
            log = self.models().ChangeLog.objects.get(model="secret")
        self.site("post", f"/admin/history/{log.pk}/undo/", {})
        with schema_context(SCHEMA):
            self.assertTrue(self.models().Secret.objects.filter(code="esewa").exists())

    def test_developer_mode_off_blocks_secrets(self):
        Tenant.objects.filter(schema_name=SCHEMA).update(developer_mode=False)
        self.assertEqual(self.site("get", "/admin/secrets/").status_code, 403)
        self.assertEqual(self.create().status_code, 403)

    def test_new_secret_starts_with_one_empty_row(self):
        html = self.page("/admin/secrets/new/")
        self.assertEqual(html.count('name="field_key" class'), 2)  # the one row + the "add a key" template
        self.assertNotIn("merchant_id", html)

    def test_a_saved_key_can_be_deleted(self):
        self.create()
        s = self.secret()
        f = {x.key: x for x in s.fields.all()}
        self.site("post", f"/admin/secrets/{s.pk}/", {
            "name": "eSewa", "code": "esewa", "field_id": [str(f["merchant_id"].pk), str(f["secret_key"].pk)],
            "field_key": ["merchant_id", "secret_key"], "field_visibility": ["public", "private"],
            "field_value": ["EPAYTEST", ""], "remove": [str(f["secret_key"].pk)]})
        with schema_context(SCHEMA):
            self.assertEqual(list(self.models().SecretField.objects.values_list("key", flat=True)), ["merchant_id"])

    def user_email(self):
        with schema_context(SCHEMA):
            from django.contrib.auth import get_user_model

            return get_user_model().objects.order_by("id").first().email


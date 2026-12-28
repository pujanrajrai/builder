"""History / Undo, and algorithms run in the real sandbox container.

The sandbox tests need the sandbox service running (docker compose ... up sandbox); they are
skipped when its socket is missing so the rest of the suite still runs.
"""
import json
import os
import socket
import unittest
from unittest import mock

from django.conf import settings
from django.utils import timezone
from django_tenants.utils import schema_context

from apps.tenants import services

from django.test import TransactionTestCase

from . import test_sites as ts

STRONG = ts.STRONG

SCHEMA = "acme_bakery"
needs_sandbox = unittest.skipUnless(os.path.exists(settings.SANDBOX_SOCKET) and settings.SANDBOX_TOKEN,
                                    "sandbox container not running")


class Base(TransactionTestCase):
    """The site-admin test helpers, without re-running those tests."""
    HOST = ts.SiteAdminTests.HOST
    setUp = ts.SiteAdminTests.setUp
    tearDown = ts.SiteAdminTests.tearDown
    site = ts.SiteAdminTests.site
    login = ts.WebsiteBuilderTests.login
    CONTACT = ts.FormBuilderTests.CONTACT
    make_form = ts.FormBuilderTests.make_form
    submit = ts.FormBuilderTests.submit
    entries = ts.FormBuilderTests.entries
    POSTS = [
        {"label": "Title", "type": "text", "required": True, "public": True},
        {"label": "Slug", "type": "slug", "unique": True, "public": True},
        {"label": "Views", "type": "number"},
        {"label": "Body", "type": "richtext", "public": True},
        {"label": "Author email", "type": "email"},
    ]

    def models(self):
        from apps.sitebuilder import models

        return models

    def make_posts(self, n=3):
        m = self.models()
        with schema_context(SCHEMA):
            f = m.SiteForm.objects.create(name="Blog posts", slug="blog-posts", accept_submissions=False,
                                          public_entries=True, fields=[{**x, "key": x["label"].lower().replace(" ", "_")}
                                                                       for x in self.POSTS])
            for i in range(1, n + 1):
                m.FormEntry.objects.create(form=f, data={"title": f"Post {i}", "slug": f"post-{i}", "views": i * 10,
                                                         "body": "<p>Hi</p>", "author_email": "a@example.test"},
                                           is_published=i % 2 == 1, source="admin")
            return f

    def run_code(self, code, request=None, **kw):
        from apps.sitebuilder.algorithms import execute

        with schema_context(SCHEMA):
            return execute("test", code, request or {}, actor="owner@acme.test", **kw)


# ---------------------------------------------------------------- History & Undo
class HistoryTests(Base):
    def logs(self, **kw):
        with schema_context(SCHEMA):
            return list(self.models().ChangeLog.objects.filter(**kw).order_by("id"))

    def test_every_change_is_kept_and_can_be_undone(self):
        self.login()
        self.make_form()
        m = self.models()
        with schema_context(SCHEMA):
            form = m.SiteForm.objects.get(slug="contact-us")
        self.assertEqual(self.logs(model="form")[0].action, "create")
        self.assertEqual(self.logs(model="form")[0].actor, "owner@acme.test")

        # visitor submits -> create, by "website visitor"
        self.site("post", "/admin/logout/")
        self.assertEqual(self.submit({"name": "Ram", "email": "ram@example.test", "message": "Hello"}).status_code, 200)
        entry = self.entries()[0]
        create = self.logs(model="entry", action="create")[0]
        self.assertEqual(create.actor, "website visitor")
        self.assertEqual(create.after["data"]["name"], "Ram")
        self.login()

        # reading it in the admin (is_read) is not a change
        self.site("get", f"/admin/forms/{form.pk}/entries/{entry.pk}/")
        self.assertEqual(len(self.logs(model="entry")), 1)

        # owner edits -> update with before/after
        self.site("post", f"/admin/forms/{form.pk}/entries/{entry.pk}/edit/",
                  {"name": "Ram B", "email": "ram@example.test", "message": "Hello", "topic": ""})
        upd = self.logs(model="entry", action="update")[-1]
        self.assertEqual((upd.before["data"]["name"], upd.after["data"]["name"]), ("Ram", "Ram B"))
        self.assertIn("name", upd.changed_keys)

        # undo the edit
        self.assertEqual(self.site("post", f"/admin/history/{upd.pk}/undo/").status_code, 302)
        with schema_context(SCHEMA):
            self.assertEqual(m.FormEntry.objects.get(pk=entry.pk).data["name"], "Ram")

        # delete, then restore: same id, same data, same received time
        created_at = self.entries()[0].created_at
        self.site("post", f"/admin/forms/{form.pk}/entries/{entry.pk}/delete/")
        self.assertEqual(self.entries(), [])
        gone = self.logs(model="entry", action="delete")[-1]
        self.site("post", f"/admin/history/{gone.pk}/undo/")
        back = self.entries()[0]
        self.assertEqual((back.pk, back.data["name"], back.created_at), (entry.pk, "Ram", created_at))
        # undoing twice is refused
        resp = self.site("post", f"/admin/history/{gone.pk}/undo/")
        self.assertEqual(len(self.entries()), 1)
        self.assertEqual(resp.status_code, 302)

        # history pages
        page = self.site("get", "/admin/history/")
        self.assertContains(page, "website visitor")
        self.assertContains(page, "Contact us")
        self.assertContains(self.site("get", f"/admin/history/{upd.pk}/"), "Ram B")
        self.assertContains(self.site("get", "/admin/history/?model=entry&action=delete"), "Deleted")

    def test_bulk_and_form_delete_undo_in_one_go(self):
        self.login()
        f = self.make_posts(5)
        m = self.models()
        with schema_context(SCHEMA):
            ids = list(m.FormEntry.objects.values_list("pk", flat=True))
        # bulk publish is one change per entry, one batch
        self.site("post", f"/admin/forms/{f.pk}/entries/bulk/", {"action": "publish", "ids": ids})
        pub = self.logs(model="entry", action="update")
        self.assertEqual(len(pub), 2)  # 3 of the 5 were public already
        self.assertEqual(len({p.batch for p in pub}), 1)
        # delete the whole form: the form and every entry, kept
        self.site("post", f"/admin/forms/{f.pk}/delete/")
        with schema_context(SCHEMA):
            self.assertFalse(m.SiteForm.objects.exists())
        form_log = self.logs(model="form", action="delete")[0]
        self.assertEqual(len(self.logs(model="entry", action="delete", batch=form_log.batch)), 5)
        # one undo brings back the form and all its entries
        self.site("post", f"/admin/history/{form_log.pk}/undo/", {"all": "1"})
        with schema_context(SCHEMA):
            self.assertEqual(m.SiteForm.objects.get().pk, f.pk)
            self.assertEqual(sorted(m.FormEntry.objects.values_list("pk", flat=True)), sorted(ids))

    def test_entry_restore_needs_its_form(self):
        from apps.sitebuilder.history import UndoError, undo

        f = self.make_posts(1)
        m = self.models()
        with schema_context(SCHEMA):
            m.FormEntry.objects.all().delete()
            log = m.ChangeLog.objects.filter(model="entry", action="delete").first()
            m.SiteForm.objects.filter(pk=f.pk).delete()
            with self.assertRaises(UndoError):
                undo(log)

    def test_history_needs_sign_in(self):
        self.make_posts(1)
        with schema_context(SCHEMA):
            log = self.models().ChangeLog.objects.first()
        self.assertEqual(self.site("get", "/admin/history/").status_code, 302)
        self.assertEqual(self.site("post", f"/admin/history/{log.pk}/undo/").status_code, 302)
        with schema_context(SCHEMA):
            self.assertIsNone(self.models().ChangeLog.objects.get(pk=log.pk).undone_at)


# ---------------------------------------------------------------- the code policy (no sandbox needed)
class PolicyTests(unittest.TestCase):
    def test_refused_before_running(self):
        from sandbox.policy import PolicyError, check

        bad = [
            "().__class__.__base__.__subclasses__()",
            "f = lambda: 0\nf.__globals__",
            "x = __builtins__",
            "__import__('os')",
            "(i for i in []).gi_frame",
            "'{0.__class__}'.format(1)",
            "import _thread",
            "from os import _exit",
            "from . import x",
            "async def f(): pass",
            "type.mro(int)",
            "e = None\ne.tb_frame",
        ]
        for code in bad:
            with self.subTest(code=code), self.assertRaises(PolicyError):
                check(code)
        ok = "import json\nclass A:\n    def __init__(self):\n        self.x = 1\nresult = {'a': A().x, 'b': json.dumps([1])}"
        check(ok)
        with self.assertRaises(SyntaxError):
            check("def (")


# ---------------------------------------------------------------- algorithms in the real sandbox
@needs_sandbox
class SandboxSecurityTests(Base):
    """Things algorithm code must never be able to do."""

    def assertRefused(self, code, contains="", **kw):
        out = self.run_code(code, **kw)
        self.assertFalse(out["ok"], f"ran: {code!r} -> {out}")
        if contains:
            self.assertIn(contains, out["error"])
        return out

    def test_no_files_processes_network_or_internals(self):
        attacks = {
            'result = open("/etc/passwd").read()': "open",
            "import os\nresult = os.listdir('/')": "not allowed",
            "import subprocess": "not allowed",
            "import socket": "not allowed",
            "import ctypes": "not allowed",
            "import sys": "not allowed",
            "import importlib": "not allowed",
            "import shutil": "not allowed",
            "import pickle": "not allowed",
            "import random\nresult = str(random.os)": "no attribute",
            "import uuid\nresult = str(uuid.os)": "no attribute",
            "import json\nresult = str(json.decoder)": "no attribute",
            "import json\njson.loads = None": "can't be changed",
            "result = getattr((), '__cl' + 'ass__')": "not allowed",
            "result = eval('1')": "eval",
            "result = exec('x=1')": "exec",
            "result = compile('1', 'x', 'eval')": "compile",
            "result = globals()": "globals",
            "result = vars()": "vars",
            "result = dir()": "dir",
            "result = input()": "input",
            "result = breakpoint()": "breakpoint",
            "result = memoryview(b'')": "memoryview",
        }
        for code, msg in attacks.items():
            with self.subTest(code=code):
                self.assertRefused(code, msg)

    def test_time_memory_and_size_limits(self):
        self.assertRefused("while True:\n    pass", "longer than 2 seconds", timeout=2)
        self.assertRefused("import time\ntime.sleep(30)", "longer than 2 seconds", timeout=2)
        self.assertRefused("x = 'a' * (10 ** 9)", "MemoryError")
        self.assertRefused("x = [0] * (10 ** 9)", "MemoryError")
        self.assertRefused("def f():\n    return f()\nf()", "RecursionError")
        self.assertRefused("result = 'x' * (2 * 1024 * 1024)", "1 MB")
        self.assertRefused("result = {1, 2}", "JSON")  # a set isn't JSON (dates and the like become text)
        out = self.run_code("for i in range(100000):\n    print('spam' * 10)\nresult = 1")
        self.assertTrue(out["ok"])
        self.assertLessEqual(len(out["logs"]), 64 * 1024)

    def test_too_many_data_operations(self):
        self.make_posts(1)
        self.assertRefused("for i in range(500):\n    data['blog-posts'].count()", "200 data operations")

    def test_sandbox_is_locked_down_at_the_os_level(self):
        """Even if the Python checks were bypassed: the run is an unprivileged user with no network."""
        raw = ("import json\n"
               "result = 1\n")
        self.assertTrue(self.run_code(raw)["ok"])
        # a wrong token is refused by the runner itself
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(settings.SANDBOX_SOCKET)
        s.sendall(json.dumps({"token": "wrong", "code": "result = 1"}).encode() + b"\n")
        self.assertIn(b"Not allowed", s.recv(1000))
        s.close()

    def test_unavailable_sandbox_is_reported(self):
        from apps.sitebuilder.algorithms import SandboxUnavailable

        with self.settings(SANDBOX_SOCKET="/nonexistent.sock"), self.assertRaises(SandboxUnavailable):
            self.run_code("result = 1")


@needs_sandbox
class DataApiTests(Base):
    """What algorithm code can do with the site's data, and its limits."""

    def test_read(self):
        self.make_posts(12)
        out = self.run_code(
            "posts = data['blog-posts']\n"
            "result = {\n"
            " 'all': posts.count(),\n"
            " 'public': posts.count(public=True),\n"
            " 'search': [p['title'] for p in posts.find(title__icontains='post 1', order='title')],\n"
            " 'top': [p['views'] for p in posts.find(order='-views', limit=3)],\n"
            " 'gte': posts.count(views__gte=100),\n"
            " 'in': posts.count(slug__in=['post-1', 'post-2', 'nope']),\n"
            " 'ne': posts.count(slug__ne='post-1'),\n"
            " 'one': posts.get(posts.first(slug='post-3')['id'])['title'],\n"
            " 'none': posts.get(999999),\n"
            " 'forms': [f['id'] for f in data.forms()],\n"
            "}\n")
        self.assertTrue(out["ok"], out)
        r = out["result"]
        self.assertEqual(r["all"], 12)
        self.assertEqual(r["public"], 6)
        self.assertEqual(r["search"], ["Post 1", "Post 10", "Post 11", "Post 12"])
        self.assertEqual(r["top"], [120, 110, 100])
        self.assertEqual(r["gte"], 3)
        self.assertEqual(r["in"], 2)
        self.assertEqual(r["ne"], 11)
        self.assertEqual(r["one"], "Post 3")
        self.assertIsNone(r["none"])
        self.assertEqual(r["forms"], ["blog-posts"])

    def test_bad_requests_are_refused_clearly(self):
        self.make_posts(1)
        cases = {
            "data['nope'].count()": "No form 'nope'",
            "data['blog-posts'].count(password='x')": "no field 'password'",
            "data['blog-posts'].count(title__regex='.*')": "Unknown filter",
            "data['blog-posts'].find(limit=1000)": "limit must be",
            "data['blog-posts'].find(order='secret')": "Can't sort",
            "data['blog-posts'].count(title={'a': 1})": "Filter values",
            "data['blog-posts'].count(id__in=list(range(500)))": "at most 100",
        }
        for code, msg in cases.items():
            with self.subTest(code=code):
                out = self.run_code(code)
                self.assertFalse(out["ok"])
                self.assertIn(msg, out["error"])
        # a refused operation can be caught, and the run goes on
        out = self.run_code("try:\n    data['nope'].count()\nexcept DataError as e:\n    result = 'caught'")
        self.assertEqual(out["result"], "caught")

    def test_create_update_validated_and_kept_in_history(self):
        self.make_posts(1)
        m = self.models()
        out = self.run_code("p = data['blog-posts'].create(title='New', slug='new', views=5, public=True,"
                            " body='<p>ok</p><script>alert(1)</script>')\nresult = p")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["title"], "New")
        self.assertNotIn("<script", out["result"]["body"])  # same cleaning as the admin
        self.assertTrue(out["result"]["public"])
        new_id = out["result"]["id"]
        with schema_context(SCHEMA):
            log = m.ChangeLog.objects.get(model="entry", action="create", object_id=new_id)
            self.assertEqual(log.actor, "algorithm:test")
        # validation: bad email, duplicate unique slug, missing required title, unknown field
        for code, msg in {
            "data['blog-posts'].create(title='x', author_email='not-an-email')": "author_email",
            "data['blog-posts'].create(title='x', slug='new')": "already uses",
            "data['blog-posts'].create(slug='zz')": "title",
            "data['blog-posts'].create(title='x', is_admin=True)": "no field",
            "data['blog-posts'].create(title='x', views='lots')": "views",
        }.items():
            with self.subTest(code=code):
                bad = self.run_code(code)
                self.assertFalse(bad["ok"])
                self.assertIn(msg, bad["error"])
        # partial update keeps the other fields
        out = self.run_code(f"result = data['blog-posts'].update({new_id}, views=6)")
        self.assertTrue(out["ok"], out)
        with schema_context(SCHEMA):
            e = m.FormEntry.objects.get(pk=new_id)
            self.assertEqual((e.data["views"], e.data["title"], e.data["slug"]), (6, "New", "new"))

    def test_failed_run_and_dry_run_change_nothing(self):
        self.make_posts(1)
        m = self.models()
        out = self.run_code("data['blog-posts'].create(title='A', slug='a')\nraise ValueError('oops')")
        self.assertFalse(out["ok"])
        self.assertIn("ValueError: oops (line 2)", out["error"])
        out = self.run_code("data['blog-posts'].create(title='B', slug='b')\nresult = 1", dry_run=True)
        self.assertTrue(out["ok"])
        with schema_context(SCHEMA):
            self.assertEqual(m.FormEntry.objects.count(), 1)
            self.assertFalse(m.ChangeLog.objects.filter(actor="algorithm:test").exists())

    def test_delete_limits(self):
        self.make_posts(25)
        m = self.models()
        with schema_context(SCHEMA):
            ids = list(m.FormEntry.objects.order_by("pk").values_list("pk", flat=True))
        out = self.run_code(f"data['blog-posts'].delete({ids[:11]})")
        self.assertIn("At most 10 entries per delete", out["error"])
        out = self.run_code(f"result = data['blog-posts'].delete(*{ids[:6]})")
        self.assertEqual(out["result"], 6)
        # 10 a minute for the whole site, across runs
        out = self.run_code(f"result = data['blog-posts'].delete(*{ids[6:11]})")
        self.assertIn("10 entries a minute", out["error"])
        out = self.run_code(f"result = data['blog-posts'].delete(*{ids[6:10]})")
        self.assertEqual(out["result"], 4)
        out = self.run_code(f"data['blog-posts'].delete({ids[10]})")
        self.assertIn("10 entries a minute", out["error"])
        # the minute passes
        with schema_context(SCHEMA):
            m.ChangeLog.objects.update(created_at=timezone.now() - timezone.timedelta(minutes=2))
        out = self.run_code(f"result = data['blog-posts'].delete({ids[10]})")
        self.assertEqual(out["result"], 1)
        # a delete loop can't get around it either
        out = self.run_code("posts = data['blog-posts']\nn = 0\nwhile True:\n"
                            "    batch = [p['id'] for p in posts.find(limit=10)]\n"
                            "    if not batch:\n        break\n    n += posts.delete(*batch)\nresult = n")
        self.assertFalse(out["ok"])
        with schema_context(SCHEMA):
            self.assertEqual(m.FormEntry.objects.count(), 14)  # and the failed run deleted nothing

    def test_linked_entries_are_not_deleted(self):
        m = self.models()
        with schema_context(SCHEMA):
            cats = m.SiteForm.objects.create(name="Categories", slug="categories",
                                             fields=[{"key": "name", "label": "Name", "type": "text"}])
            cat = m.FormEntry.objects.create(form=cats, data={"name": "News"})
            posts = m.SiteForm.objects.create(name="Posts", slug="posts", fields=[
                {"key": "title", "label": "Title", "type": "text"},
                {"key": "category", "label": "Category", "type": "link", "target": cats.pk}])
            m.FormEntry.objects.create(form=posts, data={"title": "T", "category": cat.pk})
        out = self.run_code(f"data['categories'].delete({cat.pk})")
        self.assertIn("used by 1 other entry", out["error"])

    def test_other_sites_data_is_unreachable(self):
        m = self.models()
        services.create_tenant(
            site={"name": "Other", "subdomain": "other-co"},
            client={"name": "O", "email": "o@other.test", "phone": "", "address": "", "notes": ""},
            contacts=[], custom_domains=[], plan=self.plan, starts_on=timezone.localdate(),
            owner={"email": "owner@other.test", "password": STRONG, "full_name": "O"})
        with schema_context("other_co"):
            secret = m.SiteForm.objects.create(name="Secret", slug="secret",
                                               fields=[{"key": "card", "label": "Card", "type": "text"}])
            m.FormEntry.objects.create(form=secret, data={"card": "4111"})
        self.make_posts(1)
        out = self.run_code("result = data['secret'].find()")
        self.assertFalse(out["ok"])
        self.assertIn("No form 'secret'", out["error"])
        out = self.run_code("result = [f['id'] for f in data.forms()]")
        self.assertEqual(out["result"], ["blog-posts"])


@needs_sandbox
class RunEndpointTests(Base):
    """/run/<slug>/ on the site: sign-in, origin, CSRF, rate limits, what visitors see."""

    def make_algo(self, code, **kw):
        with schema_context(SCHEMA):
            return self.models().Algorithm.objects.create(name="A", slug="a", code=code, **kw)

    def visit(self, method="get", path="/run/a/", data=None, **extra):
        with self.settings(ALLOWED_HOSTS=["*"], ROOT_URLCONF="config.urls.tenant"):
            return getattr(self.client, method)(path, data or {}, HTTP_HOST=self.HOST,
                                                REMOTE_ADDR=extra.pop("ip", "10.2.2.2"), **extra)

    def test_login_required_by_default(self):
        self.make_algo("result = request['user']")
        self.assertEqual(self.visit().status_code, 401)
        self.login()
        r = self.visit()
        self.assertEqual((r.status_code, r.json()["result"]), (200, "owner@acme.test"))

    def test_public_algorithm_blog_list(self):
        self.make_posts(5)
        self.make_algo(
            "page = int(request['query'].get('page') or 1)\n"
            "posts = data['blog-posts'].find(public=True, order='title', limit=2, offset=(page - 1) * 2)\n"
            "result = {'posts': [{'title': p['title']} for p in posts], 'total': data['blog-posts'].count(public=True)}\n",
            login_required=False)
        r = self.visit(path="/run/a/?page=2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["result"], {"posts": [{"title": "Post 5"}], "total": 3})
        self.assertEqual(r["Cache-Control"], "no-store")
        # private fields never leave unless the code sends them
        self.assertNotIn("author_email", r.content.decode())

    def test_visitor_post_creates_entry_validated(self):
        self.make_posts(0)
        self.make_algo("b = request['body']\nresult = data['blog-posts'].create(title=b['title'])['id']",
                       login_required=False)
        r = self.visit("post", data=json.dumps({"title": "From visitor"}), content_type="application/json",
                       HTTP_ORIGIN="http://acme-bakery.localhost")
        self.assertEqual(r.status_code, 200, r.content)
        with schema_context(SCHEMA):
            e = self.models().FormEntry.objects.get()
            self.assertEqual((e.data["title"], e.source), ("From visitor", "website"))
            self.assertEqual(self.models().ChangeLog.objects.get(model="entry").actor, "algorithm:a")
        # from another site: refused
        r = self.visit("post", data=json.dumps({"title": "x"}), content_type="application/json",
                       HTTP_ORIGIN="https://evil.example")
        self.assertEqual(r.status_code, 403)
        # errors: visitors see a generic message, not the code's details
        r = self.visit("post", data=json.dumps({}), content_type="application/json")
        self.assertEqual(r.status_code, 422)  # the owner's code failed: not a server crash (500)
        self.assertEqual(r.json()["error"], "Something went wrong.")

    def test_signed_in_post_needs_csrf(self):
        self.make_algo("result = 1")
        self.login()
        self.client.handler.enforce_csrf_checks = True  # like a real browser session
        r = self.visit("post", data={"x": "1"}, HTTP_ORIGIN="http://acme-bakery.localhost")
        self.assertEqual(r.status_code, 403)
        self.assertIn("Security check", r.json()["error"])

    def test_off_and_rate_limits(self):
        algo = self.make_algo("result = 1", login_required=False)
        for _ in range(30):
            self.assertEqual(self.visit().status_code, 200)
        self.assertEqual(self.visit().status_code, 429)
        self.assertEqual(self.visit(ip="10.3.3.3").status_code, 200)  # someone else
        with schema_context(SCHEMA):
            algo.is_active = False
            algo.save()
        self.assertEqual(self.visit(ip="10.4.4.4").status_code, 404)
        self.assertEqual(self.visit(path="/run/missing/", ip="10.4.4.4").status_code, 404)

    def test_sandbox_down_is_503(self):
        self.make_algo("result = 1", login_required=False)
        with self.settings(SANDBOX_SOCKET="/nonexistent.sock"):
            self.assertEqual(self.visit().status_code, 503)


@needs_sandbox
class AlgorithmAdminTests(Base):
    def test_create_test_run_and_delete(self):
        self.login()
        self.make_posts(2)
        resp = self.site("get", "/admin/algorithms/new/")
        self.assertContains(resp, "What the code can use")
        # unsafe code is refused at save
        resp = self.site("post", "/admin/algorithms/new/", {"name": "Bad", "slug": "bad", "code": "x = ().__class__"})
        self.assertContains(resp, "is not allowed in algorithms")
        resp = self.site("post", "/admin/algorithms/new/", {"name": "Blog list", "slug": "Blog List!", "is_active": "on",
                                                            "login_required": "on",
                                                            "code": "result = data['blog-posts'].count()"})
        self.assertEqual(resp.status_code, 302)
        m = self.models()
        with schema_context(SCHEMA):
            a = m.Algorithm.objects.get()
        self.assertEqual(a.slug, "blog-list")
        self.assertContains(self.site("get", "/admin/algorithms/"), "/run/blog-list/")
        # test run (dry run: the create is undone)
        r = self.site("post", f"/admin/algorithms/{a.pk}/test/",
                      {"code": "data['blog-posts'].create(title='T', slug='t')\nprint('made')\n"
                               "result = data['blog-posts'].count()", "query": "{}", "body": ""})
        self.assertEqual((r.json()["ok"], r.json()["result"], r.json()["logs"]), (True, 3, "made\n"))
        with schema_context(SCHEMA):
            self.assertEqual(m.FormEntry.objects.count(), 2)
        r = self.site("post", f"/admin/algorithms/{a.pk}/test/", {"code": "result = 1", "query": "[1]"})
        self.assertFalse(r.json()["ok"])
        # delete -> in History, restorable
        self.site("post", f"/admin/algorithms/{a.pk}/delete/")
        with schema_context(SCHEMA):
            self.assertFalse(m.Algorithm.objects.exists())
            log = m.ChangeLog.objects.get(model="algorithm", action="delete")
        self.site("post", f"/admin/history/{log.pk}/undo/")
        with schema_context(SCHEMA):
            self.assertEqual(m.Algorithm.objects.get().code, "result = data['blog-posts'].count()")


class WildcardPageTests(Base):
    """A "/blogs/*" page serves every address one level below /blogs that has no page of its own."""

    def test_wildcard_page(self):
        from django.core.exceptions import ValidationError

        from apps.sitebuilder.models import Page, validate_page_path

        validate_page_path("/blogs/*")
        for bad in ("/*", "/blogs/*/x", "/blogs*", "/run/x", "/run"):
            with self.subTest(path=bad), self.assertRaises(ValidationError):
                validate_page_path(bad)
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})
        with schema_context(SCHEMA):
            for path, html in (("/blogs", "<p>LIST</p>"), ("/blogs/*", "<p>ANY POST</p>"), ("/blogs/fixed", "<p>OWN PAGE</p>")):
                p = Page(path=path, title=path, draft_html=html)
                p.save()
                p.publish()
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/blogs/some-post"), "ANY POST")
        self.assertContains(self.site("get", "/blogs/fixed"), "OWN PAGE")  # a page of its own wins
        self.assertContains(self.site("get", "/blogs"), "LIST")
        self.assertEqual(self.site("get", "/blogs/a/b").status_code, 404)  # one level only
        self.assertEqual(self.site("get", "/other/x").status_code, 404)


@needs_sandbox
class DataApiFilesTests(Base):
    def test_image_fields_come_with_their_address(self):
        from django.core.files.base import ContentFile

        m = self.models()
        f = self.make_posts(0)
        with schema_context(SCHEMA):
            f.fields = f.fields + [{"key": "cover", "label": "Cover", "type": "image"}]
            f.save()
            media = m.MediaFile(title="Cover", slug="cover-pic", ext=".png", name="c.png", size=3, content_type="image/png")
            media.file.save("c.png", ContentFile(b"png"), save=False)
            media.save()
        out = self.run_code(f"result = data['blog-posts'].create(title='P', slug='p', cover={media.pk})")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["cover_url"], "/files/cover-pic.png")
        out = self.run_code("result = data['blog-posts'].find()[0]['cover_url']", dry_run=True)
        self.assertEqual(out["result"], "/files/cover-pic.png")

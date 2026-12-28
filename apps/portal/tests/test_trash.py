"""Deleted pages go to the Trash: off the site, address freed, restorable, or deleted forever."""
from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base


class PageTrashTests(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.site("post", "/admin/pages/live/", {"live": "home"})

    def Page(self):
        return self.models().Page

    def make(self, path, title="About", html="<p>ABOUT PAGE</p>"):
        with schema_context(SCHEMA):
            p = self.Page()(path=path, title=title, draft_html=html)
            p.save()
            p.publish("owner@acme.test")
            return p

    def get(self, pk):
        with schema_context(SCHEMA):
            return self.Page().all_objects.get(pk=pk)

    def test_delete_moves_to_trash_and_restore_brings_it_back(self):
        p = self.make("/about")
        self.assertContains(self.site("get", "/about"), "ABOUT PAGE")
        r = self.site("post", f"/admin/pages/{p.pk}/delete/")
        self.assertRedirects(r, "/admin/pages/", fetch_redirect_response=False)
        t = self.get(p.pk)
        self.assertTrue(t.in_trash)
        self.assertEqual(t.trashed_path, "/about")
        self.assertEqual(t.deleted_by, "owner@acme.test")
        # off the site, out of the list, sitemap and editor; in the Trash
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/about").status_code, 404)
        self.assertNotIn("/about", self.site("get", "/sitemap.xml").content.decode())
        self.login()
        self.assertNotContains(self.site("get", "/admin/pages/"), "/about<")
        self.assertEqual(self.site("get", f"/admin/pages/{p.pk}/").status_code, 404)
        trash = self.site("get", "/admin/pages/trash/")
        self.assertContains(trash, "/about")
        self.assertEqual(self.site("get", "/admin/pages/").context["trash_count"], 1)
        # restore: same page, same content and versions, same address, live again
        r = self.site("post", f"/admin/pages/{p.pk}/restore/")
        self.assertRedirects(r, f"/admin/pages/{p.pk}/", fetch_redirect_response=False)
        back = self.get(p.pk)
        self.assertEqual((back.path, back.in_trash, back.html), ("/about", False, "<p>ABOUT PAGE</p>"))
        with schema_context(SCHEMA):
            self.assertEqual(self.models().Revision.for_object(back).count(), 1)
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/about"), "ABOUT PAGE")

    def test_address_is_free_while_in_trash_and_restore_avoids_clashes(self):
        old = self.make("/about")
        self.site("post", f"/admin/pages/{old.pk}/delete/")
        r = self.site("post", "/admin/pages/new/", {"title": "New about", "path": "/about", "html": "<p>NEW</p>",
                                                    "css": "", "js": "", "description": ""})
        self.assertEqual(r.status_code, 302)
        self.site("post", f"/admin/pages/{old.pk}/restore/")
        self.assertEqual(self.get(old.pk).path, "/about-restored")
        self.site("post", "/admin/logout/")
        self.assertContains(self.site("get", "/about-restored"), "ABOUT PAGE")

    def test_system_pages_cannot_be_deleted(self):
        with schema_context(SCHEMA):
            home = self.Page().objects.get(role="home")
        self.site("post", f"/admin/pages/{home.pk}/delete/")
        self.assertFalse(self.get(home.pk).in_trash)

    def test_delete_forever_and_empty_trash(self):
        a, b, keep = self.make("/a", "A"), self.make("/b", "B"), self.make("/c", "C")
        # only trashed pages can be deleted forever
        self.assertEqual(self.site("post", f"/admin/pages/{keep.pk}/delete-forever/").status_code, 404)
        for p in (a, b):
            self.site("post", f"/admin/pages/{p.pk}/delete/")
        self.site("post", f"/admin/pages/{a.pk}/delete-forever/")
        with schema_context(SCHEMA):
            P = self.Page()
            self.assertFalse(P.all_objects.filter(pk=a.pk).exists())
            self.assertEqual(self.models().Revision.objects.filter(kind="page", object_id=a.pk).count(), 0)
        self.site("post", "/admin/pages/trash/empty/")
        with schema_context(SCHEMA):
            self.assertFalse(P.all_objects.filter(pk=b.pk).exists())
            self.assertTrue(P.objects.filter(pk=keep.pk).exists())
        self.assertContains(self.site("get", "/admin/pages/trash/"), "The Trash is empty")

    def test_history_records_it_and_can_undo_the_trash(self):
        p = self.make("/about")
        self.site("post", f"/admin/pages/{p.pk}/delete/")
        with schema_context(SCHEMA):
            log = self.models().ChangeLog.objects.filter(model="page", object_id=p.pk).order_by("id").last()
        self.assertEqual(log.after["trashed_path"], "/about")
        self.site("post", f"/admin/history/{log.pk}/undo/")
        self.assertEqual(self.get(p.pk).path, "/about")
        self.assertFalse(self.get(p.pk).in_trash)

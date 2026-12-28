"""Design dashboard: Default or My own design, made from widgets."""
import json
from datetime import timedelta

from django.utils import timezone
from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base


class DashboardDesignTests(Base):
    def setUp(self):
        super().setUp()
        self.login()
        self.posts = self.make_posts(4)

    def save(self, mode, widgets):
        return self.site("post", "/admin/dashboard/design/", {"mode": mode, "widgets": json.dumps(widgets)})

    def cfg(self):
        with schema_context(SCHEMA):
            return self.models().SiteSettings.load()

    def test_default_is_unchanged_until_you_choose(self):
        r = self.site("get", "/admin/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("sites/admin/dashboard.html", [t.name for t in r.templates])
        self.assertContains(r, "/admin/dashboard/design/")
        r = self.site("get", "/admin/dashboard/design/")
        self.assertEqual(r.status_code, 200)
        design = r.context["design"]
        self.assertTrue(design["widgets"])  # a starting layout to edit
        self.assertEqual({f["slug"] for f in design["forms"]}, {"blog-posts"})

    def test_own_design_shows_widgets_with_this_sites_numbers(self):
        m = self.models()
        with schema_context(SCHEMA):
            old = m.FormEntry.objects.first()
            m.FormEntry.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=20))
        r = self.save("custom", [
            {"type": "stat", "title": "This week", "form": "blog-posts", "period": "7d"},
            {"type": "stat", "title": "Public posts", "form": "blog-posts", "period": "all", "filter": "public"},
            {"type": "chart", "form": "all", "days": 30},
            {"type": "recent", "form": "blog-posts", "limit": 3},
            {"type": "links", "links": [{"label": "Data", "url": "/admin/data/"}, {"label": "Bad", "url": "javascript:alert(1)"}]},
            {"type": "note", "text": "Call <b>Ram</b>\nTomorrow"},
            {"type": "html", "html": "<p id=hello>Hi</p><script>parent.document.title='x'</script>", "height": 200},
            {"type": "pages"}, {"type": "plan"},
        ])
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.cfg().dashboard_mode, "custom")
        r = self.site("get", "/admin/")
        self.assertIn("sites/admin/dashboard_custom.html", [t.name for t in r.templates])
        ws = r.context["widgets"]
        self.assertEqual([w["type"] for w, _ in ws], ["stat", "stat", "chart", "recent", "links", "note", "html", "pages", "plan"])
        self.assertEqual(ws[0][1]["value"], 3)        # one post is 20 days old
        self.assertEqual(ws[1][1]["value"], 2)        # posts 1 and 3 are public
        self.assertEqual(ws[2][1]["total"], 4)
        self.assertEqual(len(ws[2][1]["bars"]), 30)
        self.assertEqual(len(ws[3][1]["items"]), 3)
        self.assertEqual(ws[4][0]["links"], [{"label": "Data", "url": "/admin/data/"}])  # javascript: dropped
        html = r.content.decode()
        self.assertIn("Call &lt;b&gt;Ram&lt;/b&gt;<br>Tomorrow", html)      # notes are text, not HTML
        self.assertIn('sandbox="allow-scripts allow-popups"', html)          # own HTML: sandboxed, no same-origin
        self.assertNotIn("allow-same-origin", html.split('sandbox="allow-scripts allow-popups"')[1][:80])
        self.assertIn("srcdoc=", html)

    def test_bad_input_is_cleaned_or_refused(self):
        self.save("custom", [{"type": "stat", "form": "someone-elses", "period": "year", "size": "huge", "color": "red;x"},
                             {"type": "nope"}, "text", {"type": "chart", "days": 9999}])
        w = self.cfg().dashboard
        self.assertEqual(len(w), 2)
        self.assertEqual((w[0]["form"], w[0]["period"], w[0]["size"], w[0]["color"]), ("all", "7d", "third", "indigo"))
        self.assertEqual(w[1]["days"], 90)  # clamped
        r = self.save("custom", [{"type": "note"}] * 31)
        self.assertEqual(r.status_code, 200)
        self.assertIn("at most 30", r.context["error"])
        r = self.site("post", "/admin/dashboard/design/", {"mode": "custom", "widgets": "{not json"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["error"])
        self.assertEqual(len(self.cfg().dashboard), 2)  # unchanged
        r = self.save("weird", [])
        self.assertEqual(r.status_code, 200)

    def test_switch_back_to_default_keeps_your_design(self):
        self.save("custom", [{"type": "note", "text": "Keep me"}])
        self.save("default", [{"type": "note", "text": "Keep me"}])
        self.assertEqual(self.cfg().dashboard_mode, "default")
        self.assertEqual(self.cfg().dashboard[0]["text"], "Keep me")
        self.assertIn("sites/admin/dashboard.html", [t.name for t in self.site("get", "/admin/").templates])

    def test_empty_design_and_deleted_form(self):
        self.save("custom", [])
        self.assertContains(self.site("get", "/admin/"), "Your dashboard is empty")
        self.save("custom", [{"type": "recent", "form": "blog-posts"}])
        with schema_context(SCHEMA):
            self.models().SiteForm.objects.filter(slug="blog-posts").delete()
        r = self.site("get", "/admin/")  # falls back to all forms instead of crashing
        self.assertEqual(r.status_code, 200)

    def test_signed_out(self):
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/admin/dashboard/design/").status_code, 302)
        self.assertEqual(self.save("custom", []).status_code, 302)
        self.assertEqual(self.cfg().dashboard_mode, "default")

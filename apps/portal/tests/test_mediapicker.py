"""The file picker pop-up: paged library, search, upload, and the forms that use it."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django_tenants.utils import schema_context

from .test_algorithms import SCHEMA, Base

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\x81\x00\x00\x00\x00IEND\xaeB`\x82")


class MediaPickerTests(Base):
    def setUp(self):
        super().setUp()
        self.login()

    def add_files(self, n, ext=".png", prefix="Pic"):
        from django.core.files.base import ContentFile

        with schema_context(SCHEMA):
            M = self.models().MediaFile
            out = []
            for i in range(n):
                m = M(title=f"{prefix} {i}", slug=M.unique_slug(f"{prefix} {i}"), ext=ext, name=f"p{i}{ext}", size=2048)
                m.file.save(f"p{i}{ext}", ContentFile(PNG), save=False)
                m.save()
                out.append(m)
            return out

    def test_library_is_paged_filtered_and_searchable(self):
        self.add_files(65)
        self.add_files(3, ext=".pdf", prefix="Doc")
        d = self.site("get", "/admin/files/library.json").json()
        self.assertEqual((d["total"], d["pages"], d["page"], len(d["items"])), (65, 3, 1, 30))
        first = d["items"][0]
        self.assertEqual(set(first), {"id", "url", "title", "ext", "image", "size", "uploaded"})
        self.assertTrue(first["image"])
        self.assertEqual(first["size"], "2 KB")
        d3 = self.site("get", "/admin/files/library.json?page=3").json()
        self.assertEqual(len(d3["items"]), 5)
        self.assertEqual(self.site("get", "/admin/files/library.json?page=99").json()["page"], 3)
        self.assertEqual(self.site("get", "/admin/files/library.json?type=all").json()["total"], 68)
        self.assertEqual(self.site("get", "/admin/files/library.json?type=all&q=doc").json()["total"], 3)
        self.assertEqual(self.site("get", "/admin/files/library.json?q=Pic 6").json()["total"], 6)  # 6, 60–64
        # admin only
        self.site("post", "/admin/logout/")
        self.assertEqual(self.site("get", "/admin/files/library.json").status_code, 302)

    def test_upload_from_the_picker(self):
        r = self.site("post", "/admin/files/library/upload/",
                      {"type": "images", "files": [SimpleUploadedFile("Shop Front.png", PNG, "image/png"),
                                                   SimpleUploadedFile("notes.pdf", b"%PDF-1.4", "application/pdf"),
                                                   SimpleUploadedFile("evil.exe", b"MZ", "application/octet-stream")]})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual([i["title"] for i in d["items"]], ["Shop front"])
        self.assertEqual(len(d["errors"]), 2)  # not an image; type not allowed
        with schema_context(SCHEMA):
            self.assertEqual(self.models().MediaFile.objects.count(), 1)
        r = self.site("post", "/admin/files/library/upload/", {"type": "all", "files": [SimpleUploadedFile("notes.pdf", b"%PDF-1.4")]})
        self.assertEqual(r.json()["items"][0]["image"], False)
        self.assertEqual(self.site("post", "/admin/files/library/upload/", {}).status_code, 400)
        self.site("post", "/admin/logout/")
        r = self.site("post", "/admin/files/library/upload/", {"files": [SimpleUploadedFile("a.png", PNG)]})
        self.assertEqual(r.status_code, 302)  # signed out: nothing saved
        with schema_context(SCHEMA):
            self.assertEqual(self.models().MediaFile.objects.count(), 2)

    def test_upload_needs_csrf(self):
        self.client.handler.enforce_csrf_checks = True
        r = self.site("post", "/admin/files/library/upload/", {"files": [SimpleUploadedFile("a.png", PNG)]})
        self.assertEqual(r.status_code, 403)

    def test_choosers_use_the_picker_and_only_carry_the_chosen_file(self):
        files = self.add_files(40)
        chosen = files[5]
        m = self.models()
        with schema_context(SCHEMA):
            cfg = m.SeoSettings.load()
            cfg.share_image_id = chosen.pk
            cfg.save()
            f = m.SiteForm.objects.create(name="Gallery", slug="gallery", fields=[
                {"key": "name", "label": "Name", "type": "text", "required": True},
                {"key": "photo", "label": "Photo", "type": "image"},
                {"key": "brochure", "label": "Brochure", "type": "file"}])
        html = self.site("get", "/admin/seo/").content.decode()
        self.assertIn('data-media-pick=""', html)
        self.assertIn(f'value="{chosen.pk}" selected data-url="{chosen.url}"', html)
        self.assertNotIn(f'value="{files[6].pk}"', html)  # the others load in the pop-up
        # entry form: image and file fields are pickers; a picked file saves even though the page didn't list it
        html = self.site("get", f"/admin/forms/{f.pk}/entries/new/").content.decode()
        self.assertIn('data-media-type="images"', html)
        self.assertIn('data-media-type="all"', html)
        self.assertNotIn(f'value="{files[7].pk}"', html)
        r = self.site("post", f"/admin/forms/{f.pk}/entries/new/", {"name": "One", "photo": str(files[7].pk), "brochure": ""})
        self.assertEqual(r.status_code, 302)
        with schema_context(SCHEMA):
            self.assertEqual(m.FormEntry.objects.get(form=f).data["photo"], files[7].pk)
        # the layout carries the picker's settings
        self.assertIn('data-mp-library="/admin/files/library.json"', html)
        self.assertNotIn(' data-upload=', html.split("data-media-config")[1][:400])  # must not match siteadmin.js's [data-upload]

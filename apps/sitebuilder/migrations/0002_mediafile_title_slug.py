import os

from django.db import migrations, models


def fill(apps, schema_editor):
    from django.utils.text import slugify

    MediaFile = apps.get_model("sitebuilder", "MediaFile")
    used = set()
    for f in MediaFile.objects.all():
        stem, ext = os.path.splitext(f.name)
        base = slugify(stem) or "file"
        slug, n = base, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        f.title, f.slug, f.ext = stem[:150] or "File", slug, ext.lower()
        f.save(update_fields=["title", "slug", "ext"])


class Migration(migrations.Migration):
    dependencies = [("sitebuilder", "0001_initial")]

    operations = [
        migrations.AddField("mediafile", "title", models.CharField("File name", max_length=150, default="", help_text="A name that makes it easy to find later."), preserve_default=False),
        migrations.AddField("mediafile", "slug", models.CharField("Link", max_length=100, null=True)),
        migrations.AddField("mediafile", "ext", models.CharField(max_length=10, default=""), preserve_default=False),
        migrations.AddField("mediafile", "updated_at", models.DateTimeField(auto_now=True)),
        migrations.AlterField("mediafile", "name", models.CharField("Original file name", max_length=255)),
        migrations.RunPython(fill, migrations.RunPython.noop),
        migrations.AlterField("mediafile", "slug", models.SlugField("Link", max_length=100, unique=True, help_text="The file's address. Pages that use it break if you change it.")),
    ]

from django.db import migrations, models
from django.db.models import F


def copy_live_to_draft(apps, schema_editor):
    for name in ("Page", "Component"):
        Model = apps.get_model("sitebuilder", name)
        Model.objects.update(draft_html=F("html"), draft_css=F("css"), draft_js=F("js"), published_at=F("updated_at"))


class Migration(migrations.Migration):
    dependencies = [("sitebuilder", "0003_page_role_sitesettings")]

    operations = [
        *[
            op
            for model in ("page", "component")
            for op in (
                migrations.AddField(model, "draft_html", models.TextField(blank=True)),
                migrations.AddField(model, "draft_css", models.TextField(blank=True)),
                migrations.AddField(model, "draft_js", models.TextField(blank=True)),
                migrations.AddField(model, "published_at", models.DateTimeField(blank=True, null=True)),
            )
        ],
        migrations.CreateModel(
            name="Revision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=20)),
                ("object_id", models.PositiveBigIntegerField()),
                ("label", models.CharField(max_length=150)),
                ("html", models.TextField(blank=True)),
                ("css", models.TextField(blank=True)),
                ("js", models.TextField(blank=True)),
                ("created_by", models.CharField(blank=True, max_length=254)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at", "-id"],
                     "indexes": [models.Index(fields=["kind", "object_id", "-created_at"], name="sitebuilder_kind_163938_idx")]},
        ),
        migrations.RunPython(copy_live_to_draft, migrations.RunPython.noop),
    ]

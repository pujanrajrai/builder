from django.db import migrations, models

import apps.sitebuilder.models


def roles(apps, schema_editor):
    Page = apps.get_model("sitebuilder", "Page")
    Page.objects.filter(path="/").update(role="home", is_published=True)


class Migration(migrations.Migration):
    dependencies = [("sitebuilder", "0002_mediafile_title_slug")]

    operations = [
        migrations.AddField("page", "role", models.CharField(blank=True, choices=[("", "Page"), ("home", "Home page"), ("coming_soon", "Coming soon page")], db_index=True, default="", max_length=20)),
        migrations.AlterField("page", "path", models.CharField(blank=True, help_text="The page's address, e.g. /about-us. The home page is /.", max_length=200, unique=True, validators=[apps.sitebuilder.models.validate_page_path])),
        migrations.CreateModel(
            name="SiteSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("coming_soon", models.BooleanField(default=True, help_text="On: visitors see the Coming soon page. Off: your Home page is live.")),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.RunPython(roles, migrations.RunPython.noop),
    ]

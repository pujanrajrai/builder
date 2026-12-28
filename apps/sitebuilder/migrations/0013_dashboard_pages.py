"""The dashboard builder, rebuilt like the website builder: DashPage + DashComponent.

Admin screens become dashboard pages (/<slug>, their published versions kept); a screen that was
the home dashboard becomes the dashboard's home page (/). The menu & look designers are gone: their
settings stay in admin_menu / admin_theme, read once to write the starter code."""
import django.db.models.deletion
import django.db.models.manager
from django.db import migrations, models

import apps.sitebuilder.models


def screens_to_pages(apps, schema_editor):
    AdminScreen = apps.get_model("sitebuilder", "AdminScreen")
    DashPage = apps.get_model("sitebuilder", "DashPage")
    Revision = apps.get_model("sitebuilder", "Revision")
    SiteSettings = apps.get_model("sitebuilder", "SiteSettings")
    cfg = SiteSettings.objects.filter(pk=1).first()
    home_slug = cfg.dashboard_screen if cfg is not None and cfg.dashboard_mode == "screen" else ""
    for s in AdminScreen.objects.all():
        path = "/" if s.slug == home_slug else f"/{s.slug}"
        page = DashPage.objects.create(
            title=s.title, path=path, icon=s.icon or "grid", in_menu=s.in_menu,
            html=s.html, css=s.css, js=s.js, draft_html=s.draft_html, draft_css=s.draft_css, draft_js=s.draft_js,
            published_at=s.published_at, is_published=True)
        Revision.objects.filter(kind="screen", object_id=s.pk).update(kind="dpage", object_id=page.pk)
    if cfg is not None:
        if cfg.dashboard_mode == "screen":
            cfg.dashboard_mode = "default"
        if cfg.admin_menu_mode == "custom" and cfg.admin_menu:
            cfg.admin_menu = {**cfg.admin_menu, "mode": "custom"}  # so the starter code uses it
        cfg.save()


class Migration(migrations.Migration):
    dependencies = [("sitebuilder", "0012_usage_counter")]

    operations = [
        migrations.CreateModel(
            name="DashComponent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("draft_html", models.TextField(blank=True)),
                ("draft_css", models.TextField(blank=True)),
                ("draft_js", models.TextField(blank=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("name", models.CharField(max_length=100)),
                ("slug", models.SlugField(help_text='Used to insert it: <x-component name="slug"></x-component>', max_length=60, unique=True)),
                ("html", models.TextField(blank=True)),
                ("css", models.TextField(blank=True)),
                ("js", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="DashPage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("draft_html", models.TextField(blank=True)),
                ("draft_css", models.TextField(blank=True)),
                ("draft_js", models.TextField(blank=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("title", models.CharField(max_length=150)),
                ("path", models.CharField(help_text="Its address in your dashboard, like /shipments. / is the home.", max_length=200, unique=True, validators=[apps.sitebuilder.models.validate_dash_path])),
                ("use_layout", models.BooleanField(default=True, help_text="Shows the page inside your layout component (sidebar, top bar…).", verbose_name="Use the layout")),
                ("in_menu", models.BooleanField(default=True, help_text='Your sidebar can list these pages: <x-for each="pages" as="p">.', verbose_name="List in {{ pages }}")),
                ("icon", models.CharField(blank=True, default="grid", max_length=40)),
                ("html", models.TextField(blank=True)),
                ("css", models.TextField(blank=True)),
                ("js", models.TextField(blank=True)),
                ("is_published", models.BooleanField(default=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("deleted_by", models.CharField(blank=True, max_length=254)),
                ("trashed_path", models.CharField(blank=True, max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("algorithm", models.ForeignKey(blank=True, help_text="Runs on the server before the page is shown. What it returns is {{ data }}: use it to decide what to show.", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="sitebuilder.algorithm", verbose_name="Runs first")),
            ],
            options={"ordering": ["path"], "base_manager_name": "all_objects"},
            managers=[("objects", django.db.models.manager.Manager()), ("all_objects", django.db.models.manager.Manager())],
        ),
        migrations.AddField(model_name="sitesettings", name="own_dashboard", field=models.BooleanField(default=False)),
        migrations.RunPython(screens_to_pages, migrations.RunPython.noop),
        migrations.RemoveField(model_name="sitesettings", name="dashboard_screen"),
        migrations.RemoveField(model_name="sitesettings", name="admin_menu_mode"),
        migrations.AlterField(
            model_name="sitesettings", name="dashboard_mode",
            field=models.CharField(choices=[("default", "Default"), ("custom", "My own design")], default="default", max_length=10)),
        migrations.DeleteModel(name="AdminScreen"),
    ]

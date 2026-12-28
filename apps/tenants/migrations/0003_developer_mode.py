from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0002_client_contactperson_domain_created_at_domain_kind_and_more")]

    operations = [
        # On for every site (existing ones keep designing as before); a superadmin switches it off.
        migrations.AddField(model_name="tenant", name="developer_mode", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="tenant", name="developer_until",
                            field=models.DateTimeField(blank=True, null=True, help_text="Developer mode switches itself off at this time.")),
    ]

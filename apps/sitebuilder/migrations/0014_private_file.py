import uuid

from django.db import migrations, models

import apps.sitebuilder.models


class Migration(migrations.Migration):
    dependencies = [("sitebuilder", "0013_dashboard_pages")]

    operations = [
        migrations.CreateModel(
            name="PrivateFile",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("file", models.FileField(max_length=300, upload_to=apps.sitebuilder.models.private_upload_to)),
                ("name", models.CharField(max_length=255)),
                ("content_type", models.CharField(max_length=100)),
                ("size", models.PositiveBigIntegerField(default=0)),
                ("uploaded_by", models.CharField(blank=True, max_length=254)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-uploaded_at"]},
        ),
    ]

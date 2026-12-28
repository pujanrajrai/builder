from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sitebuilder", "0011_admin_builder"),
    ]

    operations = [
        migrations.CreateModel(
            name='UsageCounter',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.CharField(max_length=200)),
                ('window', models.BigIntegerField()),
                ('n', models.PositiveIntegerField(default=0)),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('key', 'window'), name='usage_counter_key_window')],
            },
        ),
    ]

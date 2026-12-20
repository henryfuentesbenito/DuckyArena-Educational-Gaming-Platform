from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ecomotor", "0015_installed_production_catalog")]

    operations = [
        migrations.AddField(
            model_name="xpevent",
            name="result_snapshot",
            field=models.JSONField(blank=True, null=True),
        ),
    ]

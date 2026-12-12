from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ecomotor", "0011_specialization_switch_event")]
    operations = [
        migrations.AlterField(
            model_name="specializationxpevent",
            name="id",
            field=models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID"),
        ),
    ]

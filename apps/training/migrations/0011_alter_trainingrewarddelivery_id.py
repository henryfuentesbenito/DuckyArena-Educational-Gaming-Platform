from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("training", "0010_training_reward_delivery")]
    operations = [
        migrations.AlterField(
            model_name="trainingrewarddelivery",
            name="id",
            field=models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID"),
        ),
    ]

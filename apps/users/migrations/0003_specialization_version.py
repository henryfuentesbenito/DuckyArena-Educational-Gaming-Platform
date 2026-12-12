from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('users', '0002_ecomotor_progress')]
    operations = [migrations.AddField(model_name='userprofileecomotor', name='specialization_version', field=models.PositiveBigIntegerField(default=0))]

from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('training', '0011_alter_trainingrewarddelivery_id')]
    operations = [migrations.AddField(model_name='dailycycle', name='xp_destination', field=models.CharField(max_length=100, null=True, blank=True, editable=False))]

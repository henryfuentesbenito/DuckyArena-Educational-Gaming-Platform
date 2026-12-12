from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('training', '0012_xp_destination')]
    operations = [migrations.AddField(model_name=name, name='xp_destination', field=models.CharField(max_length=100, null=True, blank=True, editable=False)) for name in ('dailyexerciseprogress', 'trainingattempt')]

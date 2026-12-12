from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('ecomotor','0014_reward_event')]
    operations = [migrations.CreateModel(name='InstalledProductionCatalog', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('key', models.CharField(max_length=32, unique=True)),
        ('version', models.CharField(max_length=32)),
        ('digest', models.CharField(max_length=64)),
        ('installed_at', models.DateTimeField(auto_now_add=True)),
    ])]

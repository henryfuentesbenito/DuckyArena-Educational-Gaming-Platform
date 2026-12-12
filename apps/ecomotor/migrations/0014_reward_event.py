from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('ecomotor','0013_confirmed_rank'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='RewardEvent', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('source', models.CharField(max_length=32)),
        ('fact_id', models.CharField(max_length=255)),
        ('payload_fingerprint', models.CharField(max_length=64)),
        ('rules_version', models.CharField(max_length=32)),
        ('status', models.CharField(max_length=16, choices=[('APPLIED','Applied'),('NO_REWARD','No reward')])),
        ('result_snapshot', models.JSONField()),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('user', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
    ], options={'constraints':[models.UniqueConstraint(fields=('source','fact_id','user'), name='ecomotor_reward_fact_unique')]})]

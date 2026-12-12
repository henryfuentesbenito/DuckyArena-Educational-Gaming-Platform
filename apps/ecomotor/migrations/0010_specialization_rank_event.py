from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('ecomotor', '0009_player_stat_plan')]
    operations = [migrations.CreateModel(name='SpecializationRankEvent', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('rank', models.CharField(max_length=16)),
        ('minimum_xp', models.PositiveBigIntegerField()),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('progress', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='rank_events', to='ecomotor.userspecializationprogress')),
        ('xp_event', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='rank_events', to='ecomotor.specializationxpevent')),
    ], options={'constraints': [models.UniqueConstraint(fields=['progress', 'rank'], name='ecomotor_rank_once')]})]

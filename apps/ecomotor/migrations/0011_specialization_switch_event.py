from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('ecomotor', '0010_specialization_rank_event'), ('users', '0003_specialization_version')]
    operations = [migrations.CreateModel(name='SpecializationSwitchEvent', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('operation_key', models.CharField(max_length=255)),
        ('expected_code', models.CharField(max_length=32)),
        ('target_code', models.CharField(max_length=32)),
        ('expected_version', models.PositiveBigIntegerField()),
        ('result', models.JSONField()),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('profile', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='users.userprofileecomotor')),
    ], options={'constraints': [models.UniqueConstraint(fields=['profile', 'operation_key'], name='ecomotor_switch_profile_key')]})]

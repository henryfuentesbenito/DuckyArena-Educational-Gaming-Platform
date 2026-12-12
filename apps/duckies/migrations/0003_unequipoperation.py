from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('duckies', '0002_rename_selected_historical_item_ducky_selected_outfit_and_more')]
    operations = [migrations.CreateModel(name='UnequipOperation', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('operation_key', models.CharField(max_length=255)),
        ('slot_code', models.CharField(max_length=40)),
        ('inventory_id_snapshot', models.PositiveBigIntegerField()),
        ('ducky', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='duckies.ducky')),
        ('history', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to='duckies.equipmenthistory')),
    ], options={'constraints': [models.UniqueConstraint(fields=('ducky','operation_key'), name='ducky_unequip_operation_unique')]})]

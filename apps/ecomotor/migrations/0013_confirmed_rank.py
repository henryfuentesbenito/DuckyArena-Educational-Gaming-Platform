from django.db import migrations, models
import django.db.models.deletion


def reconcile(apps, schema_editor):
    Progress = apps.get_model('ecomotor', 'UserSpecializationProgress')
    Event = apps.get_model('ecomotor', 'SpecializationRankEvent')
    alias = schema_editor.connection.alias
    thresholds = [('Junior',100), ('Middle',500), ('Senior',1500), ('Maestro',3000)]
    for progress in Progress.objects.using(alias).filter(specialization__code__in=['GAMER','DEVELOPER','CIBER','SISTEMAS','DATA_IA']).iterator():
        rank = ''
        for name, threshold in thresholds:
            if progress.domain_xp_total >= threshold:
                Event.objects.using(alias).get_or_create(progress_id=progress.pk, rank=name, defaults={'minimum_xp':threshold})
                rank = name
        Progress.objects.using(alias).filter(pk=progress.pk).update(confirmed_rank=rank)


class Migration(migrations.Migration):
    dependencies = [('ecomotor','0012_alter_specializationxpevent_id')]
    operations = [
        migrations.AddField(model_name='userspecializationprogress', name='confirmed_rank', field=models.CharField(max_length=16, blank=True, default='')),
        migrations.AlterField(model_name='specializationrankevent', name='xp_event', field=models.ForeignKey(to='ecomotor.specializationxpevent', on_delete=django.db.models.deletion.PROTECT, related_name='rank_events', null=True, blank=True)),
        migrations.RunPython(reconcile),
    ]

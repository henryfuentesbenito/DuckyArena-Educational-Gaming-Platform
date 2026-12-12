from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('quiz_games', '0006_gameplayer_avatar_body_gameplayer_avatar_clothes_and_more')]
    operations = [migrations.AddField(model_name='gameplayer', name='xp_destination', field=models.CharField(max_length=100, null=True, blank=True, editable=False))]

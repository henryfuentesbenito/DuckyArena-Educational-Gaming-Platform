from io import StringIO
from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from apps.duckies.models import Item
from apps.users.models import UserProfileEcomotor

class P3CandidateTests(TestCase):
    @override_settings(REQUIRE_PLAYER_ONBOARDING=True)
    def test_uninitialized_player_gate(self):
        user = get_user_model().objects.create_user(username='new-player')
        self.client.force_login(user)
        self.assertEqual(self.client.get('/arena/training/').status_code,302)
        self.assertEqual(self.client.get('/api/training/').status_code,409)
        self.assertEqual(self.client.get('/escape/api/hub/').status_code,409)
        self.assertFalse(UserProfileEcomotor.objects.filter(user=user).exists())

    def test_inactive_tactical_item_rejected(self):
        call_command('bootstrap_production_catalog',apply=True,stdout=StringIO())
        Item.objects.filter(code='shop_smoke_screen').update(is_active=False)
        with self.assertRaises(CommandError):
            call_command('bootstrap_production_catalog',check=True,stdout=StringIO())

    def test_plan_is_read_only(self):
        out = StringIO()
        call_command('plan_h1_legacy_migration',stdout=out)
        self.assertIn('NO_PLAYER_DATA',out.getvalue())
        self.assertFalse(UserProfileEcomotor.objects.exists())

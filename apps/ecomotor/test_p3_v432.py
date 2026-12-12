from io import StringIO
from django.core.management import call_command, CommandError
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from apps.ecomotor.models import EvolutionStage, InstalledProductionCatalog
from apps.integrations.services import initialize_player_ducky
from apps.portal.onboarding import player_ready, PlayerOnboardingASGI
from asgiref.sync import async_to_sync
from unittest.mock import patch

class P3ResidualTests(TransactionTestCase):
    def test_dry_run_empty(self):
        call_command('migrate_h1_legacy',dry_run=True,stdout=StringIO())
        self.assertFalse(EvolutionStage.objects.exists())
        self.assertFalse(InstalledProductionCatalog.objects.exists())

    def test_apply_requires_approval(self):
        with self.assertRaises(CommandError):
            call_command('migrate_h1_legacy',apply=True,stdout=StringIO())

    @override_settings(REQUIRE_PLAYER_ONBOARDING=True)
    def test_initialized_player_gate(self):
        call_command('bootstrap_production_catalog',apply=True,stdout=StringIO())
        user=get_user_model().objects.create_user(username='p3-ready')
        initialize_player_ducky(user,'male')
        self.assertTrue(player_ready(user))
        self.client.force_login(user)
        self.assertEqual(self.client.get('/arena/training/').status_code,200)
        self.assertNotEqual(self.client.get('/escape/api/hub/').status_code,409)

    @override_settings(REQUIRE_PLAYER_ONBOARDING=True)
    def test_asgi_gate_rejects(self):
        messages=[]
        async def send(message): messages.append(message)
        async def app(*args): raise AssertionError('Downstream called')
        async def receive(): return {'type':'websocket.connect'}
        with patch('apps.portal.onboarding.player_ready',return_value=False):
            async_to_sync(PlayerOnboardingASGI(app))({'user':None},receive,send)
        self.assertEqual(messages,[{'type':'websocket.close','code':4403}])

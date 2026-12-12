"""H1 additional acceptance candidates; PostgreSQL races use real connections."""
from datetime import datetime, timezone
from io import StringIO
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings, TransactionTestCase
from channels.testing import WebsocketCommunicator
from asgiref.sync import async_to_sync
from apps.users.models import UserProfileEcomotor
from apps.integrations.services import initialize_player_ducky, grant_xp_and_sync_outfit, select_initial_specialization_and_outfit, switch_specialization_and_outfit
from apps.bank.models import Wallet
from apps.duckies.models import Ducky
from .models import XPEvent, EvolutionEvent, PlayerStatPlan, CharacterStats, STAT_ATTRIBUTES, RewardEvent, SpecializationSwitchEvent
from .player_stat_plan import redistribute_points
from .reward_types import RewardIdentity, ValidatedRewardFact
from .reward_service import process_reward
from .specialization_switch_service import StaleSpecializationStateError
from . import test_p4_v443


@skipUnless(connection.vendor == 'postgresql', 'Requires independent PostgreSQL connections')
class ProgressRaces(TransactionTestCase):
    race = test_p4_v443.ConcurrentCoreTests.race

    def setUp(self):
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        self.user = get_user_model().objects.create_user(username='p4-progress-race')
        initialize_player_ducky(self.user, 'male')

    def profile(self):
        return UserProfileEcomotor.objects.get(user=self.user)

    def test_xp_replay(self):
        self.race(lambda user, _: grant_xp_and_sync_outfit(user, 1800, 'race-xp'))
        self.assertEqual(self.profile().historical_xp_total, 1800)
        self.assertEqual(XPEvent.objects.count(), 1)
        self.assertEqual(EvolutionEvent.objects.count(), 6)
        self.assertEqual(Ducky.objects.get(user=self.user).selected_outfit.code, 'outfit_siglo_xx')

    def test_reward_replay(self):
        fact = ValidatedRewardFact(RewardIdentity('QUIZ', 'race-answer', str(self.user.pk)), 'QUIZ_CORRECT', datetime(2026,1,1,tzinfo=timezone.utc), {'eligible':True}, {'xp_destination':'HISTORICAL'})
        results = self.race(lambda user, _: process_reward(user, fact, authorize_fact=lambda u,f: True)[1])
        self.assertCountEqual(results, [False, True])
        self.assertEqual(RewardEvent.objects.count(), 1)
        self.assertEqual(XPEvent.objects.count(), 1)
        self.assertEqual(self.profile().historical_xp_total, 5)
        self.assertEqual(Wallet.objects.get(user=self.user).available_balance, 1)

    def test_xp_and_stats(self):
        allocation = dict.fromkeys(STAT_ATTRIBUTES, 0)
        allocation['atk'] = 5
        def operation(user, index):
            if index == 0:
                grant_xp_and_sync_outfit(user, 300, 'race-evolution')
            else:
                redistribute_points(UserProfileEcomotor.objects.get(user=user), allocation)
        self.race(operation)
        profile = self.profile()
        plan = PlayerStatPlan.objects.get(profile=profile)
        stats = CharacterStats.objects.get(profile=profile)
        self.assertEqual(profile.current_stage_code, 'GRECIA')
        self.assertEqual(plan.stage_code, 'GRECIA')
        self.assertIn(sum(plan.allocations.values()), (0,5))
        self.assertEqual(stats.available_points, 5-sum(plan.allocations.values()))
        self.assertEqual(sum(getattr(stats,k) for k in STAT_ATTRIBUTES), 45+sum(plan.allocations.values()))
        self.assertEqual(Ducky.objects.get(user=self.user).selected_outfit.code, 'outfit_grecia')

    def test_stale_concurrent_switch(self):
        grant_xp_and_sync_outfit(self.user, 2000, 'eligible')
        select_initial_specialization_and_outfit(self.user, 'GAMER')
        version = self.profile().specialization_version
        def operation(user,index):
            try:
                switch_specialization_and_outfit(user, ('DEVELOPER','CIBER')[index], 'GAMER', expected_version=version, operation_key=f'switch-{index}')
                return 'changed'
            except StaleSpecializationStateError:
                return 'stale'
        self.assertCountEqual(self.race(operation), ['changed','stale'])
        profile = self.profile()
        self.assertEqual(profile.specialization_version, version+1)
        self.assertEqual(SpecializationSwitchEvent.objects.count(), 1)
        self.assertEqual(Ducky.objects.get(user=self.user).selected_outfit.code, 'outfit_'+profile.active_specialization_code.lower())


@override_settings(REQUIRE_PLAYER_ONBOARDING=True, TEAM5_LOCAL_ISOLATED=False, ALLOWED_HOSTS=['testserver'], DEBUG=False)
class SecurityGateTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='p4-security')
        self.client.force_login(self.user)

    def test_uninitialized_http_gate(self):
        self.assertEqual(self.client.get('/arena/').status_code, 302)
        self.assertEqual(self.client.get('/api/training/').status_code, 409)
        self.assertFalse(UserProfileEcomotor.objects.filter(user=self.user).exists())

    def test_foreign_websocket_origin(self):
        from config.asgi import application
        async def attempt():
            communicator = WebsocketCommunicator(application, '/ws/quiz/game/123456/', headers=[(b'origin', b'https://foreign.invalid')])
            connected, _ = await communicator.connect()
            self.assertFalse(connected)
            await communicator.disconnect()
        async_to_sync(attempt)()

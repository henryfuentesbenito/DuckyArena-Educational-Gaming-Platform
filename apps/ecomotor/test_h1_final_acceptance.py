"""Additional H1 acceptance checks; no production logic changes."""
import os
import subprocess
import sys
from io import StringIO
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, SimpleTestCase
from apps.bank.models import Wallet
from apps.duckies.models import Ducky, Item
from apps.duckies.services import select_historical_outfit
from apps.integrations.services import (initialize_player_ducky, grant_xp_and_sync_outfit,
    select_initial_specialization_and_outfit, switch_specialization_and_outfit)
from apps.users.models import UserProfileEcomotor
from .models import CharacterStats, PlayerStatPlan, STAT_ATTRIBUTES, UserSpecializationProgress, XPEvent, EvolutionEvent
from .player_stat_plan import redistribute_points
from .specialization_xp_service import grant_specialization_xp
from . import test_p4_v444
from unittest import skipUnless
from django.db import connection
from django.test import TransactionTestCase

class FinalAcceptanceTests(TestCase):
    def setUp(self):
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        self.user = get_user_model().objects.create_user(username='h1-final')

    def ready(self):
        initialize_player_ducky(self.user, 'male')
        return UserProfileEcomotor.objects.get(user=self.user)

    def specialized(self):
        profile = self.ready()
        grant_xp_and_sync_outfit(self.user, 2000, 'eligible')
        select_initial_specialization_and_outfit(self.user, 'GAMER')
        profile.refresh_from_db()
        return profile

    def test_t04_outfit_failure_rolls_back(self):
        with patch('apps.integrations.services.validate_selected_outfit', side_effect=ValueError('injected outfit failure')) as failure:
            with self.assertRaisesMessage(ValueError, 'injected outfit failure'):
                initialize_player_ducky(self.user, 'male')
            failure.assert_called_once_with(self.user)
        self.assertTrue(get_user_model().objects.filter(pk=self.user.pk).exists())
        for model in (UserProfileEcomotor, CharacterStats, PlayerStatPlan, Ducky, Wallet):
            self.assertEqual(model.objects.count(), 0, model.__name__)
        self.ready()
        self.assertEqual(Wallet.objects.filter(user=self.user).count(), 1)

    def test_t08_independent_branch_allocations_and_xp(self):
        profile = self.specialized()
        a = dict(zip(STAT_ATTRIBUTES, (12,12,12,12,2,0)))
        b = dict(zip(STAT_ATTRIBUTES, (0,2,12,12,12,12)))
        def switch(target, key):
            profile.refresh_from_db()
            switch_specialization_and_outfit(self.user, target, profile.active_specialization_code,
                expected_version=profile.specialization_version, operation_key=key)
        def check(code, allocation):
            profile.refresh_from_db()
            self.assertEqual(profile.active_specialization_code, code)
            self.assertEqual(profile.historical_xp_total, 2000)
            self.assertEqual(PlayerStatPlan.objects.get(profile=profile).allocations, allocation)
            stats = CharacterStats.objects.get(profile=profile)
            self.assertEqual({k:getattr(stats,k) for k in STAT_ATTRIBUTES}, allocation)
            self.assertEqual(stats.available_points, 0)
        redistribute_points(profile, a)
        grant_specialization_xp(profile, 100, 'xp-a', specialization_code='GAMER')
        switch('DEVELOPER', 'switch-b')
        redistribute_points(profile, b)
        grant_specialization_xp(profile, 500, 'xp-b', specialization_code='DEVELOPER')
        switch('GAMER', 'switch-a')
        check('GAMER', a)
        switch('DEVELOPER', 'switch-b-again')
        check('DEVELOPER', b)
        self.assertEqual(dict(UserSpecializationProgress.objects.filter(profile=profile).values_list('specialization__code','domain_xp_total')), {'GAMER':100,'DEVELOPER':500})

    def test_t12_invalid_allocations_leave_state_unchanged(self):
        profile = self.specialized()
        redistribute_points(profile, dict(zip(STAT_ATTRIBUTES, (12,12,12,12,2,0))))
        def state():
            return [list(m.objects.order_by('pk').values()) for m in (UserProfileEcomotor, CharacterStats, PlayerStatPlan)]
        before = state()
        for values in ((12,12,12,12,3,0),(13,0,0,0,0,0)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    redistribute_points(profile, dict(zip(STAT_ATTRIBUTES, values)))
                self.assertEqual(state(), before)

    def test_t14_xp_replay_preserves_manual_outfit(self):
        profile = self.specialized()
        item = Item.objects.get(code='outfit_prehistoria')
        select_historical_outfit(self.user, item)
        before = (XPEvent.objects.count(), EvolutionEvent.objects.count())
        result = grant_xp_and_sync_outfit(self.user, 2000, 'eligible')
        self.assertTrue(result.replayed)
        self.assertEqual(Ducky.objects.get(user=self.user).selected_outfit_id, item.pk)
        profile.refresh_from_db()
        self.assertEqual(profile.historical_xp_total, 2000)
        self.assertEqual((XPEvent.objects.count(), EvolutionEvent.objects.count()), before)

@skipUnless(connection.vendor == 'postgresql', 'Requires independent PostgreSQL connections')
class FinalProgressRace(TransactionTestCase):
    race = test_p4_v444.ProgressRaces.race
    def test_t29_historical_xp_and_manual_outfit(self):
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        self.user = get_user_model().objects.create_user(username='h1-final-race')
        initialize_player_ducky(self.user, 'male')
        grant_xp_and_sync_outfit(self.user, 2000, 'eligible')
        select_initial_specialization_and_outfit(self.user, 'GAMER')
        def operation(user, index):
            if index == 0:
                grant_xp_and_sync_outfit(user, 100, 'late-historical')
            else:
                select_historical_outfit(user, Item.objects.get(code='outfit_prehistoria'))
        self.race(operation)
        profile = UserProfileEcomotor.objects.get(user=self.user)
        self.assertEqual(profile.historical_xp_total, 2100)
        self.assertEqual(profile.active_specialization_code, 'GAMER')
        self.assertEqual(Ducky.objects.get(user=self.user).selected_outfit.code, 'outfit_prehistoria')
        self.assertEqual(XPEvent.objects.filter(profile=profile).count(), 2)
        plan = PlayerStatPlan.objects.get(profile=profile)
        stats = CharacterStats.objects.get(profile=profile)
        self.assertEqual(plan.active_branch, 'GAMER')
        self.assertEqual(plan.stage_code, 'SIGLO_XX')
        self.assertEqual(stats.available_points, 50)
        self.assertEqual(sum(getattr(stats,k) for k in STAT_ATTRIBUTES), 0)

class FinalProductionConfiguration(SimpleTestCase):
    def test_t30_required_and_invalid_settings(self):
        env = dict(os.environ)
        valid = dict(DJANGO_SECRET_KEY='h1-test-only-0123456789-ABCDEFGHIJKLMNOPQRSTUVWXYZ-abcdef', DJANGO_ALLOWED_HOSTS='example.invalid', POSTGRES_DB='h1', POSTGRES_USER='h1', POSTGRES_PASSWORD='test-only', POSTGRES_HOST='localhost', POSTGRES_PORT='5432', REDIS_URL='redis://localhost:6379/0')
        env.update(valid)
        command = [sys.executable, '-c', 'import config.settings_production as s; assert not s.DEBUG and s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE and s.SECURE_SSL_REDIRECT']
        def run(e):
            return subprocess.run(command, env=e, capture_output=True, text=True, timeout=30)
        result = run(env)
        self.assertEqual(result.returncode, 0, result.stderr)
        cases = [(k, '', 'Missing required setting: '+k) for k in valid if k != 'POSTGRES_PORT']
        cases += [('DJANGO_SECRET_KEY','weak','Production secret is too weak'), ('DJANGO_ALLOWED_HOSTS','*','Explicit production hosts required'), ('POSTGRES_PORT','0','Invalid POSTGRES_PORT')]
        for key, value, message in cases:
            with self.subTest(key=key, value=value):
                result = run(dict(env, **{key:value}))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)


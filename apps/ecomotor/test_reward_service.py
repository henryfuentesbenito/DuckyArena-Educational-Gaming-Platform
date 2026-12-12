from datetime import datetime, timezone
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from apps.users.models import UserProfileEcomotor
from apps.bank.services import ensure_wallet_provisioned
from .models import RewardEvent, Specialization, UserSpecializationProgress
from .reward_types import RewardIdentity, ValidatedRewardFact
from .reward_service import process_reward, RewardConflict


class RewardServiceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='reward-v413')
        self.profile = UserProfileEcomotor.objects.create(user=self.user, current_level=21, current_stage_code='SIGLO_XX', historical_xp_total=2000, active_specialization_code='GAMER')
        spec = Specialization.objects.create(code='DEVELOPER', name='Developer')
        self.progress = UserSpecializationProgress.objects.create(profile=self.profile, specialization=spec)
        ensure_wallet_provisioned(self.user)

    def fact(self, eligible=True):
        return ValidatedRewardFact(RewardIdentity('QUIZ','new-answer-1',str(self.user.pk)), 'QUIZ_CORRECT', datetime(2026,1,1,tzinfo=timezone.utc), {'eligible':eligible}, {'xp_destination':'DEVELOPER'})

    def apply(self, fact):
        return process_reward(self.user, fact, authorize_fact=lambda user, fact: True)

    def test_apply_replay_conflict(self):
        event, replay = self.apply(self.fact())
        self.assertFalse(replay)
        self.assertEqual(event.result_snapshot['xp'],5)
        self.assertEqual(event.result_snapshot['coins'],1)
        self.assertEqual(self.apply(self.fact()),(event,True))
        self.progress.refresh_from_db()
        self.assertEqual(self.progress.domain_xp_total,5)
        self.assertEqual(RewardEvent.objects.count(),1)
        with self.assertRaises(RewardConflict):
            self.apply(self.fact(False))

    def test_no_reward(self):
        event, _ = self.apply(self.fact(False))
        self.assertEqual(event.status,'NO_REWARD')
        self.assertEqual(event.result_snapshot['xp'],0)

    def test_unauthorized(self):
        with self.assertRaises(PermissionError):
            process_reward(self.user,self.fact(),authorize_fact=lambda user,fact: False)
        self.assertFalse(RewardEvent.objects.exists())

    def test_rollback_on_bank_failure(self):
        with patch('apps.bank.services.credit_coins',side_effect=RuntimeError('bank failure')):
            with self.assertRaises(RuntimeError):
                self.apply(self.fact())
        self.progress.refresh_from_db()
        self.assertEqual(self.progress.domain_xp_total,0)
        self.assertFalse(RewardEvent.objects.exists())

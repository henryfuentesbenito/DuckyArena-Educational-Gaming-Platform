from django.contrib.auth import get_user_model
from django.test import TestCase
from apps.users.models import UserProfileEcomotor
from apps.bank.services import ensure_wallet_provisioned, credit_coins
from .legacy_reward_guard import assert_no_legacy_effects, LegacyRewardOverlap
from .models import XPEvent


class LegacyGuardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='legacy-v415')
        self.profile = UserProfileEcomotor.objects.create(user=self.user, current_level=1, current_stage_code='PREHISTORIA')
        ensure_wallet_provisioned(self.user)

    def check(self):
        assert_no_legacy_effects(self.profile, xp_key='old-xp', coin_key='old-coin')

    def test_no_overlap(self):
        self.check()

    def test_historical_overlap(self):
        XPEvent.objects.create(profile=self.profile, amount=5, xp_before=0, xp_after=5, operation_key='old-xp')
        with self.assertRaises(LegacyRewardOverlap):
            self.check()

    def test_bank_overlap(self):
        credit_coins(self.user, 1, source='TRAINING', operation_key='old-coin')
        with self.assertRaises(LegacyRewardOverlap):
            self.check()

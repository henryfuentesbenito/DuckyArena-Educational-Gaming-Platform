from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from apps.users.models import UserProfileEcomotor
from .models import CharacterStats, PlayerStatPlan
from .official_catalog import STAGES
from .stat_reconciliation import reconcile_stat_plan
from .player_stat_plan import redistribute_points
from .management.commands.audit_legacy_rewards import classify


class P1ClosureTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='p1-v416')
        self.profile = UserProfileEcomotor.objects.create(user=self.user, current_level=1, current_stage_code='PREHISTORIA')
        base = dict(STAGES['PREHISTORIA']['base_stats'])
        base['atk'] += 5
        self.stats = CharacterStats.objects.create(profile=self.profile, available_points=0, **base)

    def test_adopt_without_changing_stats_and_redistribute(self):
        self.assertEqual(reconcile_stat_plan(self.profile.pk), 'ADOPTABLE')
        self.assertFalse(PlayerStatPlan.objects.filter(profile=self.profile).exists())
        self.assertEqual(reconcile_stat_plan(self.profile.pk, apply=True), 'ADOPTED')
        self.assertEqual(reconcile_stat_plan(self.profile.pk, apply=True), 'CONSISTENT')
        allocation = dict.fromkeys(STAGES['PREHISTORIA']['base_stats'], 0)
        for field in ('vel', 'int_stat', 'atk'):
            allocation = dict.fromkeys(allocation, 0)
            allocation[field] = 5
            redistribute_points(self.profile, allocation)
            self.stats.refresh_from_db()
            self.assertEqual(self.stats.available_points, 0)
            self.assertEqual(getattr(self.stats, field), STAGES['PREHISTORIA']['base_stats'][field]+5)

    def test_invalid_legacy_is_not_rewritten(self):
        CharacterStats.objects.filter(pk=self.stats.pk).update(available_points=99)
        self.assertEqual(reconcile_stat_plan(self.profile.pk, apply=True), 'REVIEW')
        self.assertFalse(PlayerStatPlan.objects.filter(profile=self.profile).exists())
        self.stats.refresh_from_db()
        self.assertEqual(self.stats.available_points, 99)

    def test_reward_classification(self):
        self.assertEqual(classify([5], [1], [], 5, 1, True), 'LEGACY_COMPLETE')
        self.assertEqual(classify([5], [], [], 5, 1, True), 'PARTIAL_OR_INCONSISTENT')
        self.assertEqual(classify([5], [1], [{}], 5, 1, True), 'OVERLAP_REVIEW')
        self.assertEqual(classify([], [], [], 5, 1, False), 'PENDING')

    def test_start_requires_authentication(self):
        response = self.client.post(reverse('training-exercise-start', args=[999]))
        self.assertIn(response.status_code, (401, 403))

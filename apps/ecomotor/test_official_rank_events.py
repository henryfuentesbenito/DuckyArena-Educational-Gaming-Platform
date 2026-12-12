from django.test import TestCase
from django.contrib.auth import get_user_model
from apps.users.models import UserProfileEcomotor
from .models import Specialization, UserSpecializationProgress, SpecializationRankEvent
from .specialization_xp_service import grant_specialization_xp


class OfficialRankEventTests(TestCase):
    def test_multiple_crossings_and_replay(self):
        user = get_user_model().objects.create_user(username='rank-v41')
        profile = UserProfileEcomotor.objects.create(user=user, current_level=21, current_stage_code='SIGLO_XX', historical_xp_total=2000, active_specialization_code='GAMER')
        spec = Specialization.objects.create(code='GAMER', name='Gamer')
        progress = UserSpecializationProgress.objects.create(profile=profile, specialization=spec)
        event = grant_specialization_xp(profile, 3100, 'rank-test', specialization_code='GAMER')
        self.assertEqual(list(SpecializationRankEvent.objects.filter(progress=progress).order_by('minimum_xp').values_list('rank', flat=True)), ['Junior', 'Middle', 'Senior', 'Maestro'])
        self.assertEqual(grant_specialization_xp(profile, 3100, 'rank-test', specialization_code='GAMER').pk, event.pk)
        self.assertEqual(SpecializationRankEvent.objects.filter(progress=progress).count(), 4)
        progress.refresh_from_db()
        self.assertEqual(progress.confirmed_rank, 'Maestro')
        from .progress_service import get_progress
        snapshot = get_progress(user)
        self.assertEqual(snapshot['branches'], [{'code':'GAMER','xp':3100,'rank':'Maestro'}])
        self.assertTrue(snapshot['eligible_for_specialization'])

    def test_late_xp_goes_to_explicit_branch(self):
        user = get_user_model().objects.create_user(username='late-v412')
        profile = UserProfileEcomotor.objects.create(user=user, current_level=21, current_stage_code='SIGLO_XX', historical_xp_total=2000, active_specialization_code='GAMER')
        gamer = Specialization.objects.create(code='GAMER', name='Gamer')
        developer = Specialization.objects.create(code='DEVELOPER', name='Developer')
        a = UserSpecializationProgress.objects.create(profile=profile, specialization=gamer)
        b = UserSpecializationProgress.objects.create(profile=profile, specialization=developer)
        grant_specialization_xp(profile, 500, 'late-v412', specialization_code='DEVELOPER')
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(a.domain_xp_total, 0)
        self.assertEqual(b.domain_xp_total, 500)
        self.assertEqual(b.confirmed_rank, 'Middle')

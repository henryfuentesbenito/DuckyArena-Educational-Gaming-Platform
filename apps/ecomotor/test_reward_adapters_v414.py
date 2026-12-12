from django.contrib.auth import get_user_model
from django.test import TestCase
from apps.users.models import UserProfileEcomotor
from apps.ecomotor.models import Specialization, UserSpecializationProgress, RewardEvent
from apps.integrations.xp_destination import capture_xp_destination
from apps.integrations.quiz_rewards import settle_quiz_player
from apps.training.models import DailyCycle, Exercise, TrainingAttempt
from apps.training.integrations.team5_bridge import ensure_delivery, settle_delivery
from django.utils import timezone
from quizzes.models import Quiz, Question, Answer
from quiz_games.models import Game, GamePlayer, PlayerAnswer

class CapturedRewardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='capture-v414')
        self.profile = UserProfileEcomotor.objects.create(user=self.user, current_level=21,
            current_stage_code='SIGLO_XX', historical_xp_total=2000, active_specialization_code='DEVELOPER')
        for code in ('DEVELOPER', 'GAMER'):
            spec = Specialization.objects.create(code=code, name=code)
            UserSpecializationProgress.objects.create(profile=self.profile, specialization=spec)

    def switch(self):
        UserProfileEcomotor.objects.filter(pk=self.profile.pk).update(active_specialization_code='GAMER')

    def assert_destination(self):
        self.assertEqual(UserSpecializationProgress.objects.get(profile=self.profile, specialization__code='DEVELOPER').domain_xp_total, 5)
        self.assertEqual(UserSpecializationProgress.objects.get(profile=self.profile, specialization__code='GAMER').domain_xp_total, 0)

    def test_quiz_late_reward_and_replay(self):
        quiz = Quiz.objects.create(title='Capture', creator=self.user)
        game = Game.objects.create(quiz=quiz, host=self.user, status=Game.Status.FINISHED)
        gp = GamePlayer.objects.create(game=game, player=self.user, xp_destination=capture_xp_destination(self.user))
        question = Question.objects.create(quiz=quiz, text='Q')
        answer = Answer.objects.create(question=question, text='A', is_correct=True)
        PlayerAnswer.objects.create(game_player=gp, question=question, selected_answer=answer, is_correct=True, points_awarded=1000)
        self.switch()
        self.assertTrue(settle_quiz_player(gp))
        self.assertFalse(settle_quiz_player(gp))
        self.assert_destination()
        self.assertEqual(RewardEvent.objects.filter(source='QUIZ').count(), 1)

    def test_training_late_reward_and_replay(self):
        cycle = DailyCycle.objects.create(user=self.user, cycle_date=timezone.localdate(), effective_access_level='FREE', daily_limit=3, xp_destination=capture_xp_destination(self.user))
        exercise = Exercise.objects.create(number=999, logical_name='Capture', difficulty='EASY', skill='test', introductory_relation='test')
        attempt = TrainingAttempt.objects.create(user=self.user, cycle=cycle, exercise=exercise, answer_payload={}, is_correct=True, variant_reference='test', attempt_number=1)
        delivery = ensure_delivery(attempt, first_completion=True)
        self.switch()
        self.assertEqual(settle_delivery(delivery.pk).status, 'APPLIED')
        self.assertEqual(settle_delivery(delivery.pk).status, 'APPLIED')
        self.assert_destination()
        self.assertEqual(RewardEvent.objects.filter(source='TRAINING').count(), 2)

    def test_training_exercise_destination_overrides_cycle(self):
        cycle = DailyCycle.objects.create(user=self.user, cycle_date=timezone.localdate(), effective_access_level='FREE', daily_limit=3, xp_destination='GAMER')
        exercise = Exercise.objects.create(number=998, logical_name='Capture exercise', difficulty='EASY', skill='test', introductory_relation='test')
        attempt = TrainingAttempt.objects.create(user=self.user, cycle=cycle, exercise=exercise, answer_payload={}, is_correct=True, variant_reference='test', attempt_number=1, xp_destination=capture_xp_destination(self.user))
        delivery = ensure_delivery(attempt, first_completion=True)
        self.switch()
        self.assertEqual(settle_delivery(delivery.pk).status, 'APPLIED')
        self.assert_destination()

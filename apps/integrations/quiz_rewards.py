"""Quiz rewards: 5 XP and 1 DuckyCoin per correct validated answer.
Local integration policy pending approval from Core. Idempotent operation keys per game/player.
"""
from django.db import transaction
from apps.bank.services import credit_coins, ensure_wallet_provisioned
from apps.integrations.services import grant_xp_and_sync_outfit
from apps.ecomotor.specialization_xp_service import grant_specialization_xp
from apps.users.models import UserProfileEcomotor


def settle_quiz_player(game_player):
    from quiz_games.models import Game, GamePlayer, PlayerAnswer
    with transaction.atomic():
        gp = GamePlayer.objects.select_for_update().select_related('game', 'player').get(pk=game_player.pk)
        if gp.game.status != Game.Status.FINISHED or gp.is_settled:
            return False
        # Never trust the mutable leaderboard score for economic awards.
        correct = PlayerAnswer.objects.filter(
            game_player=gp, is_correct=True, question__quiz_id=gp.game.quiz_id
        ).values('question_id').distinct().count()
        xp_amount = correct * 5
        coin_amount = correct
        profile = UserProfileEcomotor.objects.select_for_update().filter(user=gp.player).first()
        if profile is None:
            # Keep unprocessed; no silent loss of a valid reward.
            return False
        if gp.xp_destination is not None:
            from apps.ecomotor.legacy_reward_guard import assert_no_legacy_effects
            assert_no_legacy_effects(profile, xp_key=f"quiz:xp:game:{gp.game_id}:player:{gp.player_id}", coin_key=f"quiz:coins:game:{gp.game_id}:player:{gp.player_id}")
            from apps.ecomotor.reward_service import process_reward
            from apps.ecomotor.reward_types import RewardIdentity, ValidatedRewardFact
            ensure_wallet_provisioned(gp.player)
            answers = PlayerAnswer.objects.filter(game_player=gp, is_correct=True,
                question__quiz_id=gp.game.quiz_id).select_related('selected_answer')
            for answer in answers:
                if answer.selected_answer.question_id != answer.question_id or not answer.selected_answer.is_correct:
                    raise ValueError('Answer belongs to a different question')
                fact = ValidatedRewardFact(RewardIdentity('QUIZ', f'answer:{answer.pk}', str(gp.player_id)),
                    'QUIZ_CORRECT', answer.answered_at, {'eligible': True}, {'xp_destination': gp.xp_destination})
                process_reward(gp.player, fact, authorize_fact=lambda user, candidate: user.pk == gp.player_id and candidate == fact)
            gp.is_settled = True
            gp.save(update_fields=['is_settled'])
            return True
        from apps.ecomotor.models import RewardEvent
        if RewardEvent.objects.filter(user=gp.player, source='QUIZ', fact_id__in=[f'answer:{pk}' for pk in PlayerAnswer.objects.filter(game_player=gp).values_list('pk', flat=True)]).exists():
            raise ValueError('Central reward evidence exists; reconcile before legacy settlement')
        # Legacy participation: preserve old operation keys; never reissue as new facts.
        if xp_amount:
            if profile.active_specialization_code:
                grant_specialization_xp(profile, xp_amount, f'quiz:xp:game:{gp.game_id}:player:{gp.player_id}')
            else:
                grant_xp_and_sync_outfit(gp.player, xp_amount, f'quiz:xp:game:{gp.game_id}:player:{gp.player_id}')
        if coin_amount:
            ensure_wallet_provisioned(gp.player)
            credit_coins(gp.player, coin_amount, source='QUIZ', issuing_entity='Quiz',
                operation_key=f'quiz:coins:game:{gp.game_id}:player:{gp.player_id}',
                reference_type='quiz_game_player', reference_id=str(gp.pk),
                description='Validated Quiz correct answers')
        gp.is_settled = True
        gp.save(update_fields=['is_settled'])
        return True

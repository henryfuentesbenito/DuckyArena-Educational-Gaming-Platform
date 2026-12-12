from django.core.management.base import BaseCommand
from apps.ecomotor.models import XPEvent, SpecializationXPEvent, RewardEvent
from apps.bank.models import Transaction
from apps.training.models import TrainingRewardDelivery
from quiz_games.models import GamePlayer, PlayerAnswer


def evidence(user_id, xp_key, coin_key, source, facts):
    xp = list(XPEvent.objects.filter(profile__user_id=user_id, operation_key=xp_key).values_list('amount', flat=True))
    xp += list(SpecializationXPEvent.objects.filter(profile__user_id=user_id, operation_key=xp_key).values_list('amount', flat=True))
    dc = list(Transaction.objects.filter(wallet__user_id=user_id, operation_key=coin_key).values_list('amount', flat=True))
    central = list(RewardEvent.objects.filter(user_id=user_id, source=source, fact_id__in=facts).values_list('result_snapshot', flat=True))
    return xp, dc, central


def classify(xp, dc, central, expected_xp, expected_dc, settled):
    if central and (xp or dc):
        return 'OVERLAP_REVIEW'
    if central:
        return 'CENTRAL_REVIEW'  # snapshots alone do not prove ledger delivery
    if len(xp) > 1 or len(dc) > 1:
        return 'INCONSISTENT'
    if sum(xp) == expected_xp and sum(dc) == expected_dc:
        return 'LEGACY_COMPLETE' if settled else 'EVIDENCE_WITHOUT_SETTLEMENT'
    if not xp and not dc:
        return 'MISSING_EVIDENCE' if settled else 'PENDING'
    return 'PARTIAL_OR_INCONSISTENT'


class Command(BaseCommand):
    help = 'Read-only reward evidence audit. Run with settlement paused; never credits balances.'

    def handle(self, *args, **options):
        for gp in GamePlayer.objects.filter(game__status='FINISHED').select_related('game').iterator():
            answers = PlayerAnswer.objects.filter(game_player=gp, is_correct=True, question__quiz_id=gp.game.quiz_id)
            count = answers.values('question_id').distinct().count()
            args = evidence(gp.player_id, f'quiz:xp:game:{gp.game_id}:player:{gp.player_id}', f'quiz:coins:game:{gp.game_id}:player:{gp.player_id}', 'QUIZ', [f'answer:{pk}' for pk in answers.values_list('pk', flat=True)])
            self.stdout.write(f'QUIZ {gp.pk}: {classify(*args, count*5, count, gp.is_settled)}')
        for delivery in TrainingRewardDelivery.objects.select_related('attempt').iterator():
            a = delivery.attempt
            facts = [f'attempt:{a.pk}']
            if delivery.coin_amount:
                facts.append(f'cycle:{a.cycle_id}:exercise:{a.exercise_id}')
            args = evidence(a.user_id, f'training:xp:attempt:{a.pk}', f'training:coin:cycle:{a.cycle_id}:exercise:{a.exercise_id}' if delivery.coin_amount else None, 'TRAINING', facts)
            self.stdout.write(f'TRAINING {a.pk}: {classify(*args, delivery.xp_amount, delivery.coin_amount, delivery.status in ("APPLIED", "NO_REWARD"))}')

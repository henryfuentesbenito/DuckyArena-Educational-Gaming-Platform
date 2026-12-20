"""H1 internal reward registry. Not an HTTP endpoint or authorization mechanism.
Only trusted game adapters may call this after validating persisted activity.
Do not route legacy settled activities here without reconciliation.
"""
from hashlib import sha256
import json
from django.db import transaction
from apps.users.models import UserProfileEcomotor
from .models import RewardEvent
from .reward_identity import semantic_fingerprint
from .reward_rules import evaluate_reward
from .reward_types import RewardRuleSet, RewardRule, ProposedEffect


class RewardConflict(ValueError):
    pass


POLICY = RewardRuleSet('H1-v1', tuple(
    RewardRule(activity, activity, {'eligible': True}, tuple(ProposedEffect(kind, qty) for kind, qty in effects))
    for activity, effects in (
        ('QUIZ_CORRECT', (('XP',5),('DC',1))),
        ('TRAINING_CORRECT', (('XP',5),)),
        ('TRAINING_FIRST_COMPLETION', (('DC',1),)),
        ('ESCAPE_CHALLENGE', (('XP',5),)),
        ('ESCAPE_ROOM', (('DC',1),)),
    )
))
SOURCES = {'QUIZ': {'QUIZ_CORRECT'}, 'TRAINING': {'TRAINING_CORRECT','TRAINING_FIRST_COMPLETION'}, 'ESCAPE': {'ESCAPE_CHALLENGE','ESCAPE_ROOM'}}


def process_reward(user, fact, *, authorize_fact):
    """Authorize against persisted game data via trusted adapter callback.
    Context xp_destination must be captured at activity start: HISTORICAL or branch code.
    Callback must be server-owned, read-only and use the same local DB.
    """
    fingerprint = semantic_fingerprint(fact)
    identity = fact.identity
    if user.pk is None or identity.recipient_id != str(user.pk):
        raise ValueError('Recipient mismatch')
    if fact.activity_type not in SOURCES.get(identity.origin_code, set()):
        raise ValueError('Invalid source/activity')
    if type(fact.result.get('eligible')) is not bool:
        raise ValueError('Explicit eligibility required')
    if user._state.db != 'default':
        raise ValueError('H1 requires default local database')
    with transaction.atomic():
        profile = UserProfileEcomotor.objects.select_for_update().get(user=user)
        if authorize_fact(user, fact) is not True:
            raise PermissionError('Unauthorized reward fact')
        existing = RewardEvent.objects.filter(user=user, source=identity.origin_code, fact_id=identity.fact_id).first()
        if existing:
            if existing.payload_fingerprint != fingerprint:
                raise RewardConflict('Reward identity reused with different payload')
            return existing, True
        decision = evaluate_reward(fact, POLICY)
        amounts = {effect.effect_type: effect.quantity for effect in decision.proposed_effects}
        xp, coins = amounts.get('XP',0), amounts.get('DC',0)
        key = 'reward:' + sha256(json.dumps([identity.origin_code, identity.fact_id, identity.recipient_id], separators=(',',':')).encode()).hexdigest()
        destination = fact.context.get('xp_destination')
        if xp:
            if destination == 'HISTORICAL':
                from apps.integrations.services import grant_xp_and_sync_outfit
                grant_xp_and_sync_outfit(user, xp, key + ':xp')
            elif isinstance(destination, str) and destination:
                from .specialization_xp_service import grant_specialization_xp
                grant_specialization_xp(profile, xp, key + ':xp', specialization_code=destination)
            else:
                raise ValueError('Captured XP destination required')
        from django.conf import settings
        external = coins and settings.P7_EXTERNAL
        if coins and not external:
            from apps.bank.services import credit_coins
            credit_coins(user, coins, source=identity.origin_code, operation_key=key + ':dc', reference_type='reward_fact', reference_id=key)
        event = RewardEvent.objects.create(user=user, source=identity.origin_code, fact_id=identity.fact_id,
            payload_fingerprint=fingerprint, rules_version=decision.rule_set_version,
            status='PENDING_BANK' if external else 'APPLIED' if xp or coins else 'NO_REWARD',
            result_snapshot={'xp':xp,'coins':coins,'xp_destination':destination,'rule_id':decision.matched_rule_id})
        if external:
            from apps.economy.queue import enqueue_reward
            enqueue_reward(event, key)
        return event, False

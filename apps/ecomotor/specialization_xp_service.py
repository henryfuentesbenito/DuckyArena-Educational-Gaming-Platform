"""Idempotent local Training XP for the currently active specialization.

This does not invent level thresholds or official Core XP rules: only the
already-existing per-specialization XP total is advanced.
"""
from django.db import transaction
from django.db.models import F
from apps.users.models import UserProfileEcomotor
from .models import SpecializationXPEvent, UserSpecializationProgress


def grant_specialization_xp(profile, amount, operation_key, *, specialization_code=None):
    if not isinstance(profile, UserProfileEcomotor) or profile.pk is None:
        raise ValueError('Persisted Ecomotor profile required')
    if type(amount) is not int or amount <= 0:
        raise ValueError('Positive integer XP required')
    if not isinstance(operation_key, str) or not 1 <= len(operation_key) <= 255:
        raise ValueError('Invalid XP operation key')
    with transaction.atomic():
        current = UserProfileEcomotor.objects.select_for_update().get(pk=profile.pk)
        existing = SpecializationXPEvent.objects.filter(profile=current, operation_key=operation_key).first()
        if existing is not None:
            if existing.amount != amount or (specialization_code is not None and existing.progress.specialization.code != specialization_code):
                raise ValueError('XP operation key reused with different amount')
            return existing
        code = specialization_code if specialization_code is not None else current.active_specialization_code
        if not code:
            raise ValueError('Active specialization required')
        progress = UserSpecializationProgress.objects.select_for_update().select_related('specialization').get(
            profile=current, specialization__code=code)
        before = progress.domain_xp_total
        if type(before) is not int or before < 0:
            raise ValueError('Invalid specialization progress')
        after = before + amount
        # SQLite/PostgreSQL BigInteger bounds; prevent accidental overflow.
        if after > 9223372036854775807:
            raise OverflowError('Specialization XP exceeds database bounds')
        event = SpecializationXPEvent.objects.create(
            profile=current, progress=progress, operation_key=operation_key,
            amount=amount, xp_before=before, xp_after=after)
        UserSpecializationProgress.objects.filter(pk=progress.pk).update(domain_xp_total=F('domain_xp_total') + amount)
        from .official_catalog import CATALOG, is_official_configuration
        from . import initialization_config
        from .models import SpecializationRankEvent
        if is_official_configuration(initialization_config.INITIAL_CONFIGURATION) and code in {row['code'] for row in CATALOG['specializations']}:
            from .rank_progression import Rank, RankPolicy, RankRequirement, RankProgress, RankEvidence, RankStatus, evaluate_rank_eligibility
            policy = RankPolicy('official-xp', '1', code, tuple(RankRequirement(rank, CATALOG['rank_thresholds'][rank.value]) for rank in Rank))
            confirmed = Rank(progress.confirmed_rank) if progress.confirmed_rank else None
            while True:
                assessment = evaluate_rank_eligibility(RankProgress(code, confirmed, after), RankEvidence(code, (), ()), policy)
                if assessment.status != RankStatus.ELIGIBLE:
                    break
                confirmed = assessment.next_rank
                threshold = CATALOG['rank_thresholds'][confirmed.value]
                SpecializationRankEvent.objects.get_or_create(progress=progress, rank=confirmed.value, defaults={'minimum_xp':threshold, 'xp_event':event if before < threshold else None})
            UserSpecializationProgress.objects.filter(pk=progress.pk).update(confirmed_rank=confirmed.value if confirmed else '')
        return event

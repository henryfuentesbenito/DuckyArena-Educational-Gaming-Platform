"""Read-only official progress snapshot; caller authorizes the user."""
from django.db import transaction
from apps.users.models import UserProfileEcomotor
from .models import UserSpecializationProgress, CharacterStats, PlayerStatPlan, STAT_ATTRIBUTES
from .official_catalog import CATALOG, STAGES


def get_progress(user):
    if user.pk is None:
        raise ValueError('INVALID_INPUT')
    alias = user._state.db or 'default'
    with transaction.atomic(using=alias):
        profile = UserProfileEcomotor.objects.using(alias).select_for_update().filter(user_id=user.pk).first()
        if profile is None:
            raise ValueError('NOT_INITIALIZED')
        stats = CharacterStats.objects.using(alias).filter(profile=profile).first()
        plan = PlayerStatPlan.objects.using(alias).filter(profile=profile).first()
        branches = list(UserSpecializationProgress.objects.using(alias).filter(profile=profile).order_by('specialization__code').values('specialization__code','domain_xp_total','confirmed_rank'))
        return {'stage_code':profile.current_stage_code, 'level':profile.current_level,
                'historical_xp_total':profile.historical_xp_total,
                'active_specialization_code':profile.active_specialization_code,
                'specialization_version':profile.specialization_version,
                'eligible_for_specialization':profile.current_stage_code == list(STAGES)[-1] and profile.historical_xp_total >= CATALOG['specialization_minimum_xp'],
                'branches':[{'code':b['specialization__code'],'xp':b['domain_xp_total'],'rank':b['confirmed_rank'] or None} for b in branches],
                'stats':{k:getattr(stats,k) for k in STAT_ATTRIBUTES} if stats else None,
                'available_points':stats.available_points if stats else None,
                'allocations':dict(plan.allocations) if plan else None}

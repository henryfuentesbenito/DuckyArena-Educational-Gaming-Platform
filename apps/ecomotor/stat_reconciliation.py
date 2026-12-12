"""Adopt only legacy allocations representable exactly by the official policy."""
from django.db import transaction
from apps.users.models import UserProfileEcomotor
from .models import CharacterStats, PlayerStatPlan, STAT_ATTRIBUTES
from .official_catalog import STAGES


def reconcile_stat_plan(profile_id, *, apply=False):
    with transaction.atomic():
        profile = UserProfileEcomotor.objects.select_for_update().get(pk=profile_id)
        stats = CharacterStats.objects.filter(profile=profile).first()
        plan = PlayerStatPlan.objects.filter(profile=profile).first()
        branch = profile.active_specialization_code or ''
        if stats is None or profile.current_stage_code not in STAGES:
            return 'REVIEW'
        base = {k: 0 for k in STAT_ATTRIBUTES} if branch else STAGES[profile.current_stage_code]['base_stats']
        allocations = {k: getattr(stats, k) - base[k] for k in STAT_ATTRIBUTES}
        budget = 50 if branch else 5
        if (any(v < 0 or (branch and v > 12) for v in allocations.values())
                or sum(allocations.values()) + stats.available_points != budget):
            return 'REVIEW'
        if plan:
            return 'CONSISTENT' if (plan.stage_code == profile.current_stage_code and plan.active_branch == branch and plan.allocations == allocations and (not branch or plan.branch_allocations.get(branch) == allocations)) else 'REVIEW'
        # Inactive branch distributions cannot be inferred from current stats.
        if branch:
            return 'REVIEW'
        if apply:
            PlayerStatPlan.objects.create(profile=profile, stage_code=profile.current_stage_code, active_branch='', allocations=allocations)
        return 'ADOPTED' if apply else 'ADOPTABLE'

"""Capture a server-owned XP destination at enrollment, never at settlement."""
from django.db import transaction
from apps.users.models import UserProfileEcomotor

@transaction.atomic
def capture_xp_destination(user):
    profile = UserProfileEcomotor.objects.select_for_update().filter(user=user).first()
    return (profile.active_specialization_code or 'HISTORICAL') if profile else None

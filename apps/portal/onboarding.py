"""Shared, read-only gate for initialized players."""
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from apps.users.models import UserProfileEcomotor
from apps.ecomotor.models import CharacterStats, PlayerStatPlan
from apps.duckies.models import Ducky
from django.core.exceptions import ObjectDoesNotExist
from apps.duckies.services import _validate_selected_outfit_locked
from apps.bank.models import Wallet


def player_ready(user):
    if not user.is_authenticated:
        return False
    profile = UserProfileEcomotor.objects.filter(user=user).first()
    if not profile or not CharacterStats.objects.filter(profile=profile).exists() or not PlayerStatPlan.objects.filter(profile=profile, stage_code=profile.current_stage_code, active_branch=profile.active_specialization_code or '').exists() or not Wallet.objects.filter(user=user).exists():
        return False
    ducky = Ducky.objects.filter(user=user, sex__in=('male','female')).select_related('selected_outfit').first()
    if not ducky:
        return False
    try:
        _validate_selected_outfit_locked(ducky, profile)
    except (ValueError, ObjectDoesNotExist):
        return False
    return True


def gate_enabled():
    return getattr(settings, 'REQUIRE_PLAYER_ONBOARDING', False) and not getattr(settings, 'TEAM5_LOCAL_ISOLATED', False)


class PlayerOnboardingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        protected = path.startswith(('/arena/', '/escape/', '/api/training/'))
        if gate_enabled() and protected and request.user.is_authenticated and not player_ready(request.user):
            if path.startswith(('/api/', '/escape/api/')) or request.method not in ('GET','HEAD'):
                return JsonResponse({'code':'PLAYER_NOT_INITIALIZED'}, status=409)
            return redirect('team5_ui:dashboard')
        return self.get_response(request)


class PlayerOnboardingASGI:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        from channels.db import database_sync_to_async
        if gate_enabled() and not await database_sync_to_async(player_ready)(scope['user']):
            await send({'type':'websocket.close', 'code':4403})
            return
        await self.app(scope, receive, send)

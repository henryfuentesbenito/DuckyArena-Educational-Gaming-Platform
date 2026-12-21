import json
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404, JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.cache import never_cache
from . import p8_engine as e
from .p8_commands import dispatch
from .models import ArenaQuestionBank, ArenaParticipant


def enabled():
    if not settings.P8_ENABLED:
        raise Http404


@login_required
@require_GET
@never_cache
def home(request):
    enabled()
    banks = ArenaQuestionBank.objects.all()
    if not getattr(settings, "P8_CANDIDATES", False):
        banks = banks.exclude(reviewed_by="")
    return render(
        request,
        "quiz_games/p8.html",
        dict(
            banks=banks.order_by("technology", "difficulty"),
            history=ArenaParticipant.objects.filter(user=request.user)
            .select_related("session")
            .order_by("-joined")[:50],
        ),
    )


@login_required
@require_GET
@never_cache
def read_state(request, pin):
    enabled()
    try:
        return JsonResponse(e.state(request.user, pin))
    except (e.Rejected, ObjectDoesNotExist):
        raise Http404


@login_required
@require_POST
@never_cache
def command(request):
    enabled()
    try:
        if len(request.body) > 10000:
            raise e.Rejected("PAYLOAD_LIMIT")
        d = json.loads(request.body)
        return JsonResponse(
            dispatch(request.user, d, request.META.get("REMOTE_ADDR", ""))
        )
    except ObjectDoesNotExist:
        return JsonResponse({"error": "NOT_FOUND"}, status=404)
    except e.Rejected as err:
        code = str(err)
        status = (
            429
            if code == "RATE_LIMIT"
            else (
                403
                if code in ("NOT_MEMBER", "NOT_HOST")
                else 503 if code == "PROVIDER_UNAVAILABLE" else 409
            )
        )
        return JsonResponse({"error": code}, status=status)
    except (ValueError, TypeError, RecursionError):
        return JsonResponse({"error": "INVALID_COMMAND"}, status=400)

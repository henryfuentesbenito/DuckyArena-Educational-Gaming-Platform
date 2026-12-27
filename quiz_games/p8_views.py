import json
from django.conf import settings
from django.templatetags.static import static
from apps.duckies.item_visuals import image_for_item, outfit_visual_key
from apps.duckies.models import Ducky, Item
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404, JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.cache import never_cache
from . import p8_engine as e
from .p8_commands import dispatch, limit
from .models import ArenaQuestionBank, ArenaParticipant
from apps.portal.views import SECTIONS
from apps.bank.models import Wallet
from apps.users.models import UserProfileEcomotor


def enabled():
    if not settings.P8_ENABLED:
        raise Http404


@login_required
@require_GET
@never_cache
def home(request):
    enabled()
    # Same outfit variant as Inventory. Resolve once per page, outside the room lock.
    visual = outfit_visual_key(Ducky.objects.filter(user=request.user).first())
    art = {
        item.code: static(path)
        for item in Item.objects.filter(code__in=e.RULES)
        if (path := image_for_item(item, visual))
    }
    banks = ArenaQuestionBank.objects.all()
    if not getattr(settings, "P8_CANDIDATES", False):
        banks = banks.exclude(reviewed_by="")
    return render(
        request,
        "quiz_games/p8.html",
        dict(
            section="arena",
            p8_art=art,
            section_title="QuizArenas",
            sections=SECTIONS,
            profile=UserProfileEcomotor.objects.filter(user=request.user).first(),
            wallet=None if settings.P7_EXTERNAL else Wallet.objects.filter(user=request.user).first(),
            p7_external=settings.P7_EXTERNAL,
            banks=banks.order_by("technology", "difficulty"),
            hosted=e.S.objects.filter(host=request.user, state__in=e.ACTIVE).order_by("-touched")[:50],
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
        limit(f"read:{request.user.pk}", 1, 10)
        return JsonResponse(e.state(request.user, pin))
    except e.Rejected as exc:
        if str(exc) in ("RATE_LIMIT", "LIMIT_UNAVAILABLE"):
            return JsonResponse({"error": str(exc)}, status=429 if str(exc) == "RATE_LIMIT" else 503)
        raise Http404
    except ObjectDoesNotExist:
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
                else 503 if code in ("PROVIDER_UNAVAILABLE", "LIMIT_UNAVAILABLE") else 409
            )
        )
        return JsonResponse({"error": code}, status=status)
    except (ValueError, TypeError, RecursionError):
        return JsonResponse({"error": "INVALID_COMMAND"}, status=400)

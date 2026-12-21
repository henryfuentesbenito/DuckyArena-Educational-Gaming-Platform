"""Rewards for uniquely solved challenges in explicitly approved content."""
import hashlib
import json
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.db.models import Q
from apps.ecomotor.models import RewardEvent
from apps.ecomotor.reward_service import process_reward
from apps.ecomotor.reward_types import RewardIdentity, ValidatedRewardFact
from apps.integrations.xp_destination import capture_xp_destination
from apps.users.models import UserProfileEcomotor
from apps.escape_arenas.models import (
    EscapeRoom, Room, Stage, Puzzle, Hint, StageAsset,
    EscapeInteractable, EscapeItemDefinition,
)


def digest(pk):
    queries = [
        EscapeRoom.objects.filter(pk=pk),
        Room.objects.filter(escape_room_id=pk),
        Stage.objects.filter(room__escape_room_id=pk),
        Puzzle.objects.filter(stage__room__escape_room_id=pk),
        Hint.objects.filter(Q(room__escape_room_id=pk) | Q(puzzle__stage__room__escape_room_id=pk)),
        StageAsset.objects.filter(stage__room__escape_room_id=pk),
        EscapeInteractable.objects.filter(room__escape_room_id=pk),
        EscapeItemDefinition.objects.filter(escape_room_id=pk),
    ]
    if not queries[0].exists():
        raise ValueError("Unknown adventure")
    data = {}
    for q in queries:
        fields = [f.attname for f in q.model._meta.concrete_fields if f.name not in ("created_at", "updated_at")]
        data[q.model._meta.label] = list(q.order_by("pk").values(*fields))
    return hashlib.sha256(json.dumps(data, cls=DjangoJSONEncoder, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def lock_content():
    if connection.vendor == "postgresql":
        # Prevent edits between checking the digest and persisting reward facts.
        tables = [EscapeRoom, Room, Stage, Puzzle, Hint, StageAsset, EscapeInteractable, EscapeItemDefinition]
        with connection.cursor() as c:
            c.execute("LOCK TABLE " + ", ".join(connection.ops.quote_name(m._meta.db_table) for m in tables) + " IN SHARE MODE")


def approved(pk):
    return settings.P7_ESCAPE_APPROVALS.get(str(pk))


def capture(user, adventure):
    if not settings.P7_EXTERNAL or adventure.pk not in settings.P7_ESCAPE_IDS:
        return {}
    lock_content()
    value = digest(adventure.pk)
    if not adventure.is_active or approved(adventure.pk) != value:
        return {}
    destination = capture_xp_destination(user)
    if not destination:
        raise ValueError("Missing profile")
    return {"p7_destination": destination, "p7_digest": value}


def eligible(session):
    pk = session.escape_room_id
    value = session.rules_snapshot.get("p7_digest")
    if not (settings.P7_EXTERNAL and pk in settings.P7_ESCAPE_IDS and value and approved(pk) == value):
        return False
    lock_content()
    return digest(pk) == value and EscapeRoom.objects.filter(pk=pk, is_active=True).exists()


def award(session, activity, key, moment):
    user = session.user
    UserProfileEcomotor.objects.select_for_update().get(user=user)
    if RewardEvent.objects.filter(user=user, source="ESCAPE", fact_id=key).exists():
        return
    fact = ValidatedRewardFact(
        RewardIdentity("ESCAPE", key, str(user.pk)), activity, moment,
        {"eligible": True}, {"xp_destination": session.rules_snapshot["p7_destination"]},
    )
    process_reward(user, fact, authorize_fact=lambda u, f: u.pk == session.user_id and f == fact)


@transaction.atomic
def challenge(session, puzzle):
    if not eligible(session) or puzzle.stage.room.escape_room_id != session.escape_room_id:
        return
    attempt = session.puzzle_attempts.filter(player=session.user, puzzle=puzzle, is_correct=True).first()
    progress = session.stage_progress.get(stage=puzzle.stage)
    if attempt and progress.is_solved and progress.completed_at:
        award(session, "ESCAPE_CHALLENGE", f"puzzle:{puzzle.pk}", progress.completed_at)


@transaction.atomic
def complete(session, room):
    if not eligible(session) or room.escape_room_id != session.escape_room_id:
        return
    progress = session.room_progress.get(room=room)
    if progress.status != "COMPLETED" or not progress.completed_at:
        return
    puzzles = set(room.stages.values_list("puzzles__pk", flat=True))
    puzzles.discard(None)
    solved = set(session.puzzle_attempts.filter(player=session.user, puzzle__stage__room=room, is_correct=True).values_list("puzzle_id", flat=True))
    if not puzzles or puzzles != solved:
        raise ValueError("Incomplete room")
    award(session, "ESCAPE_ROOM", f"room:{room.pk}", progress.completed_at)

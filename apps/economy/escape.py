"""Award the first verified completion of each approved Room."""

from django.conf import settings
from django.db import transaction
from apps.ecomotor.models import RewardEvent
from apps.ecomotor.reward_service import process_reward
from apps.ecomotor.reward_types import RewardIdentity, ValidatedRewardFact
from apps.integrations.xp_destination import capture_xp_destination
from apps.users.models import UserProfileEcomotor


def capture(user, adventure):
    if not settings.P7_EXTERNAL or adventure.pk not in settings.P7_ESCAPE_IDS:
        return {}
    destination = capture_xp_destination(user)
    if not destination:
        raise ValueError("Missing profile")
    return {"p7_destination": destination}


@transaction.atomic
def complete(session, room):
    dest = session.rules_snapshot.get("p7_destination")
    if (
        not dest
        or not settings.P7_EXTERNAL
        or session.escape_room_id not in settings.P7_ESCAPE_IDS
    ):
        return
    if (
        not session.escape_room.is_active
        or room.escape_room_id != session.escape_room_id
        or session.escape_room.version != session.rules_snapshot["version"]
    ):
        return
    progress = session.room_progress.get(room=room)
    if progress.status != "COMPLETED" or not progress.completed_at:
        return
    user = session.user
    UserProfileEcomotor.objects.select_for_update().get(user=user)
    room_id = f"room:{room.pk}"

    def seen(key):
        return RewardEvent.objects.filter(
            user=user, source="ESCAPE", fact_id=key
        ).exists()

    if seen(room_id):
        return
    puzzles = list(room.stages.order_by("order").values_list("puzzles__pk", flat=True))
    solved = set(
        session.puzzle_attempts.filter(
            player=user, puzzle__stage__room=room, is_correct=True
        ).values_list("puzzle_id", flat=True)
    )
    if not puzzles or set(puzzles) != solved:
        raise ValueError("Incomplete room")

    def award(activity, key):
        fact = ValidatedRewardFact(
            RewardIdentity("ESCAPE", key, str(user.pk)),
            activity,
            progress.completed_at,
            {"eligible": True},
            {"xp_destination": dest},
        )
        process_reward(
            user,
            fact,
            authorize_fact=lambda u, f: u.pk == session.user_id and f == fact,
        )

    for pk in puzzles:
        key = f"puzzle:{pk}"
        if not seen(key):
            award("ESCAPE_CHALLENGE", key)
    award("ESCAPE_ROOM", room_id)

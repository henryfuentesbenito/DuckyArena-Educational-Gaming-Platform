"""Versioned P8 lab engine. All commands serialize on the session row."""

import secrets
import uuid
from datetime import timedelta
from django.conf import settings
from django.db.models import Q
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.duckies.models import InventoryItem, EquippedItem, ItemLevel, Ducky
from apps.duckies.services import consume_item, equip_item
from apps.duckies.avatar import avatar_dto
from apps.ecomotor.official_catalog import CATALOG
from apps.integrations.xp_destination import capture_xp_destination
from apps.portal.onboarding import player_ready
from .models import (
    ArenaSession as S,
    ArenaParticipant as P,
    ArenaResponse as R,
    ArenaActivation as A,
    ArenaQuestionBank,
)
from .p8_questions import digest, snapshot, validate

ACTIVE = ("LOBBY", "OPEN", "CLOSED")
RULES = {
    "shop_smoke_screen": (5, 7, 10),
    "shop_option_inflator": (1, 2, 4),
    "shop_overclock": (1.2, 1.4, 1.6),
    "shop_firewall_shield": (1, 2, 3),
    "shop_noise_filter": (1, 2, 3),
    "shop_slow_time": (0.8, 0.6, 0.5),
}
ATTACK = {"shop_smoke_screen", "shop_option_inflator", "shop_overclock"}


class Rejected(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Rejected(message)


def authority():
    return "external-lab" if settings.P7_EXTERNAL else "local"


def locked(pin):
    room = S.objects.select_for_update().get(pin=pin)
    require(room.rules_version == "P8-v1", "RULES_VERSION")
    return room


def member(s, user):
    p = P.objects.filter(session=s, user=user).first()
    require(p is not None, "NOT_MEMBER")
    return p


def check_player(user):
    require(player_ready(user), "PLAYER_NOT_INITIALIZED")
    if settings.P7_EXTERNAL:
        from apps.economy.queue import binding

        return digest(binding(user))
    return ""


def create(user, tech, level, quantity):
    check_player(user)
    require(type(quantity) is int and 5 <= quantity <= 30, "QUANTITY")
    bank = ArenaQuestionBank.objects.filter(technology=tech, difficulty=level).first()
    require(
        bank
        and (bank.reviewed_by.strip() or getattr(settings, "P8_CANDIDATES", False)),
        "PROVIDER_UNAVAILABLE",
    )
    batch = dict(
        schema_version="1.0",
        technology=tech,
        difficulty=level,
        question_count=30,
        questions=bank.questions,
    )
    require(digest(batch) == bank.digest, "PROVIDER_UNAVAILABLE")
    try:
        validate(batch)
    except ValueError as exc:
        raise Rejected("PROVIDER_UNAVAILABLE") from exc
    manifest = dict(
        technology=tech,
        difficulty=level,
        bank=bank.digest,
        reviewed=bool(bank.reviewed_by.strip()),
        items=RULES,
        budget_ms=30000,
        cap_ms=60000,
        xp=5,
        dc=1,
        score_base=1000,
        streak_step=100,
        streak_cap=500,
    )
    qs = snapshot(bank.questions, quantity)
    for _ in range(10):
        try:
            with transaction.atomic():
                return S.objects.create(
                    host=user,
                    pin=f"{secrets.randbelow(1000000):06d}",
                    questions=qs,
                    manifest=manifest,
                    authority=authority(),
                )
        except IntegrityError:
            continue
    raise Rejected("PIN_UNAVAILABLE")


@transaction.atomic
def join(user, pin):
    s = locked(pin)
    check_player(user)
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    existing = P.objects.filter(session=s, user=user).first()
    if existing:
        return existing
    require(
        s.state == "LOBBY" and timezone.now() - s.touched < timedelta(minutes=15),
        "LOBBY_CLOSED",
    )
    require(s.participants.count() < 30, "ROOM_FULL")
    from .models import GamePlayer, Game

    require(
        not GamePlayer.objects.filter(
            player=user, game__status__in=[Game.Status.LOBBY, Game.Status.RUNNING]
        ).exists(),
        "LEGACY_PARTICIPATION",
    )
    try:
        with transaction.atomic():
            p = P.objects.create(session=s, user=user)
    except IntegrityError as e:
        raise Rejected("ACTIVE_PARTICIPATION") from e
    s.touched = timezone.now()
    s.save(update_fields=["touched"])
    return p


@transaction.atomic
def leave(user, pin):
    room = locked(pin)
    require(room.state == "LOBBY", "LOBBY_CLOSED")
    require(room.authority == authority(), "AUTHORITY_CHANGED")
    player = member(room, user)
    player.delete()
    room.revision += 1
    room.save(update_fields=["revision"])


def equipment(user):
    return list(equipped_stock(user))


def equipped_stock(user):
    return {(code, level): count for code, level, count in (
        EquippedItem.objects.filter(
            ducky__user=user, inventory_item__ducky__user=user,
            inventory_item__quantity__gt=0, inventory_item__item__code__in=RULES
        ).values_list("inventory_item__item__code", "inventory_item__item_level__level",
                      "inventory_item__quantity")
    )}


def initialize_round(s, now):
    s.state = "OPEN"
    s.started = now
    s.touched = now
    for p in s.participants.all():
        p.round_state = {
            "visible": [o["id"] for o in s.questions[s.round_index]["options"]],
            "removed": [],
            "effects": {},
            "budget": 30000.0,
            "anchor": 0.0,
            "answered": False,
        }
        p.save(update_fields=["round_state"])


def elapsed(s, now):
    return max(0.0, round((now - s.started).total_seconds() * 1000, 3))


def remaining(s, rs, now):
    """Integrate the piecewise rate from the last persisted anchor."""
    end = min(elapsed(s, now), 60000.0)
    anchor = rs["anchor"]
    effects = rs["effects"]
    clock = [
        (round(effects[k]["until"], 3), effects[k]["value"])
        for k in ("shop_overclock", "shop_slow_time")
        if k in effects
    ]
    cuts = sorted({anchor, end} | {t for t, _ in clock if anchor < t < end})
    cost = 0.0
    for a, b in zip(cuts, cuts[1:]):
        if a >= end:
            break
        rate = 1.0
        for t, v in clock:
            if a < t:
                rate *= v
        cost += (b - a) * max(0.5, min(1.6, rate))
    return max(0.0, round(rs["budget"] - cost, 6)) if elapsed(s, now) < 60000 else 0.0


def finish(s, now, cancel=False):
    s.state = "CANCELLED" if cancel else "FINISHED"
    s.finished = now
    s.participants.update(active=False, settlement="CANCELLED" if cancel else "PENDING")


def tick_locked(s, now):
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    old = s.state
    if s.state in ("LOBBY", "CLOSED") and now - s.touched >= timedelta(minutes=15):
        finish(s, now, True)
    elif s.state == "OPEN":
        players = list(s.participants.all())
        require(players and s.started and 0 <= s.round_index < len(s.questions), "INVALID_ROUND")
        require(all(p.active and type(p.round_state.get("answered")) is bool for p in players), "INVALID_PLAYER_STATE")
        if all(
            p.round_state["answered"] or remaining(s, p.round_state, now) <= 0
            for p in players
        ):
            for p in players:
                if not p.round_state["answered"]:
                    p.streak = 0
                    p.save(update_fields=["streak"])
            if s.round_index + 1 == len(s.questions):
                finish(s, now)
            else:
                s.state = "CLOSED"
                s.touched = now
    if old != s.state:
        s.revision += 1
        s.save()
    return s


@transaction.atomic
def tick(pin):
    return tick_locked(locked(pin), timezone.now())


@transaction.atomic
def host_command(user, pin, action, revision):
    s = locked(pin)
    require(s.host_id == user.pk, "NOT_HOST")
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    # Tick outside request transaction via caller/worker; no premature advance.
    now = timezone.now()
    if type(revision) is not int or revision != s.revision:
        raise Rejected("STALE_REVISION")
    if action == "start":
        require(s.authority == authority(), "AUTHORITY_CHANGED")
        require(
            s.state == "LOBBY"
            and now - s.touched < timedelta(minutes=15)
            and s.participants.exists(),
            "START_INVALID",
        )
        for p in s.participants.select_related("user").order_by("user_id"):
            p.binding_hash = check_player(p.user)
            p.destination = capture_xp_destination(p.user)
            require(p.destination, "NO_XP_DESTINATION")
            Ducky.objects.select_for_update().get(user=p.user)
            p.equipment = equipment(p.user)
            p.save(update_fields=["destination", "equipment", "binding_hash"])
        initialize_round(s, timezone.now())
    elif action == "advance":
        require(
            s.state == "CLOSED" and now - s.touched < timedelta(minutes=15),
            "ROUND_NOT_CLOSED",
        )
        s.round_index += 1
        initialize_round(s, timezone.now())
    elif action == "cancel":
        require(s.state in ACTIVE, "TERMINAL")
        finish(s, now, True)
    else:
        raise Rejected("UNKNOWN_COMMAND")
    s.revision += 1
    s.save()
    return s


@transaction.atomic
def answer(user, pin, round_id, option):
    revision, _ = answer_locked(locked(pin), user, round_id, option)
    return revision


def answer_locked(s, user, round_id, option):
    """Caller owns the room lock in an atomic transaction. Return revision and public change."""
    revision = s.revision
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    p = member(s, user)
    idx = next((i for i, q in enumerate(s.questions) if q["id"] == round_id), None)
    require(idx is not None, "ROUND_INVALID")
    current_round = s.state == "OPEN" and idx == s.round_index
    # The answer row and answered flag are written in the same transaction.
    # An unanswered current round needs no replay lookup. The unique response
    # constraint is still the final guard against inconsistent stored data.
    if not current_round or p.round_state.get("answered") is not False:
        old = R.objects.filter(participant=p, round_index=idx).first()
        if old:
            require(old.option == option, "ANSWER_CONFLICT")
            return s.revision, False
    require(current_round, "ROUND_INVALID")
    now = timezone.now()
    rs = p.round_state
    budget = remaining(s, rs, now)
    require(budget > 0 and not rs["answered"], "DEADLINE")
    require(option in rs["visible"], "OPTION_INVALID")
    correct = option == s.questions[idx]["correct"]
    p.streak = p.streak + 1 if correct else 0
    points = (
        int(1000 * max(0.5, budget / 30000) + min(500, 100 * (p.streak - 1)))
        if correct
        else 0
    )
    p.score += points
    p.correct += int(correct)
    rs["answered"] = True
    p.save(update_fields=["score", "correct", "streak", "round_state"])
    R.objects.create(
        participant=p,
        round_index=idx,
        option=option,
        correct=correct,
        points=points,
        answered=now,
    )
    # Before 30s / 1.6 even the fastest legal clock cannot have expired.
    # This avoids decoding every private JSON state on every early answer.
    if elapsed(s, now) < 18750 and s.participants.filter(
        active=True, round_state__answered=False
    ).exists():
        return s.revision, False
    revision_after = tick_locked(s, now).revision
    return revision_after, revision_after != revision


@transaction.atomic
def activate(user, pin, round_id, code, level, target, key):
    s = locked(pin)
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    p = member(s, user)
    try:
        key = uuid.UUID(str(key))
    except (ValueError, TypeError):
        raise Rejected("KEY_INVALID")
    fp = digest([round_id, code, level, target])
    old = A.objects.filter(actor=p, key=key).first()
    if old:
        require(old.fingerprint == fp, "KEY_CONFLICT")
        return {k: old.result[k] for k in ("accepted", "blocked")}
    require(
        s.state == "OPEN" and s.questions[s.round_index]["id"] == round_id,
        "ROUND_INVALID",
    )
    require(
        isinstance(code, str)
        and code in RULES
        and type(level) is int
        and 1 <= level <= 3,
        "ITEM_INVALID",
    )
    require([code, level] in p.equipment, "NOT_EQUIPPED_AT_START")
    require(
        not A.objects.filter(actor=p, round_index=s.round_index).exists(),
        "ALREADY_ACTIVATED",
    )
    other = (
        P.objects.filter(session=s, pk=target).first()
        if type(target) is int and 0 < target < 2**63
        else None
    )
    require(
        other is not None
        and ((other.pk != p.pk) if code in ATTACK else (other.pk == p.pk)),
        "TARGET_INVALID",
    )
    now = timezone.now()
    for person in (p, other):
        require(
            not person.round_state["answered"]
            and remaining(s, person.round_state, now) > 0,
            "PLAYER_CLOSED",
        )
    rs = other.round_state
    effects = rs["effects"]
    t = elapsed(s, now)
    value = s.manifest["items"][code][level - 1]
    require(code not in effects or round(effects[code]["until"], 3) <= t, "EFFECT_ACTIVE")
    shield = effects.get("shop_firewall_shield")
    blocked = (
        code in ("shop_smoke_screen", "shop_option_inflator")
        and shield
        and shield["value"] >= level
        and shield["until"] > t
    )
    q = s.questions[s.round_index]
    # Plan all changes before consumption.
    if code == "shop_option_inflator":
        available = sorted(
            o["id"] for o in q["extra"] if o["id"] not in rs["visible"] + rs["removed"]
        )
        require(len(available) >= value, "INSUFFICIENT_DISTRACTORS")
    if blocked:
        del effects["shop_firewall_shield"]
    elif code == "shop_option_inflator":
        rs["visible"] += available[:value]
        secrets.SystemRandom().shuffle(rs["visible"])
        effects[code] = {"until": 60000, "value": value}
    elif code == "shop_noise_filter":
        false = sorted(i for i in rs["visible"] if i != q["correct"])
        removed = false[: min(value, len(false) - 1)]
        require(bool(removed), "NO_FILTER_TARGET")
        rs["visible"] = [i for i in rs["visible"] if i not in removed]
        rs["removed"] += removed
        effects[code] = {"until": 60000, "value": value}
    elif code in ("shop_overclock", "shop_slow_time"):
        rs["budget"] = remaining(s, rs, now)
        rs["anchor"] = t
        effects[code] = {"until": round(t + 5000, 3), "value": value}
    else:
        effects[code] = {
            "until": round(t + value * 1000, 3) if code == "shop_smoke_screen" else 60000,
            "value": value,
        }
    variant = ItemLevel.objects.select_related("item").get(item__code=code, level=level)
    consume_item(
        user,
        variant.item,
        1,
        f"quiz:p8:{s.pk}:{p.pk}:{key}",
        game_reference=f"p8:{s.pk}:{s.round_index}",
        item_level=variant,
        server_accepted=True,
    )
    other.save(update_fields=["round_state"])
    result = {"accepted": True, "blocked": bool(blocked)}
    A.objects.create(
        actor=p, round_index=s.round_index, key=key, fingerprint=fp,
        result={**result, "code": code, "level": level, "target": other.pk,
                "at_ms": t, "until_ms": None if blocked else effects[code]["until"]},
    )
    return result


_STAGES = {row["code"]: row["name"] for row in CATALOG["stages"]}
_BRANCHES = {row["code"]: row["name"] for row in CATALOG["specializations"]}


def _card(player, host_id):
    profile = getattr(player.user, "userprofileecomotor", None)
    return {
        "host": player.user_id == host_id,
        "level": profile.current_level if profile else None,
        "era": _STAGES.get(profile.current_stage_code) if profile else None,
        "branch": _BRANCHES.get(profile.active_specialization_code) if profile else None,
    }


def _summary(s, p):
    # Missing rounds break a streak. Only return the caller's aggregate totals.
    answers = dict(p.responses.values_list("round_index", "correct"))
    best = run = 0
    for i in range(len(s.questions)):
        run = run + 1 if answers.get(i) else 0
        best = max(best, run)
    used = received = blocked = 0
    events = A.objects.filter(actor__session=s).filter(
        Q(actor=p) | Q(result__target=p.pk)
    ).values_list("actor_id", "result")
    for actor, result in events:
        if actor == p.pk:
            used += 1
        elif result.get("target") == p.pk:
            received += 1
            blocked += int(bool(result.get("blocked")))
    return dict(answered=len(answers), best_streak=best, used=used,
                received=received, blocked=blocked)


@transaction.atomic
def state(user, pin):
    s = locked(pin)
    # Authorize before retrieving the roster. Keep the room lock so all
    # participant and question data belong to the same committed round.
    p = P.objects.filter(session=s, user=user).first()
    require(p or s.host_id == user.pk, "NOT_MEMBER")
    players = list(s.participants.select_related("user__userprofileecomotor").defer(
        "user__userprofileecomotor__historical_xp_total",
        "user__userprofileecomotor__specialization_version",
    ).order_by(
        *(["joined", "pk"] if s.state == "OPEN"
          else ["-score", "-correct", "joined", "pk"])
    ))
    duckies = {
        d.user_id: d for d in Ducky.objects.filter(
            user_id__in=[x.user_id for x in players]
        ).select_related("user", "selected_outfit")
    }
    data = dict(
        pin=s.pin,
        state=s.state,
        revision=s.revision,
        host=s.host_id == user.pk,
        round=s.round_index + 1,
        total=len(s.questions),
        server_now=timezone.now().isoformat(),
        players=[
            dict(
                id=x.pk,
                name=x.user.get_username(),
                avatar=avatar_dto(duckies.get(x.user_id)),
                card=_card(x, s.host_id),
                score=x.score if s.state != "OPEN" else None,
            )
            for x in players
        ],
    )
    data.update(
        technology=s.manifest["technology"],
        rules=s.manifest["items"],
        difficulty=s.manifest["difficulty"],
        reviewed=s.manifest["reviewed"],
    )
    if p:
        if s.state == "LOBBY":
            data["inventory"] = list(
                stock(user).values("pk", "item__code", "item_level__level", "quantity")
            )
        if s.state == "FINISHED":
            data.update(hits=p.correct, xp=p.correct * 5, dc=p.correct, stats=_summary(s, p))
        status = p.settlement
        if status == "QUEUED":
            from apps.ecomotor.models import RewardEvent

            ids = [
                f"p8:answer:{pk}"
                for pk in p.responses.filter(correct=True).values_list("pk", flat=True)
            ]
            statuses = list(
                RewardEvent.objects.filter(
                    user=p.user, source="QUIZ", fact_id__in=ids
                ).values_list("status", flat=True)
            )
            if len(statuses) != len(ids) or "REVIEW" in statuses:
                status = "REVIEW"
            elif all(x == "APPLIED" for x in statuses):
                status = "APPLIED"
        data.update(
            member=p.pk,
            settlement=status,
            equipment=equipment(user) if s.state == "LOBBY" else p.equipment,
        )
    if s.state in ("OPEN", "CLOSED", "FINISHED"):
        q = s.questions[s.round_index]
        data.update(round_id=q["id"], statement=q["statement"], code=q["code"])
        if p:
            # Only the two parties see an activation. Legacy rows lack target/code.
            events = A.objects.filter(
                actor__session=s, round_index=s.round_index
            ).filter(Q(actor=p) | Q(result__target=p.pk)).order_by("pk")
            rows = list(events.values_list("actor_id", "result"))
            data["tactics"] = [dict(result, actor=actor) for actor, result in rows
                               if "code" in result and result.get("target")]
        if p and s.state == "OPEN":
            rs = p.round_state
            smoke = rs["effects"].get("shop_smoke_screen", {})
            current = equipped_stock(user)
            now = timezone.now()
            live = {
                k: v for k, v in rs["effects"].items() if round(v["until"], 3) > elapsed(s, now)
            }
            data["charges"] = [current.get(tuple(pair), 0) for pair in p.equipment]
            data["elapsed_ms"] = elapsed(s, now)
            data["live"] = live
            data["server_now"] = now.isoformat()
            data["available"] = [
                [code, level] for code, level in p.equipment
                if (code, level) in current and (
                    code != "shop_option_inflator" or len(q["extra"]) >= RULES[code][level - 1]
                ) and (code != "shop_noise_filter" or len(rs["visible"]) > 2)
            ]
            data["effects"] = list(live)
            data["activated"] = any(actor == p.pk for actor, _ in rows)
            data.update(
                remaining_ms=int(remaining(s, rs, now)),
                answered=rs["answered"],
                smoke=round(smoke.get("until", 0), 3) > elapsed(s, now),
                options=[
                    next(o for o in q["options"] + q["extra"] if o["id"] == oid)
                    for oid in rs["visible"]
                ],
            )
        if s.state in ("CLOSED", "FINISHED"):
            if p:
                data["my_answer"] = p.responses.filter(round_index=s.round_index).values(
                    "correct", "points"
                ).first()
            data["explanation"] = q["explanation"]
            data["correct_text"] = next(
                o["text"] for o in q["options"] if o["id"] == q["correct"]
            )
    return data


@transaction.atomic
def settle(participant_id):
    p0 = P.objects.get(pk=participant_id)
    s = S.objects.select_for_update().get(pk=p0.session_id)
    p = P.objects.select_for_update().select_related("user").get(pk=participant_id)
    require(s.rules_version == "P8-v1", "RULES_VERSION")
    if s.state != "FINISHED" or p.settlement != "PENDING":
        return
    require(s.authority == authority(), "AUTHORITY_CHANGED")
    if settings.P7_EXTERNAL:
        require(p.binding_hash == check_player(p.user), "IDENTITY_CHANGED")
    from apps.ecomotor.reward_service import process_reward
    from apps.ecomotor.reward_types import RewardIdentity, ValidatedRewardFact

    rows = list(p.responses.filter(correct=True).order_by("round_index"))
    require(len(rows) == p.correct and all(
        0 <= row.round_index < len(s.questions)
        and row.option == s.questions[row.round_index]["correct"]
        for row in rows
    ), "INVALID_REWARD_FACTS")
    require(not rows or p.destination, "NO_XP_DESTINATION")
    for row in rows:
        fact = ValidatedRewardFact(
            RewardIdentity("QUIZ", f"p8:answer:{row.pk}", str(p.user_id)),
            "QUIZ_CORRECT",
            row.answered,
            {"eligible": True},
            {"xp_destination": p.destination},
        )
        event, _ = process_reward(
            p.user,
            fact,
            authorize_fact=lambda user, candidate: user.pk == p.user_id
            and candidate == fact,
        )
        require(
            event.result_snapshot["xp"] == s.manifest["xp"]
            and event.result_snapshot["coins"] == s.manifest["dc"],
            "POLICY_CHANGED",
        )
    p.settlement = (
        "QUEUED"
        if rows and settings.P7_EXTERNAL
        else "APPLIED" if rows else "NO_REWARD"
    )
    p.save(update_fields=["settlement"])


def stock(user):
    return InventoryItem.objects.filter(
        ducky__user=user, item__code__in=RULES, item_level__isnull=False, quantity__gt=0
    )


@transaction.atomic
def equip(user, pin, pk):
    room = locked(pin)
    member(room, user)
    require(
        room.state == "LOBBY" and timezone.now() - room.touched < timedelta(minutes=15),
        "LOBBY_CLOSED",
    )
    require(type(pk) is int and 0 < pk < 2**63, "ITEM_INVALID")
    row = stock(user).select_related("item", "item_level").get(pk=pk)
    equip_item(user, row.item, item_level=row.item_level)

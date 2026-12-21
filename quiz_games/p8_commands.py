"""One authenticated command path for HTTP and Channels."""

from time import time
from uuid import UUID
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.db import transaction, OperationalError
from . import p8_engine as e
from .models import ArenaReceipt
from .p8_questions import digest


def limit(key, period, maximum):
    name = f"p8:{key}:{int(time())//period}"
    if not cache.add(name, 1, period + 1) and cache.incr(name) > maximum:
        raise e.Rejected("RATE_LIMIT")


def notify(pin):
    # Members receive only an invalidation. The next read is always private.
    layer = get_channel_layer()
    if layer:
        async_to_sync(layer.group_send)("p8." + pin, {"type": "room.changed"})


@transaction.atomic
def execute(user, d):
    a = d.get("action")
    pin = d.get("pin")
    if a != "create":
        e.require(
            isinstance(pin, str) and len(pin) == 6 and pin.isascii() and pin.isdigit(),
            "INVALID_PIN",
        )
    if a == "tick":
        s = e.locked(pin)
        if s.host_id != user.pk:
            e.member(s, user)
        rev = s.revision
        e.tick(pin)
        if e.S.objects.get(pk=s.pk).revision != rev:
            transaction.on_commit(lambda: notify(pin), robust=True)
        return {"pin": pin}
    key = UUID(str(d.get("request_id")))
    fp = digest(d)
    receipt, new = ArenaReceipt.objects.get_or_create(
        user=user, key=key, defaults={"fingerprint": fp}
    )
    if not new:
        e.require(receipt.fingerprint == fp, "KEY_CONFLICT")
        return receipt.result
    result = {}
    if a == "create":
        pin = e.create(
            user, d.get("technology"), d.get("difficulty"), d.get("quantity")
        ).pin
    elif a == "join":
        e.join(user, pin)
    elif a in ("start", "advance", "cancel"):
        e.host_command(user, pin, a, d.get("revision"))
    elif a == "answer":
        e.answer(user, pin, d.get("round_id"), d.get("option"))
    elif a == "equip":
        e.equip(user, pin, d.get("inventory_id"))
    elif a == "activate":
        result = e.activate(
            user,
            pin,
            d.get("round_id"),
            d.get("code"),
            d.get("level"),
            d.get("target"),
            key,
        )
    else:
        raise e.Rejected("UNKNOWN_COMMAND")
    result.update(
        pin=pin, request_id=str(key), revision=e.S.objects.get(pin=pin).revision
    )
    receipt.result = result
    receipt.save(update_fields=["result"])
    transaction.on_commit(lambda: notify(pin), robust=True)
    return result


def dispatch(user, d, ip):
    e.require(user.is_authenticated and user.is_active, "NOT_MEMBER")
    e.require(isinstance(d, dict), "INVALID_PAYLOAD")
    limit(f"user:{user.pk}", 1, 10)
    if d.get("action") == "join":
        limit(f"join:{user.pk}", 60, 5)
        limit(f"ip:{ip}", 60, 60)
    for attempt in range(3):
        try:
            return execute(user, d)
        except OperationalError as error:
            if (
                getattr(error.__cause__, "sqlstate", None) not in ("40P01", "40001")
                or attempt == 2
            ):
                raise

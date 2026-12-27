"""One authenticated command path for HTTP and Channels."""

from time import time
from uuid import UUID
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.cache import caches
from django.db import connection, transaction, OperationalError
from django.utils import timezone
from config.p8_cache import P8RedisCache
from . import p8_engine as e
from .models import ArenaReceipt
from .p8_questions import digest


def limit(key, period, maximum):
    name = f"p8:{key}:{int(time())//period}"
    try:
        cache = caches[getattr(settings, "P8_CACHE", "default")]
        if isinstance(cache, P8RedisCache):
            count = cache.count_window(name, period + 1)
        else:
            for _ in range(2):
                if cache.add(name, 1, period + 1):
                    return
                try:
                    count = cache.incr(name)
                    break
                except ValueError:
                    continue
            else:
                raise RuntimeError("Counter expired")
    except Exception as exc:
        raise e.Rejected("LIMIT_UNAVAILABLE") from exc
    if count > maximum:
        raise e.Rejected("RATE_LIMIT")


def notify(pin):
    # Members receive only an invalidation. The next read is always private.
    layer = get_channel_layer()
    if layer:
        async_to_sync(layer.group_send)("p8." + pin, {"type": "room.changed"})


def claim_receipt(user, key, fingerprint):
    """Reserve a receipt atomically before any gameplay side effect.

    PostgreSQL's unique constraint arbitrates concurrent claims. A conflicting
    insert waits for the other transaction, then the next READ COMMITTED query
    sees its committed result. All mutations still share execute's transaction.
    """
    if connection.vendor != "postgresql":
        return ArenaReceipt.objects.get_or_create(
            user=user, key=key, defaults={"fingerprint": fingerprint}
        )
    table = connection.ops.quote_name(ArenaReceipt._meta.db_table)
    created = timezone.now()
    with connection.cursor() as cursor:
        cursor.execute(
            f'INSERT INTO {table} ("user_id", "key", "fingerprint", "result", "created") '
            'VALUES (%s, %s, %s, %s, %s) '
            'ON CONFLICT ("user_id", "key") DO NOTHING RETURNING "id"',
            [user.pk, key, fingerprint,
             connection.ops.adapt_json_value({}, ArenaReceipt._meta.get_field("result").encoder),
             created],
        )
        row = cursor.fetchone()
    if row:
        # Hydrate the known fields without an extra SELECT.
        receipt = ArenaReceipt(pk=row[0], user=user, key=key,
                               fingerprint=fingerprint, result={}, created=created)
        receipt._state.adding = False
        receipt._state.db = connection.alias
        return receipt, True
    return ArenaReceipt.objects.get(user=user, key=key), False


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
    receipt, new = claim_receipt(user, key, fp)
    if not new:
        e.require(receipt.fingerprint == fp, "KEY_CONFLICT")
        return receipt.result
    result = {}
    revision = None
    public_change = True
    if a == "create":
        pin = e.create(
            user, d.get("technology"), d.get("difficulty"), d.get("quantity")
        ).pin
    elif a == "leave":
        e.leave(user, pin)
    elif a == "join":
        e.join(user, pin)
    elif a in ("start", "advance", "cancel"):
        e.host_command(user, pin, a, d.get("revision"))
    elif a == "answer":
        # Individual answers change only the author's private snapshot until
        # the round transitions. Avoid broadcasting N identical public snapshots.
        revision, public_change = e.answer_locked(
            e.locked(pin), user, d.get("round_id"), d.get("option")
        )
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
        pin=pin, request_id=str(key), revision=revision if revision is not None else e.S.objects.get(pin=pin).revision
    )
    receipt.result = result
    receipt.save(update_fields=["result"])
    if public_change:
        transaction.on_commit(lambda: notify(pin), robust=True)
    return result


def dispatch(user, d, ip):
    e.require(user.is_authenticated and user.is_active, "NOT_MEMBER")
    e.require(isinstance(d, dict), "INVALID_PAYLOAD")
    limit(f"user:{user.pk}", 1, 10)
    if d.get("action") == "join":
        limit(f"join:{user.pk}", 60, 5)
        limit(f"ip:{ip}", 60, getattr(settings, "P8_JOIN_IP_LIMIT", 5))
    for attempt in range(3):
        try:
            return execute(user, d)
        except OperationalError as error:
            if (
                getattr(error.__cause__, "sqlstate", None) not in ("40P01", "40001")
                or attempt == 2
            ):
                raise

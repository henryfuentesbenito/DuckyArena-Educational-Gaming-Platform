"""One step per transaction. Concurrent senders share the same P5 key."""

from datetime import timedelta
import logging
from django.db import connection, transaction
from django.utils import timezone
from apps.duckies.models import Item, ItemLevel, ItemGrant, Ducky
from apps.duckies.services import grant_item
from apps.integrations.duckybank_client import BankClient, BankError
from .models import Outbox
from .queue import binding, client

log = logging.getLogger(__name__)
DONE = {"APPLIED", "COMPLETED", "FAILED", "REVERSED", "REVIEW"}
NETWORK = {
    "DEBIT_PENDING": "debit",
    "PENDING_BANK": "credit",
    "REVERSAL_PENDING": "reversal",
}


def payload(row, kind):
    return dict(
        subject=row.subject,
        kind=kind,
        amount=row.amount,
        source=row.reward.source if row.reward_id else "shop",
        reference=row.receipt["operation_id"] if kind == "reversal" else str(row.pk),
        idempotency_key=f"p7-{kind}-{row.pk}",
    )


def bound(row):
    if binding(row.user) != dict(subject=row.subject, bank=row.bank):
        raise ValueError("Binding changed")


def remote(row, kind, audit=False):
    if connection.in_atomic_block or not connection.get_autocommit():
        raise RuntimeError("HTTP inside transaction")
    bound(row)
    api = client()
    p = payload(row, kind)
    try:
        result = api.lookup(p["idempotency_key"])
    except BankError as e:
        if audit or e.args[0] != 404:
            raise
        try:
            result = api.submit(**p)
        except BankError as exc:
            if exc.args[0] != 422:
                raise
            result = api.lookup(p["idempotency_key"])
    try:
        return BankClient._receipt(result, p)
    except BankError as e:
        if e.args[0] != 422:
            raise
        return e.args[1]


def grants(row):
    return ItemGrant.objects.filter(
        ducky__user_id=row.user_id, operation_key=row.grant_key
    )


def move(row, state):
    row.state = state
    row.attempts = 0
    row.error = ""
    row.due = timezone.now()
    row.save()
    if row.reward_id:
        if row.training_id:
            row.training.status = state
            row.training.save(update_fields=["status"])
        row.reward.status = state
        row.reward.save(update_fields=["status"])
        if state == "REVIEW":
            log.error("P7 review %s", row.pk)


def deliver(row):
    d = row.snapshot
    item = Item.objects.get(pk=d["item"], code=d["code"], consumable=True)
    level = ItemLevel.objects.get(pk=d["level"], item=item, level=d["number"])
    grant_item(
        row.user,
        item,
        d["units"],
        row.grant_key,
        item_level=level,
        reference_type="p7",
        reference_id=str(row.pk),
    )
    if not valid_grant(row):
        raise ValueError("Grant mismatch")
    move(row, "COMPLETED")


def valid_grant(row):
    d = row.snapshot
    return (
        grants(row)
        .filter(
            item_id=d["item"],
            item_level_id=d["level"],
            quantity=d["units"],
            reference_type="p7",
            reference_id=str(row.pk),
        )
        .exists()
    )


@transaction.atomic
def compensate(pk):
    row = Outbox.objects.select_for_update().get(pk=pk)
    bound(row)
    if row.state != "GRANT_PENDING" or not row.attempts:
        raise ValueError("Requires a failed delivery")
    BankClient._receipt(row.receipt, payload(row, "debit"))
    Ducky.objects.select_for_update().get(user=row.user)
    if grants(row).exists():
        raise ValueError("Already delivered")
    move(row, "REVERSAL_PENDING")


def step(pk):
    row = Outbox.objects.get(pk=pk)
    state = row.state
    if state in DONE:
        return state
    result = remote(row, NETWORK[state]) if state in NETWORK else None
    with transaction.atomic():
        current = Outbox.objects.select_for_update().get(pk=pk)
        if current.state != state:
            return current.state
        bound(current)
        if state == "CREATED":
            move(current, "DEBIT_PENDING")
        elif state == "DEBIT_CONFIRMED":
            move(current, "GRANT_PENDING")
        elif state == "GRANT_PENDING":
            deliver(current)
        else:
            if result["request"] != payload(current, NETWORK[state]):
                raise ValueError("Mismatch")
            rejected = result["status"] == "rejected"
            if state == "REVERSAL_PENDING":
                if rejected:
                    raise ValueError("Reversal rejected")
                current.reversal = result
                move(current, "REVERSED")
            else:
                current.receipt = result
                if current.reward_id:
                    move(current, "REVIEW" if rejected else "APPLIED")
                else:
                    move(current, "FAILED" if rejected else "DEBIT_CONFIRMED")
        return current.state


def process(pk):
    for _ in range(5):
        old = Outbox.objects.get(pk=pk)
        try:
            if step(pk) in DONE:
                break
        except Exception as exc:
            with transaction.atomic():
                row = Outbox.objects.select_for_update().get(pk=pk)
                if old.state == row.state and row.state not in DONE:
                    row.attempts += 1
                    row.error = type(exc).__name__[:80]
                    row.due = timezone.now() + timedelta(
                        seconds=min(3600, 2 ** min(12, row.attempts))
                    )
                    row.save(update_fields=["attempts", "error", "due"])
                    log.warning("P7 pending %s %s %s", pk, row.state, row.error)
            raise
    return Outbox.objects.get(pk=pk)


def audit(row):
    if row.state not in DONE:
        raise ValueError("Pending")
    kind = "credit" if row.reward_id else "debit"
    receipt = remote(row, kind, audit=True)
    if receipt != row.receipt or (receipt["status"] == "rejected") != (
        row.state in ("FAILED", "REVIEW")
    ):
        raise ValueError("Receipt mismatch")
    if row.reward_id:
        if (
            row.reward.status != row.state
            or row.reward.user_id != row.user_id
            or row.reward.result_snapshot != row.snapshot
            or row.snapshot["coins"] != row.amount
            or row.reward.payload_fingerprint != row.fingerprint
            or row.state == "REVIEW"
        ):
            raise ValueError("Reward review")
    else:
        if row.amount != row.snapshot["price"] * row.snapshot["packs"]:
            raise ValueError("Price mismatch")
        if row.state == "COMPLETED":
            if not valid_grant(row):
                raise ValueError("Missing grant")
        elif grants(row).exists():
            raise ValueError("Unexpected grant")
        if (
            row.state == "REVERSED"
            and remote(row, "reversal", audit=True) != row.reversal
        ):
            raise ValueError("Reversal mismatch")

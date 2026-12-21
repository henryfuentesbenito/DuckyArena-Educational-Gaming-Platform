"""Write-side API. Call inside the originating local transaction."""

from django.conf import settings
from apps.identity.models import ExternalIdentity
from apps.identity.oidc import validate
from apps.identity.services import eligible
from apps.integrations.duckybank_client import BankClient
from .models import Outbox, PurchaseIntent
from .catalog import MANIFEST


def binding(user, *, require_ready=True):
    if not (settings.P7_EXTERNAL and settings.P6_ENABLED and settings.P6_BANK):
        raise ValueError("P7 disabled")
    c = validate()
    i = (
        ExternalIdentity.objects.select_related("user")
        .filter(user=user, issuer=c["ISSUER"])
        .first()
    )
    if not i or (require_ready and not i.ready):
        raise ValueError("Identidad bancaria pendiente")
    return dict(
        subject=eligible(i).global_subject,
        bank=c["BANK_URL"].rstrip("/") + "|" + c["BANK_ISSUER"],
    )


def client():
    c = settings.P6
    return BankClient(c["BANK_URL"], c["BANK_ISSUER"], c["BANK_SECRET"])


def enqueue_reward(event, key):
    Outbox.objects.create(
        user=event.user,
        reward=event,
        key=key,
        fingerprint=event.payload_fingerprint,
        amount=event.result_snapshot["coins"],
        snapshot=event.result_snapshot,
        state="PENDING_BANK",
        **binding(event.user, require_ready=False),
    )


def existing(user, key, fp):
    intent = PurchaseIntent.objects.filter(user=user, key=key).first()
    if intent and (not settings.P7_EXTERNAL or intent.fingerprint != fp):
        from apps.shop.services import PurchaseIdempotencyConflict

        raise PurchaseIdempotencyConflict("Operación previa con otra solicitud o banco")
    return intent


def order(user, key, fp, offer, qty):
    item = offer.item
    level = offer.item_level
    if (
        not item.consumable
        or not level
        or MANIFEST.get(offer.code)
        != (item.code, level.level, offer.price_coins, offer.included_quantity)
    ):
        raise ValueError("Oferta fuera del catálogo P7 V1")
    return PurchaseIntent.objects.create(
        user=user,
        key=key,
        fingerprint=fp,
        amount=offer.price_coins * qty,
        state="CREATED",
        **binding(user),
        snapshot=dict(
            version=1,
            sku=offer.code,
            price=offer.price_coins,
            packs=qty,
            units=offer.included_quantity * qty,
            item=item.pk,
            level=level.pk,
            code=item.code,
            number=level.level,
        ),
    )

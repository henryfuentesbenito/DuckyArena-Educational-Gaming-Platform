"""Fail closed when a new reward path overlaps a legacy ledger operation.
Read-only: never manufacture historical reward events or alter balances.
"""
from apps.bank.models import Transaction
from .models import XPEvent, SpecializationXPEvent


class LegacyRewardOverlap(ValueError):
    pass


def assert_no_legacy_effects(profile, *, xp_key, coin_key):
    if (XPEvent.objects.filter(profile=profile, operation_key=xp_key).exists()
            or SpecializationXPEvent.objects.filter(profile=profile, operation_key=xp_key).exists()
            or (coin_key is not None and Transaction.objects.filter(wallet__user_id=profile.user_id, operation_key=coin_key).exists())):
        raise LegacyRewardOverlap('Legacy reward evidence exists; reconcile before central settlement')

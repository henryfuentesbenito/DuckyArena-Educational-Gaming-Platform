import logging
import hashlib
import re
import secrets
from http.client import HTTPException

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from apps.integrations.duckybank_client import BankClient, BankError

from .models import ExternalIdentity


def identifier(issuer, subject):
    if not isinstance(subject, str) or not re.fullmatch(r"[!-~]{1,255}", subject):
        raise ValueError("subject")
    return hashlib.sha256((issuer + "\0" + subject).encode()).hexdigest()


logger = logging.getLogger(__name__)


def eligible_user(user):
    if (not user.is_active or user.is_staff or user.is_superuser
            or user.groups.exists() or user.user_permissions.exists()):
        raise ValueError("account")


def eligible(i):
    eligible_user(i.user)
    if (
        not i.user.is_active
        or i.user.is_staff
        or i.user.is_superuser
        or i.user.has_usable_password()
        or i.global_subject != identifier(i.issuer, i.subject)
    ):
        raise ValueError("account")
    return i


def resolve(subject, signup):
    issuer = settings.P6["ISSUER"]
    key = identifier(issuer, subject)
    qs = ExternalIdentity.objects.select_related("user").filter(
        issuer=issuer, subject=subject
    )
    i = qs.first()
    if not i and signup and settings.P6_SIGNUP:
        try:
            with transaction.atomic():
                user = get_user_model().objects.create_user(
                    username="oidc_" + secrets.token_hex(16), password=None
                )
                i = ExternalIdentity.objects.create(
                    user=user, issuer=issuer, subject=subject, global_subject=key
                )
        except IntegrityError:
            i = qs.first()
    if not i:
        raise ValueError("unmapped")
    return eligible(i)


def provision(i):
    c = settings.P6
    if (
        i.ready
        or not settings.P6_BANK
        or not settings.P6_ENABLED
        or i.issuer != c["ISSUER"]
    ):
        return
    eligible(i)
    try:
        data = BankClient(c["BANK_URL"], c["BANK_ISSUER"], c["BANK_SECRET"]).provision(
            i.global_subject
        )
    except (BankError, HTTPException, OSError, ValueError, TypeError, KeyError):
        logger.warning("P6 bank provisioning pending")
        return
    except Exception:
        logger.error("P6 unexpected provisioning failure")
        return
    if (
        isinstance(data, dict)
        and data.get("subject") == i.global_subject
        and data.get("currency") == "DC"
        and type(data.get("balance")) is int
        and 0 <= data["balance"] < 2**63
    ):
        ExternalIdentity.objects.filter(
            pk=i.pk, global_subject=i.global_subject
        ).update(ready=True)
        i.ready = True

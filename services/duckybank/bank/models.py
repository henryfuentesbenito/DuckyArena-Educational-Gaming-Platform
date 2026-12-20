import uuid
from django.db import models as m


class Wallet(m.Model):
    global_subject = m.CharField(max_length=128, unique=True)
    available_balance = m.PositiveBigIntegerField(default=0)


class Transaction(m.Model):
    wallet = m.ForeignKey(Wallet, on_delete=m.PROTECT)
    operation_id = m.UUIDField(default=uuid.uuid4, unique=True)
    issuer = m.CharField(max_length=128)
    key = m.CharField(max_length=255)
    payload = m.JSONField()
    amount = m.BigIntegerField()
    balance_after = m.PositiveBigIntegerField()
    reversal_of = m.OneToOneField("self", null=True, on_delete=m.PROTECT)
    created_at = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["issuer", "key"], name="issuer_key"),
            m.CheckConstraint(condition=~m.Q(amount=0), name="nonzero"),
        ]


class Token(m.Model):
    digest = m.CharField(max_length=64, primary_key=True)
    issuer = m.CharField(max_length=128)
    scopes = m.JSONField()
    expires = m.BigIntegerField()


class Bucket(m.Model):
    name = m.CharField(max_length=200, primary_key=True)
    minute = m.BigIntegerField()
    hits = m.IntegerField(default=0)


class Rejection(m.Model):
    issuer = m.CharField(max_length=128)
    key = m.CharField(max_length=128)
    payload = m.JSONField()
    result = m.JSONField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["issuer", "key"], name="rejection_key")
        ]

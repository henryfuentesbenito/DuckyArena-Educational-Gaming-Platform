import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Outbox(models.Model):
    """One durable operation per purchase or coin-bearing reward."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reward = models.OneToOneField(
        "ecomotor.RewardEvent", null=True, on_delete=models.PROTECT
    )
    key = models.CharField(max_length=255)
    training = models.OneToOneField(
        "training.TrainingRewardDelivery", null=True, on_delete=models.PROTECT
    )
    fingerprint = models.CharField(max_length=64)
    subject = models.CharField(max_length=64)
    bank = models.CharField(max_length=512)
    amount = models.PositiveBigIntegerField()
    snapshot = models.JSONField()
    state = models.CharField(max_length=24)
    receipt = models.JSONField(null=True)
    reversal = models.JSONField(null=True)
    attempts = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=80, blank=True)
    due = models.DateTimeField(default=timezone.now, db_index=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"],
                condition=models.Q(reward__isnull=True),
                name="p7_purchase_key",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="p7_positive"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        reward__isnull=False,
                        state__in=["PENDING_BANK", "APPLIED", "REVIEW"],
                    )
                    | models.Q(
                        reward__isnull=True,
                        state__in=[
                            "CREATED",
                            "DEBIT_PENDING",
                            "DEBIT_CONFIRMED",
                            "GRANT_PENDING",
                            "COMPLETED",
                            "FAILED",
                            "REVERSAL_PENDING",
                            "REVERSED",
                        ],
                    )
                ),
                name="p7_state_kind",
            ),
        ]

    @property
    def grant_key(self):
        return f"p7-grant-{self.pk}"


class PurchaseManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(reward__isnull=True)


class PurchaseIntent(Outbox):
    objects = PurchaseManager()

    class Meta:
        proxy = True

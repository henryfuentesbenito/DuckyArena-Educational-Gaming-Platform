from django.conf import settings
from django.db import models


class ExternalIdentity(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    issuer = models.CharField(max_length=255)
    subject = models.CharField(max_length=255)
    global_subject = models.CharField(max_length=64, unique=True)
    ready = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["issuer", "subject"], name="p6_unique_identity"
            )
        ]


class Attempt(models.Model):
    digest = models.CharField(max_length=64, primary_key=True)
    expires = models.DateTimeField()

import csv
import hashlib
import io
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction, connection

from apps.identity.models import ExternalIdentity
from apps.identity.oidc import validate
from apps.identity.services import eligible, eligible_user, identifier, provision


def database_name():
    return str(connection.settings_dict["NAME"])


class Command(BaseCommand):
    help = "Manage shared identities on a paused staging copy."

    def add_arguments(self, p):
        p.add_argument("action", choices=["check", "retry", "map", "export"])
        p.add_argument("--file")
        p.add_argument("--apply-sha256")
        p.add_argument("--offline-copy", action="store_true")
        p.add_argument("--confirm-database")

    def handle(self, *args, **o):
        try:
            issuer = validate()["ISSUER"]
            action = o["action"]
            qs = (
                ExternalIdentity.objects.filter(issuer=issuer)
                .select_related("user")
                .order_by("pk")
            )
            if action == "check":
                self.stdout.write("Configuration complete (offline)")
                return
            if action == "retry":
                if not settings.P6_ENABLED or not settings.P6_BANK:
                    raise CommandError("Bank disabled")
                for i in qs.filter(ready=False):
                    provision(i)
                if qs.filter(ready=False).exists():
                    raise CommandError("Provisioning pending")
                return
            if not o["offline_copy"] or not o["file"]:
                raise CommandError("Require --offline-copy and --file")
            name = database_name()
            if o["confirm_database"] != name or "p6_copy" not in Path(name).name.lower():
                raise CommandError("Require a dedicated p6_copy database and exact --confirm-database")
            path = Path(o["file"])
            if action == "export":
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["user_id", "global_subject", "verified_real"])
                for i in qs:
                    eligible(i)
                    writer.writerow([i.user_id, i.global_subject, ""])
                with path.open("x", encoding="utf8", newline="") as f:
                    f.write(buf.getvalue())
                return
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            apply = o["apply_sha256"]
            if apply is not None and apply.lower() != sha:
                raise CommandError("Digest mismatch")
            rows = csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True)
            if next(rows, None) != ["user_id", "issuer", "subject", "verified_real"]:
                raise CommandError("Invalid header")
            users = set()
            keys = set()
            with transaction.atomic():
                for pk, iss, sub, verified in rows:
                    key = identifier(iss, sub)
                    user = get_user_model().objects.select_for_update().get(pk=int(pk))
                    if (
                        iss != issuer
                        or verified != "YES"
                        or user.pk in users
                        or key in keys
                        or user.is_staff
                        or user.is_superuser
                        or not user.is_active
                        or user.groups.exists()
                        or user.user_permissions.exists()
                    ):
                        raise CommandError("Invalid or privileged mapping")
                    eligible_user(user)
                    users.add(user.pk)
                    keys.add(key)
                    i, created = ExternalIdentity.objects.get_or_create(
                        user=user,
                        defaults=dict(issuer=iss, subject=sub, global_subject=key),
                    )
                    if (i.issuer, i.subject, i.global_subject) != (iss, sub, key):
                        raise CommandError("Conflict")
                    if created:
                        user.set_unusable_password()
                        user.save(update_fields=["password"])
                    eligible(i)
                if not users:
                    raise CommandError("Empty mapping")
                if not apply:
                    transaction.set_rollback(True)
            self.stdout.write(
                f"{'APPLIED' if apply else 'ROLLED BACK'} {len(users)} SHA256 {sha}"
            )
        except (
            ValueError,
            IntegrityError,
            csv.Error,
            get_user_model().DoesNotExist,
        ):
            raise CommandError("Invalid configuration, identity or collision") from None

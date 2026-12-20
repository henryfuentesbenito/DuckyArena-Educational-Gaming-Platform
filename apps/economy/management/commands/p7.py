from uuid import UUID
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.economy import worker
from apps.economy.models import Outbox


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("action", choices=["work", "audit", "status", "compensate"])
        p.add_argument("--id", type=UUID)
        p.add_argument("--confirmed-permanent", action="store_true")
        p.add_argument("--limit", type=int, default=100)

    def handle(self, action, id, confirmed_permanent, limit, **kwargs):
        if not settings.P7_EXTERNAL:
            raise CommandError("P7 disabled")
        if action == "compensate":
            if not id or not confirmed_permanent:
                raise CommandError("Requires --id and --confirmed-permanent")
            worker.compensate(id)
            self.stdout.write("REVERSAL_PENDING")
            return
        rows = Outbox.objects.order_by("due", "id")
        if id:
            rows = rows.filter(pk=id)
            if not rows.exists():
                raise CommandError("Unknown id")
        if action == "work":
            if limit < 1:
                raise CommandError("Invalid limit")
            rows = rows.exclude(state__in=worker.DONE).filter(due__lte=timezone.now())[
                :limit
            ]
        issues = 0
        count = 0
        for row in list(rows):
            count += 1
            try:
                if action == "audit":
                    worker.audit(row)
                elif action == "work":
                    row = worker.process(row.pk)
                self.stdout.write(f"{row.pk} {row.state} {row.attempts} {row.error}")
                if action == "work" and row.state == "REVIEW":
                    issues += 1
            except Exception as e:
                issues += 1
                self.stderr.write(f"{row.pk} {type(e).__name__}")
        self.stdout.write(f"rows={count} issues={issues}")
        if issues:
            raise CommandError("P7 requires attention")

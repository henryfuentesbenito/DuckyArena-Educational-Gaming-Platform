"""One independent transaction per room or participant."""
from functools import partial
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F
from quiz_games.models import ArenaSession, ArenaParticipant
from quiz_games.p8_engine import tick, settle, ACTIVE
from quiz_games.p8_commands import notify


class Command(BaseCommand):
    help = "Reconcile rooms and retry pending awards. Run every second."

    def handle(self, *args, **opts):
        if not settings.P8_ENABLED:
            raise CommandError("P8 disabled")
        failures = 0
        rooms = ArenaSession.objects.filter(state__in=ACTIVE)
        for pk, pin, revision in list(rooms.values_list("pk", "pin", "revision")):
            try:
                with transaction.atomic():
                    if tick(pin).revision != revision:
                        transaction.on_commit(partial(notify, pin), robust=True)
            except Exception as exc:
                failures += 1
                self.stderr.write(f"tick room={pk} error={type(exc).__name__}")
        pending = ArenaParticipant.objects.filter(
            settlement="PENDING", session__state="FINISHED"
        )
        for pk, pin in list(pending.values_list("pk", "session__pin")):
            try:
                with transaction.atomic():
                    settle(pk)
                    transaction.on_commit(partial(notify, pin), robust=True)
            except Exception as exc:
                failures += 1
                self.stderr.write(f"settle participant={pk} error={type(exc).__name__}")
                try:
                    pending.filter(pk=pk).update(attempts=F("attempts") + 1)
                except Exception as counter_error:
                    self.stderr.write(f"counter participant={pk} error={type(counter_error).__name__}")
        if failures:
            raise CommandError(f"{failures} failed P8 operations. Inspect and retry.")

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F
from quiz_games.models import ArenaSession, ArenaParticipant
from quiz_games.p8_engine import tick, settle, ACTIVE


class Command(BaseCommand):
    help = "One recoverable tick of P8; schedule repeatedly in the lab."

    def handle(self, *args, **opts):
        if not settings.P8_ENABLED:
            raise CommandError("P8 disabled")
        failures = 0
        for pin in ArenaSession.objects.filter(state__in=ACTIVE).values_list(
            "pin", flat=True
        ):
            tick(pin)
        for pk in ArenaParticipant.objects.filter(
            settlement="PENDING", session__state="FINISHED"
        ).values_list("pk", flat=True):
            try:
                settle(pk)
            except Exception:
                ArenaParticipant.objects.filter(pk=pk, settlement="PENDING").update(
                    attempts=F("attempts") + 1
                )
                self.stderr.write(f"Settlement pending: participant {pk}")
                failures += 1
        if failures:
            raise CommandError(
                f"{failures} pending settlements; inspect locally and retry"
            )

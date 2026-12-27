import json
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from quiz_games.models import ArenaQuestionBank
from quiz_games.p8_questions import TECH, LEVELS, validate, digest


class Command(BaseCommand):
    help = "Load synthetic questions only into the explicit P8 laboratory."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if (
            not settings.P8_ENABLED
            or not getattr(settings, "P8_CANDIDATES", False)
            or settings.P7_EXTERNAL
        ):
            raise CommandError("Requires local P8 sandbox")
        ids = set()
        for tech in TECH:
            for level in LEVELS:
                path = (
                    settings.BASE_DIR
                    / "docs/production/H3/bank"
                    / f"{tech}-{level}.json"
                )
                batch = json.loads(path.read_text(encoding="utf-8"))
                qs = validate(batch)
                keys = {q["id"] for q in qs}
                if keys & ids or (batch["technology"], batch["difficulty"]) != (
                    tech,
                    level,
                ):
                    raise CommandError("Invalid bank manifest")
                ids.update(keys)
                bank, created = ArenaQuestionBank.objects.get_or_create(
                    technology=tech,
                    difficulty=level,
                    defaults=dict(reviewed_by="", questions=qs, digest=digest(batch)),
                )
                if not created and (
                    bank.reviewed_by
                    or bank.digest != digest(batch)
                    or bank.questions != qs
                ):
                    raise CommandError("Existing category protected")
        self.stdout.write(f"{len(ids)} candidates · pending review")

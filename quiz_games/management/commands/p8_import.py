import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from quiz_games.models import ArenaQuestionBank
from quiz_games.p8_questions import validate, digest


class Command(BaseCommand):
    help = "Validate 30 questions per category; publication requires explicit human review."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--reviewed-by")
        parser.add_argument("--apply-sha256")

    def handle(self, *args, **opts):
        try:
            path = Path(opts["file"])
            if path.stat().st_size > 2_000_000:
                raise ValueError("Archivo demasiado grande")
            batch = json.loads(path.read_text(encoding="utf-8-sig"))
            qs = validate(batch)
            sha = digest(batch)
            self.stdout.write("SHA256 canonical: " + sha)
            if opts["apply_sha256"]:
                if (
                    opts["apply_sha256"].lower() != sha
                    or not (opts["reviewed_by"] or "").strip()
                    or len(opts["reviewed_by"]) > 150
                ):
                    raise ValueError("Se requiere confirmación del hash y revisor")
                with transaction.atomic():
                    ArenaQuestionBank.objects.update_or_create(
                        technology=batch["technology"],
                        difficulty=batch["difficulty"],
                        defaults=dict(
                            digest=sha, reviewed_by=opts["reviewed_by"], questions=qs
                        ),
                    )
                self.stdout.write("PUBLISHED")
            else:
                self.stdout.write("VALIDATED ONLY (no writes)")
        except (OSError, ValueError) as e:
            raise CommandError(str(e)) from e

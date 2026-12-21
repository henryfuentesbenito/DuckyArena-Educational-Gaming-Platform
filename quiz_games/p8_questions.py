"""Strict normalized boundary. Human review is separate from schema validation."""

import hashlib
import json
import secrets
import uuid

TECH = ("python", "javascript", "sql", "html-css", "git", "docker")
LEVELS = ("easy", "medium", "hard")


def norm(value):
    return " ".join(value.casefold().split())


def string(value, maximum, optional=False):
    if (
        not isinstance(value, str)
        or len(value) > maximum
        or (not optional and not value.strip())
    ):
        raise ValueError("Texto inválido")
    return value


def validate(batch, expected_count=30):
    if not isinstance(batch, dict) or set(batch) != {
        "schema_version",
        "technology",
        "difficulty",
        "question_count",
        "questions",
    }:
        raise ValueError("Contrato de lote inválido")
    if (
        batch["schema_version"] != "1.0"
        or batch["technology"] not in TECH
        or batch["difficulty"] not in LEVELS
    ):
        raise ValueError("Categoría o versión inválida")
    qs = batch["questions"]
    if (
        type(batch["question_count"]) is not int
        or batch["question_count"] != expected_count
        or not isinstance(qs, list)
        or len(qs) != expected_count
        or not 1 <= expected_count <= 30
    ):
        raise ValueError("Cantidad inválida")
    seen, statements = set(), set()
    for q in qs:
        required = {
            "id",
            "type",
            "statement",
            "options",
            "correct_option_id",
            "extra_distractors",
        }
        if (
            not isinstance(q, dict)
            or not required <= set(q) <= required | {"code", "explanation"}
            or q["type"] != "single_choice"
        ):
            raise ValueError("Pregunta inválida")
        qid = string(q["id"], 100)
        statement = (
            norm(string(q["statement"], 4000)),
            norm(string(q.get("code", ""), 8000, True)),
        )
        string(q.get("explanation", ""), 4000, True)
        if qid in seen or statement in statements:
            raise ValueError("Pregunta duplicada")
        seen.add(qid)
        statements.add(statement)
        base, extra = q["options"], q["extra_distractors"]
        if (
            not isinstance(base, list)
            or len(base) != 4
            or not isinstance(extra, list)
            or len(extra) > 4
        ):
            raise ValueError("Opciones inválidas")
        ids, texts = set(), set()
        for o in base + extra:
            if not isinstance(o, dict) or set(o) != {"id", "text"}:
                raise ValueError("Opción inválida")
            oid, txt = string(o["id"], 100), norm(string(o["text"], 255))
            if oid in ids or txt in texts:
                raise ValueError("Opción duplicada")
            ids.add(oid)
            texts.add(txt)
        if string(q["correct_option_id"], 100) not in {o["id"] for o in base}:
            raise ValueError("Correcta no pertenece a opciones base")
    return qs


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def snapshot(questions, quantity):
    if not 5 <= quantity <= 30 or len(questions) < quantity:
        raise ValueError("Cantidad no disponible")
    result = []
    for q in secrets.SystemRandom().sample(questions, quantity):
        base, extra = [], []
        correct = None
        for source, dest in ((q["options"], base), (q["extra_distractors"], extra)):
            for o in source:
                oid = uuid.uuid4().hex
                dest.append({"id": oid, "text": o["text"]})
                if o["id"] == q["correct_option_id"]:
                    correct = oid
        secrets.SystemRandom().shuffle(base)
        result.append(
            dict(
                id=uuid.uuid4().hex,
                statement=q["statement"],
                code=q.get("code", ""),
                options=base,
                extra=extra,
                correct=correct,
                explanation=q.get("explanation", ""),
            )
        )
    return result

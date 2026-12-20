"""Local integration rehearsal against an isolated synthetic subject."""

import sys, json, time, secrets, uuid
from pathlib import Path
from apps.integrations.duckybank_client import BankClient

env = Path(".env.h2")


def key():
    return secrets.token_hex(32)


if sys.argv[1:] == ["init"]:
    cfg = {
        "arena": dict(
            secrets=[key()],
            subjects=["sandbox"],
            scopes=["read", "provision", "credit", "debit", "reversal"],
        )
    }
    with env.open("x") as out:
        out.write(
            f"BANK_PASSWORD={key()}\nBANK_KEY={key()}\nBANK_CLIENTS='{json.dumps(cfg)}'\n"
        )
    print("Created .env.h2")
elif sys.argv[1:] == ["smoke"]:
    cfg = json.loads(
        next(
            l.split("=", 1)[1].strip("'")
            for l in env.read_text().splitlines()
            if l.startswith("BANK_CLIENTS=")
        )
    )

    class LostResponse(BankClient):
        lost = False

        def call(self, method, path, p=None):
            result = super().call(method, path, p)
            if method == "POST" and not self.lost:
                self.lost = True
                raise TimeoutError()
            return result

    c = LostResponse("http://127.0.0.1:58080", "arena", cfg["arena"]["secrets"][0])
    for i in range(30):
        try:
            start = c.provision("sandbox")["balance"]
            break
        except OSError:
            if i == 29:
                raise
            time.sleep(1)

    def move(kind, ref="demo", k=None):
        return c.submit(
            subject="sandbox",
            amount=10,
            source="smoke",
            reference=ref,
            kind=kind,
            idempotency_key=k or uuid.uuid4().hex,
        )

    k = uuid.uuid4().hex
    first = move("credit", k=k)
    replay = move("credit", k=k)
    debit = move("debit")
    move("reversal", debit["operation_id"])
    move("debit")
    if not (
        c.lost
        and first == replay == c.operation(first["operation_id"])
        and c.balance("sandbox")["balance"] == start
        and c.history("sandbox")["items"]
    ):
        raise RuntimeError("Smoke failed")
    print("OK HTTP, lost response, replay, debit, reversal, history, net change 0 DC")
else:
    raise SystemExit("python p5_local.py init | smoke")

import json, hashlib
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from bank.models import Transaction, Wallet, Rejection
from bank.api import valid


def check(ok):
    if not ok:
        raise CommandError("Ledger mismatch or unsafe import")


class Command(BaseCommand):
    help = "Audit balances or rehearse import on an empty isolated bank"

    def add_arguments(self, p):
        p.add_argument("--snapshot")
        p.add_argument("--apply-sha256")

    @transaction.atomic
    def handle(self, snapshot, apply_sha256, **kw):
        with connection.cursor() as c:
            c.execute("SET LOCAL lock_timeout='5s'")
            c.execute(
                "LOCK TABLE bank_wallet,bank_transaction IN SHARE ROW EXCLUSIVE MODE"
            )
        check(snapshot or not apply_sha256)
        if snapshot:
            raw = Path(snapshot).read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            check(not apply_sha256 or sha == apply_sha256.lower())
            data = json.loads(raw)
            check(
                isinstance(data, list)
                and data
                and not Wallet.objects.exists()
                and not Transaction.objects.exists()
                and not Rejection.objects.exists()
            )
            for k in ("subject", "user_id", "wallet_id"):
                check(len({w[k] for w in data}) == len(data))
            ids = set()
            for item in data:
                check(valid(item["subject"]) and type(item["balance"]) is int)
                w = Wallet.objects.create(
                    global_subject=item["subject"], available_balance=item["balance"]
                )
                keys = set()
                last = 0
                for r in item["rows"]:
                    check(
                        type(r["id"]) is int
                        and r["id"] > last
                        and r["id"] not in ids
                        and r["wallet_id"] == item["wallet_id"]
                    )
                    check(
                        type(r["amount"]) is int
                        and r["amount"]
                        and type(r["balance_after"]) is int
                        and r["operation_key"] not in keys
                    )
                    last = r["id"]
                    ids.add(last)
                    keys.add(r["operation_key"])
                    Transaction.objects.create(
                        wallet=w,
                        key=str(last),
                        issuer="legacy",
                        amount=r["amount"],
                        balance_after=r["balance_after"],
                        payload=dict(original=r, user_id=item["user_id"]),
                    )
            self.stdout.write(sha)
        count = total = 0
        for w in Wallet.objects.all():
            balance = 0
            for entry in w.transaction_set.order_by("pk").iterator():
                count += 1
                balance += entry.amount
                check(balance == entry.balance_after and balance >= 0)
            check(w.available_balance == balance)
            total += balance
        self.stdout.write(
            f"OK wallets={Wallet.objects.count()} entries={count} DC={total}"
        )
        if snapshot and not apply_sha256:
            transaction.set_rollback(True)
            self.stdout.write("DRY_RUN_ROLLED_BACK")

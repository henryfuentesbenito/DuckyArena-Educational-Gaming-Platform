"""Export only verified identities from a frozen offline PostgreSQL copy."""

import csv, json, re
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, connection
from django.core.serializers.json import DjangoJSONEncoder
from apps.bank.models import Wallet


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("mapping")
        p.add_argument("output")
        p.add_argument("--offline-copy", action="store_true")
        p.add_argument("--expected-database", required=True)

    @transaction.atomic
    def handle(self, mapping, output, offline_copy, expected_database, **kwargs):
        if not offline_copy or connection.vendor != "postgresql":
            raise CommandError("Require offline PostgreSQL copy")
        with connection.cursor() as c:
            c.execute("SELECT current_database()")
            actual = c.fetchone()[0]
            if actual != expected_database or not actual.startswith("h2_rehearsal_"):
                raise CommandError("Require explicitly named h2_rehearsal_ copy")
            c.execute("SET LOCAL lock_timeout='5s'")
            c.execute("LOCK TABLE bank_wallet,bank_transaction IN SHARE MODE")
        wallets = []
        users = set()
        subjects = set()
        with open(mapping, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                uid = int(row["user_id"])
                s = row["global_subject"]
                if (
                    uid in users
                    or s in subjects
                    or row["verified_real"] != "YES"
                    or not re.fullmatch("[A-Za-z0-9_-][A-Za-z0-9_.:-]{0,127}", s)
                ):
                    raise CommandError("Invalid mapping")
                users.add(uid)
                subjects.add(s)
                w = Wallet.objects.get(user_id=uid)
                rows = list(w.transactions.order_by("pk").values())
                total = 0
                for r in rows:
                    total += r["amount"]
                    if not r["amount"] or total < 0 or total != r["balance_after"]:
                        raise CommandError("Ledger mismatch")
                if total != w.available_balance:
                    raise CommandError("Balance mismatch")
                wallets.append(
                    dict(
                        subject=s, user_id=uid, wallet_id=w.pk, balance=total, rows=rows
                    )
                )
        if not wallets:
            raise CommandError("Empty")
        with open(output, "x", encoding="utf8") as f:
            json.dump(wallets, f, cls=DjangoJSONEncoder)
        self.stdout.write(
            f"Exported {len(wallets)} of {Wallet.objects.count()} wallets"
        )

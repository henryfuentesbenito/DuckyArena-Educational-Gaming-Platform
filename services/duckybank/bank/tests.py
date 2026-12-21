from concurrent.futures import ThreadPoolExecutor
import base64, json
from django.test import TransactionTestCase, Client, override_settings
from django.db import connections, DatabaseError
from .models import Wallet, Transaction
from .api import post
from django.core.management import call_command
from django.core.management.base import CommandError

secret = "a" * 40
cfg = dict(
    secrets=[secret],
    subjects=["s", "t"],
    scopes=["read", "credit", "debit", "reversal", "provision"],
)


def payload(key="first", kind="credit", amount=10, reference="x"):
    return dict(
        subject="s",
        source="arena",
        kind=kind,
        amount=amount,
        reference=reference,
        idempotency_key=key,
    )


@override_settings(
    BANK_LOCAL=True,
    LOCAL=True,
    CLIENTS={"arena": cfg, "other": dict(cfg, scopes=["read"])},
)
class BankTests(TransactionTestCase):
    def login_client(self, name):
        c = Client()
        r = c.post(
            "/oauth/token",
            "grant_type=client_credentials",
            content_type="application/x-www-form-urlencoded",
            HTTP_AUTHORIZATION="Basic "
            + base64.b64encode((name + ":" + secret).encode()).decode(),
        )
        c.defaults["HTTP_AUTHORIZATION"] = "Bearer " + r.json()["access_token"]
        return c

    def setUp(self):
        self.c = self.login_client("arena")
        self.assertEqual(self.c.put("/v1/wallets/s").status_code, 200)

    def send(self, *args, **kw):
        return self.c.post(
            "/v1/operations", payload(*args, **kw), content_type="application/json"
        )

    def test_replay(self):
        first = self.send().json()
        self.send("buy", "debit", 4)
        self.assertEqual(first, self.send().json())
        self.assertEqual(self.send(amount=11).status_code, 409)
        self.assertEqual(self.c.get("/v1/wallets/s/balance").json()["balance"], 6)
        self.assertEqual(self.c.get("/v1/operations/by-key/first").json(), first)
        self.assertEqual(Transaction.objects.count(), 2)

    def test_permissions(self):
        self.send()
        self.assertEqual(Client().get("/v1/wallets/s/balance").status_code, 401)
        self.assertEqual(self.c.get("/v1/wallets/z/balance").status_code, 403)
        other = self.login_client("other")
        self.assertEqual(other.get("/v1/operations/by-key/first").status_code, 404)
        self.assertEqual(
            other.post(
                "/v1/operations", payload(), content_type="application/json"
            ).status_code,
            403,
        )

    def test_issuer_history(self):
        first = self.send().json()
        self.assertEqual(self.c.get("/v1/operations/history").json()["items"], [first])
        other = self.login_client("other")
        self.assertEqual(other.get("/v1/operations/history").json()["items"], [])
        self.assertEqual(Client().get("/v1/operations/history").status_code, 401)
        self.assertEqual(self.c.get("/v1/operations/history?cursor=0").status_code, 400)
        with override_settings(CLIENTS={"arena": dict(cfg, subjects=["t"])}):
            self.assertEqual(self.c.get("/v1/operations/history").status_code, 403)

    def test_reversal(self):
        self.send()
        oid = self.send("buy", "debit").json()["operation_id"]
        self.assertEqual(
            self.send("rev", "reversal", 10, oid).json()["balance_after"], 10
        )
        self.assertEqual(self.send("rev", "reversal", 10, oid).status_code, 200)
        self.assertEqual(self.send("rev2", "reversal", 10, oid).status_code, 409)

    def test_invalid(self):
        for v in (0, -1, True, 1.5, "1", 2**63):
            self.assertEqual(self.send(amount=v).status_code, 400)

    def test_race(self):
        from threading import Barrier

        gate = Barrier(2)

        def worker(key):
            try:
                gate.wait(5)
                return self.send(
                    key, "credit" if key == "same" else "debit"
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(worker, ["same", "same"])), [200, 200])
            self.assertEqual(sorted(pool.map(worker, ["a", "b"])), [200, 422])
        self.assertEqual(Transaction.objects.count(), 2)
        self.assertEqual(Wallet.objects.get().available_balance, 0)

    def test_immutable(self):
        self.send()
        with self.assertRaises(DatabaseError):
            Transaction.objects.update(amount=8)
        with self.assertRaises(DatabaseError):
            Transaction.objects.all().delete()

    def test_history(self):
        for i in range(51):
            post("arena", payload(str(i)))
        url = "/v1/wallets/s/transactions"
        page = self.c.get(url).json()
        self.assertEqual(len(page["items"]), 50)
        self.assertEqual(
            len(self.c.get(url, {"cursor": page["next_cursor"]}).json()["items"]), 1
        )

    def test_audit(self):
        self.send()
        call_command("ledger")
        Wallet.objects.update(available_balance=2)
        with self.assertRaises(CommandError):
            call_command("ledger")

    def test_import(self):
        import tempfile, hashlib
        from pathlib import Path

        Wallet.objects.all().delete()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "snapshot.json"
            data = [
                dict(
                    subject="s",
                    user_id=1,
                    wallet_id=2,
                    balance=4,
                    rows=[
                        dict(
                            id=1,
                            wallet_id=2,
                            amount=4,
                            balance_after=4,
                            operation_key="a",
                        )
                    ],
                )
            ]
            f.write_text(json.dumps(data))
            with self.assertRaises(CommandError):
                call_command("ledger", snapshot=str(f), apply_sha256="0"*64)
            self.assertFalse(Wallet.objects.exists())
            bad = [dict(data[0], balance=5)]
            f.write_text(json.dumps(bad))
            with self.assertRaises(CommandError):
                call_command("ledger", snapshot=str(f))
            self.assertFalse(Wallet.objects.exists())
            f.write_text(json.dumps(data))
            call_command("ledger", snapshot=str(f))
            self.assertFalse(Wallet.objects.exists())
            sha = hashlib.sha256(f.read_bytes()).hexdigest()
            call_command("ledger", snapshot=str(f), apply_sha256=sha)
            self.assertEqual(Wallet.objects.get().available_balance, 4)
            with self.assertRaises(CommandError):
                call_command("ledger", snapshot=str(f), apply_sha256=sha)

    def test_rejection_is_final(self):
        self.assertEqual(self.send("buy", "debit").status_code, 422)
        self.send()
        self.assertEqual(self.send("buy", "debit").status_code, 422)
        self.assertEqual(
            self.c.get("/v1/operations/by-key/buy").json()["status"], "rejected"
        )
        self.assertEqual(Transaction.objects.count(), 1)

    @override_settings(LOCAL=True)
    def test_tls(self):
        self.settings_context = self.settings(LOCAL=False)
        self.settings_context.enable()
        self.addCleanup(self.settings_context.disable)
        self.assertEqual(self.c.get("/v1/wallets/s/balance").status_code, 403)

    @override_settings(CLIENTS={"arena": dict(cfg, rpm=1)})
    def test_rate(self):
        self.assertEqual(self.c.get("/v1/wallets/s/balance").status_code, 429)

    def test_rejection_immutable(self):
        from .models import Rejection
        self.assertEqual(self.send('reject', 'debit').status_code, 422)
        with self.assertRaises(DatabaseError):
            Rejection.objects.update(result={})
        with self.assertRaises(DatabaseError):
            Rejection.objects.all().delete()

    def test_cross_subject_key(self):
        self.send()
        self.c.put('/v1/wallets/t')
        p = dict(payload(), subject='t')
        self.assertEqual(self.c.post('/v1/operations', p, content_type='application/json').status_code, 409)
        self.assertEqual(Wallet.objects.get(global_subject='t').available_balance, 0)

    def test_overflow(self):
        self.assertEqual(self.send(amount=2**63-1).status_code, 200)
        self.assertEqual(self.send('overflow', amount=1).status_code, 422)
        self.assertEqual(Wallet.objects.get().available_balance, 2**63-1)

    def test_expired_and_revoked(self):
        from .models import Token
        Token.objects.update(expires=0)
        self.assertEqual(self.c.get('/v1/wallets/s/balance').status_code, 401)
        self.c = self.login_client('arena')
        with self.settings(CLIENTS={'arena': dict(cfg, scopes=['read'])}):
            self.assertEqual(self.send().status_code, 403)

    def test_global_history(self):
        self.send()
        post('other', payload('other'))
        url = '/v1/wallets/s/transactions'
        self.assertEqual(self.c.get(url, {'scope':'global'}).status_code, 403)
        with self.settings(CLIENTS={'arena':dict(cfg, scopes=cfg['scopes']+['history_global'])}):
            c = self.login_client('arena')
            self.assertEqual(len(c.get(url).json()['items']), 1)
            items = c.get(url, {'scope':'global'}).json()['items']
            self.assertEqual(len(items), 2)
            self.assertNotIn('request', items[0])
            self.assertEqual(c.get('/v1/wallets/z/transactions', {'scope':'global'}).status_code, 403)

    def test_reversal_race(self):
        from threading import Barrier
        self.send()
        oid = self.send('buy', 'debit').json()['operation_id']
        gate = Barrier(2)
        def worker(key):
            try:
                gate.wait(5)
                return self.send(key, 'reversal', 10, oid).status_code
            finally:
                connections.close_all()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(worker, ['r1','r2'])), [200,409])
        self.assertEqual(Wallet.objects.get().available_balance, 10)

import base64
import hashlib
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Attempt, ExternalIdentity
from .services import identifier, resolve

C = dict(
    ISSUER="https://id.test",
    AUTHORIZE="https://id.test/auth",
    TOKEN="https://id.test/token",
    JWKS="https://id.test/keys",
    CALLBACK="https://testserver/identity/callback/",
    CLIENT="arena",
    SECRET="test",
    BANK_URL="https://bank.test",
    BANK_SECRET="test",
    BANK_ISSUER="arena",
)
User = get_user_model()


@override_settings(P6_ENABLED=True, P6_SIGNUP=True, P6=C, P6_BANK=False)
class IdentityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def start(self, signup=True):
        response = self.client.post(
            "/identity/start/", {"signup": "1"} if signup else {}, secure=True
        )
        self.assertEqual(response.status_code, 302)
        self.params = {
            k: v[0] for k, v in parse_qs(urlsplit(response.url).query).items()
        }
        self.assertEqual(self.params["code_challenge_method"], "S256")
        self.assertEqual(self.params["redirect_uri"], C["CALLBACK"])
        return dict(state=self.params["state"], code="one")

    def complete(self, q, **changes):
        now = int(time.time())
        claims = dict(
            iss=C["ISSUER"],
            aud="arena",
            iat=now,
            exp=now + 60,
            sub="abc",
            nonce=self.params["nonce"],
        )
        claims.update(changes)
        signed = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "one"})

        def provider(method, url, **kw):
            self.assertFalse(kw["allow_redirects"])
            r = Mock(status_code=200)
            if method == "POST":
                self.assertEqual(url, C["TOKEN"])
                v = kw["data"]["code_verifier"]
                self.assertEqual(
                    base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest())
                    .decode()
                    .rstrip("="),
                    self.params["code_challenge"],
                )
                r.json.return_value = {"id_token": signed}
            else:
                self.assertEqual(url, C["JWKS"])
                r.json.return_value = {
                    "keys": [
                        dict(
                            jwt.algorithms.RSAAlgorithm.to_jwk(
                                self.key.public_key(), as_dict=True
                            ),
                            kid="one",
                        )
                    ]
                }
            return r

        with patch("apps.identity.oidc.requests.request", side_effect=provider):
            return self.client.get("/identity/callback/", q, secure=True)

    def test_signup_login_logout(self):
        self.assertContains(self.client.get("/accounts/login/"), "/identity/start/")
        self.assertContains(self.client.get("/accounts/register/"), 'name="signup"')
        for email, signup in [
            ("old@test.test", True),
            ("new@test.test", False),
            ("other@test.test", True),
        ]:
            self.assertEqual(
                self.complete(self.start(signup), email=email).status_code, 302
            )
            self.assertContains(self.client.get("/identity/status/"), "verificada")
            self.assertEqual(self.client.get("/").status_code, 200)
            self.client.post("/accounts/logout/")
            self.assertNotIn("_auth_user_id", self.client.session)
        u = User.objects.get()
        self.assertFalse(u.email or u.has_usable_password() or u.is_staff)
        self.assertEqual(ExternalIdentity.objects.count(), 1)

    def test_unknown_login(self):
        u = User.objects.create_user(username="old", email="same@test.test")
        self.assertEqual(
            self.complete(self.start(False), email=u.email).status_code, 403
        )
        self.assertFalse(ExternalIdentity.objects.exists())

    def test_invalid_claims(self):
        for k, v in dict(
            iss="foreign",
            aud="foreign",
            azp="foreign",
            exp=1,
            nonce="bad",
            sub="",
            iat=1,
        ).items():
            with self.subTest(k=k):
                self.assertEqual(self.complete(self.start(), **{k: v}).status_code, 403)
        self.assertFalse(User.objects.exists())

    def test_wrong_signature(self):
        with patch.object(
            jwt.algorithms.RSAAlgorithm,
            "to_jwk",
            return_value=jwt.algorithms.RSAAlgorithm.to_jwk(
                rsa.generate_private_key(
                    public_exponent=65537, key_size=2048
                ).public_key(),
                as_dict=True,
            ),
        ):
            self.assertEqual(self.complete(self.start()).status_code, 403)

    def test_csrf_state_expiry(self):
        self.assertEqual(
            Client(enforce_csrf_checks=True).post("/identity/start/").status_code, 403
        )
        q = self.start()
        self.assertEqual(self.complete(dict(q, state="bad")).status_code, 403)
        q = self.start()
        Attempt.objects.update(expires=timezone.now())
        self.assertEqual(self.complete(q).status_code, 403)

    def test_replay(self):
        q = self.start()
        self.assertEqual(self.complete(q, nonce="invalid").status_code, 403)
        self.assertFalse(Attempt.objects.exists())
        self.assertEqual(self.complete(q).status_code, 403)

    @override_settings(P6_ENABLED=False)
    def test_off(self):
        self.assertEqual(self.client.post("/identity/start/").status_code, 404)
        self.assertNotContains(self.client.get("/accounts/login/"), "/identity/start/")

    @override_settings(P6_BANK=True)
    @patch("apps.identity.services.BankClient.provision")
    def test_pending(self, put):
        put.side_effect = TimeoutError()
        self.assertEqual(self.complete(self.start()).status_code, 302)
        self.assertContains(self.client.get("/identity/status/"), "pendiente")
        put.side_effect = None
        put.return_value = dict(subject="wrong", balance=0, currency="DC")
        with self.assertRaises(CommandError):
            call_command("p6_identity", "retry")
        put.return_value["subject"] = identifier(C["ISSUER"], "abc")
        call_command("p6_identity", "retry")
        call_command("p6_identity", "retry")
        self.assertEqual(put.call_count, 3)
        self.assertTrue(ExternalIdentity.objects.get().ready)

    def test_block_privileged(self):
        i = resolve("abc", True)
        i.user.is_staff = True
        i.user.save()
        with self.assertRaises(ValueError):
            resolve("abc", True)

    @patch("apps.identity.management.commands.p6_identity.database_name", return_value="p6_copy_test")
    def test_mapping(self, db_name):
        u = User.objects.create_user(username="old", password="random")
        self.client.force_login(u)
        with TemporaryDirectory() as d:
            f = Path(d) / "input.csv"
            f.write_text(
                f"user_id,issuer,subject,verified_real\n{u.pk},https://id.test,abc,YES\n"
            )

            def run(**kw):
                call_command("p6_identity", "map", file=str(f), offline_copy=True, confirm_database="p6_copy_test", **kw)

            run()
            self.assertFalse(ExternalIdentity.objects.exists())
            with self.assertRaises(CommandError):
                run(apply_sha256="wrong")
            run(apply_sha256=hashlib.sha256(f.read_bytes()).hexdigest())
            self.assertEqual(resolve("abc", False).user_id, u.pk)
            self.assertFalse(self.client.get("/").wsgi_request.user.is_authenticated)
            f.write_text(f.read_text().replace("abc", "other"))
            with self.assertRaises(CommandError):
                run()
            call_command(
                "p6_identity", "export", file=str(f) + ".out", offline_copy=True, confirm_database="p6_copy_test"
            )
            self.assertIn(
                identifier(C["ISSUER"], "abc"), Path(str(f) + ".out").read_text()
            )

    def test_bad_config(self):
        from .apps import identity_config

        with self.settings(P6={**C, "TOKEN": "http://id.test/token"}):
            self.assertTrue(identity_config(None))
            self.assertEqual(self.client.post("/identity/start/").status_code, 403)

    def test_provider_down(self):
        q = self.start()
        with patch("apps.identity.oidc.requests.request", side_effect=TimeoutError()):
            self.assertEqual(
                self.client.get("/identity/callback/", q, secure=True).status_code, 403
            )
        self.assertFalse(User.objects.exists())

    def test_no_session_switch(self):
        self.client.force_login(User.objects.create_user(username="other"))
        self.assertEqual(self.client.post("/identity/start/").status_code, 403)

    @patch("apps.identity.management.commands.p6_identity.database_name", return_value="p6_copy_test")
    def test_collision_rollback(self, db_name):
        a, b = [User.objects.create_user(username=x) for x in ("a", "b")]
        with TemporaryDirectory() as d:
            f = Path(d) / "data"
            f.write_text(
                f"user_id,issuer,subject,verified_real\n{a.pk},https://id.test,x,YES\n{b.pk},https://id.test,x,YES\n"
            )
            with self.assertRaises(CommandError):
                call_command(
                    "p6_identity",
                    "map",
                    file=str(f),
                    offline_copy=True, confirm_database="p6_copy_test",
                    apply_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
                )
            self.assertFalse(ExternalIdentity.objects.exists())


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL")
@override_settings(P6_ENABLED=True, P6_SIGNUP=True, P6=C)
class ConcurrentSignup(TransactionTestCase):
    def test_parallel(self):
        barrier = Barrier(2)

        def create(n):
            try:
                barrier.wait(timeout=5)
                return resolve("parallel", True).user_id
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(len(set(pool.map(create, range(2)))), 1)
        self.assertEqual(User.objects.count(), 1)


@override_settings(P6_ENABLED=True, P6_SIGNUP=True, P6=C, P6_BANK=False)
class HardeningTests(TestCase):
    def test_permissions_and_groups(self):
        from django.contrib.auth.models import Group, Permission
        i = resolve('privileged', True)
        group = Group.objects.create(name='restricted')
        i.user.groups.add(group)
        with self.assertRaises(ValueError):
            resolve('privileged', False)
        i.user.groups.clear()
        i.user.user_permissions.add(Permission.objects.first())
        with self.assertRaises(ValueError):
            resolve('privileged', False)

    def test_immutable(self):
        from django.db import DatabaseError, transaction
        from django.db.models.deletion import ProtectedError
        i = resolve('immutable', True)
        for field, value in [('subject', 'other'), ('global_subject', 'a'*64), ('user_id', User.objects.create_user(username='other').pk)]:
            with self.assertRaises(DatabaseError), transaction.atomic():
                ExternalIdentity.objects.filter(pk=i.pk).update(**{field: value})
        with self.assertRaises(ProtectedError), transaction.atomic():
            ExternalIdentity.objects.filter(pk=i.pk).delete()
        ExternalIdentity.objects.filter(pk=i.pk).update(ready=True)
        i.refresh_from_db()
        self.assertTrue(i.ready)

    def test_database_guard(self):
        with self.assertRaises(CommandError):
            call_command('p6_identity', 'map', file='unused', offline_copy=True)

    @override_settings(P6_BANK=True)
    def test_unexpected_bank_failure(self):
        from .services import provision
        i = resolve('pending', True)
        with patch('apps.identity.services.BankClient.provision', side_effect=RuntimeError('secret-test')):
            with self.assertLogs('apps.identity.services', level='ERROR') as logs:
                provision(i)
        self.assertNotIn('secret-test', str(logs.output))
        i.refresh_from_db()
        self.assertFalse(i.ready)
        with patch('apps.identity.services.BankClient.provision', return_value=dict(subject=i.global_subject, currency='DC', balance=2**63)):
            provision(i)
        i.refresh_from_db()
        self.assertFalse(i.ready)

    @override_settings(P6_BANK=True)
    def test_bad_bank_origin(self):
        from .oidc import validate
        for url in ('https://bank.test/path', 'https://bank.test:1234'):
            with self.settings(P6={**C, 'BANK_URL': url}):
                with self.assertRaises(ValueError):
                    validate()

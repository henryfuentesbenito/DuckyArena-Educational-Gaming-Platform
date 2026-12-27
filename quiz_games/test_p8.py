from copy import deepcopy
from datetime import timedelta
from io import StringIO
import uuid
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings, TransactionTestCase
from django.utils import timezone
from apps.integrations.services import initialize_player_ducky
from apps.duckies.models import ItemLevel
from apps.duckies.services import grant_item, equip_item, get_item_ownership
from apps.ecomotor.models import RewardEvent
from apps.users.models import UserProfileEcomotor
from apps.bank.models import Wallet
from .models import ArenaQuestionBank, ArenaParticipant, ArenaResponse, ArenaSession
from .p8_questions import validate, digest
from . import p8_engine as e


def batch():
    return dict(
        schema_version="1.0",
        technology="python",
        difficulty="easy",
        question_count=30,
        questions=[
            dict(
                id=str(i),
                type="single_choice",
                statement=f"¿Cuánto es {i}+2?",
                code=f"{i}+2",
                options=[dict(id=str(j), text=str(i + j)) for j in (1, 2, 3, 4)],
                correct_option_id="2",
                extra_distractors=[
                    dict(id=str(j), text=str(i + j)) for j in (5, 6, 7, 8)
                ],
                explanation="Suma entera",
            )
            for i in range(30)
        ],
    )


def seed(cls):
    call_command("bootstrap_production_catalog", apply=True, stdout=StringIO())
    U = get_user_model()
    cls.host = U.objects.create_user(username="p8-host")
    cls.a = U.objects.create_user(username="p8-a")
    cls.b = U.objects.create_user(username="p8-b")
    for u in (cls.host, cls.a, cls.b):
        initialize_player_ducky(u, "male")
    data = batch()
    ArenaQuestionBank.objects.create(
        technology="python",
        difficulty="easy",
        questions=validate(data),
        digest=digest(data),
        reviewed_by="test fixture",
    )


@override_settings(P8_ENABLED=True)
class ArenaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed(cls)

    def room(self, join=True, start=True):
        s = e.create(self.host, "python", "easy", 5)
        if join:
            e.join(self.a, s.pin)
        if start:
            s = e.host_command(self.host, s.pin, "start", 0)
        return s

    def test_schema(self):
        for mutate in (
            lambda x: x["questions"][0]["options"].append({"id": "x", "text": "x"}),
            lambda x: x["questions"][0].update(correct_option_id="5"),
            lambda x: x["questions"][1].update(id=x["questions"][0]["id"]),
            lambda x: x.update(question_count=True),
            lambda x: x["questions"][0]["extra_distractors"][0].update(
                text=x["questions"][0]["options"][0]["text"]
            ),
        ):
            data = batch()
            mutate(data)
            with self.assertRaises(ValueError):
                validate(data)

    def test_missing_provider(self):
        with self.assertRaises(e.Rejected):
            e.create(self.host, "docker", "hard", 5)
        self.assertFalse(ArenaSession.objects.exists())

    def test_join_and_host(self):
        s = self.room(start=False)
        self.assertEqual(e.join(self.a, s.pin).pk, e.join(self.a, s.pin).pk)
        another = e.create(self.host, "python", "easy", 5)
        with self.assertRaises(e.Rejected):
            e.join(self.a, another.pin)
        with self.assertRaises(e.Rejected):
            e.host_command(self.a, s.pin, "start", 0)
        e.host_command(self.host, s.pin, "start", 0)
        with self.assertRaises(e.Rejected):
            e.host_command(self.host, s.pin, "start", 0)

    def test_no_solution_or_hidden_and_permissions(self):
        s = self.room()
        data = e.state(self.a, s.pin)
        self.assertEqual(len(data["options"]), 4)
        self.assertNotIn("correct", data)
        self.assertNotIn("explanation", data)
        self.assertNotIn("options", e.state(self.host, s.pin))
        with self.assertRaises(e.Rejected):
            e.state(self.b, s.pin)

    def test_round_authority(self):
        s = self.room()
        q = s.questions[0]
        for rid, oid in (
            (s.questions[1]["id"], s.questions[1]["correct"]),
            (q["id"], q["extra"][0]["id"]),
        ):
            with self.assertRaises(e.Rejected):
                e.answer(self.a, s.pin, rid, oid)
        with self.assertRaises(e.Rejected):
            e.host_command(self.host, s.pin, "advance", s.revision)
        e.answer(self.a, s.pin, q["id"], q["correct"])
        e.answer(self.a, s.pin, q["id"], q["correct"])
        with self.assertRaises(e.Rejected):
            e.answer(
                self.a,
                s.pin,
                q["id"],
                next(o["id"] for o in q["options"] if o["id"] != q["correct"]),
            )
        self.assertEqual(ArenaResponse.objects.count(), 1)
        s.refresh_from_db()
        self.assertEqual(s.state, "CLOSED")

    def test_expired(self):
        s = self.room()
        ArenaSession.objects.filter(pk=s.pk).update(
            started=timezone.now() - timedelta(seconds=30)
        )
        with self.assertRaises(e.Rejected):
            e.answer(self.a, s.pin, s.questions[0]["id"], s.questions[0]["correct"])
        e.tick(s.pin)
        s.refresh_from_db()
        self.assertEqual(s.state, "CLOSED")
        self.assertFalse(ArenaResponse.objects.exists())

    def test_finish_and_reward_replay(self):
        s = self.room()
        for idx in range(5):
            q = s.questions[idx]
            e.answer(self.a, s.pin, q["id"], q["correct"])
            s.refresh_from_db()
            if idx < 4:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
        self.assertEqual(s.state, "FINISHED")
        p = s.participants.get()
        self.assertFalse(p.active)
        self.assertEqual(p.settlement, "PENDING")
        for _ in range(2):
            e.settle(p.pk)
        p.refresh_from_db()
        self.assertEqual(p.settlement, "APPLIED")
        self.assertEqual(
            RewardEvent.objects.filter(user=self.a, source="QUIZ").count(), 5
        )
        self.assertEqual(
            UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 25
        )
        self.assertEqual(Wallet.objects.get(user=self.a).available_balance, 5)

    def test_cancel_no_reward(self):
        s = self.room()
        e.host_command(self.host, s.pin, "cancel", s.revision)
        e.settle(s.participants.get().pk)
        self.assertFalse(RewardEvent.objects.exists())

    def test_piecewise_clock(self):
        s = self.room()
        rs = {
            "anchor": 0,
            "budget": 30000,
            "effects": {"shop_overclock": {"until": 5000, "value": 1.2}},
        }
        self.assertEqual(e.remaining(s, rs, s.started + timedelta(seconds=10)), 19000)

    def test_inflator_consumption_and_replay(self):
        from apps.integrations.services import grant_xp_and_sync_outfit

        grant_xp_and_sync_outfit(self.a, 1800, "p8-equip-xp")
        variant = ItemLevel.objects.get(item__code="shop_option_inflator", level=3)
        grant_item(self.a, variant.item, 2, "p8-test-grant", item_level=variant)
        equip_item(self.a, variant.item, item_level=variant)
        s = self.room(start=False)
        target = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        key = uuid.uuid4()
        for _ in range(2):
            e.activate(
                self.a,
                s.pin,
                s.questions[0]["id"],
                variant.item.code,
                3,
                target.pk,
                key,
            )
        self.assertEqual(get_item_ownership(self.a, variant.item, variant), 1)
        self.assertEqual(len(e.state(self.b, s.pin)["options"]), 8)
        with self.assertRaises(e.Rejected):
            e.activate(
                self.a,
                s.pin,
                s.questions[0]["id"],
                variant.item.code,
                2,
                target.pk,
                key,
            )

    def test_http_gate_and_csrf(self):
        self.client.force_login(self.a)
        self.assertEqual(self.client.get("/arena/quiz/games/p8/").status_code, 200)
        with self.settings(P8_ENABLED=False):
            self.assertEqual(self.client.get("/arena/quiz/games/p8/").status_code, 404)
        from django.test import Client

        c = Client(enforce_csrf_checks=True)
        c.force_login(self.a)
        self.assertEqual(
            c.post(
                "/arena/quiz/games/p8/command/",
                data="{}",
                content_type="application/json",
            ).status_code,
            403,
        )

    def test_settlement_failure_rolls_back_and_retries(self):
        from unittest.mock import patch
        from apps.ecomotor.reward_service import process_reward

        s = self.room()
        for idx in range(5):
            q = s.questions[idx]
            e.answer(self.a, s.pin, q["id"], q["correct"])
            s.refresh_from_db()
            if idx < 4:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
        p = s.participants.get()
        calls = []

        def fail_second(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise ValueError("Injected failure")
            return process_reward(*args, **kwargs)

        with patch(
            "apps.ecomotor.reward_service.process_reward", side_effect=fail_second
        ):
            with self.assertRaises(ValueError):
                e.settle(p.pk)
        p.refresh_from_db()
        self.assertEqual(p.settlement, "PENDING")
        self.assertFalse(RewardEvent.objects.exists())
        self.assertEqual(
            UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 0
        )
        e.settle(p.pk)
        self.assertEqual(RewardEvent.objects.count(), 5)

    def test_zero_and_get_read_only(self):
        s = self.room()
        for idx in range(5):
            q = s.questions[idx]
            wrong = next(o["id"] for o in q["options"] if o["id"] != q["correct"])
            e.answer(self.a, s.pin, q["id"], wrong)
            s.refresh_from_db()
            if idx < 4:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
        self.client.force_login(self.a)
        for _ in range(2):
            self.assertEqual(
                self.client.get(f"/arena/quiz/games/p8/state/{s.pin}/").json()[
                    "settlement"
                ],
                "PENDING",
            )
        p = s.participants.get()
        e.settle(p.pk)
        p.refresh_from_db()
        self.assertEqual(p.settlement, "NO_REWARD")
        self.assertFalse(RewardEvent.objects.exists())

    def test_pin_collision_and_frozen_bank(self):
        from unittest.mock import patch

        with patch(
            "quiz_games.p8_engine.secrets.randbelow", side_effect=[123, 123, 456]
        ):
            a = e.create(self.host, "python", "easy", 5)
            b = e.create(self.host, "python", "easy", 5)
        self.assertEqual((a.pin, b.pin), ("000123", "000456"))
        ArenaQuestionBank.objects.all().delete()
        e.join(self.a, a.pin)
        a = e.host_command(self.host, a.pin, "start", 0)
        self.assertEqual(len(e.state(self.a, a.pin)["options"]), 4)

    def test_overdue_lobby(self):
        s = self.room(start=False)
        ArenaSession.objects.filter(pk=s.pk).update(
            touched=timezone.now() - timedelta(minutes=15)
        )
        e.tick(s.pin)
        s.refresh_from_db()
        self.assertEqual(s.state, "CANCELLED")
        self.assertFalse(s.participants.get().active)

    def test_tactical_effects_and_shield(self):
        from apps.integrations.services import grant_xp_and_sync_outfit

        for u in (self.a, self.b):
            grant_xp_and_sync_outfit(u, 1800, "p8-unlock")
        for u, code in (
            (self.a, "shop_smoke_screen"),
            (self.b, "shop_firewall_shield"),
        ):
            variant = ItemLevel.objects.get(item__code=code, level=1)
            grant_item(u, variant.item, 2, "grant-" + code, item_level=variant)
            equip_item(u, variant.item, item_level=variant)
        s = self.room(start=False)
        b = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        q = s.questions[0]
        e.activate(
            self.b, s.pin, q["id"], "shop_firewall_shield", 1, b.pk, uuid.uuid4()
        )
        result = e.activate(
            self.a, s.pin, q["id"], "shop_smoke_screen", 1, b.pk, uuid.uuid4()
        )
        self.assertTrue(result["blocked"])
        self.assertFalse(e.state(self.b, s.pin)["smoke"])

    def test_authority_cannot_switch_at_settlement(self):
        s = self.room()
        ArenaSession.objects.filter(pk=s.pk).update(
            authority="external-lab", state="FINISHED"
        )
        p = s.participants.get()
        p.settlement = "PENDING"
        p.save(update_fields=["settlement"])
        with self.assertRaises(e.Rejected):
            e.settle(p.pk)

    def test_receipt_recovery(self):
        from .p8_commands import dispatch

        d = dict(
            action="create",
            technology="python",
            difficulty="easy",
            quantity=5,
            request_id=str(uuid.uuid4()),
        )
        first = dispatch(self.host, d, "local")
        self.assertEqual(dispatch(self.host, d, "local"), first)
        with self.assertRaises(e.Rejected):
            dispatch(self.host, dict(d, quantity=6), "local")
        self.assertEqual(ArenaSession.objects.count(), 1)
        pin = first["pin"]
        e.join(self.a, pin)
        d = dict(action="start", pin=pin, revision=0, request_id=str(uuid.uuid4()))
        self.assertEqual(
            dispatch(self.host, d, "local"), dispatch(self.host, d, "local")
        )

    @override_settings(P8_CANDIDATES=False)
    def test_candidates(self):
        ArenaQuestionBank.objects.all().delete()
        with self.settings(P8_CANDIDATES=True):
            for _ in range(2):
                call_command("p8_candidates", stdout=StringIO())
            self.assertEqual(ArenaQuestionBank.objects.count(), 18)
            for bank in ArenaQuestionBank.objects.all():
                room = e.create(self.a, bank.technology, bank.difficulty, 30)
                self.assertEqual(len(room.questions), 30)
                self.assertTrue(all(len(q["extra"]) == 4 for q in room.questions))
        with self.assertRaises(e.Rejected):
            self.room()

    def test_variants(self):
        from apps.integrations.services import grant_xp_and_sync_outfit

        grant_xp_and_sync_outfit(self.a, 1800, "unlock")
        for code in e.RULES:
            for level in (1, 2, 3):
                with self.subTest(code=code, level=level):
                    s = self.room(start=False)
                    variant = ItemLevel.objects.get(item__code=code, level=level)
                    grant_item(
                        self.a,
                        variant.item,
                        1,
                        f"grant-{code}-{level}",
                        item_level=variant,
                    )
                    e.equip(self.a, s.pin, e.stock(self.a).get(item_level=variant).pk)
                    other = e.join(self.b, s.pin)
                    target = (
                        other if code in e.ATTACK else s.participants.get(user=self.a)
                    )
                    s = e.host_command(self.host, s.pin, "start", 0)
                    e.activate(
                        self.a,
                        s.pin,
                        s.questions[0]["id"],
                        code,
                        level,
                        target.pk,
                        uuid.uuid4(),
                    )
                    target.refresh_from_db()
                    rs = target.round_state
                    self.assertEqual(
                        rs["effects"][code]["value"], e.RULES[code][level - 1]
                    )
                    if code == "shop_option_inflator":
                        self.assertEqual(len(rs["visible"]), 4 + (1, 2, 4)[level-1])
                    if code == "shop_noise_filter":
                        self.assertEqual(len(rs["visible"]), (3, 2, 2)[level-1])
                    if code == "shop_smoke_screen":
                        from unittest.mock import patch
                        end = s.started + timedelta(milliseconds=rs["effects"][code]["until"])
                        self.assertAlmostEqual((end-s.started).total_seconds(), (5, 7, 10)[level-1], delta=2)
                        for offset, visible in ((-1, True), (0, False)):
                            with patch.object(timezone, "now", return_value=end+timedelta(milliseconds=offset)):
                                self.assertEqual(e.state(self.b, s.pin)["smoke"], visible)
                    if code in ("shop_slow_time", "shop_overclock"):
                        rate = {"shop_slow_time": (.8, .6, .5), "shop_overclock": (1.2, 1.4, 1.6)}[code][level-1]
                        self.assertAlmostEqual(rs["effects"][code]["until"]-rs["anchor"], 5000)
                        after = s.started + timedelta(milliseconds=rs["anchor"]+6000)
                        self.assertAlmostEqual(e.remaining(s, rs, after), rs["budget"]-rate*5000-1000, places=4)
                    self.assertIn(s.questions[0]["correct"], rs["visible"])
                    self.assertGreaterEqual(len(rs["visible"]), 2)
                    self.assertEqual(
                        get_item_ownership(self.a, variant.item, variant), 0
                    )
                    e.host_command(self.host, s.pin, "cancel", s.revision)

    def test_full_room(self):
        import time

        s = self.room(join=False, start=False)
        users = []
        for i in range(30):
            u = get_user_model().objects.create_user(username=f"bench-{i}")
            initialize_player_ducky(u, "female")
            users.append(u)
            e.join(u, s.pin)
        with self.assertRaises(e.Rejected):
            e.join(self.a, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        timings = []
        for i in range(5):
            q = s.questions[i]
            for u in users:
                start = time.monotonic()
                e.answer(u, s.pin, q["id"], q["correct"])
                timings.append(time.monotonic() - start)
            s.refresh_from_db()
            if i < 4:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
        self.assertEqual(s.state, "FINISHED")
        self.assertEqual(s.participants.filter(correct=5, active=False).count(), 30)
        print("P8 sequential 30x5 p95 ms", round(sorted(timings)[142] * 1000, 2))

    def test_unavailable_corrupt_bank(self):
        ArenaQuestionBank.objects.update(questions=[])
        with self.assertRaisesRegex(e.Rejected, "PROVIDER_UNAVAILABLE"):
            self.room()


@override_settings(P8_ENABLED=True)
class ArenaIntegration(TransactionTestCase):
    room = ArenaTests.room

    def setUp(self):
        seed(self)

    def test_external_queue(self):
        from apps.economy.tests import CONFIG, link, Bank
        from apps.economy import worker
        from apps.economy.models import Outbox
        from unittest.mock import patch

        with self.settings(P7_EXTERNAL=True, P6_ENABLED=True, P6_BANK=True, P6=CONFIG):
            link(self.a)
            s = e.create(self.a, "python", "easy", 5)
            p = e.join(self.a, s.pin)
            s = e.host_command(self.a, s.pin, "start", 0)
            for i, q in enumerate(s.questions):
                e.answer(self.a, s.pin, q["id"], q["correct"])
                s.refresh_from_db()
                if i < 4:
                    s = e.host_command(self.a, s.pin, "advance", s.revision)
            e.settle(p.pk)
            e.settle(p.pk)
            self.assertEqual(e.state(self.a, s.pin)["settlement"], "QUEUED")
            self.assertEqual(Outbox.objects.count(), 5)
            bank = Bank()
            with patch.object(worker, "client", return_value=bank):
                for row in Outbox.objects.all():
                    worker.process(row.pk)
                    worker.process(row.pk)
            self.assertEqual(len(bank.records), 5)
            self.assertEqual(
                UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 25
            )
            self.assertEqual(e.state(self.a, s.pin)["settlement"], "APPLIED")

    @override_settings(ALLOWED_HOSTS=["testserver"])
    def test_socket(self):
        from asgiref.sync import async_to_sync
        from channels.testing import WebsocketCommunicator
        from config.asgi import application

        self.client.force_login(self.a)
        s = self.room(start=False)
        e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)

        async def run():
            route = f"/ws/quiz/p8/{s.pin}/"
            cookie = (
                b"cookie",
                ("sessionid=" + self.client.cookies["sessionid"].value).encode(),
            )
            for origin, auth in [
                (b"https://foreign.invalid", [cookie]),
                (b"https://testserver", []),
            ]:
                bad = WebsocketCommunicator(
                    application, route, headers=[(b"origin", origin), *auth]
                )
                self.assertFalse((await bad.connect())[0])
                await bad.disconnect()
            ws = WebsocketCommunicator(
                application, route, headers=[(b"origin", b"https://testserver"), cookie]
            )
            self.assertTrue((await ws.connect())[0])
            state = (await ws.receive_json_from())["data"]
            self.assertNotIn("correct", state)
            await ws.send_json_to(
                dict(
                    action="answer",
                    round_id=state["round_id"],
                    option=state["options"][0]["id"],
                    request_id=str(uuid.uuid4()),
                )
            )
            self.assertEqual((await ws.receive_json_from())["type"], "ack")
            snapshot = await ws.receive_json_from()
            self.assertEqual(snapshot["type"], "state_snapshot")
            self.assertEqual(snapshot["data"]["state"], "OPEN")
            self.assertTrue(snapshot["data"]["answered"])
            self.assertNotIn("correct_text", snapshot["data"])
            await ws.disconnect()

        async_to_sync(run)()


from django.test import TransactionTestCase
from django.db import connection, connections
from unittest import skipUnless


@skipUnless(
    connection.vendor == "postgresql", "Requires independent PostgreSQL connections"
)
@override_settings(P8_ENABLED=True)
class ArenaRace(TransactionTestCase):
    def test_parallel_answers(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from time import monotonic

        call_command("bootstrap_production_catalog", apply=True, stdout=StringIO())
        data = batch()
        ArenaQuestionBank.objects.create(
            technology="python",
            difficulty="easy",
            questions=validate(data),
            digest=digest(data),
            reviewed_by="test",
        )
        users = [
            get_user_model().objects.create_user(username=f"concurrent-{i}")
            for i in range(30)
        ]
        for u in users:
            initialize_player_ducky(u, "male")
        s = e.create(users[0], "python", "easy", 5)
        for u in users:
            e.join(u, s.pin)
        s = e.host_command(users[0], s.pin, "start", 0)
        q = s.questions[0]
        barrier = Barrier(31, timeout=12)

        def submit(user):
            try:
                connections["default"].ensure_connection()
                barrier.wait()
                start = monotonic()
                e.answer(user, s.pin, q["id"], q["correct"])
                return monotonic() - start
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=31) as pool:
            elapsed = list(pool.map(submit, users + [users[0]]))
        print(
            "P8 PostgreSQL 30 concurrent + replay max ms", round(max(elapsed) * 1000, 2)
        )
        s.refresh_from_db()
        self.assertEqual(s.state, "CLOSED")
        self.assertEqual(ArenaResponse.objects.count(), 30)
        self.assertEqual(s.participants.filter(correct=1).count(), 30)

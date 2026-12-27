from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command, CommandError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from apps.duckies.models import ItemLevel, EquippedItem
from apps.duckies.services import grant_item, equip_item, get_item_ownership
from apps.integrations.services import grant_xp_and_sync_outfit
from apps.ecomotor.models import RewardEvent, UserSpecializationProgress
from apps.users.models import UserProfileEcomotor
from . import test_p8 as base, p8_engine as e
from .p8_commands import execute, limit


class Fixture:
    room = base.ArenaTests.room

    def finish(self, s):
        for i, q in enumerate(s.questions):
            e.answer(self.a, s.pin, q["id"], q["correct"])
            s.refresh_from_db()
            if i < 4:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
        return s.participants.get()


@override_settings(P8_ENABLED=True)
class Recovery(Fixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        base.seed(cls)

    def test_leave_and_guard(self):
        s = self.room(start=False)
        other = self.room(False, False)
        with self.assertRaisesRegex(e.Rejected, "ACTIVE_PARTICIPATION"):
            e.join(self.a, other.pin)
        d = dict(action="leave", pin=s.pin, request_id=str(uuid4()))
        execute(self.a, d)
        e.join(self.a, other.pin)
        execute(self.a, d)
        self.assertFalse(s.participants.exists())
        e.host_command(self.host, other.pin, "start", 0)
        with self.assertRaises(e.Rejected):
            e.leave(self.a, other.pin)
        self.assertEqual(other.participants.count(), 1)

    def test_worker_isolation_and_broadcast(self):
        bad = self.room()
        bad.participants.update(round_state={})
        good = self.room(False, False)
        e.S.objects.filter(pk=good.pk).update(touched=timezone.now()-timedelta(minutes=16))
        with patch("quiz_games.management.commands.p8_worker.notify") as notify:
            with self.captureOnCommitCallbacks(execute=True), self.assertRaises(CommandError):
                call_command("p8_worker", stderr=StringIO())
            notify.assert_called_once_with(good.pin)
        good.refresh_from_db()
        bad.refresh_from_db()
        self.assertEqual((bad.state, good.state), ("OPEN", "CANCELLED"))

    def test_pending_retry(self):
        p = self.finish(self.room())
        with patch("quiz_games.management.commands.p8_worker.settle", side_effect=TimeoutError):
            with self.assertRaises(CommandError):
                call_command("p8_worker", stderr=StringIO())
        p.refresh_from_db()
        self.assertEqual((p.attempts, p.settlement), (1, "PENDING"))
        for _ in range(2):
            call_command("p8_worker")
        self.assertEqual(RewardEvent.objects.count(), 5)

    def test_bad_facts(self):
        p = self.finish(self.room())
        p.responses.update(option="invalid")
        with self.assertRaisesRegex(e.Rejected, "INVALID_REWARD_FACTS"):
            e.settle(p.pk)
        self.assertFalse(RewardEvent.objects.exists())

    def test_destination_branch(self):
        profile = UserProfileEcomotor.objects.get(user=self.a)
        from apps.integrations.services import select_initial_specialization_and_outfit, switch_specialization_and_outfit
        grant_xp_and_sync_outfit(self.a, 2000, "eligible")
        select_initial_specialization_and_outfit(self.a, "GAMER")
        profile.refresh_from_db()
        s = self.room()
        switch_specialization_and_outfit(self.a, "DEVELOPER", "GAMER",
            expected_version=profile.specialization_version, operation_key="switch-p8")
        tracks = [UserSpecializationProgress.objects.get(
            profile=profile, specialization__code=code
        ) for code in ("GAMER", "DEVELOPER")]
        p = self.finish(s)
        e.settle(p.pk)
        e.settle(p.pk)
        for t in tracks:
            t.refresh_from_db()
        self.assertEqual([t.domain_xp_total for t in tracks], [25, 0])

    def test_historical_destination(self):
        s = self.room()
        from apps.integrations.services import select_initial_specialization_and_outfit
        grant_xp_and_sync_outfit(self.a, 2000, "eligible")
        select_initial_specialization_and_outfit(self.a, "GAMER")
        p = self.finish(s)
        e.settle(p.pk)
        self.assertEqual(UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 2025)

    def test_closed_timeout(self):
        s = self.room()
        e.answer(self.a, s.pin, s.questions[0]["id"], s.questions[0]["correct"])
        e.S.objects.filter(pk=s.pk).update(touched=timezone.now()-timedelta(minutes=15))
        self.assertEqual(e.tick(s.pin).state, "CANCELLED")
        self.assertFalse(s.participants.get().active)

    def test_limits_and_host(self):
        for n in (4, 31, True):
            with self.assertRaises(e.Rejected):
                e.create(self.host, "python", "easy", n)
        s = self.room()
        self.assertNotIn("member", e.state(self.host, s.pin))
        self.assertNotIn("options", e.state(self.host, s.pin))

    def test_clock_cap(self):
        s = self.room()
        rs = s.participants.get().round_state
        rs["effects"] = {"shop_slow_time": {"until": 5000, "value": .5},
                         "shop_overclock": {"until": 3000, "value": 1.6}}
        self.assertEqual(e.remaining(s, rs, s.started + timedelta(seconds=6)), 25600)
        rs["budget"] = 90000
        self.assertEqual(e.remaining(s, rs, s.started + timedelta(seconds=60)), 0)

    def test_limiter(self):
        with patch("quiz_games.p8_commands.time", return_value=123):
            key = str(uuid4())
            limit(key, 60, 1)
            with self.assertRaisesRegex(e.Rejected, "RATE_LIMIT"):
                limit(key, 60, 1)
        with patch("quiz_games.p8_commands.caches") as caches:
            caches.__getitem__.return_value.add.side_effect = TimeoutError
            with self.assertRaisesRegex(e.Rejected, "LIMIT_UNAVAILABLE"):
                limit(key, 60, 1)

    def arm(self, user, code, label):
        grant_xp_and_sync_outfit(user, 1800, "unlock-"+label)
        v = ItemLevel.objects.get(item__code=code, level=3)
        grant_item(user, v.item, 2, "grant-"+label, item_level=v)
        equip_item(user, v.item, item_level=v)
        return v

    def duel(self):
        v = self.arm(self.a, "shop_option_inflator", "attack")
        self.arm(self.b, "shop_noise_filter", "defense")
        s = self.room(start=False)
        target = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        return s, target, v

    def test_filter_inflator(self):
        s, target, v = self.duel()
        for i in range(2):
            q = s.questions[i]
            pairs = [(self.a, v.item.code), (self.b, "shop_noise_filter")]
            for u, code in pairs[::1 if i else -1]:
                e.activate(u, s.pin, q["id"], code, 3, target.pk, uuid4())
            target.refresh_from_db()
            rs = target.round_state
            self.assertIn(q["correct"], rs["visible"])
            self.assertFalse(set(rs["removed"]) & set(rs["visible"]))
            self.assertEqual(len(rs["visible"]), 5 if i else 6)
            for u in (self.a, self.b):
                e.answer(u, s.pin, q["id"], q["correct"])
            s.refresh_from_db()
            s = e.host_command(self.host, s.pin, "advance", s.revision)
        e.host_command(self.host, s.pin, "cancel", s.revision)
        self.assertEqual(get_item_ownership(self.a, v.item, v), 0)

    def test_insufficient_extras(self):
        s, target, v = self.duel()
        s.questions[0]["extra"] = []
        s.save(update_fields=["questions"])
        self.assertEqual(e.state(self.a, s.pin)["available"], [])
        with self.assertRaisesRegex(e.Rejected, "INSUFFICIENT_DISTRACTORS"):
            e.activate(self.a, s.pin, s.questions[0]["id"], v.item.code, 3, target.pk, uuid4())
        self.assertEqual(get_item_ownership(self.a, v.item, v), 2)

    def test_rollback_and_unequip(self):
        s, target, v = self.duel()
        args = (self.a, s.pin, s.questions[0]["id"], v.item.code, 3, target.pk, uuid4())
        with patch.object(e.A.objects, "create", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            e.activate(*args)
        self.assertEqual(get_item_ownership(self.a, v.item, v), 2)
        EquippedItem.objects.filter(ducky__user=self.a).delete()
        with self.assertRaises(ValueError):
            e.activate(*args)
        self.assertEqual(len(e.state(self.b, s.pin)["options"]), 4)
        self.assertFalse(e.A.objects.exists())


@override_settings(P8_ENABLED=True)
class External(Fixture, TransactionTestCase):
    def test_bank_timeout(self):
        from apps.economy.tests import CONFIG, link, Bank
        from apps.economy import worker
        from apps.economy.models import Outbox
        base.seed(self)
        with self.settings(P7_EXTERNAL=True, P6_ENABLED=True, P6_BANK=True, P6=CONFIG):
            link(self.a)
            self.host = self.a
            p = self.finish(self.room())
            e.settle(p.pk)
            bank = Bank()
            with patch.object(worker, "client", return_value=bank):
                with patch.object(bank, "lookup", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                    worker.process(Outbox.objects.first().pk)
                self.assertEqual(e.state(self.a, p.session.pin)["settlement"], "QUEUED")
                for row in Outbox.objects.all():
                    worker.process(row.pk)
                    worker.process(row.pk)
            self.assertEqual(len(bank.records), 5)
            self.assertEqual(UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 25)
            self.assertEqual(e.state(self.a, p.session.pin)["settlement"], "APPLIED")


@override_settings(P8_ENABLED=True)
class Additional(Fixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        base.seed(cls)

    def test_http_permissions(self):
        s = self.room(start=False)
        self.client.force_login(self.a)
        response = self.client.post("/arena/quiz/games/p8/command/", dict(
            action="start", request_id=str(uuid4()), revision=0, pin=s.pin
        ), content_type="application/json")
        self.assertEqual(response.status_code, 403)
        s.refresh_from_db()
        self.assertEqual(s.state, "LOBBY")
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(f"/arena/quiz/games/p8/state/{s.pin}/").status_code, 404)
        self.assertNotContains(self.client.get("/arena/quiz/games/p8/"), f'data-pin="{s.pin}"')

    def test_equipment_slots(self):
        v = ItemLevel.objects.get(item__code="shop_smoke_screen", level=1)
        grant_item(self.a, v.item, 2, "slots", item_level=v)
        with self.assertRaises(ValueError):
            equip_item(self.a, v.item, item_level=v)
        grant_xp_and_sync_outfit(self.a, 1800, "slots-unlock")
        equip_item(self.a, v.item, item_level=v)
        self.assertEqual(get_item_ownership(self.a, v.item, v), 2)
        self.assertIn([v.item.code, 1], self.room().participants.get().equipment)

    def test_tie(self):
        s = self.room(start=False)
        e.join(self.b, s.pin)
        s.participants.update(joined=timezone.now())
        self.assertEqual([x["id"] for x in e.state(self.host, s.pin)["players"]],
                         list(s.participants.order_by("pk").values_list("pk", flat=True)))
        s.participants.filter(user=self.b).update(correct=1)
        self.assertEqual(e.state(self.host, s.pin)["players"][0]["name"], self.b.username)
        s.participants.filter(user=self.a).update(score=1)
        self.assertEqual(e.state(self.host, s.pin)["players"][0]["name"], self.a.username)

    def test_firewall_levels(self):
        for u in (self.a, self.b):
            grant_xp_and_sync_outfit(u, 1800, "shield-unlock")
        for attack in ("shop_smoke_screen", "shop_option_inflator"):
            for level in (1, 2, 3):
                for defense in (1, 2, 3):
                    variants = []
                    for user, code, n in [(self.a, attack, level), (self.b, "shop_firewall_shield", defense)]:
                        v = ItemLevel.objects.get(item__code=code, level=n)
                        grant_item(user, v.item, 1, str(uuid4()), item_level=v)
                        equip_item(user, v.item, item_level=v)
                        variants.append((user, v))
                    s = self.room(start=False)
                    target = e.join(self.b, s.pin)
                    s = e.host_command(self.host, s.pin, "start", 0)
                    for user, v in reversed(variants):
                        result = e.activate(user, s.pin, s.questions[0]["id"], v.item.code,
                                            v.level, target.pk, uuid4())
                        self.assertEqual(get_item_ownership(user, v.item, v), 0)
                    self.assertEqual(result["blocked"], level <= defense)
                    self.assertEqual("shop_firewall_shield" in e.state(self.b, s.pin)["effects"], level > defense)
                    e.host_command(self.host, s.pin, "cancel", s.revision)

    def test_broadcast_failure(self):
        s = self.room()
        q = s.questions[0]
        d = dict(action="answer", request_id=str(uuid4()), pin=s.pin, round_id=q["id"], option=q["correct"])
        with patch("quiz_games.p8_commands.notify", side_effect=RuntimeError("test")):
            with self.assertLogs("django.test", level="ERROR"), self.captureOnCommitCallbacks(execute=True):
                execute(self.a, d)
        self.assertEqual(e.state(self.a, s.pin)["state"], "CLOSED")
        execute(self.a, d)
        self.assertEqual(e.R.objects.count(), 1)

    def test_import_atomic(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        old = e.ArenaQuestionBank.objects.get()
        data = base.batch()
        data["questions"][1]["id"] = data["questions"][0]["id"]
        with TemporaryDirectory() as directory:
            file = Path(directory) / "invalid.json"
            file.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("p8_import", str(file), reviewed_by="test", apply_sha256=base.digest(data))
        self.assertEqual(e.ArenaQuestionBank.objects.get().questions, old.questions)

    def test_last_round_replay(self):
        s = self.room()
        p = self.finish(s)
        s.refresh_from_db()
        q = s.questions[-1]
        e.answer(self.a, s.pin, q["id"], q["correct"])
        self.assertEqual(e.tick(s.pin).revision, s.revision)
        self.assertEqual(p.responses.count(), 5)
        self.assertEqual(p.correct, 5)
        self.assertEqual(s.state, "FINISHED")

    def test_evolved_avatar(self):
        from apps.duckies.avatar import avatar_for_user
        s = self.room(start=False)
        before = e.state(self.host, s.pin)["players"][0]["avatar"]
        grant_xp_and_sync_outfit(self.a, 1800, "evolve")
        after = e.state(self.host, s.pin)["players"][0]["avatar"]
        self.assertEqual(after, avatar_for_user(self.a))
        self.assertTrue(after["image_url"])
        self.assertNotEqual(before["image_url"], after["image_url"])

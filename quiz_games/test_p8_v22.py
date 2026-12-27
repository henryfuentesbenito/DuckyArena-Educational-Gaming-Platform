"""Private tactical snapshots, legacy activations and round feedback."""
from uuid import uuid4

from django.test import TestCase, override_settings
from . import p8_engine as e, test_p8 as base, test_p8_v2 as v2


@override_settings(P8_ENABLED=True)
class Tactics(TestCase):
    room = base.ArenaTests.room
    arm = v2.Recovery.arm
    duel = v2.Recovery.duel

    @classmethod
    def setUpTestData(cls):
        base.seed(cls)

    def test_explicit_target_private_and_idempotent(self):
        s, target, v = self.duel()
        args = (self.a, s.pin, s.questions[0]["id"], v.item.code, 3)
        with self.assertRaisesRegex(e.Rejected, "TARGET_INVALID"):
            e.activate(*args, None, uuid4())
        self.assertEqual(e.state(self.a, s.pin)["charges"], [2])
        key = uuid4()
        first = e.activate(*args, target.pk, key)
        self.assertEqual(first, e.activate(*args, target.pk, key))
        self.assertEqual(first, {"accepted": True, "blocked": False})
        a, b = [e.state(u, s.pin) for u in (self.a, self.b)]
        self.assertEqual(a["charges"], [1])
        self.assertEqual(a["tactics"], b["tactics"])
        self.assertEqual(b["tactics"][0]["target"], target.pk)
        self.assertEqual(b["tactics"][0]["code"], v.item.code)
        self.assertNotIn("tactics", e.state(self.host, s.pin))
        self.assertNotIn("my_answer", a)
        e.A.objects.update(result=first)
        legacy = e.state(self.a, s.pin)
        self.assertTrue(legacy["activated"])
        self.assertEqual(legacy["tactics"], [])

    def test_clock_and_round_feedback(self):
        self.arm(self.a, "shop_slow_time", "slow")
        s = self.room()
        q = s.questions[0]
        e.activate(self.a, s.pin, q["id"], "shop_slow_time", 3,
                   s.participants.get().pk, uuid4())
        state = e.state(self.a, s.pin)
        event = state["tactics"][0]
        self.assertAlmostEqual(event["until_ms"]-event["at_ms"], 5000)
        self.assertEqual(state["live"]["shop_slow_time"]["value"], .5)
        self.assertNotIn("correct_text", state)
        e.answer(self.a, s.pin, q["id"], q["correct"])
        closed = e.state(self.a, s.pin)
        self.assertTrue(closed["my_answer"]["correct"])
        self.assertGreater(closed["my_answer"]["points"], 0)
        e.host_command(self.host, s.pin, "advance", closed["revision"])
        fresh = e.state(self.a, s.pin)
        self.assertEqual(fresh["tactics"], [])
        self.assertNotIn("my_answer", fresh)

    def test_block_reported_to_both(self):
        self.arm(self.a, "shop_smoke_screen", "smoke")
        self.arm(self.b, "shop_firewall_shield", "shield")
        s = self.room(start=False)
        target = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        for u, code in [(self.b, "shop_firewall_shield"), (self.a, "shop_smoke_screen")]:
            e.activate(u, s.pin, s.questions[0]["id"], code, 3, target.pk, uuid4())
        for u in (self.a, self.b):
            state = e.state(u, s.pin)
            self.assertTrue(state["tactics"][-1]["blocked"])
            self.assertFalse(state["smoke"])
            self.assertEqual(state["live"], {})

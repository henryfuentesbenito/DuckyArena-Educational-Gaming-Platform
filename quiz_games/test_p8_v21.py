"""Regression cases for P8 V2.1: private answers, roster and portal."""
from unittest.mock import patch
from uuid import uuid4

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.duckies.avatar import avatar_for_user
from apps.duckies.services import get_item_ownership
from . import p8_engine as e, test_p8 as base
from .p8_commands import execute
from .test_p8_v2 import Recovery


@override_settings(P8_ENABLED=True)
class Optimizations(TestCase):
    room = base.ArenaTests.room
    arm = Recovery.arm
    duel = Recovery.duel

    @classmethod
    def setUpTestData(cls):
        base.seed(cls)

    def test_only_public_transition_broadcasts(self):
        s = self.room(start=False)
        e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        q = s.questions[0]
        def payload():
            return dict(action="answer", request_id=str(uuid4()), pin=s.pin,
                        round_id=q["id"], option=q["correct"])
        d = payload()
        with patch("quiz_games.p8_commands.notify") as notify:
            with self.captureOnCommitCallbacks(execute=True):
                first = execute(self.a, d)
                self.assertEqual(execute(self.a, d), first)
                execute(self.a, payload())  # different receipt, same valid answer
            notify.assert_not_called()
            self.assertTrue(e.state(self.a, s.pin)["answered"])
            private = e.state(self.b, s.pin)
            self.assertFalse(private["answered"])
            self.assertNotIn("correct_text", private)
            self.assertTrue(all(x["score"] is None for x in private["players"]))
            with self.captureOnCommitCallbacks(execute=True):
                execute(self.b, payload())
            notify.assert_called_once_with(s.pin)
        self.assertEqual(e.state(self.host, s.pin)["state"], "CLOSED")
        self.assertEqual(e.R.objects.count(), 2)

    def test_batch_avatar_queries(self):
        s = self.room(start=False)
        e.join(self.b, s.pin)
        with CaptureQueriesContext(connection) as captured:
            data = e.state(self.host, s.pin)
        ducky_queries = [q["sql"] for q in captured if 'FROM "duckies_ducky"' in q["sql"]]
        self.assertEqual(len(ducky_queries), 1)
        self.assertEqual({p["name"]: p["avatar"] for p in data["players"]},
                         {u.username: avatar_for_user(u) for u in (self.a, self.b)})

    def test_activation_survives_failed_broadcast(self):
        s, target, v = self.duel()
        d = dict(action="activate", request_id=str(uuid4()), pin=s.pin,
                 round_id=s.questions[0]["id"], code=v.item.code, level=3,
                 target=target.pk)
        with patch("quiz_games.p8_commands.notify", side_effect=RuntimeError("test")):
            with self.assertLogs("django.test", level="ERROR"), self.captureOnCommitCallbacks(execute=True):
                first = execute(self.a, d)
        self.assertEqual(execute(self.a, d), first)
        self.assertEqual(len(e.state(self.b, s.pin)["options"]), 8)
        self.assertEqual(e.A.objects.count(), 1)
        self.assertEqual(get_item_ownership(self.a, v.item, v), 1)

    def test_official_portal_and_feature_flag(self):
        self.client.force_login(self.a)
        self.assertFalse(self.a.is_staff)
        page = self.client.get("/arena/quiz/games/p8/")
        self.assertEqual(page.status_code, 200)
        self.assertTemplateUsed(page, "team5_ui/base.html")
        self.assertNotContains(page, "DOCENTE")
        self.assertNotContains(page, 'href="/admin/"')
        self.assertContains(page, 'href="/arena/"')
        self.assertContains(self.client.get("/arena/"), 'href="/arena/quiz/games/p8/"')
        with override_settings(P8_ENABLED=False):
            self.assertEqual(self.client.get("/arena/quiz/games/p8/").status_code, 404)
            self.assertContains(self.client.get("/arena/"), 'href="/arena/quiz/quizzes/"')

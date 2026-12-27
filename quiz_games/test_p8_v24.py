"""Presentation data must not expose another player's private results."""
from datetime import timedelta
from uuid import uuid4

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.users.models import UserProfileEcomotor
from . import p8_engine as e, test_p8 as base, test_p8_v2 as v2


@override_settings(P8_ENABLED=True)
class Presentation(TestCase):
    room = base.ArenaTests.room
    arm = v2.Recovery.arm

    @classmethod
    def setUpTestData(cls):
        base.seed(cls)

    def test_batch_cards_and_host(self):
        s = self.room(start=False)
        e.join(self.host, s.pin)
        UserProfileEcomotor.objects.filter(user=self.a).update(
            current_level=17, current_stage_code="ROMA", active_specialization_code="GAMER"
        )
        with CaptureQueriesContext(connection) as queries:
            snapshot = e.state(self.host, s.pin)
        cards = {r["name"]: r["card"] for r in snapshot["players"]}
        self.assertEqual(cards[self.a.username], dict(
            host=False, level=17, era=e._STAGES["ROMA"], branch="Gamer"
        ))
        self.assertTrue(cards[self.host.username]["host"])
        self.assertNotIn("stats", snapshot)
        self.assertEqual(sum("users_userprofileecomotor" in q["sql"] for q in queries), 1)

    def test_summary_handles_skips_and_wrong_answers(self):
        s = self.room()
        for i, q in enumerate(s.questions):
            if i:
                s = e.host_command(self.host, s.pin, "advance", s.revision)
            if i == 2:
                e.S.objects.filter(pk=s.pk).update(started=timezone.now()-timedelta(seconds=61))
                e.tick(s.pin)
            else:
                option = q["correct"] if i != 4 else next(
                    o["id"] for o in q["options"] if o["id"] != q["correct"]
                )
                e.answer(self.a, s.pin, q["id"], option)
            s.refresh_from_db()
            if i < 4:
                self.assertNotIn("stats", e.state(self.a, s.pin))
        data = e.state(self.a, s.pin)
        self.assertEqual(data["stats"], dict(
            answered=4, best_streak=2, used=0, received=0, blocked=0
        ))
        self.assertEqual(data["hits"], 3)
        self.assertEqual(data["settlement"], "PENDING")
        self.assertNotIn("stats", e.state(self.host, s.pin))
        e.settle(data["member"])
        self.assertEqual(e.state(self.a, s.pin)["stats"], data["stats"])

    def test_block_count_is_private_and_does_not_count_self_defense(self):
        self.arm(self.a, "shop_smoke_screen", "smoke")
        self.arm(self.b, "shop_firewall_shield", "shield")
        s = self.room(start=False)
        target = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        for user, code in [(self.b, "shop_firewall_shield"), (self.a, "shop_smoke_screen")]:
            e.activate(user, s.pin, s.questions[0]["id"], code, 3, target.pk, uuid4())
        self.assertNotIn("stats", e.state(self.a, s.pin))
        e.finish(s, timezone.now())
        s.save()
        for user, n in [(self.a, 0), (self.b, 1)]:
            data = e.state(user, s.pin)
            self.assertEqual(data["stats"], dict(
                answered=0, best_streak=0, used=1, received=n, blocked=n
            ))
            self.assertTrue(all("stats" not in p for p in data["players"]))

    def test_page_uses_inventory_visuals_and_local_audio(self):
        self.client.force_login(self.a)
        r = self.client.get("/arena/quiz/games/p8/")
        self.assertEqual(set(r.context["p8_art"]), set(e.RULES))
        self.assertIn("/variants/", r.context["p8_art"]["shop_smoke_screen"])
        self.assertContains(r, 'id="volumeP8"')
        self.assertContains(r, 'id="motionP8"')
        self.assertContains(r, "quiz_games/p8/arena.js")

    @override_settings(P8_CANDIDATES=False)
    def test_setup_only_lists_available_banks_and_keeps_pin_entry(self):
        from .models import ArenaQuestionBank

        self.client.force_login(self.a)
        url = "/arena/quiz/games/p8/"
        page = self.client.get(url)
        self.assertContains(page, 'data-tech="python" data-level="easy"', count=1)
        self.assertContains(page, 'id="quantity" value="5" min="5" max="30"')
        ArenaQuestionBank.objects.update(reviewed_by="")
        page = self.client.get(url)
        self.assertNotContains(page, "data-tech=")
        self.assertContains(page, 'id="pin" inputmode="numeric"')
        self.assertContains(page, 'id="resume"')

    def test_history_masks_open_scores_and_uses_string_pins(self):
        s = self.room()
        e.S.objects.filter(pk=s.pk).update(pin="001245")
        e.P.objects.filter(session=s, user=self.a).update(score=8765)
        self.client.force_login(self.a)
        url = "/arena/quiz/games/p8/"
        page = self.client.get(url)
        self.assertContains(page, 'data-pin="001245" data-state="OPEN"')
        self.assertNotContains(page, "8765 pts")
        e.S.objects.filter(pk=s.pk).update(state="FINISHED")
        page = self.client.get(url)
        self.assertContains(page, 'data-pin="001245" data-state="FINISHED"')
        self.assertContains(page, "8765 pts")

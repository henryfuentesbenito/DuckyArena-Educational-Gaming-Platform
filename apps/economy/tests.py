from io import StringIO
from unittest.mock import patch
from unittest import skipUnless
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, connections
from django.utils import timezone
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from apps.identity.models import ExternalIdentity
from apps.identity.services import identifier
from apps.integrations.services import initialize_player_ducky
from apps.integrations.duckybank_client import BankError
from apps.ecomotor.reward_service import process_reward
from apps.ecomotor.reward_types import RewardIdentity, ValidatedRewardFact
from apps.ecomotor.models import RewardEvent
from apps.bank.models import Transaction
from apps.shop.services import purchase_item, PurchaseIdempotencyConflict
from apps.shop.models import ShopItem
from apps.duckies.models import ItemGrant
from apps.users.models import UserProfileEcomotor
from . import worker
from .models import Outbox
from .catalog import MANIFEST

CONFIG = {
    k: "https://lab.invalid"
    for k in ["ISSUER", "AUTHORIZE", "TOKEN", "JWKS", "BANK_URL"]
}
CONFIG.update(
    CALLBACK="https://lab.invalid/identity/callback/",
    CLIENT="test",
    SECRET="test",
    BANK_SECRET="test",
    BANK_ISSUER="arena",
)


class Bank:
    reject = False

    def __init__(self):
        self.records = {}

    def lookup(self, key):
        if key not in self.records:
            raise BankError(404, b"")
        return self.records[key]

    def submit(self, **p):
        key = p["idempotency_key"]
        if self.reject:
            self.records[key] = dict(
                status="rejected", request=p, error="insufficient_balance"
            )
            raise BankError(422, b"")
        return self.records.setdefault(
            key,
            dict(
                status="applied",
                request=p,
                amount=p["amount"],
                balance_after=25,
                currency="DC",
                operation_id=str(uuid4()),
            ),
        )


def link(user):
    user.set_unusable_password()
    user.save()
    ExternalIdentity.objects.create(
        user=user,
        issuer=CONFIG["ISSUER"],
        subject="demo",
        global_subject=identifier(CONFIG["ISSUER"], "demo"),
        ready=True,
    )


@override_settings(P7_EXTERNAL=True, P6_ENABLED=True, P6_BANK=True, P6=CONFIG)
class EconomicTests(TransactionTestCase):
    def setUp(self):
        call_command("bootstrap_production_catalog", apply=True, stdout=StringIO())
        self.user = get_user_model().objects.create_user(username="buyer")
        initialize_player_ducky(self.user, "male")
        link(self.user)
        self.bank = Bank()
        self.enterContext(patch.object(worker, "client", return_value=self.bank))

    def order(self, n=1):
        return purchase_item(
            self.user, "shop_smoke_screen_lvl1", operation_key="basket", quantity=n
        )

    def reward(self, eligible=True):
        fact = ValidatedRewardFact(
            RewardIdentity("QUIZ", "answer:100", str(self.user.pk)),
            "QUIZ_CORRECT",
            timezone.now(),
            {"eligible": eligible},
            {"xp_destination": "HISTORICAL"},
        )
        return process_reward(self.user, fact, authorize_fact=lambda u, f: True)[0]

    def test_manifest(self):
        self.assertEqual(len(MANIFEST), 18)
        for sku, expected in MANIFEST.items():
            offer = ShopItem.objects.get(code=sku)
            self.assertTrue(offer.item.consumable)
            self.assertEqual(
                (
                    offer.item.code,
                    offer.item_level.level,
                    offer.price_coins,
                    offer.included_quantity,
                ),
                expected,
            )

    def test_snapshot(self):
        row = self.order(2)
        ShopItem.objects.filter(code=row.snapshot["sku"]).update(price_coins=999)
        self.assertEqual(row.pk, self.order(2).pk)
        with self.assertRaises(PurchaseIdempotencyConflict):
            self.order()
        self.assertEqual(worker.process(row.pk).state, "COMPLETED")
        worker.audit(worker.process(row.pk))
        self.assertEqual(ItemGrant.objects.get().quantity, 2)
        self.assertEqual(row.amount, 100)
        self.assertFalse(Transaction.objects.exists())
        with self.assertRaises(ValueError):
            worker.compensate(row.pk)

    def test_reject(self):
        self.bank.reject = True
        row = worker.process(self.order().pk)
        self.assertEqual(row.state, "FAILED")
        worker.audit(row)
        self.assertFalse(ItemGrant.objects.exists())

    def test_uncertain(self):
        row = self.order()
        worker.step(row.pk)
        worker.remote(row, "debit")
        worker.audit(worker.process(row.pk))
        self.assertEqual(len(self.bank.records), 1)

    def test_credit_recovery(self):
        event = self.reward()
        self.assertEqual(event.status, "PENDING_BANK")
        row = event.outbox
        worker.remote(row, "credit")
        worker.audit(worker.process(row.pk))
        self.assertEqual(len(self.bank.records), 1)
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 5)

    def test_credit_review(self):
        self.bank.reject = True
        self.assertEqual(worker.process(self.reward().outbox.pk).state, "REVIEW")
        self.assertEqual(RewardEvent.objects.get().status, "REVIEW")

    def test_zero(self):
        self.assertEqual(self.reward(False).status, "NO_REWARD")
        self.assertFalse(Outbox.objects.exists())

    def test_down(self):
        row = self.order()
        with (
            patch.object(self.bank, "lookup", side_effect=TimeoutError),
            self.assertRaises(TimeoutError),
        ):
            worker.process(row.pk)
        row.refresh_from_db()
        self.assertEqual(row.state, "DEBIT_PENDING")
        self.assertFalse(ItemGrant.objects.exists())
        worker.audit(worker.process(row.pk))

    def test_compensation(self):
        row = self.order()
        with (
            patch.object(worker, "valid_grant", return_value=False),
            self.assertRaises(ValueError),
        ):
            worker.process(row.pk)
        self.assertFalse(ItemGrant.objects.exists())
        worker.compensate(row.pk)
        done = worker.process(row.pk)
        self.assertEqual(done.state, "REVERSED")
        worker.audit(done)
        self.assertFalse(ItemGrant.objects.exists())

    def test_binding(self):
        row = self.order()
        with (
            self.settings(P6=dict(CONFIG, BANK_ISSUER="other")),
            self.assertRaises(ValueError),
        ):
            worker.process(row.pk)
        self.assertFalse(self.bank.records)

    def test_ui(self):
        row = self.order()
        self.client.force_login(self.user)
        self.assertContains(
            self.client.get(reverse("shop:purchase-history")), str(row.pk)
        )
        other = get_user_model().objects.create_user(username="other")
        self.client.force_login(other)
        self.assertNotContains(
            self.client.get(reverse("shop:purchase-history")), str(row.pk)
        )

    @skipUnless(connection.vendor == "postgresql", "PostgreSQL row locks")
    def test_parallel(self):
        def run(_):
            try:
                return worker.process(self.order().pk).state
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(run, range(2))), ["COMPLETED"] * 2)
        self.assertEqual(ItemGrant.objects.count(), 1)
        self.assertEqual(len(self.bank.records), 1)

    def test_escape_once(self):
        from apps.escape_arenas.models import EscapeRoom, Room, Stage, Puzzle
        from apps.escape_arenas.services import start_session, register_attempt

        game = EscapeRoom.objects.create(
            name="P7",
            slug="p7",
            description="Lab",
            estimated_duration=10,
            time_limit_seconds=600,
            final_solution_hash="",
        )
        room = Room.objects.create(
            escape_room=game,
            name="Lab",
            description="Lab",
            order=1,
            door_solution_hash="",
            final_fragment="",
        )
        stage = Stage.objects.create(room=room, name="Demo", description="Lab", order=1)
        puzzle = Puzzle.objects.create(
            stage=stage,
            title="Demo",
            description="Lab",
            type="TEXT",
            solution_hash="yes",
            points=10,
            max_attempts=3,
        )
        for enabled in [False, True, True]:
            with self.settings(P7_ESCAPE_IDS={game.pk} if enabled else set()):
                session = start_session(user=self.user, escape_room=game)
                register_attempt(session=session, puzzle=puzzle, answer="yes")
                self.assertEqual(Outbox.objects.count(), int(enabled))
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 5)
        worker.audit(worker.process(Outbox.objects.get().pk))

    def test_training(self):
        from apps.training.models import DailyCycle, Exercise, TrainingAttempt
        from apps.training.integrations.team5_bridge import (
            ensure_delivery,
            settle_delivery,
        )

        cycle = DailyCycle.objects.create(
            user=self.user,
            cycle_date=timezone.localdate(),
            effective_access_level="FREE",
            daily_limit=3,
            xp_destination="HISTORICAL",
        )
        exercise = Exercise.objects.create(
            number=999,
            logical_name="Capture",
            difficulty="EASY",
            skill="test",
            introductory_relation="test",
        )
        attempt = TrainingAttempt.objects.create(
            user=self.user,
            cycle=cycle,
            exercise=exercise,
            answer_payload={},
            is_correct=True,
            variant_reference="test",
            attempt_number=1,
        )
        delivery = ensure_delivery(attempt, first_completion=True)
        self.assertEqual(settle_delivery(delivery.pk).status, "PENDING_BANK")
        call_command("p7", "work", stdout=StringIO())
        self.assertEqual(settle_delivery(delivery.pk).status, "APPLIED")
        call_command("p7", "audit", stdout=StringIO())
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 5)

    def test_quiz(self):
        from quizzes.models import Quiz, Question, Answer
        from quiz_games.models import Game, GamePlayer, PlayerAnswer
        from apps.integrations.quiz_rewards import settle_quiz_player

        quiz = Quiz.objects.create(title="Capture", creator=self.user)
        game = Game.objects.create(
            quiz=quiz, host=self.user, status=Game.Status.FINISHED
        )
        gp = GamePlayer.objects.create(
            game=game, player=self.user, xp_destination="HISTORICAL"
        )
        q = Question.objects.create(quiz=quiz, text="Q")
        a = Answer.objects.create(question=q, text="A", is_correct=True)
        PlayerAnswer.objects.create(
            game_player=gp,
            question=q,
            selected_answer=a,
            is_correct=True,
            points_awarded=1000,
        )
        self.assertTrue(settle_quiz_player(gp))
        self.assertFalse(settle_quiz_player(gp))
        self.assertEqual(Outbox.objects.get().amount, 1)
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 5)

    def test_invalid_receipt(self):
        row = self.order()
        with (
            patch.object(self.bank, "lookup", return_value={"status": "applied"}),
            self.assertRaises(ValueError),
        ):
            worker.process(row.pk)
        self.assertFalse(ItemGrant.objects.exists())

    def test_atomic_reward(self):
        with (
            patch("apps.economy.queue.enqueue_reward", side_effect=ValueError),
            self.assertRaises(ValueError),
        ):
            self.reward()
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 0)
        self.assertFalse(RewardEvent.objects.exists())

    def test_wait_for_provisioning(self):
        identities = ExternalIdentity.objects.filter(user=self.user)
        identities.update(ready=False)
        with self.assertRaises(ValueError):
            self.order()
        row = self.reward().outbox
        with self.assertRaises(ValueError):
            worker.process(row.pk)
        self.assertFalse(self.bank.records)
        identities.update(ready=True)
        worker.audit(worker.process(row.pk))
        self.assertEqual(UserProfileEcomotor.objects.get().historical_xp_total, 5)

    def test_audit_detects_missing_receipt(self):
        row = worker.process(self.order().pk)
        self.bank.records.clear()
        with self.assertRaises(BankError):
            worker.audit(row)
        self.assertFalse(self.bank.records)

    def test_local_bank_disabled(self):
        from apps.bank.services import BankError as LocalError, credit_coins

        with self.assertRaises(LocalError):
            credit_coins(self.user, 1, source="demo", operation_key="blocked")
        self.assertFalse(Transaction.objects.exists())

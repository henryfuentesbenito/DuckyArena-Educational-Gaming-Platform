"""Regression tests for the V2.3 command hot path and shared Redis pool."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.core.cache import caches
from django.db import connection, connections
from django.test import TransactionTestCase, SimpleTestCase
from django.test.utils import CaptureQueriesContext

from config.p8_cache import P8RedisCache
from . import p8_engine as e, test_p8 as base
from .models import ArenaReceipt
from .p8_commands import execute, limit


@skipUnless(settings.SETTINGS_MODULE == "config.settings_p8_distributed",
            "Dedicated Redis laboratory only")
class CacheTests(SimpleTestCase):
    def test_shared_bounded_pool_and_atomic_counter(self):
        cache = caches[settings.P8_CACHE]
        self.assertIsInstance(cache, P8RedisCache)
        key = "test-p8-v23:" + uuid4().hex
        full = cache.make_and_validate_key(key)
        barrier = Barrier(8, timeout=10)

        def run(_):
            local_cache = caches[settings.P8_CACHE]
            barrier.wait()
            count = local_cache.count_window(key, 60)
            return count, local_cache._cache, local_cache._cache.get_client().connection_pool

        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(run, range(8)))
            self.assertEqual(sorted(row[0] for row in results), list(range(1, 9)))
            self.assertTrue(all(row[1] is cache._cache for row in results))
            redis = cache._cache.get_client()
            self.assertTrue(all(row[2] is redis.connection_pool for row in results))
            self.assertEqual(redis.connection_pool.max_connections, 12)
            self.assertEqual(cache.get(key), 8)
            self.assertGreater(redis.ttl(full), 0)
            self.assertLessEqual(redis.ttl(full), 60)
            redis.expire(full, 10)
            self.assertEqual(cache.count_window(key, 60), 9)
            self.assertGreater(redis.ttl(full), 0)
            self.assertLessEqual(redis.ttl(full), 10)
            redis.delete(full)
            self.assertEqual(cache.count_window(key, 60), 1)
            self.assertGreater(redis.ttl(full), 10)
        finally:
            cache.delete(key)

    def test_limiter_fails_closed(self):
        with patch.object(P8RedisCache, "count_window", side_effect=TimeoutError):
            with self.assertRaisesRegex(e.Rejected, "LIMIT_UNAVAILABLE"):
                limit(uuid4().hex, 60, 10)


class Receipts(TransactionTestCase):
    room = base.ArenaTests.room

    def setUp(self):
        base.seed(self)
        self.s = self.room()
        q = self.s.questions[0]
        self.payload = dict(action="answer", request_id=str(uuid4()), pin=self.s.pin,
                            round_id=q["id"], option=q["correct"])
        self.wrong = next(o["id"] for o in q["options"] if o["id"] != q["correct"])

    def test_rejected_command_does_not_reserve_key(self):
        with self.assertRaisesRegex(e.Rejected, "OPTION_INVALID"):
            execute(self.a, dict(self.payload, option="invalid"))
        self.assertFalse(ArenaReceipt.objects.exists())
        self.assertFalse(e.R.objects.exists())
        result = execute(self.a, self.payload)
        self.assertEqual(execute(self.a, self.payload), result)
        self.assertEqual(ArenaReceipt.objects.count(), 1)
        self.assertEqual(e.R.objects.count(), 1)
        self.assertEqual(self.s.participants.get(user=self.a).correct, 1)
        with self.assertRaisesRegex(e.Rejected, "KEY_CONFLICT"):
            execute(self.a, dict(self.payload, option=self.wrong))

    def test_failure_after_answer_rolls_back_everything(self):
        # SQLite also calls save during reservation. Fail only the final write.
        original = ArenaReceipt.save
        def fail_final(instance, *args, **kwargs):
            if kwargs.get("update_fields") == ["result"]:
                raise RuntimeError("test")
            return original(instance, *args, **kwargs)

        with patch.object(ArenaReceipt, "save", fail_final):
            with self.assertRaisesRegex(RuntimeError, "test"):
                execute(self.a, self.payload)
        self.assertFalse(ArenaReceipt.objects.exists())
        self.assertFalse(e.R.objects.exists())
        self.s.refresh_from_db()
        self.assertEqual(self.s.state, "OPEN")
        self.assertEqual(self.s.participants.get(user=self.a).correct, 0)
        self.assertIsInstance(execute(self.a, self.payload), dict)

    def test_new_postgres_receipt_is_single_insert(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL-specific hot path")
        with CaptureQueriesContext(connection) as captured:
            execute(self.a, self.payload)
        receipt_sql = [q["sql"] for q in captured if "quiz_games_arenareceipt" in q["sql"]]
        self.assertEqual(len(receipt_sql), 2)
        self.assertIn("ON CONFLICT", receipt_sql[0])
        self.assertIn("UPDATE", receipt_sql[1])

    def race(self, payloads):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL concurrency")
        barrier = Barrier(2, timeout=10)
        def run(payload):
            try:
                barrier.wait()
                return execute(self.a, payload)
            except e.Rejected as exc:
                return str(exc)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, payloads))

    def test_concurrent_replay(self):
        results = self.race([self.payload, self.payload])
        self.assertIsInstance(results[0], dict)
        self.assertEqual(results[0], results[1])
        self.assertEqual(ArenaReceipt.objects.count(), 1)
        self.assertEqual(e.R.objects.count(), 1)
        self.assertEqual(self.s.participants.get(user=self.a).correct, 1)

    def test_concurrent_conflicting_payload(self):
        results = self.race([self.payload, dict(self.payload, option=self.wrong)])
        self.assertEqual(results.count("KEY_CONFLICT"), 1)
        winner = next(x for x in results if isinstance(x, dict))
        self.assertEqual(ArenaReceipt.objects.get().result, winner)
        self.assertEqual(e.R.objects.count(), 1)

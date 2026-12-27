"""Explicit synthetic load test. Run through manage.py test quiz_games.p8_load."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter_ns
from unittest import skipUnless
from uuid import uuid4
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TransactionTestCase
from apps.integrations.services import initialize_player_ducky
from . import p8_engine as e
from .test_p8 import seed
from .p8_commands import dispatch
from .models import ArenaReceipt


@skipUnless(settings.SETTINGS_MODULE == "config.settings_p8_distributed", "Dedicated PostgreSQL/Redis lab only")
class Load(TransactionTestCase):
    def test_ten_rooms(self):
        seed(self)
        rooms = [e.create(self.host, "python", "easy", 5) for _ in range(10)]
        jobs = []
        for i in range(300):
            user = get_user_model().objects.create_user(username=f"bench-p8-{i}")
            initialize_player_ducky(user, "male")
            s = rooms[i % 10]
            e.join(user, s.pin)
            q = s.questions[0]
            jobs.append((user, dict(action="answer", request_id=str(uuid4()),
                                    round_id=q["id"], option=q["correct"], pin=s.pin)))

        def run(job):
            u, payload = job
            try:
                start = perf_counter_ns()
                dispatch(u, payload, "127.0.0.1")
                return (perf_counter_ns()-start)/1_000_000
            finally:
                connections.close_all()

        for s in rooms:
            e.host_command(self.host, s.pin, "start", 0)
        start = perf_counter_ns()
        with ThreadPoolExecutor(max_workers=30) as pool:
            times = sorted(pool.map(run, jobs))
        duration = (perf_counter_ns()-start)/1_000_000_000
        self.assertEqual(e.S.objects.filter(state="CLOSED").count(), 10)
        self.assertEqual(e.R.objects.filter(correct=True).count(), 300)
        self.assertEqual(e.P.objects.filter(correct=1).count(), 300)
        self.assertEqual(ArenaReceipt.objects.count(), 300)
        print(f"10x30, 30 threads, 300 answers, duration={duration:.3f}s "
              f"p95={times[284]:.2f}ms max={times[-1]:.2f}ms")
        self.assertLess(times[284], 500)

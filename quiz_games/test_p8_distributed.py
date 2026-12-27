"""Opt-in real network rehearsal. Only connects to a disposable Django test DB."""
import json
import socket
import subprocess
import sys
import time
from datetime import timedelta
from unittest import skipUnless
from uuid import uuid4

from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase, Client, override_settings
from django.utils import timezone
from . import test_p8 as base, p8_engine as e

CHILD = """
import sys
from django.conf import settings
settings.DATABASES['default']['NAME'] = sys.argv[1]
from daphne.cli import CommandLineInterface
CommandLineInterface().run(['-b','127.0.0.1','-p',sys.argv[2], 'config.asgi:application'])
"""


@skipUnless(settings.SETTINGS_MODULE == "config.settings_p8_distributed", "Requires P8 PostgreSQL + Redis lab")
class Distributed(TransactionTestCase):
    def launch(self):
        db = connection.settings_dict["NAME"]
        self.assertTrue(db.startswith("test_p8_lab_"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([sys.executable, "-c", CHILD, db, str(port)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop, proc)
        for _ in range(150):
            if proc.poll() is not None:
                self.fail("Daphne exited during startup")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    return proc, port
            except OSError:
                time.sleep(.1)
        self.fail("Daphne did not start")

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def test_websocket_survives_idle_period(self):
        from websockets.sync.client import connect

        base.seed(self)
        s = e.create(self.host, "python", "easy", 5)
        e.join(self.a, s.pin)

        self.client.force_login(self.a)
        host = Client()
        host.force_login(self.host)

        def open_ws(port, client):
            cookie = client.cookies["sessionid"].value
            return connect(
                f"ws://127.0.0.1:{port}/ws/quiz/p8/{s.pin}/",
                origin="http://127.0.0.1",
                proxy=None,
                additional_headers={"Cookie": "sessionid=" + cookie},
                open_timeout=6,
            )

        def read(ws):
            return json.loads(ws.recv(timeout=6))

        _, player_port = self.launch()
        _, host_port = self.launch()

        with open_ws(host_port, host) as h, open_ws(
            player_port, self.client
        ) as a:
            self.assertEqual(read(h)["data"]["state"], "LOBBY")
            self.assertEqual(read(a)["data"]["state"], "LOBBY")

            # Cross more than two Redis blocking receive cycles.
            time.sleep(12)

            # The original socket must still be usable.
            a.send(json.dumps(dict(action="request_state")))
            snapshot = read(a)

            self.assertEqual(snapshot["type"], "state_snapshot")
            self.assertEqual(snapshot["data"]["state"], "LOBBY")

            # Verify cross-process delivery without reconnecting.
            h.send(json.dumps(dict(
                action="start",
                request_id=str(uuid4()),
                revision=0,
            )))

            updated = read(a)

            self.assertEqual(updated["type"], "state_snapshot")
            self.assertEqual(updated["data"]["state"], "OPEN")
            self.assertNotIn("correct", updated["data"])

    def test_two_servers(self):
        import requests
        from websockets.sync.client import connect
        base.seed(self)
        s = e.create(self.host, "python", "easy", 5)
        e.join(self.a, s.pin)
        self.client.force_login(self.a)
        host = Client()
        host.force_login(self.host)
        def open_ws(port, client):
            cookie = client.cookies["sessionid"].value
            return connect(f"ws://127.0.0.1:{port}/ws/quiz/p8/{s.pin}/",
                           origin="http://127.0.0.1", proxy=None,
                           additional_headers={"Cookie": "sessionid="+cookie}, open_timeout=6)
        def read(ws):
            return json.loads(ws.recv(timeout=6))
        first, port = self.launch()
        _, second = self.launch()
        from websockets.exceptions import InvalidStatus
        stranger = Client()
        stranger.force_login(self.b)
        with self.assertRaises(InvalidStatus) as rejected:
            with open_ws(port, stranger):
                self.fail("Non-member accepted")
        self.assertEqual(rejected.exception.response.status_code, 403)
        with open_ws(second, host) as h, open_ws(port, self.client) as a:
            self.assertEqual(read(h)["data"]["state"], "LOBBY")
            self.assertEqual(read(a)["data"]["state"], "LOBBY")
            h.send(json.dumps(dict(action="start", request_id=str(uuid4()), revision=0)))
            state = read(a)["data"]
            self.assertEqual(state["state"], "OPEN")
            self.assertNotIn("correct", state)
            messages = [read(h), read(h)]
            public = next(m["data"] for m in messages if m["type"]=="state_snapshot")
            self.assertNotIn("options", public)
        self.stop(first)
        _, restarted = self.launch()
        with open_ws(restarted, self.client) as a:
            restored = read(a)["data"]
            self.assertEqual(restored["round_id"], state["round_id"])
            self.assertLess(restored["remaining_ms"], state["remaining_ms"])
            e.S.objects.filter(pk=s.pk).update(started=timezone.now()-timedelta(seconds=61))
            late = dict(action="answer", request_id=str(uuid4()), pin=s.pin,
                        round_id=state["round_id"], option=s.questions[0]["correct"])
            a.send(json.dumps(late))
            self.assertEqual(read(a)["type"], "error")
            late["request_id"] = str(uuid4())
            response = self.client.post("/arena/quiz/games/p8/command/", late, content_type="application/json")
            self.assertEqual(response.json()["error"], "DEADLINE")
            self.assertFalse(e.R.objects.exists())
            call_command("p8_worker")
            self.assertEqual(read(a)["data"]["state"], "CLOSED")
        # A sixth join for this user must hit the same minute bucket across both processes.
        if time.time() % 60 > 55:
            time.sleep(5)
        cookie = self.client.cookies["sessionid"].value
        csrf = "a"*32
        statuses = []
        for n in range(6):
            port = second if n % 2 else restarted
            response = requests.post(f"http://127.0.0.1:{port}/arena/quiz/games/p8/command/",
                cookies={"sessionid":cookie, "csrftoken":csrf}, headers={"X-CSRFToken":csrf},
                json=dict(action="join",pin=s.pin,request_id=str(uuid4())), timeout=5)
            statuses.append(response.status_code)
        self.assertEqual(statuses, [200]*5+[429])


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
@override_settings(P8_ENABLED=True)
class Races(TransactionTestCase):
    room = base.ArenaTests.room

    def setUp(self):
        base.seed(self)

    def race(self, fn):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        barrier = Barrier(2, timeout=10)
        def run(i):
            try:
                connections["default"].ensure_connection()
                barrier.wait()
                return fn(i)
            except e.Rejected as exc:
                return str(exc)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, [0, 1]))

    def test_guard(self):
        rooms = [self.room(False, False) for _ in range(2)]
        results = self.race(lambda i: e.join(self.a, rooms[i].pin))
        self.assertEqual(results.count("ACTIVE_PARTICIPATION"), 1)
        self.assertEqual(e.P.objects.filter(user=self.a, active=True).count(), 1)

    def test_consumption(self):
        from .test_p8_v2 import Recovery
        from apps.duckies.services import get_item_ownership
        v = Recovery.arm(self, self.a, "shop_option_inflator", "attack")
        s = self.room(start=False)
        target = e.join(self.b, s.pin)
        s = e.host_command(self.host, s.pin, "start", 0)
        results = self.race(lambda i: e.activate(self.a, s.pin, s.questions[0]["id"],
                                                 v.item.code, 3, target.pk, uuid4()))
        self.assertEqual(results.count("ALREADY_ACTIVATED"), 1)
        self.assertEqual(e.A.objects.count(), 1)
        self.assertEqual(get_item_ownership(self.a, v.item, v), 1)

    def test_settlement(self):
        from .test_p8_v2 import Fixture
        from apps.bank.models import Wallet
        from apps.users.models import UserProfileEcomotor
        p = Fixture.finish(self, self.room())
        self.assertEqual(self.race(lambda i: e.settle(p.pk)), [None, None])
        self.assertEqual(Wallet.objects.get(user=self.a).available_balance, 5)
        self.assertEqual(UserProfileEcomotor.objects.get(user=self.a).historical_xp_total, 25)

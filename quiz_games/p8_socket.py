import json
from importlib import import_module
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth import get_user
from django.http import HttpRequest
from .p8_commands import dispatch, limit
from .p8_engine import state, require


class ArenaSocket(AsyncWebsocketConsumer):
    @database_sync_to_async
    def resolve(self, command=None):
        request = HttpRequest()
        request.session = import_module(settings.SESSION_ENGINE).SessionStore(
            self.scope["session"].session_key
        )
        user = get_user(request)
        require(
            settings.P8_ENABLED
            and user.is_active
            and user.is_authenticated
            and user.pk == self.scope["user"].pk,
            "NOT_MEMBER",
        )
        if command is None:
            return state(user, self.pin)
        if command.get("action") == "request_state":
            limit(f"read:{user.pk}", 1, 10)
            return state(user, self.pin)
        require(
            command.get("action")
            in ("leave", "start", "advance", "cancel", "activate", "answer", "equip", "tick"),
            "UNKNOWN_COMMAND",
        )
        require(command.get("pin", self.pin) == self.pin, "INVALID_PIN")
        command["pin"] = self.pin
        return dispatch(user, command, (self.scope.get("client") or [""])[0])

    async def connect(self):
        self.pin = self.scope["url_route"]["kwargs"]["pin"]
        self.group = "p8." + self.pin
        if not settings.P8_ENABLED or not self.scope["user"].is_authenticated:
            return await self.close(code=4403)
        try:
            snapshot = await self.resolve()
        except (ValueError, ObjectDoesNotExist):
            return await self.close(code=4403)
        await self.channel_layer.group_add(self.group, self.channel_name)
        # Read again after subscription to close the join/snapshot race.
        try:
            snapshot = await self.resolve()
        except (ValueError, ObjectDoesNotExist):
            return await self.close(code=4403)
        await self.accept()
        await self.send(json.dumps(dict(type="state_snapshot", data=snapshot)))

    async def room_changed(self, event):
        try:
            snapshot = await self.resolve()
        except (ValueError, ObjectDoesNotExist):
            return await self.close(code=4403)
        await self.send(json.dumps(dict(type="state_snapshot", data=snapshot)))

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data or len(text_data.encode()) > 10000:
            return await self.close(code=4400)
        try:
            command = json.loads(text_data)
            require(isinstance(command, dict), "INVALID_COMMAND")
            data = await self.resolve(command)
            kind = (
                "state_snapshot" if command.get("action") == "request_state" else "ack"
            )
            await self.send(json.dumps(dict(type=kind, data=data)))
            if command.get("action") == "answer":
                # Early answers no longer invalidate everyone else's snapshot.
                # Deliver the author's private state immediately after the ack.
                await self.room_changed({})
        except (ValueError, ObjectDoesNotExist, TypeError, RecursionError):
            await self.send(json.dumps(dict(type="error", code="COMMAND_REJECTED")))

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)

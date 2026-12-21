from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'^ws/quiz/game/(?P<code>\w+)/$', consumers.GameRoomConsumer.as_asgi()),
]

from .p8_socket import ArenaSocket

websocket_urlpatterns.append(
    re_path(r'^ws/quiz/p8/(?P<pin>[0-9]{6})/$', ArenaSocket.as_asgi())
)

from django.conf import settings

if settings.P8_ENABLED:
    websocket_urlpatterns = websocket_urlpatterns[1:]

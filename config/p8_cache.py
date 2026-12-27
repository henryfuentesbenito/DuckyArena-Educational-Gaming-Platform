"""Process-local, bounded Redis connections for the dedicated P8 cache."""
import os
from threading import Lock

from django.core.cache.backends.redis import RedisCache, RedisCacheClient


class _SharedClient(RedisCacheClient):
    def __init__(self, servers, **options):
        super().__init__(servers, **options)
        self._pool_lock = Lock()

    def _get_connection_pool(self, write):
        # Django's default client is thread-local. Protect lazy pool creation
        # now that the client is shared among threads.
        with self._pool_lock:
            return super()._get_connection_pool(write)


_clients = {}
_clients_lock = Lock()


def _reset_after_fork():
    global _clients, _clients_lock
    _clients = {}
    _clients_lock = Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_after_fork)


class P8RedisCache(RedisCache):
    """Retain Django cache keys/serialization, share only the connection client."""

    @property
    def _cache(self):
        # P8 supplies only hashable, static connection options.
        key = (os.getpid(), tuple(self._servers), tuple(sorted(self._options.items())))
        with _clients_lock:
            if key not in _clients:
                _clients[key] = _SharedClient(self._servers, **self._options)
            return _clients[key]

    def count_window(self, key, seconds):
        key = self.make_and_validate_key(key)
        client = self._cache.get_client(key, write=True)
        # One round trip; preserve existing bucket and expiry. Redis executes
        # the complete script atomically, including expiry for a newly made key.
        return client.eval(
            """
            if redis.call('SET', KEYS[1], 1, 'NX', 'EX', ARGV[1]) then
                return 1
            end
            return redis.call('INCR', KEYS[1])
            """,
            1, key, seconds,
        )

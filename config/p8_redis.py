"""Dedicated cache alias keeps unrelated cache users isolated."""
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured


def configure(namespace, url):
    parsed = urlsplit(url)
    if parsed.scheme not in ("redis", "rediss") or not parsed.hostname:
        raise ImproperlyConfigured("Set P8_REDIS_URL for a dedicated Redis lab")
    namespace["CHANNEL_LAYERS"] = {"default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [{
                "address": url,
                "socket_timeout": 15,
                "socket_connect_timeout": 5,
            }],
            "prefix": "p8lab",
        },
    }}
    namespace["CACHES"] = {
        **namespace.get("CACHES", {"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}),
        "p8": {"BACKEND": "config.p8_cache.P8RedisCache",
               "LOCATION": url, "KEY_PREFIX": "p8lab",
               "OPTIONS": {"socket_timeout": 2, "socket_connect_timeout": 2,
                           "pool_class": "redis.BlockingConnectionPool",
                           "max_connections": 12, "timeout": 2}},
    }
    namespace["P8_CACHE"] = "p8"

"""Fail-closed deployment settings candidate; infrastructure validation belongs to P4/H4."""
import os
from django.core.exceptions import ImproperlyConfigured
from .settings import *
from .database_config import postgres_database

def required(name):
    value = os.environ.get(name, '').strip()
    if not value:
        raise ImproperlyConfigured(f'Missing required setting: {name}')
    return value

SECRET_KEY = required('DJANGO_SECRET_KEY')
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith('django-insecure'):
    raise ImproperlyConfigured('Production secret is too weak')
DEBUG = False
ALLOWED_HOSTS = [x.strip() for x in required('DJANGO_ALLOWED_HOSTS').split(',') if x.strip()]
if not ALLOWED_HOSTS or any('*' in h or h.startswith('.') or '/' in h or ' ' in h for h in ALLOWED_HOSTS):
    raise ImproperlyConfigured('Explicit production hosts required')
DATABASES = {'default': postgres_database()}
CHANNEL_LAYERS = {'default': {'BACKEND':'channels_redis.core.RedisChannelLayer', 'CONFIG':{'hosts':[required('REDIS_URL')]}}}
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
STATIC_ROOT = BASE_DIR / 'staticfiles'
REQUIRE_PLAYER_ONBOARDING = True

SECURE_HSTS_SECONDS = 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
# TLS termination/proxy trust must be configured explicitly at H4.

if P7_EXTERNAL:
    raise ImproperlyConfigured("P7 external-lab is disabled in production")

if P8_ENABLED:
    raise ImproperlyConfigured('P8 laboratory mode is not approved for production')

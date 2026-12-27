"""Dedicated HTTPS rehearsal settings. No inherited development database."""
import os
from django.core.exceptions import ImproperlyConfigured
from .settings_postgres import *

if not P7_EXTERNAL or not DATABASES["default"]["NAME"].startswith("p7_lab_"):
    raise ImproperlyConfigured("Use P7 external-lab with a dedicated p7_lab_ database")
DEBUG = False
SECRET_KEY = os.environ["P7_LAB_SECRET"]
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("Set a random P7_LAB_SECRET")
ALLOWED_HOSTS = [os.environ["P7_LAB_HOST"]]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

if P8_ENABLED:
    from .p8_redis import configure
    configure(globals(), os.getenv("P8_REDIS_URL", ""))

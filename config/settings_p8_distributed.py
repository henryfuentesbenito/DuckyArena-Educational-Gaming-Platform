"""Disposable PostgreSQL + Redis rehearsal with local rewards."""
import os
from django.core.exceptions import ImproperlyConfigured
from .settings_postgres import *
from .p8_redis import configure

if not P8_ENABLED or P7_EXTERNAL or not DATABASES["default"]["NAME"].startswith("p8_lab_"):
    raise ImproperlyConfigured("Requires P8_ENABLED=1 and p8_lab_ database, local economy")
REQUIRE_PLAYER_ONBOARDING = True
P8_CANDIDATES = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
configure(globals(), os.getenv("P8_REDIS_URL", ""))
# Pre-establish a moderate pool during normal database startup.
# This lab can run multiple processes, so keep the upper bound unchanged.
DATABASES["default"]["OPTIONS"]["pool"] = {
    "min_size": 16, "max_size": 36, "timeout": 6,
}

"""Explicit disposable SQLite lab. No use of the existing database."""

import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .settings import *

if not P8_ENABLED or P7_EXTERNAL:
    raise ImproperlyConfigured("P8 local lab requires P8_ENABLED=1 and local economy")
path = Path(os.environ.get("P8_SQLITE_PATH", "")).resolve()
if path.parent != (BASE_DIR / "evidence").resolve() or path.name != "p8_lab.sqlite3":
    raise ImproperlyConfigured("Use evidence/p8_lab.sqlite3 for the isolated lab")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": path,
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 5},
    }
}
REQUIRE_PLAYER_ONBOARDING = True
P8_CANDIDATES = True

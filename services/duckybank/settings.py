import os, json

env = os.environ
SECRET_KEY = env["BANK_KEY"]
CLIENTS = json.loads(env["BANK_CLIENTS"])
LOCAL = env.get("BANK_LOCAL") == "1"
ALLOWED_HOSTS = env.get("BANK_HOSTS", "127.0.0.1,localhost").split(",")
INSTALLED_APPS = ["bank"]
ROOT_URLCONF = "bank.api"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATABASES = {
    "default": dict(
        ENGINE="django.db.backends.postgresql",
        NAME="duckybank",
        USER="duckybank",
        PASSWORD=env["BANK_PASSWORD"],
        HOST=env.get("BANK_HOST", "127.0.0.1"),
        PORT=env.get("BANK_PORT", "5432"),
    )
}
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]

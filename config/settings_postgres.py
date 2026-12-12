"""Local PostgreSQL integration; not for public deployment."""
from .settings import *
from .database_config import postgres_database

DATABASES = {"default": postgres_database()}

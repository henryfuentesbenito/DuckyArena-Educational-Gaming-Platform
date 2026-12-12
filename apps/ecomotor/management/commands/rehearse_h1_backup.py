"""Offline SQLite backup and verified restore to a NEW file, never overwrite live data."""
import hashlib
import sqlite3
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings


def copy_verified(source, target):
    if not source.is_file() or target.exists() or source.resolve() == target.resolve():
        raise CommandError('Source must exist and destination must be new.')
    # Exclusive creation prevents accidental replacement.
    with target.open('xb'):
        pass
    try:
        with sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True) as src, sqlite3.connect(target) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise CommandError('Integrity check failed.')
            if dst.execute('PRAGMA foreign_key_check').fetchone():
                raise CommandError('Foreign key check failed.')
            if list(src.iterdump()) != list(dst.iterdump()):
                raise CommandError('Logical snapshot mismatch; stop all writers.')
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return hashlib.sha256(target.read_bytes()).hexdigest()


class Command(BaseCommand):
    help = 'Offline backup or restore rehearsal to a new SQLite file.'
    def add_arguments(self, parser):
        parser.add_argument('--source', required=True, type=Path)
        parser.add_argument('--destination', required=True, type=Path)
    def handle(self, *args, **opts):
        source, target = opts['source'], opts['destination']
        if target.resolve() == Path(settings.DATABASES['default']['NAME']).resolve():
            raise CommandError('Cannot overwrite configured database.')
        self.stdout.write('SHA256 '+copy_verified(source, target))

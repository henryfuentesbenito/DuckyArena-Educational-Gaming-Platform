"""Configuration checks and portable database smoke tests."""
import os
import subprocess
import sys
from io import StringIO
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from config.database_config import postgres_database
from apps.integrations.services import initialize_player_ducky
from apps.portal.onboarding import player_ready


class DatabaseConfigurationTests(SimpleTestCase):
    def test_missing_database_settings(self):
        with self.assertRaises(ImproperlyConfigured):
            postgres_database({})

    def test_postgres_options(self):
        env = dict(POSTGRES_DB='h1', POSTGRES_USER='h1', POSTGRES_PASSWORD='test', POSTGRES_HOST='localhost')
        db = postgres_database(env)
        self.assertEqual(db['ENGINE'], 'django.db.backends.postgresql')
        self.assertNotIn('transaction_mode', db['OPTIONS'])
        with self.assertRaises(ImproperlyConfigured):
            postgres_database(dict(env, POSTGRES_PORT='0'))

    def test_production_missing_secret_fails(self):
        env = dict(os.environ)
        env.pop('DJANGO_SECRET_KEY', None)
        result = subprocess.run([sys.executable, '-c', 'import config.settings_production'], env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Missing required setting: DJANGO_SECRET_KEY', result.stderr)


class PortableDatabaseSmokeTests(TestCase):
    def test_bootstrap_and_onboarding_replay(self):
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        user = get_user_model().objects.create_user(username='p4-portable')
        initialize_player_ducky(user, 'male')
        initialize_player_ducky(user, 'male')
        self.assertTrue(player_ready(user))

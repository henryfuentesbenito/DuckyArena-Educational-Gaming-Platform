"""Configuration checks and portable database smoke tests."""
import os
import subprocess
import sys
from dataclasses import replace
from io import StringIO
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from config.database_config import postgres_database
from apps.integrations.services import initialize_player_ducky, grant_xp_and_sync_outfit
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


    def test_official_xp_replay_preserves_original_response_and_current_state(self):
        from apps.duckies.models import Ducky
        from apps.users.models import UserProfileEcomotor
        from .models import CharacterStats, EvolutionEvent, PlayerStatPlan, STAT_ATTRIBUTES, XPEvent
        from .player_stat_plan import redistribute_points

        call_command("bootstrap_production_catalog", apply=True, stdout=StringIO())
        user = get_user_model().objects.create_user(username="p4-xp-snapshot")
        initialize_player_ducky(user, "male")
        profile = UserProfileEcomotor.objects.get(user=user)
        first = grant_xp_and_sync_outfit(user, 300, "p4-first-xp")
        self.assertEqual(first.stage_after_code, "GRECIA")
        self.assertEqual(first.available_points_after, 5)
        grant_xp_and_sync_outfit(user, 600, "p4-later-xp")
        allocation = dict.fromkeys(STAT_ATTRIBUTES, 0)
        allocation["atk"] = 5
        redistribute_points(profile, allocation)

        def state():
            return [list(model.objects.order_by("pk").values()) for model in (
                UserProfileEcomotor, CharacterStats, PlayerStatPlan, Ducky, XPEvent,
                EvolutionEvent,
            )]

        before = state()
        self.assertEqual(grant_xp_and_sync_outfit(user, 300, "p4-first-xp"),
                         replace(first, replayed=True))
        self.assertEqual(state(), before)
        self.assertEqual(CharacterStats.objects.get(profile=profile).available_points, 0)

    def test_generic_shop_slots_are_references_not_equippable_positions(self):
        from apps.duckies.models import EquipmentSlot, EquippedItem, EquipmentHistory, Item
        from apps.duckies.services import equip_item, grant_item

        call_command("bootstrap_production_catalog", apply=True, stdout=StringIO())
        user = get_user_model().objects.create_user(username="p4-shop-slot-reference")
        initialize_player_ducky(user, "male")
        grant_xp_and_sync_outfit(user, 1800, "p4-unlock-slots")
        codes = set(EquipmentSlot.objects.values_list("code", flat=True))
        self.assertEqual(codes, {
            "ATTACK", "DEFENSE", "ATTACK_1", "DEFENSE_1",
            "ATTACK_2", "DEFENSE_2", "ATTACK_3", "DEFENSE_3",
        })
        for item_code, generic, position in (
            ("shop_smoke_screen", "ATTACK", "ATTACK_1"),
            ("shop_firewall_shield", "DEFENSE", "DEFENSE_1"),
        ):
            item = Item.objects.get(code=item_code)
            self.assertEqual(item.slot.code, generic)
            level = item.levels.get(level=1)
            grant_item(user, item, 1, "p4-grant-" + generic, item_level=level)
            counts = (EquippedItem.objects.count(), EquipmentHistory.objects.count())
            with self.assertRaises(ValueError):
                equip_item(user, item, item_level=level, slot_code=generic)
            self.assertEqual((EquippedItem.objects.count(), EquipmentHistory.objects.count()), counts)
            equipped = equip_item(user, item, item_level=level, slot_code=position)
            self.assertEqual(equipped.slot.code, position)

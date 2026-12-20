"""Upgrade 0015 -> 0016 on a disposable DB, preserving historical records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from django.db import connections
from django.db.migrations.executor import MigrationExecutor


class XPSnapshotMigrationTests(TestCase):
    def test_legacy_xp_and_evolution_survive_upgrade(self):
        alias = "xp_snapshot_migration_test"
        with TemporaryDirectory() as directory:
            connections.databases[alias] = connections["default"].settings_dict.copy() | {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": str(Path(directory) / "upgrade.sqlite3"),
                "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 5},
                "USER": "", "PASSWORD": "", "HOST": "", "PORT": "",
            }
            db = connections[alias]
            try:
                def migrate(target):
                    executor = MigrationExecutor(db)
                    targets = [("ecomotor", target)] + executor.loader.graph.leaf_nodes("auth")
                    executor.migrate(targets)
                    return executor.loader.project_state(targets).apps

                old = migrate("0015_installed_production_catalog")
                user = old.get_model("auth", "User").objects.using(alias).create(username="old-xp")
                profile = old.get_model("users", "UserProfileEcomotor").objects.using(alias).create(
                    user_id=user.pk, historical_xp_total=17, current_level=2,
                    current_stage_code="legacy-stage-2",
                )
                stage = old.get_model("ecomotor", "EvolutionStage").objects.using(alias).create(
                    code="legacy-stage-2", ordinal=2, minimum_xp=17, name="Legacy stage",
                )
                event = old.get_model("ecomotor", "XPEvent").objects.using(alias).create(
                    profile_id=profile.pk, amount=17, xp_before=0, xp_after=17,
                    operation_key="legacy-grant",
                )
                evolution = old.get_model("ecomotor", "EvolutionEvent").objects.using(alias).create(
                    profile_id=profile.pk, stage_id=stage.pk, xp_event_id=event.pk,
                )
                new = migrate("0016_xpevent_result_snapshot")
                events = new.get_model("ecomotor", "XPEvent").objects.using(alias)
                recovered = events.get(pk=event.pk)
                self.assertEqual(events.count(), 1)
                self.assertIsNone(recovered.result_snapshot)
                self.assertEqual((recovered.profile_id, recovered.amount, recovered.xp_before,
                                  recovered.xp_after, recovered.operation_key, recovered.created_at),
                                 (profile.pk, 17, 0, 17, "legacy-grant", event.created_at))
                recovered_evolution = new.get_model("ecomotor", "EvolutionEvent").objects.using(alias).get(
                    pk=evolution.pk,
                )
                self.assertEqual((recovered_evolution.profile_id, recovered_evolution.stage_id,
                                  recovered_evolution.xp_event_id),
                                 (profile.pk, stage.pk, event.pk))
                self.assertEqual(new.get_model("users", "UserProfileEcomotor").objects.using(alias).get(
                    pk=profile.pk).historical_xp_total, 17)
            finally:
                db.close()
                del connections[alias]
                del connections.databases[alias]

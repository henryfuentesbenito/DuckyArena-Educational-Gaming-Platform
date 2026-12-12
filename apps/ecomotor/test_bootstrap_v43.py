from io import StringIO
from django.core.management import call_command, CommandError
from django.test import TestCase
from apps.ecomotor.models import InstalledProductionCatalog, EvolutionStage
from apps.duckies.models import EquipmentSlot
from apps.shop.models import ShopItem

class ProductionBootstrapTests(TestCase):
    def run_bootstrap(self, **kwargs):
        call_command('bootstrap_production_catalog', stdout=StringIO(), **kwargs)

    def test_check_empty_is_read_only(self):
        with self.assertRaises(CommandError):
            self.run_bootstrap(check=True)
        self.assertFalse(InstalledProductionCatalog.objects.exists())
        self.assertFalse(EvolutionStage.objects.exists())

    def test_apply_twice_and_check(self):
        self.run_bootstrap(apply=True)
        record = InstalledProductionCatalog.objects.get(key='H1')
        self.run_bootstrap(apply=True)
        self.run_bootstrap(check=True)
        self.assertEqual(InstalledProductionCatalog.objects.get(key='H1').installed_at, record.installed_at)
        self.assertEqual(EquipmentSlot.objects.filter(code__in=['ATTACK_1','ATTACK_2','ATTACK_3','DEFENSE_1','DEFENSE_2','DEFENSE_3']).count(),6)
        self.assertEqual(ShopItem.objects.count(),18)

    def test_incompatible_slot_rolls_back(self):
        EquipmentSlot.objects.create(code='ATTACK_1',name='Attack',is_main_piece=True)
        with self.assertRaises(CommandError):
            self.run_bootstrap(apply=True)
        self.assertFalse(EvolutionStage.objects.exists())
        self.assertFalse(InstalledProductionCatalog.objects.exists())

    def test_hash_conflict_is_not_overwritten(self):
        self.run_bootstrap(apply=True)
        InstalledProductionCatalog.objects.update(digest='0'*64)
        with self.assertRaises(CommandError):
            self.run_bootstrap(apply=True)
        self.assertEqual(InstalledProductionCatalog.objects.get().digest,'0'*64)

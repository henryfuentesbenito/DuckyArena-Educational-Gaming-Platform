"""Real independent connections; no mocked database locks."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from io import StringIO
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, connections, close_old_connections
from django.test import TransactionTestCase

from apps.bank.models import Wallet, Transaction
from apps.bank.services import credit_coins, InsufficientFunds
from apps.duckies.models import Ducky, Item, InventoryItem, ItemGrant
from apps.integrations.services import initialize_player_ducky
from apps.shop.models import ShopItem, Purchase
from apps.shop.services import purchase_item
from apps.users.models import UserProfileEcomotor
from .models import CharacterStats, PlayerStatPlan



@skipUnless(connection.vendor == "postgresql", "Real PostgreSQL concurrency; SQLite shared-memory test DB is not equivalent")
class ConcurrentCoreTests(TransactionTestCase):
    def setUp(self):
        call_command('bootstrap_production_catalog', apply=True, stdout=StringIO())
        self.user = get_user_model().objects.create_user(username='concurrent-h1')

    def race(self, operation):
        barrier = Barrier(2, timeout=15)
        pk = self.user.pk
        def worker(index):
            close_old_connections()
            try:
                user = get_user_model().objects.get(pk=pk)
                barrier.wait()
                return operation(user, index)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, i) for i in range(2)]
            return [future.result(timeout=30) for future in futures]

    def test_concurrent_onboarding(self):
        ids = self.race(lambda user, _: initialize_player_ducky(user, 'male').pk)
        self.assertEqual(ids[0], ids[1])
        for model in (UserProfileEcomotor, CharacterStats, PlayerStatPlan, Ducky, Wallet):
            self.assertEqual(model.objects.count(), 1)

    def prepare_purchase(self):
        initialize_player_ducky(self.user, 'male')
        item = Item.objects.create(code='race-hint', name='Race hint', category=Item.HINT, consumable=True, is_active=True)
        offer = ShopItem.objects.create(code='race-offer', name='Race offer', item=item, price_coins=10, included_quantity=1)
        credit_coins(self.user, 10, source='test', operation_key='race-credit')
        return offer.code

    def assert_single_purchase(self):
        self.assertEqual(Purchase.objects.count(), 1)
        self.assertEqual(ItemGrant.objects.count(), 1)
        self.assertEqual(InventoryItem.objects.get().quantity, 1)
        self.assertEqual(Wallet.objects.get(user=self.user).available_balance, 0)
        self.assertEqual(Transaction.objects.filter(amount=-10).count(), 1)

    def test_concurrent_same_purchase_key(self):
        sku = self.prepare_purchase()
        ids = self.race(lambda user, _: purchase_item(user, sku, operation_key='same-key').pk)
        self.assertEqual(ids[0], ids[1])
        self.assert_single_purchase()

    def test_concurrent_insufficient_balance(self):
        sku = self.prepare_purchase()
        def buy(user, index):
            try:
                purchase_item(user, sku, operation_key=f'order-{index}')
                return 'completed'
            except InsufficientFunds:
                return 'insufficient'
        self.assertCountEqual(self.race(buy), ['completed', 'insufficient'])
        self.assert_single_purchase()

    def test_concurrent_consume_replay(self):
        from apps.duckies.models import EquipmentSlot, EquippedItem, ItemLevel, ItemUsage
        from apps.duckies.services import grant_item, consume_item
        ducky = initialize_player_ducky(self.user, 'male')
        slot = EquipmentSlot.objects.get(code='ATTACK_1')
        item = Item.objects.create(code='race-attack', name='Race attack', category=Item.ATTACK,
                                   consumable=True, slot=slot)
        level = ItemLevel.objects.create(item=item, level=1)
        grant_item(self.user, item, 1, 'race-grant', item_level=level)
        inventory = InventoryItem.objects.get(ducky=ducky, item=item)
        # Fixture isolates consumption; equip eligibility is tested separately.
        EquippedItem.objects.create(ducky=ducky, slot=slot, inventory_item=inventory)
        ids = self.race(lambda user, _: consume_item(user, item, 1, 'race-use',
                        game_reference='race-game', item_level=level, server_accepted=True).pk)
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(ItemUsage.objects.count(), 1)
        self.assertFalse(InventoryItem.objects.filter(pk=inventory.pk).exists())
        self.assertFalse(EquippedItem.objects.filter(ducky=ducky).exists())


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL-specific freeze service test')
class PostgreSQLFreezeServiceTests(TransactionTestCase):
    def test_freeze_and_replay(self):
        from .test_target_catalog_persistence import synthetic_catalog
        from .target_catalog_freeze import freeze_target_catalog_version
        catalog = synthetic_catalog()
        first = freeze_target_catalog_version(catalog.pk, using='default')
        second = freeze_target_catalog_version(catalog.pk, using='default')
        self.assertEqual(first, second)
        catalog.refresh_from_db()
        self.assertEqual(catalog.frozen_at, first.frozen_at)

"""Read-only inventory; no automatic conversion of synthetic balances."""
import json
from django.core.management.base import BaseCommand
from django.db.models import Sum, Count
from apps.users.models import UserProfileEcomotor
from apps.ecomotor.models import EvolutionStage, Specialization, UserSpecializationProgress, XPEvent, SpecializationXPEvent, PlayerStatPlan
from apps.duckies.models import Ducky, InventoryItem
from apps.bank.models import Wallet, Transaction
from apps.ecomotor.official_catalog import CATALOG

class Command(BaseCommand):
    help = 'Inventory existing data before an explicitly approved migration.'
    def handle(self, *args, **options):
        models = [UserProfileEcomotor, UserSpecializationProgress, XPEvent, SpecializationXPEvent, PlayerStatPlan, Ducky, InventoryItem, Wallet, Transaction]
        result = {'counts': {m.__name__: m.objects.count() for m in models},
                  'historical_xp': UserProfileEcomotor.objects.aggregate(total=Sum('historical_xp_total'))['total'] or 0,
                  'domain_xp': UserSpecializationProgress.objects.aggregate(total=Sum('domain_xp_total'))['total'] or 0,
                  'wallet_balance': Wallet.objects.aggregate(total=Sum('available_balance'))['total'] or 0,
                  'ledger_amount': Transaction.objects.aggregate(total=Sum('amount'))['total'] or 0,
                  'stage_codes': list(EvolutionStage.objects.values_list('code', flat=True)),
                  'branch_codes': list(Specialization.objects.values_list('code', flat=True)),
                  'profile_stages': list(UserProfileEcomotor.objects.values('current_stage_code').annotate(count=Count('pk'))),
                  'stage_mapping_proposed': {f'team5-local-stage-{i}': r['code'] for i,r in enumerate(CATALOG['stages'],1)},
                  'branch_mapping_proposed': {'team5-local-gamer':'GAMER','team5-local-developer':'DEVELOPER','team5-local-ciber':'CIBER','team5-local-sistemas':'SISTEMAS','team5-local-data':'DATA_IA'}}
        self.stdout.write(json.dumps(result, ensure_ascii=False, indent=2))

"""Read-only explicit mapping and blockers; no synthetic economy import."""
import json
from django.core.management.base import BaseCommand
from apps.ecomotor.official_catalog import CATALOG
from apps.ecomotor.models import EvolutionStage, Specialization, PlayerStatPlan
from apps.users.models import UserProfileEcomotor
from apps.bank.models import Wallet, Transaction
from apps.duckies.models import Ducky

class Command(BaseCommand):
    help = 'Plan legacy catalog migration; never mutate player data.'
    def handle(self, *args, **opts):
        stages = {f'team5-local-stage-{i}': r['code'] for i,r in enumerate(CATALOG['stages'],1)}
        branches = {'team5-local-'+k:v for k,v in [('gamer','GAMER'),('developer','DEVELOPER'),('ciber','CIBER'),('sistemas','SISTEMAS'),('data','DATA_IA')]}
        blockers = []
        for model, mapping in [(EvolutionStage,stages),(Specialization,branches)]:
            codes = set(model.objects.values_list('code',flat=True))
            for old,new in mapping.items():
                if old in codes and new in codes:
                    blockers.append(f'Collision {model.__name__}: {old} / {new}')
            if codes - set(mapping) - set(mapping.values()):
                blockers.append(f'Unknown {model.__name__} codes')
        counts = {m.__name__:m.objects.count() for m in (UserProfileEcomotor,PlayerStatPlan,Ducky,Wallet,Transaction)}
        if any(counts.values()):
            blockers.append('Player provenance, stats, historical snapshots and economy require explicit reconciliation; no automatic import.')
        self.stdout.write(json.dumps({'stage_mapping':stages,'branch_mapping':branches,'counts':counts,'blockers':blockers,'status':'REVIEW_REQUIRED' if blockers else 'NO_PLAYER_DATA'},indent=2))

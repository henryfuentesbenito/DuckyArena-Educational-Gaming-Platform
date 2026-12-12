"""Offline, explicitly approved migration of compatible legacy catalog rows."""
from io import StringIO
from django.core.management.base import BaseCommand, CommandError
from django.core.management import call_command
from django.db import transaction
from django.conf import settings
from apps.ecomotor.official_catalog import CATALOG
from apps.ecomotor.models import (EvolutionStage, Specialization, PlayerStatPlan, StatAllocationEvent, RewardEvent, SpecializationSwitchEvent, UserSpecializationProgress)
from apps.users.models import UserProfileEcomotor
from apps.duckies.models import Item, EvolutionItem, SpecializationItem, Ducky
from apps.bank.models import Wallet, Transaction
from apps.ecomotor.stat_reconciliation import reconcile_stat_plan
from apps.duckies.services import validate_selected_outfit

class Command(BaseCommand):
    help = 'Offline migration on a disposable copy; dry run rolls back all writes.'
    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--dry-run', action='store_true')
        mode.add_argument('--apply', action='store_true')
        parser.add_argument('--approved-copy', action='store_true', help='Confirm offline backup and reviewed player provenance.')
    def handle(self, *args, **opts):
        if getattr(settings, 'TEAM5_LOCAL_ISOLATED', False):
            raise CommandError('Use normal settings on an offline copy.')
        if opts['apply'] and not opts['approved_copy']:
            raise CommandError('Apply requires --approved-copy after backup and review.')
        stages = {f'team5-local-stage-{i}': r for i,r in enumerate(CATALOG['stages'],1)}
        branches = {f'team5-local-{k}': next(r for r in CATALOG['specializations'] if r['code']==v) for k,v in [('gamer','GAMER'),('developer','DEVELOPER'),('ciber','CIBER'),('sistemas','SISTEMAS'),('data','DATA_IA')]}
        with transaction.atomic():
            legacy = EvolutionStage.objects.filter(code__in=stages).exists() or Specialization.objects.filter(code__in=branches).exists()
            if legacy:
                # Never silently reinterpret economic provenance or signed reward snapshots.
                if Transaction.objects.exists() or Wallet.objects.exclude(available_balance=0).exists() or RewardEvent.objects.exists() or SpecializationSwitchEvent.objects.exists():
                    raise CommandError('Economy or reward/switch snapshots require individual reconciliation; no changes made.')
                from apps.training.models import DailyCycle, DailyExerciseProgress, TrainingAttempt
                from quiz_games.models import GamePlayer
                for model in (DailyCycle, DailyExerciseProgress, TrainingAttempt, GamePlayer):
                    if model.objects.filter(xp_destination__in=branches).exists():
                        raise CommandError('Captured legacy reward destination requires reconciliation.')
                for mapping, model, link, field in ((stages,EvolutionStage,EvolutionItem,'stage'),(branches,Specialization,SpecializationItem,'specialization')):
                    for old,row in mapping.items():
                        obj = model.objects.filter(code=old).first()
                        if not obj: continue
                        if model.objects.filter(code=row['code']).exists():
                            raise CommandError('Catalog collision: '+old)
                        if model is EvolutionStage and (obj.ordinal != row['ordinal'] or obj.minimum_xp != row['minimum_xp']):
                            raise CommandError('Incompatible historical thresholds: '+old)
                        association = link.objects.filter(**{field:obj}).select_related('item').first()
                        if not association: raise CommandError('Missing outfit: '+old)
                        item = association.item
                        expected = f'team5_local_outfit_{obj.ordinal}' if model is EvolutionStage else f'outfit_{old}'
                        if item.code != expected or Item.objects.filter(code=row['outfit_code']).exists():
                            raise CommandError('Ambiguous outfit: '+old)
                        item.code = row['outfit_code']; item.name = 'Vestimenta '+row['name']; item.save(update_fields=['code','name'])
                        obj.code = row['code']; obj.name = row['name']; obj.save(update_fields=['code','name'])
                        if model is EvolutionStage:
                            UserProfileEcomotor.objects.filter(current_stage_code=old).update(current_stage_code=obj.code)
                            PlayerStatPlan.objects.filter(stage_code=old).update(stage_code=obj.code)
                            StatAllocationEvent.objects.filter(stage_code_at_allocation=old).update(stage_code_at_allocation=obj.code)
                        else:
                            UserProfileEcomotor.objects.filter(active_specialization_code=old).update(active_specialization_code=obj.code)
                            PlayerStatPlan.objects.filter(active_branch=old).update(active_branch=obj.code)
                for plan in PlayerStatPlan.objects.all():
                    allocations = {}
                    for key,value in plan.branch_allocations.items():
                        new = branches.get(key,{}).get('code',key)
                        if new in allocations: raise CommandError('Branch allocation collision')
                        allocations[new]=value
                    if allocations != plan.branch_allocations:
                        plan.branch_allocations=allocations; plan.save(update_fields=['branch_allocations'])
                for profile in UserProfileEcomotor.objects.select_related('user'):
                    xp=profile.historical_xp_total
                    stage=max((r for r in CATALOG['stages'] if r['minimum_xp']<=xp),key=lambda r:r['ordinal'])
                    if profile.current_stage_code != stage['code'] or profile.current_level != min(21,xp//100+1) or (profile.active_specialization_code and xp<2000):
                        raise CommandError('Incompatible progression: '+str(profile.pk))
                    if UserSpecializationProgress.objects.filter(profile=profile).exists():
                        raise CommandError('Legacy specialization rank reconciliation requires review.')
                    if reconcile_stat_plan(profile.pk,apply=True) not in ('CONSISTENT','ADOPTED'):
                        raise CommandError('Incompatible stats: '+str(profile.pk))
                    if not Ducky.objects.filter(user=profile.user).exists(): raise CommandError('Missing Ducky')
                    validate_selected_outfit(profile.user)
            call_command('bootstrap_production_catalog',apply=True,stdout=StringIO())
            if opts['dry_run']: transaction.set_rollback(True)
        self.stdout.write('DRY_RUN_ROLLED_BACK' if opts['dry_run'] else 'MIGRATION_APPLIED')

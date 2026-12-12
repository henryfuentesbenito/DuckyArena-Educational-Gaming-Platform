from django.core.management.base import BaseCommand
from apps.users.models import UserProfileEcomotor
from apps.ecomotor.stat_reconciliation import reconcile_stat_plan


class Command(BaseCommand):
    help = 'Audit official stat plans; optionally adopt exactly representable historical allocations.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        for pk in UserProfileEcomotor.objects.values_list('pk', flat=True).iterator():
            self.stdout.write(f'{pk}: {reconcile_stat_plan(pk, apply=options["apply"])}')

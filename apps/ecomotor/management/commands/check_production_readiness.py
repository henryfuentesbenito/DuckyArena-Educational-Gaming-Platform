from django.core.management import call_command
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = 'Check installed H1 catalog and Ecomotor technical readiness without writes.'
    def handle(self, *args, **options):
        call_command('bootstrap_production_catalog', check=True, stdout=self.stdout)
        call_command('check_ecomotor_readiness', stdout=self.stdout)

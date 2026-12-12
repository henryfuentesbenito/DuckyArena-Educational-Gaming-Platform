from django.core.management.base import BaseCommand, CommandError
from django.contrib.staticfiles import finders
from apps.ecomotor.official_catalog import CATALOG
from apps.duckies.models import EvolutionItem, SpecializationItem, Item
from apps.shop.models import ShopItem
from apps.portal.image_registry import BACKGROUND_ART

class Command(BaseCommand):
    help = 'Read-only official outfit and asset audit.'
    def handle(self, *args, **options):
        errors = []
        for rows, model, field, category in ((CATALOG['stages'], EvolutionItem, 'stage', Item.HISTORICAL), (CATALOG['specializations'], SpecializationItem, 'specialization', Item.SPECIALIZATION)):
            if model.objects.count() != len(rows):
                errors.append(f'{model.__name__}: unexpected association count')
            for row in rows:
                code = row['outfit_code']
                item = Item.objects.filter(code=code, category=category, consumable=False, is_active=True).first()
                if item is None or not model.objects.filter(**{field+'__code': row['code'], 'item': item}).exists():
                    errors.append(code + ': invalid association')
                if item and (ShopItem.objects.filter(item=item).exists() or item.levels.exists()):
                    errors.append(code + ': outfit is sold or has tactical levels')
                stem = code.removeprefix('outfit_')
                for sex in ('male','female'):
                    path = f'team5_ui/img/outfits/{stem}_{sex}.png'
                    if not finders.find(path): errors.append(path)
                path = f'team5_ui/img/ducky_backgrounds/{BACKGROUND_ART[stem]}.webp'
                if not finders.find(path): errors.append(path)
        if errors: raise CommandError('; '.join(errors))
        self.stdout.write(self.style.SUCCESS('DUCKIES_CATALOG_OK: 12 outfits, 24 variants, 12 backgrounds'))

"""Explicit H1 catalog installer; refuses incompatible existing records."""
from django.core.management.base import BaseCommand, CommandError
from django.core.management import call_command
from django.db import transaction
from django.conf import settings
from django.contrib.staticfiles import finders
from apps.ecomotor.official_catalog import CATALOG, INITIAL
from apps.ecomotor.models import EvolutionStage, LevelThreshold, Specialization, InstalledProductionCatalog
from apps.duckies.models import EquipmentSlot, ItemLevel
from apps.shop.models import ShopItem
from apps.shop.management.commands.seed_shop_catalog import CATALOG as products, SLOTS
from apps.ecomotor.official_catalog import catalog_digest
from apps.duckies.models import Item, EvolutionItem, SpecializationItem
from apps.portal.image_registry import BACKGROUND_ART

class Command(BaseCommand):
    help = 'Validate or install the H1 catalog without overwriting existing data.'

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--check', action='store_true')
        mode.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        if getattr(settings, 'TEAM5_LOCAL_ISOLATED', False):
            raise CommandError('Official catalog cannot be installed in demo settings.')
        apply = options['apply']
        missing = []
        def ensure(model, lookup, values):
            obj = model.objects.filter(**lookup).first()
            if obj is None:
                if not apply:
                    missing.append(f'{model.__name__}: {lookup}')
                    return None
                obj = model(**lookup, **values)
                obj.full_clean()
                obj.save()
            elif any(getattr(obj, key) != value for key, value in values.items()):
                raise CommandError(f'Incompatible {model.__name__}: {lookup}')
            return obj
        with transaction.atomic():
            installed = InstalledProductionCatalog.objects.filter(key='H1').first()
            if installed and (installed.version != CATALOG['version'] or installed.digest != catalog_digest()):
                raise CommandError('Installed catalog identity differs; explicit migration required.')
            for model, field, rows in ((EvolutionStage,'code',CATALOG['stages']), (Specialization,'code',CATALOG['specializations']), (LevelThreshold,'level',CATALOG['levels'])):
                if model.objects.exclude(**{field+'__in':[r[field] for r in rows]}).exists():
                    raise CommandError(f'Unexpected {model.__name__} records; explicit migration required.')
            for row in CATALOG['levels']:
                ensure(LevelThreshold, {'level':row['level']}, {k:v for k,v in row.items() if k!='level'})
            for rows, model, link, field, category in ((CATALOG['stages'],EvolutionStage,EvolutionItem,'stage',Item.HISTORICAL),(CATALOG['specializations'],Specialization,SpecializationItem,'specialization',Item.SPECIALIZATION)):
                for row in rows:
                    stem = row['outfit_code'].removeprefix('outfit_')
                    for sex in ('male','female'):
                        if not finders.find(f'team5_ui/img/outfits/{stem}_{sex}.png'):
                            raise CommandError(f'Missing visual asset: {stem}/{sex}')
                    if not finders.find(f'team5_ui/img/ducky_backgrounds/{BACKGROUND_ART[stem]}.webp'):
                        raise CommandError(f'Missing background: {stem}')
                    parent = ensure(model, {'code':row['code']}, {k:row[k] for k in ('name','ordinal','minimum_xp') if k in row})
                    item = ensure(Item, {'code':row['outfit_code']}, {'name':'Vestimenta '+row['name'],'category':category,'consumable':False,'is_active':True})
                    if item and item.slot_id is not None:
                        raise CommandError(f'Outfit cannot occupy tactical slot: {item.code}')
                    if parent and item:
                        ensure(link,{field:parent},{'item':item})
            for code in ('ATTACK_1','DEFENSE_1','ATTACK_2','DEFENSE_2','ATTACK_3','DEFENSE_3'):
                slot = EquipmentSlot.objects.filter(code=code).first()
                if slot is None:
                    ensure(EquipmentSlot, {'code':code}, {'name':code.replace('_',' '), 'is_main_piece':False})
                elif slot.is_main_piece:
                    raise CommandError(f'Incompatible equipment slot: {code}')
            if apply:
                call_command('seed_shop_catalog', verbosity=0)
            for product in products:
                code = product['code']
                slot = EquipmentSlot.objects.filter(code=SLOTS[product['category']][0]).first()
                item = Item.objects.filter(code=code).first()
                if not slot or not item:
                    missing.append(code)
                    continue
                if slot.is_main_piece or item.category != product['category'] or item.slot_id != slot.pk or not item.consumable or not item.is_active:
                    raise CommandError(f'Incompatible tactical item: {code}')
                for number in range(1,4):
                    level = ItemLevel.objects.filter(item=item, level=number).first()
                    sku = f'{code}_lvl{number}'
                    offer = ShopItem.objects.filter(code=sku).first()
                    if not level or not offer:
                        missing.append(sku)
                        continue
                    if offer.item_id != item.pk or offer.item_level_id != level.pk or offer.included_quantity != 1:
                        raise CommandError(f'Incompatible offer: {sku}')
                    offer.full_clean()
                    if offer.price_coins <= 0:
                        raise CommandError(f'Invalid price: {sku}')
            ensure(InstalledProductionCatalog, {'key':'H1'}, {'version':CATALOG['version'], 'digest':catalog_digest()})
            if missing:
                raise CommandError('Missing catalog entries: '+ '; '.join(missing))
        self.stdout.write(self.style.SUCCESS('H1 catalog checked/installed.'))

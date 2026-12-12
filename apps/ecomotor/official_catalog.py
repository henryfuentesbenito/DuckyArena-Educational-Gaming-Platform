"""Versioned H1 catalog, without database access on import."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2] / 'contracts'
CATALOG = json.loads((ROOT / 'catalog-v1.json').read_text(encoding='utf-8'))
INITIAL = json.loads((ROOT / 'initialization-v1.json').read_text(encoding='utf-8'))
STAGES = {row['code']: row for row in CATALOG['stages']}


def is_official_configuration(configuration):
    stage_codes = getattr(configuration, "ordered_stage_codes", None)
    return isinstance(stage_codes, (tuple, list)) and tuple(stage_codes) == tuple(STAGES)


def catalog_digest():
    import hashlib
    from apps.shop.management.commands.seed_shop_catalog import CATALOG as products, SLOTS
    payload = {'catalog': CATALOG, 'initialization': INITIAL, 'shop_defaults': products, 'shop_slots': SLOTS,
               'equipment_slots': ['ATTACK_1','DEFENSE_1','ATTACK_2','DEFENSE_2','ATTACK_3','DEFENSE_3']}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()

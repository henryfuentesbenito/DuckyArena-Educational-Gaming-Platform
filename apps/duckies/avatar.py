"""Read-only official avatar contract; legacy renderer remains compatible."""
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from apps.ecomotor.official_catalog import CATALOG

OUTFITS = {r['outfit_code']: r for r in CATALOG['stages'] + CATALOG['specializations']}

def official_outfit_image(item, sex):
    if item.code not in OUTFITS or item.category not in ('HISTORICAL', 'SPECIALIZATION'):
        return None
    if sex not in ('male', 'female'):
        raise ValueError('Invalid avatar sex')
    path = f"team5_ui/img/outfits/{item.code.removeprefix('outfit_')}_{sex}.png"
    if not finders.find(path):
        raise ValueError(f'Missing official avatar asset: {path}')
    return static(path)

def avatar_dto(ducky):
    if ducky is None:
        return None
    from apps.portal.image_registry import ducky_image
    return {'id': ducky.pk, 'name': ducky.user.get_username(), 'sex': ducky.sex,
            'outfit_code': ducky.selected_outfit.code if ducky.selected_outfit_id else None,
            'image_url': ducky_image(ducky)}

def avatar_for_user(user):
    from .selectors import get_ducky
    return avatar_dto(get_ducky(user))

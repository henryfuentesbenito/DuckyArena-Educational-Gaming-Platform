"""Read-only bridge to official Duckies DTO."""

def public_ducky(user):
    from apps.duckies.selectors import get_ducky
    from apps.duckies.avatar import avatar_dto
    ducky = get_ducky(user)
    if ducky is None:
        return {"exists": False, "image_url": None, "name": "Ducky no creado", "outfit": None}
    return {**avatar_dto(ducky), "exists": True, "name": "Mi Ducky", "outfit": ducky.selected_outfit.name if ducky.selected_outfit_id else None}

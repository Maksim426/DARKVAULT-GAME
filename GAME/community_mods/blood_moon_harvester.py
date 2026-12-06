# Global Community Mod: Blood Moon Harvester
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "blood_moon_harvester",
    "name": "Жнец Кровавой Луны",
    "name_en": "Blood Moon Harvester",
    "version": "1.0",
    "author": "NoirReaper",
    "scope": "global",
    "description": "Добавляет реликвию «Алая Чаша», пробивающие заряды, +1.2 к урону и шанс выпадения сердца за зачистку комнат.",
    "description_en": "Adds the 'Crimson Chalice' relic, piercing shots, +1.2 DMG, and a heart drop chance on room clears.",
}


def on_register(api):
    api.add_item({
        "id": "crimson_chalice",
        "name": "Алая Чаша",
        "name_en": "Crimson Chalice",
        "desc": "+1.6 Урон, пробивающие заряды, +1 Контейнер сердца",
        "desc_en": "+1.6 DMG, piercing shots, +1 Heart Container",
        "type": "passive",
        "dmg_add": 1.6,
        "hp_add": 2,
        "color": (235, 235, 235),
        "icon": "cup",
    })


def on_player_init(player, api):
    player.damage += 1.2
    player.has_piercing = True


def on_room_clear(player, room, api):
    if api.rand() < 0.34:
        room.spawn_pickup(room.center_x + 26, room.center_y - 22, "heart")

# Global Community Mod: Frost Mirror Aegis
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "frost_mirror_aegis",
    "name": "Эгида Ледяного Зеркала",
    "name_en": "Frost Mirror Aegis",
    "version": "1.0",
    "author": "VaultGlass",
    "scope": "global",
    "description": "Добавляет реликвию «Осколок Зеркала», щит душ, увеличенную дальность выстрела и шанс выпадения сердца души.",
    "description_en": "Adds the 'Mirror Shard' relic, extra soul shield, extended shot range, and a soul heart drop chance.",
}


def on_register(api):
    api.add_item({
        "id": "mirror_shard",
        "name": "Осколок Зеркала",
        "name_en": "Mirror Shard",
        "desc": "+2 Сердца души, +70 Дальность, отскок заряд",
        "desc_en": "+2 Soul Hearts, +70 Range, bouncing shots",
        "type": "passive",
        "soul_add": 4,
        "range_add": 70,
        "color": (250, 250, 250),
        "icon": "diamond",
    })


def on_player_init(player, api):
    player.soul_hp += 2
    player.shot_range = float(getattr(player, "shot_range", 320.0)) + 55.0


def on_room_clear(player, room, api):
    if api.rand() < 0.22:
        room.spawn_pickup(room.center_x - 32, room.center_y - 18, "soul_heart")

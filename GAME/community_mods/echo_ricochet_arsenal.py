# Global Community Mod: Echo Ricochet Arsenal
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "echo_ricochet_arsenal",
    "name": "Арсенал Эхо-Рикошета",
    "name_en": "Echo Ricochet Arsenal",
    "version": "1.1",
    "author": "VaultTinker",
    "scope": "global",
    "description": "Добавляет реликвию «Призма Эха», двойной залп, отскок зарядов от стен и спектральный полёт сквозь камни.",
    "description_en": "Adds the 'Echo Prism' relic, twin shots, wall-bouncing shots, and spectral shots through rocks.",
}


def on_register(api):
    api.add_item({
        "id": "echo_prism",
        "name": "Призма Эха",
        "name_en": "Echo Prism",
        "desc": "+1.1 Урон, +1.2 Скорость зарядов, +60 Дальность",
        "desc_en": "+1.1 DMG, +1.2 shot Speed, +60 Range",
        "type": "passive",
        "dmg_add": 1.1,
        "shot_speed_add": 1.2,
        "range_add": 60,
        "color": (240, 240, 240),
        "icon": "prism",
    })


def on_player_init(player, api):
    player.has_bouncing = True
    player.has_spectral = True
    player.multi_shot = max(2, int(getattr(player, "multi_shot", 1)))
    player.shot_speed += 1.0

export const KNOWN_MOD_HOOKS = [
  "on_register",
  "on_player_init",
  "on_run_start",
  "on_room_enter",
  "on_room_clear",
  "on_new_floor",
  "on_update",
];

export const DEFAULT_MODS = [
  {
    filename: "quick_boost_example.py",
    title: "Quick Boost Example",
    desc: "Даёт +1.0 Урон, +5 монет и лечит 1 сердце при входе в новые комнаты.",
    enabled: true,
    builtIn: true,
    code: `# Mod Example: Run Boost & Room Blessing
MOD_NAME = "Quick Boost Example"
MOD_AUTHOR = "DarkVault"
MOD_VERSION = "1.0"
MOD_DESC = "Grants +1.0 DMG, +5 coins & heals 1 red HP on new rooms (enable to test)."


def on_register(api):
    api.log("Registered Quick Boost Example")


def on_run_start(api, game, player):
    player.damage += 1.0
    player.coins += 5


def on_room_enter(api, game, room, player):
    if player.hp < player.max_hp:
        player.hp = min(player.max_hp, player.hp + 1)
`,
  },
  {
    filename: "custom_relic_example.py",
    title: "Abyssal Tinker Pack",
    desc: "Добавляет артефакт «Ядро Призмы» (prism_core) и героя «Кузнец Теней» (shade_smith).",
    enabled: true,
    builtIn: true,
    code: `# Mod Example: Custom Hero & Relic (see heroes.py & items.py)
MOD_NAME = "Abyssal Tinker Pack"
MOD_AUTHOR = "DarkVault"
MOD_VERSION = "1.0"
MOD_DESC = "Adds a custom artifact 'prism_core' and custom hero 'shade_smith'."


def on_register(api):
    api.add_item({
        "id": "prism_core",
        "name": "Ядро Призмы",
        "name_en": "Prism Core",
        "desc": "+1.8 Урон, +0.4 Скорость, +1 Орбиталь",
        "desc_en": "+1.8 DMG, +0.4 SPD, +1 Orbital",
        "type": "passive",
        "dmg_add": 1.8,
        "speed_add": 0.4,
        "orbitals_add": 1,
        "color": (240, 240, 240),
        "icon": "prism",
    })
    api.add_hero({
        "id": "shade_smith",
        "name": "Кузнец Теней",
        "name_en": "Shade Smith",
        "title": "Мастер модов",
        "desc": "Пользовательский герой из мода: +10 монет, +2 бомбы и старт с Prism Core.",
        "hp": 6,
        "max_hp": 6,
        "soul_hp": 2,
        "black_hp": 0,
        "speed": 4.4,
        "damage": 4.2,
        "fire_delay": 16,
        "shot_speed": 8.0,
        "shot_range": 430,
        "luck": 1,
        "coins": 10,
        "bombs": 2,
        "keys": 2,
        "starting_active": "wooden_nickel",
        "starting_passive": ["prism_core"],
        "has_flight": False,
        "has_piercing": False,
    })


def on_run_start(api, game, player):
    if player.hero_id == "shade_smith" and "prism_core" not in getattr(player, "collected_ids", ()):
        player.orbitals += 1
`,
  },
  {
    filename: "abyss_vortex_pack.py",
    title: "Пак Гравитационной Бездны",
    desc: "Добавляет гравитационную реликвию, стягивающую врагов, и ускоряет откат рывка и прыжка.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Abyss Vortex Pack
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "abyss_vortex_pack",
    "name": "Пак Гравитационной Бездны",
    "name_en": "Abyss Vortex Pack",
    "version": "1.2",
    "author": "DarkVault Global",
    "scope": "global",
    "description": "Добавляет гравитационную реликвию, стягивающую врагов, и ускоряет откат рывка и прыжка.",
    "description_en": "Adds a gravity singularity relic that pulls foes inward plus faster dash/jump cooldowns.",
}


def on_player_init(player, api):
    player.speed = min(6.2, player.speed + 0.3)
    player.dash_cd_max = max(36, int(getattr(player, "dash_cd_max", 82) * 0.85))
    player.jump_max_cd = max(40, int(getattr(player, "jump_max_cd", 120) * 0.85))
    if not getattr(player, "has_vortex", False):
        player.has_vortex = True


def on_room_clear(player, room, api):
    if api.rand() < 0.35:
        room.spawn_pickup(room.center_x, room.center_y + 34, "coin")
`,
  },
  {
    filename: "coop_sync_blessings.py",
    title: "Узы Двойной Тени",
    desc: "Дарует +1 Сердце души при спуске на новый ярус и цепную дугу зарядов для обоих спутников.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Co-op Sync Blessings
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "coop_sync_blessings",
    "name": "Узы Двойной Тени",
    "name_en": "Twin Shade Blessings",
    "version": "1.1",
    "author": "ChronoSmith",
    "scope": "global",
    "description": "Дарует +1 Сердце души при спуске на новый ярус и цепную дугу зарядов для обоих спутников.",
    "description_en": "Grants +1 Soul Heart on each new floor and unlocks Chain-Arc shots for solo & co-op runs.",
}


def on_player_init(player, api):
    player.has_chain_arc = True
    player.soul_hp += 2


def on_new_floor(player, floor_num, api):
    player.soul_hp += 2
    api.log(f"Twin Shade: Floor {floor_num} +1 Soul Heart")
`,
  },
  {
    filename: "stealth_phantom_challenge.py",
    title: "Испытание Фантома",
    desc: "Усиливает урон засад из невидимости [V] и снижает её перезарядку ценой уменьшения стартового здоровья.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Stealth Phantom Challenge
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "stealth_phantom_challenge",
    "name": "Испытание Фантома",
    "name_en": "Stealth Phantom Challenge",
    "version": "1.0",
    "author": "NightArchivist",
    "scope": "global",
    "description": "Усиливает урон засад из невидимости [V] и снижает её перезарядку ценой уменьшения стартового здоровья.",
    "description_en": "Amplifies [V] invisibility ambush crits and cooldown at the cost of -1 starting Red Heart.",
}


def on_player_init(player, api):
    if player.max_red_hp > 2:
        player.max_red_hp -= 2
        player.red_hp = min(player.red_hp, player.max_red_hp)
    player.damage += 0.8
    player.invis_cd_max = max(120, int(getattr(player, "invis_cd_max", 300) * 0.65))
    player.ambush_mult = max(2.4, float(getattr(player, "ambush_mult", 2.0)) + 0.4)
`,
  },
  {
    filename: "lantern_warden_pact.py",
    title: "Пакт Хранителя Фонаря",
    desc: "Расширяет конус света фонаря, добавляет реликвию «Сердце Фонаря» и подпитывает пламя при зачистке комнат.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Lantern Warden Pact
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "lantern_warden_pact",
    "name": "Пакт Хранителя Фонаря",
    "name_en": "Lantern Warden Pact",
    "version": "1.2",
    "author": "DarkVault Global",
    "scope": "global",
    "description": "Расширяет конус света фонаря, добавляет реликвию «Сердце Фонаря» и подпитывает пламя при зачистке комнат.",
    "description_en": "Expands the lantern cone, adds the 'Lantern Heart' relic, and restores lantern fuel on room clears.",
}


def on_register(api):
    api.add_item({
        "id": "lantern_heart",
        "name": "Сердце Фонаря",
        "name_en": "Lantern Heart",
        "desc": "+0.9 Урон, +1 Сердце души, усиленный свет фонаря",
        "desc_en": "+0.9 DMG, +1 Soul Heart, wider lantern cone",
        "type": "passive",
        "dmg_add": 0.9,
        "soul_add": 2,
        "range_add": 40,
        "color": (246, 246, 246),
        "icon": "halo",
    })


def on_player_init(player, api):
    player.lantern_bonus = max(float(getattr(player, "lantern_bonus", 1.0)), 1.32)
    player.lantern_fuel = 1.0
    player.soul_hp += 2


def on_room_clear(player, room, api):
    fuel = float(getattr(player, "lantern_fuel", 1.0))
    player.lantern_fuel = min(1.0, fuel + 0.16)
    if api.rand() < 0.25:
        room.spawn_pickup(room.center_x - 28, room.center_y + 24, "coin")
`,
  },
  {
    filename: "echo_ricochet_arsenal.py",
    title: "Арсенал Эхо-Рикошета",
    desc: "Добавляет реликвию «Призма Эха», двойной залп, отскок зарядов от стен и спектральный полёт сквозь камни.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Echo Ricochet Arsenal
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
        "desc_en": "+1.1 DMG, +1.2 Shot Speed, +60 Range",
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
`,
  },
  {
    filename: "iron_bastion_protocol.py",
    title: "Протокол Железного Бастиона",
    desc: "Добавляет бронепластину Бастиона и обновляемый щит комнаты с орбитальной защитой.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Iron Bastion Protocol
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "iron_bastion_protocol",
    "name": "Протокол Железного Бастиона",
    "name_en": "Iron Bastion Protocol",
    "version": "1.2",
    "author": "IronForge",
    "scope": "global",
    "description": "Добавляет бронепластину Бастиона и обновляемый щит комнаты с орбитальной защитой.",
    "description_en": "Adds the Bastion Plate relic granting protective orbitals and a refreshing chamber shield.",
}


def on_register(api):
    api.add_item({
        "id": "bastion_plate",
        "name": "Броня Бастиона",
        "name_en": "Bastion Plate",
        "desc": "+1 Сердце, +1 Орбиталь, +0.8 Урон",
        "desc_en": "+1 Heart Container, +1 Orbital, +0.8 DMG",
        "type": "passive",
        "max_hp_add": 2,
        "hp_add": 2,
        "orbitals_add": 1,
        "dmg_add": 0.8,
        "color": (222, 222, 222),
        "icon": "shield",
    })


def on_player_init(player, api):
    player.holy_mantle = True
    player.mantle_broken_room = False
    if int(getattr(player, "orbitals", 0)) < 1:
        player.orbitals = 1


def on_room_enter(api, game, room, player):
    if getattr(room, "room_type", "") == "boss" or (
        getattr(room, "floor_level", 1) >= 2 and api.rand() < 0.35
    ):
        player.holy_mantle = True
        player.mantle_broken_room = False
`,
  },
  {
    filename: "void_blink_relic.py",
    title: "Реликвия Шага Пустоты",
    desc: "Добавляет реликвию «Ядро Скачка», ускоряет рывок и прыжок с ударным импульсом, дарует уклонение и Чёрное сердце за ярус.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Void Blink Relic
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "void_blink_relic",
    "name": "Реликвия Шага Пустоты",
    "name_en": "Void Blink Relic",
    "version": "1.1",
    "author": "RiftWalker",
    "scope": "global",
    "description": "Добавляет реликвию «Ядро Скачка», ускоряет рывок и прыжок с ударным импульсом, дарует уклонение и Чёрное сердце за ярус.",
    "description_en": "Adds 'Blink Core' relic, slashes dash/jump cooldowns, unlocks dash-strike, dodge chance & Black Heart per floor.",
}


def on_register(api):
    api.add_item({
        "id": "void_step_core",
        "name": "Ядро Скачка",
        "name_en": "Void Step Core",
        "desc": "+0.55 Скорость, быстрый рывок и +1 Чёрное сердце",
        "desc_en": "+0.55 SPD, faster dash & +1 Black Heart",
        "type": "passive",
        "speed_add": 0.55,
        "black_add": 2,
        "dmg_add": 0.6,
        "color": (196, 196, 196),
        "icon": "cloak",
    })


def on_player_init(player, api):
    player.speed = min(6.6, player.speed + 0.35)
    player.dash_max_cd = max(32.0, float(getattr(player, "dash_max_cd", 95.0)) * 0.65)
    player.jump_max_cd = max(44.0, float(getattr(player, "jump_max_cd", 120.0)) * 0.72)
    player.has_dash_strike = True
    player.dodge_chance = min(0.45, float(getattr(player, "dodge_chance", 0.0)) + 0.15)


def on_new_floor(player, floor_num, api):
    player.black_hp += 2
    api.log(f"Void Blink: Floor {floor_num} granted +1 Black Heart")
`,
  },
  {
    filename: "alchemist_loot_forge.py",
    title: "Кузница Алхимика",
    desc: "Добавляет реликвию «Тигель Алхимика», повышает удачу и превращает зачищенные комнаты в источник монет, ключей, бомб и сердец.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Alchemist Loot Forge
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "alchemist_loot_forge",
    "name": "Кузница Алхимика",
    "name_en": "Alchemist Loot Forge",
    "version": "1.2",
    "author": "GoldAlchemist",
    "scope": "global",
    "description": "Добавляет реликвию «Тигель Алхимика», повышает удачу и превращает зачищенные комнаты в источник монет, ключей, бомб и сердец.",
    "description_en": "Adds 'Alchemist Crucible' relic, boosts luck, and transmutes cleared rooms into coins, keys, bombs, and hearts.",
}


def on_register(api):
    api.add_item({
        "id": "alchemist_crucible",
        "name": "Тигель Алхимика",
        "name_en": "Alchemist Crucible",
        "desc": "+3 Удача, +5 Монет, +2 Ключа, +2 Бомбы",
        "desc_en": "+3 Luck, +5 Coins, +2 Keys, +2 Bombs",
        "type": "passive",
        "luck_add": 3,
        "coins_add": 5,
        "keys_add": 2,
        "bombs_add": 2,
        "color": (238, 238, 238),
        "icon": "gem",
    })


def on_player_init(player, api):
    player.luck += 2
    player.coins += 5
    player.bombs += 2
    player.keys += 2


def on_room_clear(player, room, api):
    roll = api.rand()
    if roll < 0.35:
        room.spawn_pickup(room.center_x + 26, room.center_y + 20, "coin")
    elif roll < 0.52:
        room.spawn_pickup(room.center_x + 26, room.center_y + 20, "key")
    elif roll < 0.68:
        room.spawn_pickup(room.center_x + 26, room.center_y + 20, "bomb")
    elif roll < 0.80:
        room.spawn_pickup(room.center_x + 26, room.center_y + 20, "heart")


def on_new_floor(player, floor_num, api):
    player.coins += 3
    api.log(f"Alchemist Forge: Floor {floor_num} +3 coins")
`,
  },
  {
    filename: "eclipse_resonance_overdrive.py",
    title: "Перегрузка Затмения",
    desc: "Добавляет реликвию «Призма Затмения», ускоряет набор Резонанса Фонаря и даёт всплеск урона при входе к боссу.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Eclipse Resonance Overdrive
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "eclipse_resonance_overdrive",
    "name": "Перегрузка Затмения",
    "name_en": "Eclipse Resonance Overdrive",
    "version": "1.0",
    "author": "DarkVault Global",
    "scope": "global",
    "description": "Добавляет реликвию «Призма Затмения», ускоряет набор Резонанса Фонаря и даёт всплеск урона при входе к боссу.",
    "description_en": "Adds the 'Eclipse Prism' relic, accelerates Lantern Resonance charging, and boosts damage on boss room entry.",
}


def on_register(api):
    api.add_item({
        "id": "eclipse_prism",
        "name": "Призма Затмения",
        "name_en": "Eclipse Prism",
        "desc": "+1.2 Урон, +0.25 Скорость, ускоренный заряд Резонанса",
        "desc_en": "+1.2 DMG, +0.25 Speed, faster Resonance charge",
        "type": "passive",
        "dmg_add": 1.2,
        "speed_add": 0.25,
        "range_add": 45,
        "color": (244, 244, 244),
        "icon": "star",
    })


def on_player_init(player, api):
    player.resonance_gain_mult = max(float(getattr(player, "resonance_gain_mult", 1.0)), 1.45)
    player.damage += 0.45


def on_room_enter(player, room, api):
    if getattr(room, "room_type", "") == "boss" and not getattr(room, "cleared", False):
        player.lantern_fuel = min(1.0, float(getattr(player, "lantern_fuel", 1.0)) + 0.35)
        player.speed = min(7.2, player.speed + 0.15)
        api.log("Eclipse Overdrive: boss surge active")
`,
  },
  {
    filename: "clockwork_familiar_guild.py",
    title: "Гильдия Часовых Стражей",
    desc: "Добавляет реликвию «Латунный Маятник», дарует орбитальных стражей, ускоряет стрельбу и выдаёт ключ на каждом ярусе.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Clockwork Familiar Guild
# Automatically available to every DarkVault player in the global library.

MOD_META = {
    "id": "clockwork_familiar_guild",
    "name": "Гильдия Часовых Стражей",
    "name_en": "Clockwork Familiar Guild",
    "version": "1.0",
    "author": "Gearwright",
    "scope": "global",
    "description": "Добавляет реликвию «Латунный Маятник», дарует орбитальных стражей, ускоряет стрельбу и выдаёт ключ на каждом ярусе.",
    "description_en": "Adds the 'Brass Pendulum' relic, grants orbital guardians, boosts fire rate, and supplies +1 key per floor.",
}


def on_register(api):
    api.add_item({
        "id": "brass_pendulum",
        "name": "Латунный Маятник",
        "name_en": "Brass Pendulum",
        "desc": "+Скорострельность, +1 Орбиталь, +1 Ключ",
        "desc_en": "+Fire Rate, +1 Orbital, +1 Key",
        "type": "passive",
        "keys_add": 1,
        "dmg_add": 0.4,
        "color": (218, 218, 218),
        "icon": "gear",
    })


def on_player_init(player, api):
    player.orbitals = int(getattr(player, "orbitals", 0)) + 1
    player.fire_delay = max(5.0, float(getattr(player, "fire_delay", 14.0)) - 1.5)
    player.keys = int(getattr(player, "keys", 0)) + 1


def on_new_floor(player, floor_num, api):
    player.keys = int(getattr(player, "keys", 0)) + 1
    api.log(f"Clockwork Guild: Floor {floor_num} +1 key")
`,
  },
  {
    filename: "blood_moon_harvester.py",
    title: "Жнец Кровавой Луны",
    desc: "Добавляет реликвию «Алая Чаша», пробивающие заряды, +1.2 к урону и шанс выпадения сердца за зачистку комнат.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Blood Moon Harvester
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
`,
  },
  {
    filename: "frost_mirror_aegis.py",
    title: "Эгида Ледяного Зеркала",
    desc: "Добавляет реликвию «Осколок Зеркала», щит душ, увеличенную дальность выстрела и шанс выпадения сердца души.",
    enabled: true,
    builtIn: true,
    code: `# Global Community Mod: Frost Mirror Aegis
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
        "desc": "+2 Сердца души, +70 Дальность, отскок зарядов",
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
`,
  },
];

export const CODE_SNIPPETS = {
  item: `
def on_register(api):
    api.add_item({
        "id": "custom_orb",
        "name": "Сфера Тени",
        "name_en": "Shadow Orb",
        "desc": "+1.5 Урон",
        "desc_en": "+1.5 DMG",
        "type": "passive",
        "color": (235, 235, 235),
        "icon": "prism",
    })
`,
  hero: `
def on_register(api):
    api.add_hero({
        "id": "custom_walker",
        "name": "Странник Бездны",
        "name_en": "Abyss Walker",
        "title": "Новый герой",
        "desc": "Пользовательский герой с повышенной скоростью.",
        "hp": 6,
        "max_hp": 6,
        "soul_hp": 2,
        "speed": 4.6,
        "damage": 3.8,
    })
`,
  hook: `
def on_room_clear(player, room, api):
    if api.rand() < 0.25:
        room.spawn_pickup(room.center_x, room.center_y, "coin")
`,
};

export function sanitizeModFilename(rawName, existingFilenames = []) {
  const raw = String(rawName || "").trim().toLowerCase();
  let ext = ".dv";
  if (raw.endsWith(".dvmod")) ext = ".dvmod";
  else if (raw.endsWith(".py")) ext = ".py";
  else if (raw.endsWith(".dv")) ext = ".dv";

  const cleaned = raw
    .replace(/\.(dv|dvmod|py)$/i, "")
    .replace(/[^a-z0-9_-]+/g, "_")
    .replace(/^_+|_+$/g, "");
  const base = cleaned || "custom_mod";
  let candidate = `${base}${ext}`;
  const taken = new Set(existingFilenames.map((f) => String(f).toLowerCase()));
  if (!taken.has(candidate.toLowerCase())) {
    return candidate;
  }
  let idx = 2;
  while (taken.has(`${base}_${idx}${ext}`.toLowerCase())) {
    idx += 1;
  }
  return `${base}_${idx}${ext}`;
}

export function parseModMetadata(code, fallbackFilename = "custom_mod.dv") {
  const src = String(code || "");
  const nameMatch =
    src.match(/MOD_NAME\s*=\s*["']([^"'\n]+)["']/) ||
    src.match(/["']name["']\s*:\s*["']([^"'\n]+)["']/);
  const descMatch =
    src.match(/MOD_DESC\s*=\s*["']([^"'\n]+)["']/) ||
    src.match(/["']description["']\s*:\s*["']([^"'\n]+)["']/);

  const fallbackTitle = String(fallbackFilename || "custom_mod.dv")
    .replace(/\.(dv|dvmod|py)$/i, "")
    .replace(/[_-]+/g, " ")
    .trim();

  return {
    title: nameMatch ? nameMatch[1].trim() : fallbackTitle || "Custom Mod",
    desc: descMatch ? descMatch[1].trim() : "Пользовательский Python-скрипт в файле .dv для DarkVault.",
  };
}

export function validatePythonLikeSyntax(code) {
  const src = String(code || "");
  if (!src.trim()) {
    return { valid: false, errors: ["Код мода не может быть пустым."], hooks: [], lines: 0 };
  }

  const errors = [];
  const stack = [];
  const pairs = { ")": "(", "]": "[", "}": "{" };
  const opening = new Set(["(", "[", "{"]);
  const lines = src.split(/\r?\n/);

  for (let lineIdx = 0; lineIdx < lines.length; lineIdx += 1) {
    const line = lines[lineIdx];
    let i = 0;
    let inString = null;
    while (i < line.length) {
      const ch = line[i];
      if (!inString && ch === "#") {
        break;
      }
      if (!inString && (ch === '"' || ch === "'")) {
        if (line.slice(i, i + 3) === ch.repeat(3)) {
          // Triple-quoted strings can span multiple lines; skip basic per-line check cleanly.
          inString = ch.repeat(3);
          i += 3;
          const endTriple = line.indexOf(inString, i);
          if (endTriple !== -1) {
            inString = null;
            i = endTriple + 3;
            continue;
          }
          break;
        }
        inString = ch;
        i += 1;
        continue;
      }
      if (inString && inString.length === 1) {
        if (ch === "\\") {
          i += 2;
          continue;
        }
        if (ch === inString) {
          inString = null;
        }
        i += 1;
        continue;
      }
      if (!inString) {
        if (opening.has(ch)) {
          stack.push({ ch, line: lineIdx + 1 });
        } else if (pairs[ch]) {
          const top = stack.pop();
          if (!top || top.ch !== pairs[ch]) {
            errors.push(`Строка ${lineIdx + 1}: лишняя или непарная скобка '${ch}'.`);
          }
        }
      }
      i += 1;
    }
    if (inString && inString.length === 1) {
      errors.push(`Строка ${lineIdx + 1}: незакрытая кавычка ${inString}.`);
    }
  }

  if (stack.length > 0) {
    const unclosed = stack[stack.length - 1];
    errors.push(`Строка ${unclosed.line}: незакрытая скобка '${unclosed.ch}'.`);
  }

  const hooks = [];
  for (const hook of KNOWN_MOD_HOOKS) {
    const re = new RegExp(`^\\s*def\\s+${hook}\\s*\\(`, "m");
    if (re.test(src)) {
      hooks.push(hook);
    }
  }

  return {
    valid: errors.length === 0,
    errors,
    hooks,
    lines: lines.length,
  };
}

export function mergeStoredMods(storedList, defaults = DEFAULT_MODS) {
  const defaultMap = new Map(defaults.map((d) => [d.filename, { ...d }]));
  if (!Array.isArray(storedList) || storedList.length === 0) {
    return defaults.map((d) => ({ ...d }));
  }

  const merged = [];
  const seen = new Set();

  for (const item of storedList) {
    if (!item || typeof item !== "object" || !item.filename || typeof item.code !== "string") {
      continue;
    }
    if (seen.has(item.filename)) {
      continue;
    }
    seen.add(item.filename);
    const meta = parseModMetadata(item.code, item.filename);
    merged.push({
      filename: String(item.filename),
      title: String(item.title || meta.title),
      desc: String(item.desc || meta.desc),
      enabled: Boolean(item.enabled),
      builtIn: defaultMap.has(item.filename) || Boolean(item.builtIn),
      code: item.code,
    });
  }

  for (const def of defaults) {
    if (!seen.has(def.filename)) {
      merged.push({ ...def });
    }
  }
  return merged;
}

export function filterModsList(mods, query) {
  const q = String(query || "").toLowerCase().trim();
  if (!q) {
    return [...mods];
  }
  return mods.filter(
    (m) =>
      String(m.title || "").toLowerCase().includes(q) ||
      String(m.desc || "").toLowerCase().includes(q) ||
      String(m.filename || "").toLowerCase().includes(q)
  );
}

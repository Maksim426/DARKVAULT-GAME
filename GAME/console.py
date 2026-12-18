import ast
import builtins
import math
import os
import random
import time
import pygame
from achievements import ACHIEVEMENT_DEFS
from bosses import PLAYABLE_BOSS_KEYS, spawn_boss_for_room
from enemy import REGULAR_ENEMY_TYPES, create_enemy
from heroes import HERO_ROSTER, get_hero
from i18n import get_lang, tr_boss, tr_floor, tr_room
from items import ITEM_POOL_65, ITEM_REGISTRY, ItemPedestal, Pickup, get_item_by_id, get_random_item, tr_item_name
from room import (
    BEGGAR_TYPES,
    MACHINE_TYPES,
    NPC_KEYS,
    SHOPKEEPER_VARIANTS,
    Beggar,
    DiceFloor,
    Door,
    LoreMonolith,
    Machine,
    MysticalNPC,
    Obstacle,
    SacrificeSpike,
    Shopkeeper,
)
from settings import (
    GAME_SETTINGS,
    PALETTE,
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    ROOM_COLOR_SCHEMES,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    clamp,
    draw_aa_circle,
    get_panel_surf,
    get_user_data_dir,
    get_view_width,
    get_world_offset_x,
    render_text_cached,
    save_user_settings,
)

EFFECT_DEFINITIONS = {
    "godmode": {
        "ru": "Бессмертие",
        "en": "Godmode",
        "desc_ru": "Полная неуязвимость ко всему урону.",
        "desc_en": "Complete immunity to all incoming damage.",
        "default_dur": 30.0,
    },
    "rage": {
        "ru": "Ярость",
        "en": "Rage",
        "desc_ru": "Урон зарядов умножен на x1.65.",
        "desc_en": "Multiplies shot damage by x1.65.",
        "default_dur": 25.0,
    },
    "haste": {
        "ru": "Ускорение",
        "en": "Haste",
        "desc_ru": "+2.1 к скорости и скорострельность x1.8.",
        "desc_en": "+2.1 movement speed and x1.8 fire rate.",
        "default_dur": 25.0,
    },
    "flight": {
        "ru": "Полёт",
        "en": "Flight",
        "desc_ru": "Позволяет парить над ямами, шипами и камнями.",
        "desc_en": "Grants flight over pits, spikes, and rocks.",
        "default_dur": 35.0,
    },
    "spectral": {
        "ru": "Призрачные заряды",
        "en": "Spectral shots",
        "desc_ru": "Заряды свободно проходят сквозь камни и колонны.",
        "desc_en": "Shots phase cleanly through rocks and pillars.",
        "default_dur": 30.0,
    },
    "homing": {
        "ru": "Наведение",
        "en": "Homing",
        "desc_ru": "Заряды загибаются и преследуют ближайших врагов.",
        "desc_en": "Shots curve automatically toward nearby enemies.",
        "default_dur": 30.0,
    },
    "poison_touch": {
        "ru": "Ядовитый шлейф",
        "en": "Venom Shots",
        "desc_ru": "Каждый заряд отравляет врагов на 2.5 секунды.",
        "desc_en": "Every shot inflicts lingering poison damage.",
        "default_dur": 30.0,
    },
    "brimstone": {
        "ru": "Кровь серы",
        "en": "Brimstone Gaze",
        "desc_ru": "Заряды пробивают врагов и наносят повышенный урон.",
        "desc_en": "High-power piercing brimstone projectiles.",
        "default_dur": 25.0,
    },
    "shield": {
        "ru": "Щит бездны",
        "en": "Abyssal Shield",
        "desc_ru": "Блокирует следующий входящий удар без потери ОЗ.",
        "desc_en": "Absorbs incoming hits with an impenetrable ward.",
        "default_dur": 20.0,
    },
    "lantern_blaze": {
        "ru": "Пылающий фонарь",
        "en": "Lantern Blaze",
        "desc_ru": "Мощный свет разгоняет тьму почти по всей комнате.",
        "desc_en": "Expands lantern illumination across nearly the entire room.",
        "default_dur": 35.0,
    },
    "magnet": {
        "ru": "Магнит",
        "en": "Magnetism",
        "desc_ru": "Притягивает бесплатные припасы и монеты по комнате.",
        "desc_en": "Pulls nearby free coins and pickups toward you.",
        "default_dur": 35.0,
    },
    "giant": {
        "ru": "Гигантизм",
        "en": "Giantism",
        "desc_ru": "Размер, отдача и урон увеличены (x1.35 DMG).",
        "desc_en": "Increases body size, shot radius, and DMG (x1.35).",
        "default_dur": 25.0,
    },
}

ENEMY_EFFECT_DEFINITIONS = {
    "burn": {"ru": "Ожог", "en": "Burn", "default_dur": 6.0},
    "poison": {"ru": "Яд", "en": "Poison", "default_dur": 6.0},
    "freeze": {"ru": "Стужа", "en": "Freeze", "default_dur": 5.0},
    "weaken": {"ru": "Слабость", "en": "Weaken", "default_dur": 8.0},
    "bleed": {"ru": "Кровоток", "en": "Bleed", "default_dur": 6.0},
}

CONSOLE_DOC_ENTRIES = [
    {
        "id": "console_basics",
        "icon_kind": "terminal",
        "name": "Консоль Разработчика",
        "name_en": "Developer Console",
        "sub": "ОТЛАДКА · БЫСТРЫЕ КОМАНДЫ",
        "sub_en": "DEBUG · QUICK COMMANDS",
        "lore": "Сначала включите в Настройках («Консоль разработчика: ВКЛ»), затем вызывайте в игре клавишей [ё] / [`] / [F1]. Поддерживает историю команд (↑/↓) и автодополнение [Tab].",
        "lore_en": "Enable in Settings ('Developer Console: ON') first, then toggle in-game with [`] / [~] / [F1]. Supports command history (Up/Down) and [Tab] autocompletion.",
        "ability_ru": "НАСТРОЙКИ → Консоль ВКЛ  |  [` / ё / F1] открыть  |  [Tab] дополнение  |  [Enter] ввод",
        "ability_en": "SETTINGS → Console ON  |  [` / ~ / F1] Toggle  |  [Tab] Autocomplete  |  [Enter] Execute",
        "stats_rows_ru": [("ОТКРЫТИЕ", "` / ~ / ё / F1"), ("ИСТОРИЯ", "↑ / ↓"), ("ДОПОЛНЕНИЕ", "TAB"), ("ДОКУМЕНТ", "CONSOLE_COMMANDS.txt")],
        "stats_rows_en": [("TOGGLE", "` / ~ / F1"), ("HISTORY", "UP / DOWN"), ("COMPLETE", "TAB"), ("DOC FILE", "CONSOLE_COMMANDS.txt")],
        "footer_ru": "Все команды работают без перезапуска забега",
        "footer_en": "All commands apply live without restarting your run",
    },
    {
        "id": "editor_mode",
        "icon_kind": "editor",
        "name": "Режим Редактора Комнат",
        "name_en": "Room Editor Mode",
        "sub": "СПАВН · ПОСТРОЙКА · СЕТКА",
        "sub_en": "SPAWN · ARCHITECT · SNAP GRID",
        "lore": "Активируется командой «editor on» в консоли (затем переключается по [F2]). Позволяет ставить препятствия, врагов, боссов, НПС, пьедесталы и менять тип зала мышью.",
        "lore_en": "Unlocked via 'editor on' in console (thereafter toggleable with [F2]). Place or erase obstacles, enemies, bosses, NPCs, pedestals, and convert room types live.",
        "ability_ru": "ЛКМ — поставить · ПКМ — удалить ближайший объект · [1-6] — категория · [[]/[]]/Колесо — объект · [P] — пауза ИИ · [G] — сетка",
        "ability_en": "LMB Place · RMB Erase nearest · [1-6] Category · [[]/[]]/Wheel Cycle item · [P] Freeze AI · [G] Grid snap",
        "stats_rows_ru": [("АКТИВАЦИЯ", "editor on / F2"), ("КАТЕГОРИИ", "Клавиши 1–6"), ("ЗАМОРОЗКА ИИ", "Клавиша P"), ("ОЧИСТКА ЗАЛА", "Клавиша C")],
        "stats_rows_en": [("ACTIVATE", "editor on / F2"), ("CATEGORIES", "Keys 1–6"), ("FREEZE AI", "Key P"), ("CLEAR ROOM", "Key C")],
        "footer_ru": "Команды редактора: editor on | editor off",
        "footer_en": "Console toggle: editor on | editor off",
    },
    {
        "id": "effect_commands",
        "icon_kind": "effect",
        "name": "Эффекты Игрока и Врагов",
        "name_en": "Player & Enemy Effects",
        "sub": "СТАТУС-ЭФФЕКТЫ · ВРЕМЕННЫЕ БАФФЫ",
        "sub_en": "STATUS EFFECTS · TIMED BUFFS",
        "lore": "Команда «effect give <id> [сек]» накладывает временный или вечный (0 сек) эффект: godmode, rage, haste, flight, spectral, homing, poison_touch, brimstone, shield, lantern_blaze, magnet, giant.",
        "lore_en": "Use 'effect give <id> [sec]' for timed or permanent (0 sec) buffs: godmode, rage, haste, flight, spectral, homing, poison_touch, brimstone, shield, lantern_blaze, magnet, giant.",
        "ability_ru": "ПРИМЕР: effect give godmode 0  |  effect enemy freeze 8  |  effect clear  |  effect list",
        "ability_en": "EXAMPLES: effect give godmode 0  |  effect enemy freeze 8  |  effect clear  |  effect list",
        "stats_rows_ru": [("ДЛЯ ИГРОКА", "effect give <id> [sec]"), ("СНЯТИЕ", "effect clear [id]"), ("ДЛЯ ВРАГОВ", "effect enemy <id> [sec]"), ("СПИСОК", "effect list")],
        "stats_rows_en": [("PLAYER BUFF", "effect give <id> [sec]"), ("CLEAR BUFFS", "effect clear [id]"), ("ENEMY STATUS", "effect enemy <id> [sec]"), ("LIST ALL", "effect list")],
        "footer_ru": "Эффекты врагов: burn, poison, freeze, weaken, bleed",
        "footer_en": "Enemy effects: burn, poison, freeze, weaken, bleed",
    },
    {
        "id": "player_commands",
        "icon_kind": "relic",
        "name": "Команды Героя и Реликвий",
        "name_en": "Hero & Relic Commands",
        "sub": "АРТЕФАКТЫ · СТАТЫ · ЛЕЧЕНИЕ",
        "sub_en": "RELICS · STATS · HEALING",
        "lore": "Выдавайте любые реликвии командой «give <id|random> [кол-во]», настраивайте характеристики через «stat <имя> <число>» и переключайте героев командой «hero <id>».",
        "lore_en": "Grant any relic via 'give <id|random> [count]', tune stats with 'stat <field> <value>', heal completely with 'heal', or morph into any hero via 'hero <id>'.",
        "ability_ru": "ПОЛЯ STAT: hp, max_hp, soul, black, coins, bombs, keys, dmg, spd, luck, charge",
        "ability_en": "STAT FIELDS: hp, max_hp, soul, black, coins, bombs, keys, dmg, spd, luck, charge",
        "stats_rows_ru": [("АРТЕФАКТЫ", "give godhead 1"), ("ПОЛУЧИТЬ", "give random 3"), ("СТАТЫ", "stat dmg 18"), ("ЛЕЧЕНИЕ / СМЕНА", "heal  |  hero azazel")],
        "stats_rows_en": [("GRANT RELIC", "give godhead 1"), ("RANDOM PACK", "give random 3"), ("SET STAT", "stat dmg 18"), ("HEAL / HERO", "heal  |  hero azazel")],
        "footer_ru": "Включите сквозь стены командой noclip",
        "footer_en": "Toggle wall/obstacle phasing with noclip",
    },
    {
        "id": "world_commands",
        "icon_kind": "world",
        "name": "Команды Мира и Спавна",
        "name_en": "World & Spawn Commands",
        "sub": "ЯРУСЫ · КОМНАТЫ · СУЩНОСТИ",
        "sub_en": "FLOORS · ROOMS · ENTITIES",
        "lore": "Управляйте подземельем на лету: переходите на любой ярус («floor 5»), преобразуйте комнату («room devil»), открывайте всю карту («reveal»), зачищайте врагов («killall») или спавните боссов.",
        "lore_en": "Control the dungeon on the fly: jump to any floor ('floor 5'), convert room type ('room devil'), reveal minimap ('reveal'), wipe foes ('killall'), or spawn anything.",
        "ability_ru": "СПАВН: spawn enemy/boss/pickup/pedestal/npc/machine/beggar/monolith [id] [x y]  |  timescale 1.5",
        "ability_en": "SPAWN: spawn enemy/boss/pickup/pedestal/npc/machine/beggar/monolith [id] [x y]  |  timescale 1.5",
        "stats_rows_ru": [("СПАВН БОССА", "spawn boss satan"), ("СМЕНА ЗАЛА", "room treasure"), ("ЯРУС / ТП", "floor 4 | tp 640 360"), ("ВРЕМЯ / КАРТА", "timescale 0.5 | reveal")],
        "stats_rows_en": [("SPAWN BOSS", "spawn boss satan"), ("CONVERT ROOM", "room treasure"), ("FLOOR / TP", "floor 4 | tp 640 360"), ("TIME / MAP", "timescale 0.5 | reveal")],
        "footer_ru": "killall убирает врагов и открывает двери · clearroom чистит зал",
        "footer_en": "killall slays foes & opens doors · clearroom wipes room props",
    },
]

COMMAND_NAMES = [
    "help",
    "clear",
    "status",
    "spawn_enemy",
    "spawn_boss",
    "clear_enemies",
    "give_artifact",
    "remove_artifact",
    "heal",
    "set_gold",
    "set_combo",
    "next_room",
    "goto_floor",
    "set_mode",
    "companion_cmd",
    "ghost",
    "share_build",
    "load_build",
    "mutation",
    "god_safe",
    "reset_cooldowns",
    "list_ids",
    "code_editor",
    "editor",
    "effect",
    "give",
    "stat",
    "oath",
    "spawn",
    "room",
    "floor",
    "tp",
    "reveal",
    "killall",
    "clearroom",
    "timescale",
    "noclip",
    "hero",
    "play",
    "mode",
    "coop",
    "preview",
    "exec",
    "writefile",
    "savefile",
    "readfile",
    "cat",
    "ls",
    "files",
    "restart",
    "menu",
    "sound",
    "lang",
    "screen",
    "info",
    "unlock_all",
    "seed",
    "stats",
    "reload",
    "freeze",
    "dump",
    "zoom",
    "fly",
    "kill",
]

ROOM_TYPE_LIST = [
    "normal",
    "treasure",
    "shop",
    "curse",
    "arcade",
    "sacrifice",
    "library",
    "dice",
    "secret",
    "boss",
    "devil",
]

PICKUP_TYPES = [
    "coin",
    "nickel",
    "dime",
    "heart",
    "half_heart",
    "soul_heart",
    "black_heart",
    "bomb",
    "key",
    "battery",
]


CHEAT_CONSOLE_COMMANDS = frozenset({
    "gamemode",
    "gm",
    "god",
    "god_safe",
    "give",
    "give_artifact",
    "remove_artifact",
    "stat",
    "set_gold",
    "set_combo",
    "heal",
    "reset_cooldowns",
    "hearts",
    "soul",
    "damage",
    "dmg",
    "speed",
    "spd",
    "luck",
    "charge",
    "coins",
    "bombs",
    "keys",
    "light",
    "resonance",
    "nova",
    "spawn",
    "spawn_enemy",
    "summon",
    "spawn_boss",
    "clear_enemies",
    "room",
    "next_room",
    "floor",
    "goto_floor",
    "tp",
    "reveal",
    "kill",
    "killall",
    "clearroom",
    "timescale",
    "noclip",
    "fly",
    "freeze",
    "hero",
    "unlock_all",
    "exec",
    "code_editor",
})


def is_cheat_console_command(cmd, args):
    c = str(cmd or "").strip().lower().lstrip("/")
    al = [str(a).strip().lower() for a in (args or [])]
    if c == "code_editor":
        return (not al) or (al[0] not in ("close", "off", "check"))
    if c in CHEAT_CONSOLE_COMMANDS:
        if c in ("gamemode", "gm") and not al:
            return False
        if c in ("give", "give_artifact", "remove_artifact", "stat", "set_gold", "set_combo", "coins", "bombs", "keys", "hearts", "soul", "damage", "dmg", "speed", "spd", "luck", "tp", "room", "floor", "goto_floor", "hero", "spawn_enemy") and not al:
            return False
        return True
    if c == "effect":
        return bool(al and al[0] != "list")
    if c == "oath":
        return bool(al and al[0] in ("pledge", "break", "cleanse"))
    if c == "companion_cmd":
        return bool(al and al[0] == "recruit")
    if c == "editor":
        return (not al) or (al[0] in ("on", "1", "true", "enable"))
    return False


def _default_room_center():
    return (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2, (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2


def convert_room_type(room, rtype, player_collected_ids=None, floor_level=1):
    rtype = str(rtype).strip().lower()
    if rtype not in ROOM_COLOR_SCHEMES:
        return False
    room.room_type = rtype
    room.scheme = ROOM_COLOR_SCHEMES[rtype]
    room._baked_bg = None
    cx, cy = _default_room_center()
    if rtype in ("start", "treasure", "shop", "arcade", "sacrifice", "library", "dice", "secret", "devil"):
        room.cleared = True
    if rtype == "treasure" and not room.pedestals:
        room.pedestals.append(ItemPedestal(cx, cy, get_random_item(player_collected_ids, "passive")))
    elif rtype == "shop" and not room.pedestals and not room.pickups:
        room.pedestals.append(ItemPedestal(cx - 75, cy, get_random_item(player_collected_ids), price=15))
        room.pickups.append(Pickup(cx + 15, cy + 10, "soul_heart", price=5))
        room.pickups.append(Pickup(cx + 75, cy + 10, "key", price=5))
        room.shopkeepers.append(Shopkeeper(cx, cy - 88, random.choice(SHOPKEEPER_VARIANTS)))
    elif rtype == "sacrifice" and room.sacrifice_spike is None:
        room.sacrifice_spike = SacrificeSpike(cx, cy)
    elif rtype == "dice" and room.dice_floor is None:
        room.dice_floor = DiceFloor(cx, cy, random.randint(1, 6))
    elif rtype == "devil" and not room.pedestals:
        room.pedestals.append(ItemPedestal(cx - 70, cy + 15, get_random_item(player_collected_ids, "passive"), devil_cost=1))
        room.pedestals.append(ItemPedestal(cx + 70, cy + 15, get_random_item(player_collected_ids, "passive"), devil_cost=2))
    elif rtype == "boss" and not room.bosses:
        bk = random.choice(PLAYABLE_BOSS_KEYS)
        room.bosses = spawn_boss_for_room(room, bk, cx, cy - 80, floor_level, room.floor_modifier)
        room.cleared = False
    return True


class DevConsole:
    def __init__(self):
        self.open = False
        self.editor_unlocked = False
        self.input_text = ""
        self.history = []
        self.hist_idx = -1
        self.logs = []
        self.scroll_offset = 0
        self.cursor_timer = 0.0
        self.log("DarkVault Console ready. Type 'help' for commands.", 210)

    def log(self, text, lum=220):
        for line in str(text).splitlines() or [""]:
            self.logs.append((line[:116], int(clamp(lum, 90, 252))))
        if len(self.logs) > 220:
            self.logs = self.logs[-220:]
        self.scroll_offset = 0

    def is_toggle_key(self, event):
        if event.type != pygame.KEYDOWN:
            return False
        if event.key in (pygame.K_BACKQUOTE, pygame.K_F1):
            return True
        uc = getattr(event, "unicode", "")
        return uc in ("`", "~", "ё", "Ё")

    def _close_rect(self):
        panel_w = get_view_width() - 48
        px, py = 24, 16
        return pygame.Rect(px + panel_w - 42, py + 5, 30, 22)

    def toggle(self, force=None):
        self.open = (not self.open) if force is None else bool(force)
        if self.open:
            self.hist_idx = -1
            try:
                pygame.key.start_text_input()
            except Exception:
                pass
        else:
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass

    def _autocomplete(self):
        raw = self.input_text
        if not raw.strip():
            return
        parts = raw.split(" ")
        if len(parts) == 1:
            pref = parts[0].lower()
            matches = [c for c in COMMAND_NAMES if c.startswith(pref)]
            if len(matches) == 1:
                self.input_text = matches[0] + " "
            elif matches:
                self.log("Commands: " + ", ".join(matches[:10]), 176)
            return

        cmd = parts[0].lower()
        pref = parts[-1].lower()
        candidates = []
        if cmd == "effect":
            if len(parts) == 2:
                candidates = ["give", "clear", "list", "enemy"]
            elif parts[1].lower() == "enemy" and len(parts) == 3:
                candidates = list(ENEMY_EFFECT_DEFINITIONS.keys())
            elif len(parts) == 3:
                candidates = list(EFFECT_DEFINITIONS.keys())
        elif cmd in ("give", "give_artifact"):
            candidates = ["random"] + [it["id"] for it in ITEM_POOL_65]
        elif cmd == "remove_artifact":
            candidates = [it["id"] for it in ITEM_POOL_65]
        elif cmd == "spawn_enemy":
            candidates = list(REGULAR_ENEMY_TYPES)
        elif cmd == "spawn_boss":
            candidates = list(PLAYABLE_BOSS_KEYS)
        elif cmd == "list_ids":
            candidates = ["enemies", "bosses", "artifacts", "modes", "npcs", "oaths", "heroes"]
        elif cmd == "code_editor":
            candidates = ["open", "close", "check", "rollback"]
        elif cmd == "god_safe":
            candidates = ["on", "off"]
        elif cmd == "editor":
            candidates = ["on", "off"]
        elif cmd == "hero":
            candidates = [h["id"] for h in HERO_ROSTER]
        elif cmd == "room":
            candidates = list(ROOM_TYPE_LIST)
        elif cmd in ("play", "mode", "set_mode"):
            from settings import GAME_MODES
            candidates = list(GAME_MODES)
        elif cmd == "coop":
            candidates = ["on", "off"]
        elif cmd == "stat":
            candidates = ["hp", "max_hp", "soul", "black", "coins", "bombs", "keys", "dmg", "spd", "luck", "charge"]
        elif cmd == "set_combo":
            candidates = ["0", "5", "10", "20", "35", "50"]
        elif cmd == "companion_cmd":
            if len(parts) == 2:
                candidates = ["follow", "guard", "hold", "dismiss", "list", "recruit"]
            elif len(parts) == 3 and parts[1].lower() == "recruit":
                from companion_ai import COMPANION_ARCHETYPES
                candidates = sorted(COMPANION_ARCHETYPES.keys())
        elif cmd == "oath":
            if len(parts) == 2:
                candidates = ["list", "pledge", "break", "cleanse"]
            elif len(parts) == 3 and parts[1].lower() == "pledge":
                from oaths import OATH_REGISTRY
                candidates = sorted(OATH_REGISTRY.keys())
        elif cmd == "spawn":
            if len(parts) == 2:
                candidates = ["enemy", "boss", "pickup", "pedestal", "npc", "machine", "beggar", "monolith"]
            elif len(parts) == 3:
                kind = parts[1].lower()
                if kind == "enemy":
                    candidates = list(REGULAR_ENEMY_TYPES)
                elif kind == "boss":
                    candidates = list(PLAYABLE_BOSS_KEYS)
                elif kind == "pickup":
                    candidates = list(PICKUP_TYPES)
                elif kind == "npc":
                    candidates = list(NPC_KEYS[:3])
                elif kind == "machine":
                    candidates = list(MACHINE_TYPES)
                elif kind == "beggar":
                    candidates = list(BEGGAR_TYPES)
                elif kind == "pedestal":
                    candidates = ["random"] + [it["id"] for it in ITEM_POOL_65]

        matches = [c for c in candidates if c.lower().startswith(pref)]
        if len(matches) == 1:
            parts[-1] = matches[0]
            self.input_text = " ".join(parts) + " "
        elif matches:
            self.log("Matches: " + ", ".join(matches[:10]), 176)

    def execute(self, cmd_str, game):
        cleaned = cmd_str.strip()
        if not cleaned:
            return
        self.log(f"> {cleaned}", 246)
        if not self.history or self.history[-1] != cleaned:
            self.history.append(cleaned)
        self.hist_idx = -1

        tokens = cleaned.split()
        raw_cmd = tokens[0].lower()
        cmd = raw_cmd[1:] if raw_cmd.startswith("/") else raw_cmd
        args = tokens[1:]
        player = game.player
        room = game.current_room
        is_ru = GAME_SETTINGS.get("language", "ru") == "ru"
        if is_cheat_console_command(cmd, args) and hasattr(game, "mark_test_run"):
            newly_flagged = game.mark_test_run(cmd)
            if newly_flagged:
                self.log(
                    "[TEST RUN] Чит-команда зафиксирована — забег исключён из честного рейтинга."
                    if is_ru
                    else "[TEST RUN] Cheat command logged — run excluded from honest leaderboards.",
                    220,
                )

        if cmd == "help":
            helps_ru = {
                "help": "/help [1|2|3|команда] — Справка по всем командам консоли и примеры.",
                "gamemode": "/gamemode <survival|creative|god|0|1> — Режим игры (creative = бессмертие, полёт, 99 ресурсов).",
                "god": "/god [on|off] — Включить/выключить бессмертие (God Mode).",
                "give": "/give <item_id|random> [кол-во] — Выдать реликвию. Пример: /give random 2",
                "summon": "/summon <enemy|boss|npc|machine|beggar|pickup> [id] — Призвать сущность в комнату.",
                "spawn": "/spawn <enemy|boss|pickup|pedestal|npc|machine|beggar|monolith> [id] [x y] — Спавн по координатам.",
                "spawn_boss": "/spawn_boss [key] — Призвать босса (например /spawn_boss monstro).",
                "effect": "/effect give <id> [сек] | clear [id] | list | enemy <burn|poison|freeze> [сек]",
                "stat": "/stat <hp|max_hp|soul|black|coins|bombs|keys|dmg|spd|luck|charge> <знач>",
                "set_combo": "/set_combo <число> [p1|p2|all] — Задать множитель серии комбо игрока (пороги x5, x10, x20).",
                "set_mode": "/set_mode <id> — Запустить забег в одном из 14 игровых режимов (pact_run, dark_trial, symbiosis, abyss_echo...).",
                "companion_cmd": "/companion_cmd <follow|guard|hold|dismiss|list|recruit [npc]> — Управление отрядом НПС.",
                "oath": "/oath <list|pledge <id>|break|cleanse> — Управление присягами и проклятиями.",
                "coins": "/coins <число|+число> — Установить или добавить монеты. Пример: /coins +25",
                "bombs": "/bombs <число|+число> — Установить или добавить бомбы.",
                "keys": "/keys <число|+число> — Установить или добавить ключи.",
                "hearts": "/hearts <число> — Установить полные красные сердца (1..12).",
                "soul": "/soul <число> — Добавить/задать сердца души.",
                "damage": "/damage <число> — Задать урон зарядов (например /damage 12).",
                "speed": "/speed <число> — Задать скорость передвижения (например /speed 6.5).",
                "luck": "/luck <число> — Задать удачу игрока.",
                "charge": "/charge — Полностью зарядить активную реликвию.",
                "heal": "/heal — Полностью восстановить здоровье.",
                "light": "/light <0.3..2.0> — Яркость и топливо фонаря.",
                "resonance": "/resonance <0..100> — Заряд Резонанса Фонаря (100 = Затмение).",
                "nova": "/nova — Мгновенно активировать волну Затмения (Eclipse Nova).",
                "music": "/music <0..7|on|off> — Переключить трек на терминале в комнате.",
                "nick": "/nick <имя> — Сменить свой ник для локальной игры (до 16 симв.).",
                "say": "/say <текст> — Показать красивый баннер с сообщением на экране.",
                "mods": "/mods [list|enable <имя>|disable <имя>] — Управление модами.",
                "tp": "/tp <x> <y> — Телепортировать игрока внутри комнаты.",
                "floor": "/floor <номер> — Перейти сразу на нужный ярус (1..99).",
                "room": "/room <normal|treasure|shop|boss|arcade|library|curse|secret|dice> — Тип комнаты.",
                "reveal": "/reveal — Открыть всю карту текущего яруса.",
                "kill": "/kill [player] — Убить всех врагов в комнате (или себя).",
                "killall": "/killall — Мгновенно зачистить всех врагов и боссов.",
                "clearroom": "/clearroom — Открыть двери и зачистить комнату.",
                "fly": "/fly — Включить/выключить полёт над ямами и камнями.",
                "noclip": "/noclip — Проход сквозь препятствия.",
                "freeze": "/freeze — Заморозить/разморозить врагов.",
                "timescale": "/timescale <0.1..4.0> — Скорость времени в игре.",
                "hero": "/hero <id> — Сменить героя прямо во время забега.",
                "seed": "/seed — Показать текущий сид подземелья.",
                "pos": "/pos — Показать координаты игрока, комнаты и яруса.",
                "editor": "/editor [on|off] — Режим редактора комнат [F2].",
                "code_editor": "/code_editor [open|close|check|rollback] — Скрытый редактор кода (проверка синтаксиса и откат).",
                "spawn_enemy": "/spawn_enemy <type> [count] — Призвать врагов указанного архетипа.",
                "clear_enemies": "/clear_enemies — Убрать всех врагов и боссов из комнаты.",
                "give_artifact": "/give_artifact <id|random> [count] — Выдать артефакт игроку.",
                "remove_artifact": "/remove_artifact <id> — Забрать артефакт из инвентаря.",
                "set_gold": "/set_gold <число> — Установить количество монет.",
                "next_room": "/next_room — Перейти в следующую комнату яруса.",
                "goto_floor": "/goto_floor <n> — Перейти на указанный этаж.",
                "god_safe": "/god_safe [on|off] — Безопасное бессмертие (тестовый забег).",
                "reset_cooldowns": "/reset_cooldowns — Сбросить кулдауны рывка, атаки, активки и врагов.",
                "list_ids": "/list_ids <enemies|bosses|artifacts|modes|npcs|oaths|heroes> — Список ID.",
                "clear": "/clear — Очистить окно консоли.",
            }
            helps_en = {
                "help": "/help [1|2|3|cmd] — Command reference with examples (slash / is optional).",
                "gamemode": "/gamemode <survival|creative|god|0|1> — Switch mode (creative = god + flight + 99 stock).",
                "god": "/god [on|off] — Toggle invulnerability.",
                "give": "/give <item_id|random> [count] — Grant relic(s). Example: /give random 2",
                "summon": "/summon <enemy|boss|npc|machine|beggar|pickup> [id] — Summon entity.",
                "spawn": "/spawn <enemy|boss|pickup|pedestal|npc|machine|beggar|monolith> [id] [x y]",
                "spawn_boss": "/spawn_boss [key] — Spawn a boss immediately (e.g. /spawn_boss monstro).",
                "effect": "/effect give <id> [sec] | clear [id] | list | enemy <burn|poison|freeze> [sec]",
                "stat": "/stat <hp|max_hp|soul|black|coins|bombs|keys|dmg|spd|luck|charge> <val>",
                "set_combo": "/set_combo <count> [p1|p2|all] — Set player combo streak counter (thresholds x5, x10, x20).",
                "set_mode": "/set_mode <id> — Switch and start run in one of 14 modes (pact_run, dark_trial, symbiosis, abyss_echo...).",
                "companion_cmd": "/companion_cmd <follow|guard|hold|dismiss|list|recruit [npc]> — Control NPC squadmates.",
                "oath": "/oath <list|pledge <id>|break|cleanse> — Manage active Oaths and Punisher curses.",
                "coins": "/coins <n|+n> — Set or add coins. Example: /coins +25",
                "bombs": "/bombs <n|+n> — Set or add bombs.",
                "keys": "/keys <n|+n> — Set or add keys.",
                "hearts": "/hearts <n> — Set full red heart containers (1..12).",
                "soul": "/soul <n> — Set soul heart halves.",
                "damage": "/damage <val> — Set shot damage (e.g. /damage 12).",
                "speed": "/speed <val> — Set movement speed (e.g. /speed 6.5).",
                "luck": "/luck <val> — Set player luck.",
                "charge": "/charge — Fully charge active relic.",
                "heal": "/heal — Restore full HP.",
                "light": "/light <0.3..2.0> — Adjust lantern fuel & brightness.",
                "resonance": "/resonance <0..100> — Set Lantern Resonance charge.",
                "nova": "/nova — Trigger Eclipse Nova immediately.",
                "music": "/music <0..7|on|off> — Control room computer terminal track.",
                "nick": "/nick <name> — Change your LAN/co-op nickname (max 16 chars).",
                "say": "/say <text> — Broadcast an in-game banner message.",
                "mods": "/mods [list|enable <name>|disable <name>] — Manage mods.",
                "tp": "/tp <x> <y> — Teleport player inside room.",
                "floor": "/floor <n> — Jump directly to floor n.",
                "room": "/room <type> — Convert current room type.",
                "reveal": "/reveal — Reveal full floor minimap.",
                "kill": "/kill [player] — Slay room enemies (or player).",
                "killall": "/killall — Slay all enemies and bosses.",
                "clearroom": "/clearroom — Mark current room cleared & open doors.",
                "fly": "/fly — Toggle flight over pits/rocks.",
                "noclip": "/noclip — Toggle noclip.",
                "freeze": "/freeze — Freeze/unfreeze AI.",
                "timescale": "/timescale <0.1..4.0> — Scale simulation speed.",
                "hero": "/hero <id> — Swap hero mid-run.",
                "seed": "/seed — Show active dungeon seed.",
                "pos": "/pos — Show player coords, room coord, and floor.",
                "editor": "/editor [on|off] — Toggle live Room Editor [F2].",
                "clear": "/clear — Clear console log.",
            }
            hmap = helps_ru if is_ru else helps_en
            if not args or args[0] in ("1", "2", "3"):
                page = args[0] if args else "1"
                if page == "1":
                    self.log("--- СПРАВКА 1/3 (Игрок и Ресурсы) ---  [/help 2 | /help <команда>]" if is_ru else "--- HELP 1/3 (Player & Loot) ---  [/help 2 | /help <cmd>]", 242)
                    self.log("  /gamemode  /god  /heal  /hearts  /soul  /damage  /speed  /luck  /charge", 210)
                    self.log("  /coins  /bombs  /keys  /give  /effect  /stat  /set_combo  /hero  /fly", 210)
                    self.log("  Пример: /gamemode creative | /coins +50 | /give random 2" if is_ru else "  Example: /gamemode creative | /coins +50 | /give random 2", 168)
                elif page == "2":
                    self.log("--- СПРАВКА 2/3 (Мир, Бой и Свет) ---  [/help 3 | /help <команда>]" if is_ru else "--- HELP 2/3 (World, Combat & Light) ---  [/help 3 | /help <cmd>]", 242)
                    self.log("  /summon  /spawn  /spawn_boss  /kill  /killall  /clearroom  /freeze", 210)
                    self.log("  /floor  /room  /tp  /reveal  /light  /resonance  /nova  /timescale", 210)
                    self.log("  Пример: /floor 5 | /resonance 100 | /nova | /spawn_boss monstro" if is_ru else "  Example: /floor 5 | /resonance 100 | /nova | /spawn_boss monstro", 168)
                else:
                    self.log("--- СПРАВКА 3/3 (Сеть, Музыка и Моды) ---  [/help 1 | /help <команда>]" if is_ru else "--- HELP 3/3 (LAN, Audio & Mods) ---  [/help 1 | /help <cmd>]", 242)
                    self.log("  /nick  /say  /music  /mods  /editor  /coop  /seed  /pos  /stats  /clear", 210)
                    self.log("  /restart  /menu  /sound  /lang  /screen  /unlock_all  /reload  /dump", 210)
                    self.log("  Совет: знак '/' перед командой необязателен (help = /help)." if is_ru else "  Tip: leading '/' is optional (help = /help).", 168)
            else:
                sub = args[0].lower().lstrip("/")
                self.log(hmap.get(sub, f"/{sub} — нет описания. Введите /help 1..3" if is_ru else f"/{sub} — no details. Type /help 1..3"), 225)
            return

        if cmd == "clear":
            self.logs.clear()
            self.scroll_offset = 0
            return

        if cmd == "editor":
            if not args:
                want = not game.editor.active
            else:
                want = args[0].lower() in ("on", "1", "true", "enable")
            if want:
                self.editor_unlocked = True
                game.editor.unlocked = True
                game.editor.active = True
                self.open = False
                self.log("Room Editor ENABLED ([F2] quick toggle).", 242)
            else:
                game.editor.active = False
                self.log("Room Editor DISABLED.", 190)
            return

        if cmd in ("play", "mode", "set_mode"):
            from settings import GAME_MODES

            if not args:
                self.log("Modes (" + str(len(GAME_MODES)) + "): " + ", ".join(GAME_MODES), 205)
                return
            m = args[0].lower()
            mapping = {gm: gm for gm in GAME_MODES}
            mapping.update({
                "endless": "endless_abyss",
                "normal": "classic",
                "shared_seed": "classic",
                "pact": "pact_run",
                "trial": "dark_trial",
                "echo": "abyss_echo",
            })
            if m in mapping:
                target_mode = mapping[m]
                game.game_mode = target_mode
                if target_mode in GAME_MODES:
                    game.selected_mode_idx = GAME_MODES.index(target_mode)
                game.start_new_run()
                self.log(f"Started run in mode '{game.game_mode}'.", 240)
            else:
                self.log(f"Unknown mode '{m}'. Available: {', '.join(GAME_MODES)}.", 160)
            return

        if cmd == "coop":
            want = (not getattr(game, "coop_enabled", False)) if not args else (args[0].lower() in ("on", "1", "true"))
            game.coop_enabled = bool(want)
            self.log(f"2P Co-op set to {'ON' if game.coop_enabled else 'OFF'}. Restart run to apply.", 240)
            return

        if cmd == "preview":
            if not args:
                self.log("Usage: preview <0-5>", 180)
                return
            try:
                idx = int(args[0])
                game.preview.load_scene(idx)
                self.log(f"Loaded preview scene {idx}.", 230)
            except Exception as ex:
                self.log(f"Error: {ex}", 160)
            return

        if cmd == "exec":
            if not args:
                self.log("Usage: exec <python_code>", 180)
                return
            code = cleaned[len("exec"):].strip()
            try:
                env = {
                    "game": game,
                    "player": game.player,
                    "room": game.current_room,
                    "math": math,
                    "random": random,
                    "pygame": pygame,
                }
                try:
                    res = eval(code, {"__builtins__": builtins}, env)
                    if res is not None:
                        self.log(str(res), 246)
                    else:
                        self.log("Executed expression successfully.", 232)
                except SyntaxError:
                    exec(code, {"__builtins__": builtins}, env)
                    self.log("Executed statement successfully.", 232)
            except Exception as ex:
                self.log(f"Exec error: {ex}", 165)
            return

        if cmd in ("writefile", "savefile"):
            if len(args) < 2:
                self.log("Usage: writefile <filename> <content>", 180)
                return
            fname = os.path.basename(args[0].strip())
            content = cleaned.split(maxsplit=2)[2] if len(cleaned.split(maxsplit=2)) > 2 else ""
            try:
                path = os.path.join(get_user_data_dir(), fname)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                self.log(f"Successfully wrote {len(content)} chars to '{fname}'.", 242)
            except Exception as ex:
                self.log(f"Write error: {ex}", 160)
            return

        if cmd in ("readfile", "cat"):
            if not args:
                self.log("Usage: readfile <filename>", 180)
                return
            fname = os.path.basename(args[0].strip())
            try:
                path = os.path.join(get_user_data_dir(), fname)
                if os.path.exists(path):
                    with open(path, "r", encoding="utf-8") as f:
                        lines = f.readlines()
                    self.log(f"--- {fname} ({len(lines)} lines) ---", 210)
                    for ln in lines[:40]:
                        self.log(ln.rstrip(), 190)
                    if len(lines) > 40:
                        self.log(f"... ({len(lines) - 40} more lines truncated)", 170)
                else:
                    self.log(f"File '{fname}' not found.", 160)
            except Exception as ex:
                self.log(f"Read error: {ex}", 160)
            return

        if cmd in ("ls", "files"):
            try:
                files = [f for f in os.listdir(get_user_data_dir()) if not f.startswith(".")]
                self.log("Workspace files: " + ", ".join(sorted(files)[:30]), 215)
            except Exception as ex:
                self.log(f"Error listing files: {ex}", 160)
            return

        if cmd == "restart":
            game.start_new_run()
            self.log("Restarted run.", 240)
            return

        if cmd == "menu":
            game.state = "MENU"
            self.open = False
            self.log("Returned to Main Menu.", 230)
            return

        if cmd == "sound":
            if not args:
                self.log(f"Sound is {'ON' if GAME_SETTINGS.get('sound_enabled', True) else 'OFF'}", 200)
                return
            val = args[0].lower() in ("on", "1", "true", "yes")
            GAME_SETTINGS["sound_enabled"] = val
            save_user_settings()
            self.log(f"Sound set to {'ON' if val else 'OFF'}.", 232)
            return

        if cmd == "lang":
            if not args:
                self.log(f"Language: {GAME_SETTINGS.get('language', 'ru').upper()}", 200)
                return
            lg = args[0].lower()
            if lg in ("ru", "en"):
                GAME_SETTINGS["language"] = lg
                save_user_settings()
                self.log(f"Language switched to {lg.upper()}.", 240)
            else:
                self.log("Usage: lang <ru|en>", 160)
            return

        if cmd == "screen":
            if not args:
                self.log(f"Fullscreen: {GAME_SETTINGS.get('fullscreen', False)}", 200)
                return
            fs = args[0].lower() in ("full", "fullscreen", "1", "true")
            game._apply_display_mode(fs)
            self.log(f"Display mode -> {'Fullscreen' if fs else 'Windowed'}", 232)
            return

        if cmd in ("info", "status"):
            self.log(f"State: {game.state} | Mode: {game.game_mode} | Floor: {game.floor_level} | Timescale: {game.timescale}", 220)
            if game.player:
                self.log(f"Player HP: {game.player.hp}/{game.player.max_hp} | DMG: {game.player.damage} | Coins: {game.player.coins}", 210)
            return

        if player is None or room is None:
            self.log("Start a run first to run gameplay commands.", 165)
            return

        if cmd == "effect":
            if not args or args[0].lower() == "list":
                self.log("Player effects: " + ", ".join(EFFECT_DEFINITIONS.keys()), 210)
                self.log("Enemy effects: " + ", ".join(ENEMY_EFFECT_DEFINITIONS.keys()), 190)
                return
            sub = args[0].lower()
            if sub == "clear":
                if len(args) >= 2:
                    eid = args[1].lower()
                    player.clear_effects(eid)
                    self.log(f"Cleared effect '{eid}'.", 210)
                else:
                    player.clear_effects()
                    self.log("Cleared all active player effects.", 210)
                return
            if sub == "enemy":
                if len(args) < 2:
                    self.log("Usage: effect enemy <burn|poison|freeze|weaken|bleed> [sec]", 180)
                    return
                eid = args[1].lower()
                if eid not in ENEMY_EFFECT_DEFINITIONS:
                    self.log(f"Unknown enemy effect '{eid}'.", 160)
                    return
                dur = float(args[2]) if len(args) >= 3 else ENEMY_EFFECT_DEFINITIONS[eid]["default_dur"]
                frames = max(60.0, dur * 60.0)
                targets = [e for e in room.enemies if e.alive] + [b for b in room.bosses if b.alive]
                attr = f"{eid}_timer"
                for tgt in targets:
                    setattr(tgt, attr, max(getattr(tgt, attr, 0.0), frames))
                self.log(f"Applied '{eid}' ({dur:.1f}s) to {len(targets)} foes.", 232)
                return
            if sub == "give":
                if len(args) < 2:
                    self.log("Usage: effect give <effect_id> [sec]", 180)
                    return
                eid = args[1].lower()
                if eid not in EFFECT_DEFINITIONS:
                    self.log(f"Unknown effect '{eid}'. Try 'effect list'.", 160)
                    return
                try:
                    dur = float(args[2]) if len(args) >= 3 else EFFECT_DEFINITIONS[eid]["default_dur"]
                except ValueError:
                    dur = EFFECT_DEFINITIONS[eid]["default_dur"]
                player.add_effect(eid, dur)
                dur_lbl = "perm" if dur <= 0 else f"{dur:.1f}s"
                self.log(f"Effect '{eid}' applied ({dur_lbl}).", 240)
                return
            eid = sub
            if eid in EFFECT_DEFINITIONS:
                try:
                    dur = float(args[1]) if len(args) >= 2 else EFFECT_DEFINITIONS[eid]["default_dur"]
                except ValueError:
                    dur = EFFECT_DEFINITIONS[eid]["default_dur"]
                player.add_effect(eid, dur)
                self.log(f"Effect '{eid}' applied.", 240)
            else:
                self.log("Usage: effect <give|clear|list|enemy> [id] [sec]", 170)
            return

        if cmd == "give":
            if not args:
                self.log("Usage: give <item_id|random> [count]", 175)
                return
            iid = args[0].lower()
            try:
                cnt = int(clamp(int(args[1]), 1, 20)) if len(args) >= 2 else 1
            except ValueError:
                cnt = 1
            given = 0
            last_it = None
            for _ in range(cnt):
                if iid == "random":
                    it = get_random_item(player.collected_ids if len(player.collected_ids) < len(ITEM_POOL_65) - 2 else None)
                else:
                    it = get_item_by_id(iid)
                if it is None:
                    self.log(f"Unknown item id '{iid}'.", 160)
                    return
                player.apply_item(it)
                last_it = it
                given += 1
            if last_it is not None:
                self.log(f"Granted {given}x {tr_item_name(last_it)} [{last_it['id']}].", 240)
            return

        if cmd == "stat":
            if len(args) < 2:
                self.log("Usage: stat <hp|max_hp|soul|black|coins|bombs|keys|dmg|spd|luck|charge> <val>", 175)
                return
            key = args[0].lower()
            try:
                val = float(args[1])
            except ValueError:
                self.log("Numeric value required.", 160)
                return
            if key == "hp":
                player.max_hp = max(player.max_hp, int(clamp(val, 1, 24)))
                player.hp = int(clamp(val, 0, player.max_hp))
            elif key == "max_hp":
                player.max_hp = int(clamp(val, 0, 24))
                player.hp = min(player.hp, player.max_hp)
            elif key in ("soul", "soul_hp"):
                player.soul_hp = int(clamp(val, 0, 24))
            elif key in ("black", "black_hp"):
                player.black_hp = int(clamp(val, 0, 24))
            elif key == "coins":
                player.coins = int(clamp(val, 0, 999))
            elif key == "bombs":
                player.bombs = int(clamp(val, 0, 99))
            elif key == "keys":
                player.keys = int(clamp(val, 0, 99))
            elif key == "dmg":
                player.damage = clamp(val, 0.5, 999.0)
            elif key == "spd":
                player.speed = clamp(val, 1.5, 9.5)
            elif key == "luck":
                player.luck = int(clamp(val, -10, 50))
            elif key == "charge":
                if player.active_items:
                    player.active_charge = int(clamp(val, 0, player.max_charge))
            else:
                self.log(f"Unknown stat '{key}'.", 160)
                return
            self.log(f"Set {key} -> {val}.", 236)
            return

        if cmd == "set_combo":
            if not args:
                cur_c = player.combo.count if hasattr(player, "combo") else 0
                self.log(f"Usage: /set_combo <0..999> [p1|p2|all] (current: x{cur_c})", 185)
                return
            try:
                cval = int(clamp(int(args[0]), 0, 999))
            except ValueError:
                self.log("Usage: /set_combo <0..999> [p1|p2|all]", 165)
                return
            who = args[1].lower() if len(args) >= 2 else "p1"
            targets = []
            if who in ("p2", "all") and getattr(game, "player2", None) is not None:
                targets.append(("P2", game.player2))
            if who != "p2" or not targets:
                targets.insert(0, ("P1", player))
            for lbl, tp in targets:
                if hasattr(tp, "combo"):
                    tp.combo.set_value(cval)
                    cb = tp.combo.get_buffs()
                    self.log(
                        f"{lbl} Combo -> x{tp.combo.count} (mult x{cb['damage_mult']:.2f}, tier {cb['tier']})",
                        244,
                    )
            return

        if cmd == "companion_cmd":
            from companion_ai import COMPANION_ARCHETYPES, apply_companion_command, recruit_npc_companion
            if player is None:
                self.log("No active player.", 165)
                return
            sub = args[0].lower() if args else "list"
            lang = "en" if not is_ru else "ru"
            if sub == "list":
                comps = [c for c in getattr(player, "companions", ()) if getattr(c, "alive", False)]
                if not comps:
                    self.log("Squad is empty. Use /companion_cmd recruit <npc_key>" if not is_ru else "Отряд пуст. Пример: /companion_cmd recruit pale_wanderer", 185)
                else:
                    for idx_c, c in enumerate(comps):
                        self.log(f"[{idx_c}] {c.npc_key} ({c.display_name(lang)}) · cmd={c.command}", 236)
                return
            if sub == "recruit":
                npc_k = args[1].lower() if len(args) >= 2 else "pale_wanderer"
                if npc_k not in COMPANION_ARCHETYPES:
                    self.log("Available: " + ", ".join(sorted(COMPANION_ARCHETYPES.keys())), 176)
                    return
                comp = recruit_npc_companion(player, npc_k, room=room)
                self.log(f"Recruited companion: {comp.npc_key} ({comp.display_name(lang)})", 244)
                return
            idx_arg = None
            if len(args) >= 2:
                try:
                    idx_arg = int(args[1])
                except ValueError:
                    idx_arg = None
            ok_c, msg_c = apply_companion_command(player, sub, target_idx=idx_arg, lang=lang)
            self.log(msg_c, 242 if ok_c else 165)
            return

        if cmd == "oath":
            from oaths import OATH_REGISTRY, OathManager
            if player is None:
                self.log("No active player.", 165)
                return
            om = getattr(game, "oath_manager", None)
            if om is None:
                om = OathManager()
                game.oath_manager = om
            sub = args[0].lower() if args else "list"
            lang = "en" if not is_ru else "ru"
            if sub == "list":
                self.log("Oaths: " + ", ".join(sorted(OATH_REGISTRY.keys())), 220)
                for st_kind, line in om.get_summary_lines(lang):
                    self.log(f"[{st_kind.upper()}] {line}", 244 if st_kind == "active" else 170)
                return
            if sub == "pledge":
                oid = args[1].lower() if len(args) >= 2 else "ash_blade"
                if oid not in OATH_REGISTRY:
                    self.log("Unknown oath id. Options: " + ", ".join(sorted(OATH_REGISTRY.keys())), 165)
                    return
                ok_o, nm_o = om.pledge(oid, player, lang=lang)
                self.log(f"Oath pledged: {nm_o}" if ok_o else f"Cannot pledge {oid} (already active/broken).", 244 if ok_o else 170)
                return
            if sub == "break":
                if not om.active_oaths:
                    self.log("No active oaths to break.", 170)
                    return
                ev_map = {
                    "ash_blade": "heal_red",
                    "silent_step": "place_bomb",
                    "gilded_scale": "coins_update",
                    "iron_resolve": "combat_dash",
                    "unbroken_streak": "active_used_combat",
                }
                first_oid = sorted(om.active_oaths)[0]
                if first_oid == "gilded_scale":
                    player.coins = min(player.coins, 5)
                broken = om.check_violation(ev_map[first_oid], player, room=room, floor_level=getattr(game, "floor_level", 1), lang=lang)
                self.log(f"Broken oaths & summoned Punisher: {broken}", 242)
                return
            if sub == "cleanse":
                ok_cl, msg_cl = om.cleanse_curses(player, lang=lang)
                self.log(msg_cl if ok_cl else "No Oathbreaker curses active.", 242 if ok_cl else 185)
                return
            self.log("Usage: /oath <list|pledge <id>|break|cleanse>", 176)
            return

        if cmd == "heal":
            if player.max_hp <= 0:
                player.soul_hp = max(player.soul_hp, 6)
            else:
                player.hp = player.max_hp
            player.recharge_active(full=True)
            player.lantern_fuel = max(player.lantern_fuel, player.lantern_bonus)
            self.log("Restored full vitality, relic charge & lantern flame.", 240)
            return

        if cmd == "spawn":
            if not args:
                self.log("Usage: spawn <enemy|boss|pickup|pedestal|npc|machine|beggar|monolith> [id] [x y]", 175)
                return
            kind = args[0].lower()
            sx = clamp(player.x + 90.0, PLAYABLE_LEFT + 50, PLAYABLE_RIGHT - 50)
            sy = clamp(player.y, PLAYABLE_TOP + 50, PLAYABLE_BOTTOM - 50)
            eid = args[1].lower() if len(args) >= 2 else None
            if len(args) >= 4:
                try:
                    sx = clamp(float(args[2]), PLAYABLE_LEFT + 40, PLAYABLE_RIGHT - 40)
                    sy = clamp(float(args[3]), PLAYABLE_TOP + 40, PLAYABLE_BOTTOM - 40)
                except ValueError:
                    pass
            if kind == "enemy":
                et = eid if eid in REGULAR_ENEMY_TYPES else random.choice(REGULAR_ENEMY_TYPES)
                room.enemies.append(create_enemy(et, sx, sy, game.floor_level, game.floor_modifier))
                room.cleared = False
                self.log(f"Spawned enemy '{et}' at ({int(sx)}, {int(sy)}).", 236)
            elif kind == "boss":
                bk = eid if eid in PLAYABLE_BOSS_KEYS else random.choice(PLAYABLE_BOSS_KEYS)
                spawned = spawn_boss_for_room(room, bk, sx, sy, game.floor_level, game.floor_modifier)
                room.bosses.extend(spawned)
                room.cleared = False
                self.log(f"Spawned boss '{bk}' at ({int(sx)}, {int(sy)}).", 242)
            elif kind == "pickup":
                pk = eid if eid in PICKUP_TYPES else "soul_heart"
                room.pickups.append(Pickup(sx, sy, pk))
                self.log(f"Spawned pickup '{pk}'.", 230)
            elif kind == "pedestal":
                it = get_item_by_id(eid) if (eid and eid != "random") else get_random_item(player.collected_ids)
                if it is None:
                    self.log(f"Unknown item '{eid}'.", 160)
                    return
                room.pedestals.append(ItemPedestal(sx, sy, it))
                self.log(f"Spawned pedestal: {tr_item_name(it)} [{it['id']}].", 236)
            elif kind == "npc":
                nk = eid if eid in ("pale_wanderer", "silent_shadow", "ancient_oracle") else "pale_wanderer"
                room.mystical_npcs.append(MysticalNPC(sx, sy, nk))
                self.log(f"Spawned NPC '{nk}'.", 230)
            elif kind == "machine":
                mk = eid if eid in MACHINE_TYPES else random.choice(MACHINE_TYPES)
                room.machines.append(Machine(sx, sy, mk))
                self.log(f"Spawned machine '{mk}'.", 230)
            elif kind == "beggar":
                bg = eid if eid in BEGGAR_TYPES else random.choice(BEGGAR_TYPES)
                room.beggars.append(Beggar(sx, sy, bg))
                self.log(f"Spawned beggar '{bg}'.", 230)
            elif kind == "monolith":
                room.monoliths.append(LoreMonolith(sx, sy))
                self.log("Spawned Lore Monolith.", 230)
            else:
                self.log(f"Unknown spawn type '{kind}'.", 160)
            return

        if cmd == "room":
            if not args:
                self.log("Room types: " + ", ".join(ROOM_TYPE_LIST), 190)
                return
            rt = args[0].lower()
            if convert_room_type(room, rt, player.collected_ids, game.floor_level):
                self.log(f"Converted room to '{rt}'.", 238)
            else:
                self.log(f"Unknown room type '{rt}'.", 160)
            return

        if cmd == "floor":
            if not args:
                self.log(f"Current floor: {game.floor_level}", 200)
                return
            try:
                fl = int(clamp(int(args[0]), 1, 99))
            except ValueError:
                self.log("Floor must be an integer >= 1.", 160)
                return
            game._generate_floor(fl)
            game.ui.show_banner(f"{tr_floor(fl)}")
            self.log(f"Jumped to floor {fl}.", 240)
            return

        if cmd == "tp":
            if len(args) < 2:
                self.log("Usage: tp <x> <y>", 175)
                return
            try:
                tx = clamp(float(args[0]), PLAYABLE_LEFT + 20, PLAYABLE_RIGHT - 20)
                ty = clamp(float(args[1]), PLAYABLE_TOP + 20, PLAYABLE_BOTTOM - 20)
            except ValueError:
                self.log("Coordinates must be numbers.", 160)
                return
            player.x, player.y = tx, ty
            self.log(f"Teleported to ({int(tx)}, {int(ty)}).", 230)
            return

        if cmd == "reveal":
            player.compass_reveal = True
            for r in game.rooms.values():
                r.visited = True
                for d in r.doors.values():
                    if d.secret:
                        d.opened = True
            self.log("Revealed entire floor map and opened all secret doors.", 240)
            return

        if cmd == "killall":
            cnt = 0
            for e in room.enemies:
                if e.alive:
                    e.hp = 0.0
                    e.alive = False
                    cnt += 1
            for b in room.bosses:
                if b.alive:
                    b.hp = 0.0
                    b.alive = False
                    cnt += 1
            game.enemy_projectiles.clear()
            room.cleared = True
            self.log(f"Vanquished {cnt} active enemies/bosses.", 240)
            return

        if cmd == "clearroom":
            room.enemies.clear()
            room.bosses.clear()
            room.obstacles.clear()
            game.enemy_projectiles.clear()
            room.cleared = True
            self.log("Cleared all obstacles and enemies from current room.", 235)
            return

        if cmd == "timescale":
            if not args:
                self.log(f"Current timescale: {game.timescale:.2f}", 200)
                return
            try:
                ts = float(clamp(float(args[0]), 0.1, 4.0))
            except ValueError:
                self.log("Usage: timescale <0.1..4.0>", 160)
                return
            game.timescale = ts
            self.log(f"Timescale set to {ts:.2f}x.", 238)
            return

        if cmd == "noclip":
            player.noclip = not player.noclip
            self.log(f"Noclip {'ENABLED' if player.noclip else 'DISABLED'}.", 240)
            return

        if cmd == "hero":
            if not args:
                self.log("Heroes: " + ", ".join(h["id"] for h in HERO_ROSTER), 195)
                return
            hid = args[0].lower()
            valid = [h["id"] for h in HERO_ROSTER]
            if hid not in valid:
                self.log(f"Unknown hero '{hid}'.", 160)
                return
            h = get_hero(hid)
            player.hero = h
            player.hero_id = h["id"]
            player.damage = float(h["damage"])
            player.speed = float(h["speed"])
            player.fire_delay = float(h["fire_delay"])
            player.shot_speed = float(h["shot_speed"])
            player.shot_range = float(h["shot_range"])
            player.has_flight = bool(h["has_flight"])
            player.has_piercing = bool(h["has_piercing"])
            self.log(f"Hero switched to {h.get('name_en', h['name'])}.", 240)
            return

        if cmd == "unlock_all":
            if hasattr(game, "achievement_manager") and game.achievement_manager:
                am = game.achievement_manager
                acc = am.acc_mgr.get_active()
                unlocked = acc.setdefault("achievements", {})
                now_ts = int(time.time())
                for ach in ACHIEVEMENT_DEFS:
                    if ach["id"] not in unlocked:
                        unlocked[ach["id"]] = now_ts
                am.acc_mgr.save()
            for it in ITEM_POOL_65:
                player.collected_ids.add(it["id"])
            self.log("Unlocked all achievements and registered all items!", 245)
            return

        if cmd == "seed":
            if not args:
                self.log(f"Active run seed: {getattr(game, 'active_seed', 'N/A')}", 210)
                return
            game.active_seed = str(args[0])
            self.log(f"Seed set to '{game.active_seed}'.", 238)
            return

        if cmd == "stats":
            self.log(f"STATS -> HP: {player.hp}/{player.max_hp} | DMG: {player.damage:.2f} | SPD: {player.speed:.2f} | LUCK: {player.luck}", 220)
            self.log(f"          Coins: {player.coins} | Bombs: {player.bombs} | Keys: {player.keys} | Relics: {len(player.collected_ids)}", 210)
            return

        if cmd == "reload":
            room._baked_bg = None
            self.log("Reloaded current room graphics & cache.", 232)
            return

        if cmd == "freeze":
            game.editor.ai_paused = not getattr(game.editor, "ai_paused", False)
            self.log(f"AI & Enemies freeze {'ENABLED' if game.editor.ai_paused else 'DISABLED'}.", 240)
            return

        if cmd == "dump":
            try:
                import json
                dump_data = {
                    "floor": game.floor_level,
                    "mode": game.game_mode,
                    "hp": player.hp,
                    "max_hp": player.max_hp,
                    "dmg": player.damage,
                    "coins": player.coins,
                    "pos": [player.x, player.y],
                    "collected": player.collected_ids,
                }
                path = os.path.join(get_user_data_dir(), "dump_state.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(dump_data, f, indent=2)
                self.log(f"Dumped game state to '{path}'.", 242)
            except Exception as ex:
                self.log(f"Dump error: {ex}", 165)
            return

        if cmd == "zoom":
            self.log("Zoom/scale is controlled via display & UI scale settings.", 210)
            return

        if cmd == "fly":
            player.has_flight = not player.has_flight
            self.log(f"Flight {'ENABLED' if player.has_flight else 'DISABLED'}.", 240)
            return

        if cmd == "kill":
            if args and args[0].lower() == "player":
                player.hp = 0
                self.log("Player terminated.", 180)
            else:
                cnt = 0
                for e in room.enemies:
                    if e.alive:
                        e.hp = 0.0
                        e.alive = False
                        cnt += 1
                for b in room.bosses:
                    if b.alive:
                        b.hp = 0.0
                        b.alive = False
                        cnt += 1
                self.log(f"Terminated {cnt} entities in current room.", 235)
            return

        def _parse_rel_int(cur_v, tok, lo=0, hi=999):
            s = str(tok).strip()
            if s.startswith("+"):
                return int(max(lo, min(hi, cur_v + int(s[1:]))))
            if s.startswith("-"):
                return int(max(lo, min(hi, cur_v - int(s[1:]))))
            return int(max(lo, min(hi, int(s))))

        if cmd in ("gamemode", "gm"):
            if not args:
                self.log("Usage: /gamemode <survival|creative|god|0|1>", 200)
                return
            m = args[0].lower()
            if m in ("creative", "c", "1", "god"):
                player.god_mode = True
                player.has_flight = True
                player.coins = max(player.coins, 99)
                player.bombs = max(player.bombs, 99)
                player.keys = max(player.keys, 99)
                player.hp = player.max_hp
                player.active_charge = player.max_charge
                self.log("Режим CREATIVE/GOD включён (бессмертие, полёт, 99 ресурсов)." if is_ru else "Gamemode set to CREATIVE (god, flight, 99 resources).", 246)
            elif m in ("survival", "s", "0"):
                player.god_mode = False
                player.has_flight = False
                self.log("Режим SURVIVAL включён." if is_ru else "Gamemode set to SURVIVAL.", 236)
            else:
                self.log("Unknown mode. Use: survival (0) or creative (1).", 175)
            return

        if cmd == "god":
            want = (not getattr(player, "god_mode", False)) if not args else (args[0].lower() in ("on", "1", "true"))
            player.god_mode = want
            self.log(f"God Mode: {'ON' if want else 'OFF'}", 244)
            return

        if cmd == "summon":
            if not args:
                self.log("Usage: /summon <enemy|boss|npc|machine|beggar|pickup|pedestal> [id]", 200)
                return
            self.execute("spawn " + " ".join(args), game)
            return

        if cmd == "spawn_boss":
            bkey = args[0].lower() if args else "monstro"
            self.execute(f"spawn boss {bkey}", game)
            return

        if cmd == "spawn_enemy":
            if not args:
                self.log("Usage: spawn_enemy <type> [count] (use list_ids enemies)", 190)
                return
            etype = args[0].lower()
            try:
                ecnt = int(clamp(int(args[1]), 1, 12)) if len(args) >= 2 else 1
            except ValueError:
                ecnt = 1
            if etype not in REGULAR_ENEMY_TYPES:
                self.log(f"Unknown enemy '{etype}'. Use: list_ids enemies", 165)
                return
            cx, cy = _default_room_center()
            for i in range(ecnt):
                ang = (i / max(1, ecnt)) * math.pi * 2.0
                sx = clamp(cx + math.cos(ang) * 90.0, PLAYABLE_LEFT + 34, PLAYABLE_RIGHT - 34)
                sy = clamp(cy + math.sin(ang) * 65.0, PLAYABLE_TOP + 34, PLAYABLE_BOTTOM - 34)
                room.enemies.append(create_enemy(etype, sx, sy, game.floor_level, room.floor_modifier))
            room.cleared = False
            self.log(f"Spawned {ecnt}x enemy '{etype}'.", 240)
            return

        if cmd == "clear_enemies":
            self.execute("killall", game)
            return

        if cmd == "give_artifact":
            if not args:
                self.log("Usage: give_artifact <id|random> [count] (use list_ids artifacts)", 185)
                return
            self.execute("give " + " ".join(args), game)
            return

        if cmd == "remove_artifact":
            if not args:
                self.log("Usage: remove_artifact <id>", 185)
                return
            rid = args[0].lower()
            removed = False
            if rid in getattr(player, "collected_ids", ()):
                player.collected_ids.discard(rid)
                removed = True
            if hasattr(player, "passive_items"):
                before = len(player.passive_items)
                player.passive_items = [it for it in player.passive_items if it.get("id") != rid]
                removed = removed or len(player.passive_items) < before
            if hasattr(player, "active_items"):
                before = len(player.active_items)
                player.active_items = [it for it in player.active_items if it.get("id") != rid]
                removed = removed or len(player.active_items) < before
            if hasattr(player, "_recompute_synergies"):
                player._recompute_synergies()
            self.log(f"Removed artifact '{rid}'." if removed else f"Artifact '{rid}' not found on player.", 240 if removed else 175)
            return

        if cmd == "set_gold":
            if not args:
                self.log(f"Gold (coins) = {getattr(player, 'coins', 0)} | Usage: set_gold <0..999>", 200)
                return
            try:
                nv = int(clamp(int(args[0]), 0, 999))
            except ValueError:
                self.log("Usage: set_gold <0..999>", 165)
                return
            player.coins = nv
            self.log(f"Gold -> {nv}", 244)
            return

        if cmd == "goto_floor":
            if not args:
                self.log(f"Current floor: {game.floor_level} | Usage: goto_floor <1..99>", 200)
                return
            self.execute("floor " + args[0], game)
            return

        if cmd == "next_room":
            rooms = getattr(game, "rooms", {}) or {}
            cur_c = getattr(game, "current_coord", (0, 0))
            if not rooms:
                self.log("No active dungeon map.", 165)
                return
            unvisited = [c for c, r in rooms.items() if c != cur_c and not getattr(r, "visited", False)]
            neighbors = [d.target_coord for d in getattr(room, "doors", {}).values() if getattr(d, "target_coord", None) in rooms]
            target_c = unvisited[0] if unvisited else (neighbors[0] if neighbors else None)
            if target_c is None:
                self.log("No other rooms on this floor. Try goto_floor.", 185)
                return
            if hasattr(game, "_enter_room"):
                game._enter_room(target_c, "south")
            else:
                game.current_coord = target_c
                game.current_room = rooms[target_c]
                from companion_ai import sync_companions_to_room
                for cp in (getattr(game, "player", None), getattr(game, "player2", None)):
                    if cp is not None:
                        sync_companions_to_room(cp, game.current_room)
            self.log(f"Moved to room {target_c} ({getattr(game.current_room, 'room_type', '?')}).", 242)
            return

        if cmd == "god_safe":
            want = (not getattr(player, "god_mode", False)) if not args else (args[0].lower() in ("on", "1", "true"))
            player.god_mode = want
            if want:
                player.hp = max(player.hp, max(2, player.max_hp))
            self.log(f"God Safe Mode: {'ON' if want else 'OFF'} (test run flagged).", 244)
            return

        if cmd == "reset_cooldowns":
            player.dash_cd = 0.0
            player.melee_cd = 0.0
            player.fire_timer = 0.0
            player.invuln_timer = 0.0
            if getattr(player, "active_items", None):
                player.active_charge = player.max_charge
            if hasattr(player, "combo"):
                player.combo.timer = player.combo.max_timer
            for ent in list(getattr(room, "enemies", ())) + list(getattr(room, "bosses", ())):
                for attr in ("attack_cd", "gcd", "recovery_timer", "shot_timer"):
                    if hasattr(ent, attr):
                        setattr(ent, attr, 0.0)
            self.log("All player and room cooldowns reset.", 244)
            return

        if cmd == "list_ids":
            cat = args[0].lower() if args else "categories"
            if cat == "enemies":
                self.log(f"Enemies ({len(REGULAR_ENEMY_TYPES)}): " + ", ".join(REGULAR_ENEMY_TYPES), 220)
            elif cat == "bosses":
                self.log(f"Bosses ({len(PLAYABLE_BOSS_KEYS)}): " + ", ".join(PLAYABLE_BOSS_KEYS[:34]), 220)
                if len(PLAYABLE_BOSS_KEYS) > 34:
                    self.log("  ... " + ", ".join(PLAYABLE_BOSS_KEYS[34:]), 200)
            elif cat == "artifacts":
                ids = [it["id"] for it in ITEM_POOL_65]
                self.log(f"Artifacts ({len(ids)}): " + ", ".join(ids[:30]), 220)
                if len(ids) > 30:
                    self.log("  ... " + ", ".join(ids[30:]), 200)
            elif cat == "modes":
                from settings import GAME_MODES
                self.log(f"Modes ({len(GAME_MODES)}): " + ", ".join(GAME_MODES), 220)
            elif cat == "npcs":
                from companion_ai import COMPANION_ARCHETYPES
                self.log(f"NPCs ({len(COMPANION_ARCHETYPES)}): " + ", ".join(sorted(COMPANION_ARCHETYPES.keys())), 220)
            elif cat == "oaths":
                from oaths import OATH_REGISTRY
                self.log(f"Oaths ({len(OATH_REGISTRY)}): " + ", ".join(sorted(OATH_REGISTRY.keys())), 220)
            elif cat == "heroes":
                self.log(f"Heroes ({len(HERO_ROSTER)}): " + ", ".join(h["id"] for h in HERO_ROSTER), 220)
            else:
                self.log("Usage: list_ids <enemies|bosses|artifacts|modes|npcs|oaths|heroes>", 195)
            return

        if cmd == "code_editor":
            ce = getattr(game, "code_editor", None)
            if ce is None:
                self.log("CodeEditor unavailable.", 165)
                return
            sub_ce = args[0].lower() if args else "open"
            if sub_ce in ("close", "off"):
                ce.open = False
                self.log("Hidden Code Editor closed.", 200)
            elif sub_ce == "check":
                ok_s, msg_s = ce.check_syntax()
                self.log(msg_s, 240 if ok_s else 160)
            elif sub_ce == "rollback":
                ok_r, msg_r = ce.rollback(game)
                self.log(msg_r, 240 if ok_r else 165)
            else:
                ce.toggle(True)
                self.open = False
                self.log("Hidden Code Editor opened ([F5] Apply, [F6] Rollback, [F9] Check, [ESC] Close).", 242)
            return

        if cmd in ("coins", "bombs", "keys"):
            if not args:
                self.log(f"{cmd} = {getattr(player, cmd, 0)}", 220)
                return
            try:
                nv = _parse_rel_int(int(getattr(player, cmd, 0)), args[0], 0, 999)
                setattr(player, cmd, nv)
                self.log(f"{cmd} -> {nv}", 242)
            except Exception:
                self.log(f"Usage: /{cmd} <number|+number>", 175)
            return

        if cmd == "hearts":
            if not args:
                self.log(f"HP: {player.hp}/{player.max_hp}", 220)
                return
            try:
                h_full = max(1, min(12, int(args[0])))
                player.max_hp = h_full * 2
                player.hp = player.max_hp
                self.log(f"Hearts -> {h_full} ({player.hp}/{player.max_hp})", 242)
            except Exception:
                self.log("Usage: /hearts <1..12>", 175)
            return

        if cmd == "soul":
            try:
                nv = _parse_rel_int(int(getattr(player, "soul_hp", 0)), args[0] if args else "+2", 0, 24)
                player.soul_hp = nv
                self.log(f"Soul HP -> {nv}", 242)
            except Exception:
                self.log("Usage: /soul <n|+n>", 175)
            return

        if cmd in ("damage", "dmg"):
            try:
                player.damage = max(0.5, min(200.0, float(args[0])))
                self.log(f"Damage -> {player.damage:.2f}", 242)
            except Exception:
                self.log("Usage: /damage <value>", 175)
            return

        if cmd in ("speed", "spd"):
            try:
                player.speed = max(1.0, min(14.0, float(args[0])))
                self.log(f"Speed -> {player.speed:.2f}", 242)
            except Exception:
                self.log("Usage: /speed <value>", 175)
            return

        if cmd == "luck":
            try:
                player.luck = max(-10.0, min(50.0, float(args[0])))
                self.log(f"Luck -> {player.luck:.1f}", 242)
            except Exception:
                self.log("Usage: /luck <value>", 175)
            return

        if cmd == "charge":
            if hasattr(player, "recharge_active"):
                player.recharge_active(True)
            else:
                player.active_charge = player.max_charge
            self.log("Active relic fully charged.", 244)
            return

        if cmd == "light":
            try:
                val = max(0.25, min(2.2, float(args[0]) if args else 1.4))
                player.lantern_fuel = val
                player.lantern_bonus = max(1.0, val)
                self.log(f"Lantern light -> {val:.2f}", 242)
            except Exception:
                self.log("Usage: /light <0.3..2.0>", 175)
            return

        if cmd == "resonance":
            try:
                val = max(0.0, min(100.0, float(args[0]) if args else 100.0))
                game.resonance = val
                self.log(f"Resonance -> {val:.0f}%", 244)
            except Exception:
                self.log("Usage: /resonance <0..100>", 175)
            return

        if cmd == "nova":
            game.resonance = 100.0
            if hasattr(game, "trigger_eclipse_nova"):
                game.trigger_eclipse_nova(player)
                self.log("Eclipse Nova unleashed!", 252)
            else:
                self.log("Eclipse Nova charged to 100%.", 240)
            return

        if cmd == "music":
            terms = [m for m in getattr(room, "machines", []) if getattr(m, "kind", "") == "computer_terminal"] if room else []
            if not terms:
                self.log("В этой комнате нет музыкального терминала." if is_ru else "No computer terminal in this room.", 185)
                return
            t_mac = terms[0]
            if not args:
                t_mac.playing = True
                t_mac.track_idx = (int(t_mac.track_idx) + 1) % 8
            elif args[0].lower() in ("off", "stop", "0ff"):
                t_mac.playing = False
            elif args[0].lower() in ("on", "play"):
                t_mac.playing = True
            else:
                try:
                    t_mac.track_idx = int(args[0]) % 8
                    t_mac.playing = True
                except Exception:
                    self.log("Usage: /music <0..7|on|off>", 175)
                    return
            self.log(f"Terminal track: #{t_mac.track_idx} ({'PLAY' if t_mac.playing else 'OFF'})", 238)
            return

        if cmd == "nick":
            if not args:
                cur_n = game._get_lan_nick("Player") if hasattr(game, "_get_lan_nick") else "Player"
                self.log(f"Nickname: {cur_n}", 230)
                return
            new_n = " ".join(args).strip()[:16]
            game.lan_nick_input = new_n
            if hasattr(game, "_save_lan_nick"):
                game._save_lan_nick()
            else:
                GAME_SETTINGS["lan_nickname"] = new_n
            self.log(f"Ник изменён на: {new_n}" if is_ru else f"Nickname set to: {new_n}", 246)
            return

        if cmd == "say":
            msg_txt = " ".join(args).strip()
            if not msg_txt:
                self.log("Usage: /say <message>", 185)
                return
            if hasattr(game, "ui") and hasattr(game.ui, "show_banner"):
                game.ui.show_banner(msg_txt[:48], "CHAT", duration=140.0)
            self.log(f"[CHAT] {msg_txt}", 250)
            return

        if cmd == "mods":
            mm = getattr(game, "mod_manager", None)
            if mm is None:
                self.log("ModManager unavailable.", 170)
                return
            sub_m = args[0].lower() if args else "list"
            if sub_m == "list":
                files = mm.scan_mods()
                en_set = {m.filename for m in mm.loaded_mods}
                self.log(f"Mods ({len(en_set)}/{len(files)} ON): " + ", ".join(f"{'[ON]' if f in en_set else '[off]'}{f}" for f in files[:10]), 220)
            elif sub_m in ("enable", "disable") and len(args) >= 2:
                target = args[1]
                want_on = (sub_m == "enable")
                mm.enabled_map[target] = want_on
                mm._save_enabled_map()
                mm.load_all()
                self.log(f"Mod {target} -> {'ENABLED' if want_on else 'DISABLED'}", 242)
            else:
                self.log("Usage: /mods [list|enable <file>|disable <file>]", 185)
            return

        if cmd == "pos":
            self.log(
                f"Pos: ({player.x:.0f}, {player.y:.0f}) | Room: {getattr(game, 'current_coord', (0,0))} "
                f"({getattr(room, 'room_type', '?')}) | Floor: {getattr(game, 'floor_level', 1)} | Seed: {getattr(game, 'active_seed', None) or '-'}",
                232,
            )
            return

        if cmd == "ghost":
            gs = getattr(game, "ghost_system", None)
            if gs is None:
                self.log("Ghost system unavailable.", 165)
                return
            state_on = gs.toggle()
            self.log(f"Ghost replay: {'ON' if state_on else 'OFF'}", 242)
            return

        if cmd == "mutation":
            ms = getattr(game, "mutation_system", None)
            if ms is None:
                self.log("Mutation system unavailable.", 165)
                return
            if not args:
                lbl = ms.label("ru" if is_ru else "en") or "none"
                self.log(f"Room mutation: {lbl} (options: echo_strikes, reverse_telegraph, mirror_zones, off)", 232)
                return
            res = ms.set_forced(args[0], getattr(game, "current_coord", (0, 0)))
            if res is None:
                self.log("Unknown mutation. Use: echo_strikes | reverse_telegraph | mirror_zones | off", 180)
            else:
                self.log(f"Room mutation set: {res or 'off'}", 242)
            return

        if cmd == "share_build":
            from features_alpha27 import BuildShareCodec
            from mods import mod_manager
            oaths = sorted(getattr(getattr(game, "oath_manager", None), "active_oaths", ()))
            mods = [k for k, v in getattr(mod_manager, "enabled_map", {}).items() if v]
            code = BuildShareCodec.encode(
                hero=getattr(player, "hero_id", "isaac"),
                mode=getattr(game, "game_mode", "classic"),
                seed=getattr(game, "active_seed", ""),
                artifacts=list(getattr(player, "collected_ids", ())),
                oaths=oaths,
                mods=mods,
            )
            self.log(code, 250)
            try:
                pygame.scrap.init()
                pygame.scrap.put(pygame.SCRAP_TEXT, code.encode("utf-8"))
                self.log("Copied to clipboard." if not is_ru else "Код билда скопирован.", 195)
            except Exception:
                pass
            return

        if cmd == "load_build":
            if not args:
                self.log("Usage: /load_build <DVB1-...>", 185)
                return
            from features_alpha27 import BuildShareCodec
            from settings import GAME_MODES
            ok, data = BuildShareCodec.decode(args[0])
            if not ok:
                self.log(str(data), 165)
                return
            applied = []
            seed_val = str(data.get("seed", "") or "")
            if seed_val:
                game.custom_seed = seed_val
                applied.append(f"seed={seed_val}")
            target_mode = str(data.get("mode", "") or "")
            if target_mode in GAME_MODES:
                game.selected_mode_idx = GAME_MODES.index(target_mode)
                applied.append(f"mode={target_mode}")
            target_hero = str(data.get("hero", "") or "")
            for idx_h, h_obj in enumerate(HERO_ROSTER):
                if h_obj.get("id") == target_hero:
                    game.selected_hero_idx = idx_h
                    applied.append(f"hero={target_hero}")
                    break
            self.log(
                f"Build loaded ({', '.join(applied) or 'ok'}) | "
                f"items={len(data['artifacts'])} oaths={len(data['oaths'])} mods={len(data['mods'])}",
                245,
            )
            return

        self.log(f"Unknown command '/{cmd}'. Type '/help' (1..3)." if not is_ru else f"Неизвестная команда '/{cmd}'. Введите '/help' (1..3).", 165)

    def handle_event(self, event, game):
        if event.type == pygame.KEYDOWN:
            if self.is_toggle_key(event):
                self.toggle(False)
                return True
            if event.key == pygame.K_ESCAPE:
                self.toggle(False)
                return True
            if event.key == pygame.K_RETURN:
                cmd = self.input_text
                self.input_text = ""
                self.execute(cmd, game)
                return True
            if event.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
                return True
            if event.key == pygame.K_TAB:
                self._autocomplete()
                return True
            if event.key == pygame.K_UP:
                if self.history:
                    self.hist_idx = len(self.history) - 1 if self.hist_idx == -1 else max(0, self.hist_idx - 1)
                    self.input_text = self.history[self.hist_idx]
                return True
            if event.key == pygame.K_DOWN:
                if self.history and self.hist_idx != -1:
                    if self.hist_idx >= len(self.history) - 1:
                        self.hist_idx = -1
                        self.input_text = ""
                    else:
                        self.hist_idx += 1
                        self.input_text = self.history[self.hist_idx]
                return True
            if event.key == pygame.K_PAGEUP:
                self.scroll_offset = min(max(0, len(self.logs) - 10), self.scroll_offset + 4)
                return True
            if event.key == pygame.K_PAGEDOWN:
                self.scroll_offset = max(0, self.scroll_offset - 4)
                return True
            uc = getattr(event, "unicode", "")
            if uc and uc.isprintable() and uc not in ("`", "~", "ё", "Ё") and len(self.input_text) < 96:
                self.input_text += uc
                return True
            return True
        if event.type == pygame.MOUSEWHEEL:
            self.scroll_offset = int(clamp(self.scroll_offset + (2 if getattr(event, "y", 0) > 0 else -2), 0, max(0, len(self.logs) - 10)))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            btn = getattr(event, "button", 0)
            if btn in (4, 5):
                delta = 2 if btn == 4 else -2
                self.scroll_offset = int(clamp(self.scroll_offset + delta, 0, max(0, len(self.logs) - 10)))
                return True
            if btn == 1:
                pos = getattr(event, "pos", None)
                if pos is not None:
                    panel_rect = pygame.Rect(24, 16, get_view_width() - 48, 336)
                    if self._close_rect().collidepoint(pos) or not panel_rect.collidepoint(pos):
                        self.toggle(False)
                        return True
        return True

    def draw(self, screen, ui):
        if not self.open:
            return
        self.cursor_timer += 1.0
        panel_w = get_view_width() - 48
        panel_h = 336
        px, py = 24, 16
        surf = get_panel_surf(panel_w, panel_h, fill_lum=8, fill_alpha=236, border_lum=148, radius=10)
        screen.blit(surf, (px, py))

        hdr = render_text_cached(
            ui.font_tiny,
            "DEV CONSOLE  [` / ~ / F1]   |   [TAB] AUTOCOMPLETE   |   [UP/DOWN] HISTORY   |   TYPE 'help'",
            PALETTE["text_muted"],
        )
        screen.blit(hdr, (px + 16, py + 10))
        close_rc = self._close_rect()
        pygame.draw.rect(screen, (36, 36, 36), close_rc, border_radius=4)
        pygame.draw.rect(screen, (140, 140, 140), close_rc, 1, border_radius=4)
        x_lbl = render_text_cached(ui.font_tiny, "X", (242, 242, 242))
        screen.blit(x_lbl, (close_rc.centerx - x_lbl.get_width() // 2, close_rc.centery - x_lbl.get_height() // 2))

        log_box = pygame.Rect(px + 14, py + 30, panel_w - 28, panel_h - 82)
        pygame.draw.rect(screen, (14, 14, 14), log_box, border_radius=6)
        pygame.draw.rect(screen, (64, 64, 64), log_box, 1, border_radius=6)

        max_lines = 12
        total = len(self.logs)
        end_idx = max(0, total - self.scroll_offset)
        start_idx = max(0, end_idx - max_lines)
        vis = self.logs[start_idx:end_idx]
        for i, (line, lum) in enumerate(vis):
            ts = render_text_cached(ui.font_small, line, (lum, lum, lum))
            screen.blit(ts, (log_box.x + 12, log_box.y + 8 + i * 20))

        inp_rect = pygame.Rect(px + 14, py + panel_h - 42, panel_w - 28, 30)
        pygame.draw.rect(screen, (20, 20, 20), inp_rect, border_radius=6)
        pygame.draw.rect(screen, (186, 186, 186), inp_rect, 1, border_radius=6)
        cursor_ch = "_" if int(self.cursor_timer * 0.08) % 2 == 0 else " "
        prompt_s = render_text_cached(ui.font_med, f"> {self.input_text}{cursor_ch}", PALETTE["text_main"])
        screen.blit(prompt_s, (inp_rect.x + 12, inp_rect.y + 6))


class RoomEditor:
    CATEGORIES = [
        ("OBSTACLES", "ПРЕПЯТСТВИЯ"),
        ("ENEMIES", "ВРАГИ"),
        ("BOSSES", "БОССЫ"),
        ("NPC & MACH", "НПС И МАШИНЫ"),
        ("LOOT", "ЛУТ И ПЬЕДЕСТ."),
        ("ROOM TOOLS", "ЗАЛ И ИНСТР."),
    ]

    def __init__(self):
        self.active = False
        self.unlocked = False
        self.category = 0
        self.item_idx = 0
        self.grid_snap = True
        self.freeze_ai = False
        self.hover_pos = _default_room_center()
        self.status_msg = ""

    def _category_items(self):
        if self.category == 0:
            return ["rock", "tinted_rock", "pillar", "pit", "spike", "poop", "urn", "brazier"]
        if self.category == 1:
            return list(REGULAR_ENEMY_TYPES)
        if self.category == 2:
            return list(PLAYABLE_BOSS_KEYS)
        if self.category == 3:
            return (
                [f"npc:{k}" for k in NPC_KEYS[:3]]
                + ["npc:lore_monolith"]
                + [f"beggar:{k}" for k in BEGGAR_TYPES]
                + [f"machine:{k}" for k in MACHINE_TYPES]
                + [f"keeper:{k}" for k in SHOPKEEPER_VARIANTS]
            )
        if self.category == 4:
            return PICKUP_TYPES + ["pedestal:random", "pedestal:devil", "pedestal:shop"]
        return [
            "tool:trapdoor",
            "tool:devil_door",
            "tool:sacrifice",
            "tool:dice",
            "tool:open_secrets",
        ] + [f"type:{rt}" for rt in ROOM_TYPE_LIST]

    def current_item(self):
        items = self._category_items()
        if not items:
            return "rock"
        self.item_idx = self.item_idx % len(items)
        return items[self.item_idx]

    def snap_pos(self, x, y):
        px = clamp(float(x), PLAYABLE_LEFT + 30, PLAYABLE_RIGHT - 30)
        py = clamp(float(y), PLAYABLE_TOP + 30, PLAYABLE_BOTTOM - 30)
        if self.grid_snap:
            px = PLAYABLE_LEFT + 24 + round((px - (PLAYABLE_LEFT + 24)) / 48.0) * 48.0
            py = PLAYABLE_TOP + 24 + round((py - (PLAYABLE_TOP + 24)) / 48.0) * 48.0
            px = clamp(px, PLAYABLE_LEFT + 26, PLAYABLE_RIGHT - 26)
            py = clamp(py, PLAYABLE_TOP + 26, PLAYABLE_BOTTOM - 26)
        return px, py

    def _cat_rects(self):
        ox = get_world_offset_x()
        return [pygame.Rect(ox + 210 + i * 144, 14, 138, 26) for i in range(len(self.CATEGORIES))]

    def place_at(self, game, x, y):
        room = game.current_room
        player = game.player
        if room is None or player is None:
            return False
        px, py = self.snap_pos(x, y)
        item_key = self.current_item()

        if self.category == 0:
            room.obstacles.append(Obstacle(px, py, item_key))
            self.status_msg = f"+ {item_key}"
            return True
        if self.category == 1:
            room.enemies.append(create_enemy(item_key, px, py, game.floor_level, game.floor_modifier))
            room.cleared = False
            self.status_msg = f"+ enemy {item_key}"
            return True
        if self.category == 2:
            room.bosses.extend(spawn_boss_for_room(room, item_key, px, py, game.floor_level, game.floor_modifier))
            room.cleared = False
            self.status_msg = f"+ boss {item_key}"
            return True
        if self.category == 3:
            sub_k, val = item_key.split(":", 1)
            if sub_k == "npc":
                if val == "lore_monolith":
                    room.monoliths.append(LoreMonolith(px, py))
                else:
                    room.mystical_npcs.append(MysticalNPC(px, py, val))
            elif sub_k == "beggar":
                room.beggars.append(Beggar(px, py, val))
            elif sub_k == "machine":
                room.machines.append(Machine(px, py, val))
            elif sub_k == "keeper":
                room.shopkeepers.append(Shopkeeper(px, py, val))
            self.status_msg = f"+ {val}"
            return True
        if self.category == 4:
            if item_key.startswith("pedestal:"):
                mode = item_key.split(":", 1)[1]
                it = get_random_item(player.collected_ids)
                if mode == "devil":
                    room.pedestals.append(ItemPedestal(px, py, it, devil_cost=1))
                elif mode == "shop":
                    room.pedestals.append(ItemPedestal(px, py, it, price=15))
                else:
                    room.pedestals.append(ItemPedestal(px, py, it))
                self.status_msg = f"+ {tr_item_name(it)}"
            else:
                room.pickups.append(Pickup(px, py, item_key))
                self.status_msg = f"+ {item_key}"
            return True

        sub_k, val = item_key.split(":", 1)
        if sub_k == "type":
            convert_room_type(room, val, player.collected_ids, game.floor_level)
            self.status_msg = f"room -> {val}"
        elif val == "trapdoor":
            room.trapdoor_rect = pygame.Rect(int(px - 26), int(py - 26), 52, 52)
            self.status_msg = "+ trapdoor"
        elif val == "devil_door":
            avail = [d for d in ("N", "E", "W", "S") if d not in room.doors]
            room.devil_door = Door(avail[0] if avail else "N", (99, 99), target_type="devil", locked=False)
            self.status_msg = "+ devil door"
        elif val == "sacrifice":
            room.sacrifice_spike = SacrificeSpike(px, py)
            self.status_msg = "+ sacrifice spike"
        elif val == "dice":
            room.dice_floor = DiceFloor(px, py, random.randint(1, 6))
            self.status_msg = "+ dice floor"
        elif val == "open_secrets":
            for d in room.doors.values():
                if d.secret:
                    d.opened = True
            self.status_msg = "secret doors opened"
        return True

    def remove_nearest(self, game, x, y, max_dist=52.0):
        room = game.current_room
        if room is None:
            return False
        best_dist = float(max_dist)
        best_action = None

        pools = [
            (room.obstacles, lambda o: o.rect.center),
            (room.enemies, lambda e: (e.x, e.y)),
            (room.bosses, lambda b: (b.x, b.y)),
            (room.pickups, lambda p: (p.x, p.y)),
            (room.pedestals, lambda p: (p.x, p.y)),
            (room.beggars, lambda b: (b.x, b.y)),
            (room.shopkeepers, lambda s: (s.x, s.y)),
            (room.machines, lambda m: (m.x, m.y)),
            (room.monoliths, lambda m: (m.x, m.y)),
            (room.mystical_npcs, lambda n: (n.x, n.y)),
        ]
        for lst, pos_fn in pools:
            for obj in lst:
                ox, oy = pos_fn(obj)
                d = math.hypot(ox - x, oy - y)
                if d < best_dist:
                    best_dist = d
                    best_action = (lst, obj)

        if best_action is not None:
            lst, obj = best_action
            lst.remove(obj)
            self.status_msg = "- removed object"
            return True
        if room.sacrifice_spike is not None and math.hypot(room.sacrifice_spike.x - x, room.sacrifice_spike.y - y) < max_dist:
            room.sacrifice_spike = None
            return True
        if room.dice_floor is not None and math.hypot(room.dice_floor.x - x, room.dice_floor.y - y) < max_dist:
            room.dice_floor = None
            return True
        if room.trapdoor_rect is not None and math.hypot(room.trapdoor_rect.centerx - x, room.trapdoor_rect.centery - y) < max_dist:
            room.trapdoor_rect = None
            return True
        return False

    def handle_event(self, event, game):
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP) and hasattr(game, "_is_touch_mouse_event") and game._is_touch_mouse_event(event):
            return False
        ox = get_world_offset_x()
        if event.type == pygame.MOUSEMOTION:
            lx, ly = game._to_logical_pos(getattr(event, "pos", (0, 0)))
            self.hover_pos = (lx - ox, ly)
            return False
        if event.type == pygame.MOUSEWHEEL:
            items = self._category_items()
            if items:
                self.item_idx = (self.item_idx + (-1 if getattr(event, "y", 0) > 0 else 1)) % len(items)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            mx, my = game._to_logical_pos(getattr(event, "pos", (0, 0)))
            wx = mx - ox
            self.hover_pos = (wx, my)
            btn = getattr(event, "button", 0)
            if btn == 4:
                items = self._category_items()
                if items:
                    self.item_idx = (self.item_idx - 1) % len(items)
                return True
            if btn == 5:
                items = self._category_items()
                if items:
                    self.item_idx = (self.item_idx + 1) % len(items)
                return True
            if btn == 1:
                for i, rc in enumerate(self._cat_rects()):
                    if rc.collidepoint(mx, my):
                        self.category = i
                        self.item_idx = 0
                        return True
                self.place_at(game, wx, my)
                return True
            if btn == 3:
                self.remove_nearest(game, wx, my)
                return True
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_F2, pygame.K_ESCAPE):
                self.active = False
                return True
            if pygame.K_1 <= event.key <= pygame.K_6:
                self.category = event.key - pygame.K_1
                self.item_idx = 0
                return True
            if event.key == pygame.K_LEFTBRACKET:
                items = self._category_items()
                if items:
                    self.item_idx = (self.item_idx - 1) % len(items)
                return True
            if event.key == pygame.K_RIGHTBRACKET:
                items = self._category_items()
                if items:
                    self.item_idx = (self.item_idx + 1) % len(items)
                return True
            if event.key == pygame.K_g:
                self.grid_snap = not self.grid_snap
                return True
            if event.key == pygame.K_p:
                self.freeze_ai = not self.freeze_ai
                return True
            if event.key == pygame.K_c:
                if game.current_room is not None:
                    game.current_room.obstacles.clear()
                    game.current_room.enemies.clear()
                    game.current_room.bosses.clear()
                    game.current_room.cleared = True
                return True
        return False

    def draw(self, screen, ui, game):
        if not self.active:
            return
        lang = get_lang()
        ox = get_world_offset_x()
        if self.grid_snap:
            gx = PLAYABLE_LEFT + 24
            while gx < PLAYABLE_RIGHT - 16:
                pygame.draw.line(screen, (36, 36, 36), (ox + gx, PLAYABLE_TOP), (ox + gx, PLAYABLE_BOTTOM), 1)
                gx += 48
            gy = PLAYABLE_TOP + 24
            while gy < PLAYABLE_BOTTOM - 16:
                pygame.draw.line(screen, (36, 36, 36), (ox + PLAYABLE_LEFT, gy), (ox + PLAYABLE_RIGHT, gy), 1)
                gy += 48

        sx, sy = self.snap_pos(self.hover_pos[0], self.hover_pos[1])
        ghost = pygame.Rect(int(ox + sx - 22), int(sy - 22), 44, 44)
        pygame.draw.rect(screen, (220, 220, 220), ghost, 1, border_radius=5)
        draw_aa_circle(screen, (240, 240, 240), ox + sx, sy, 3.5)

        top_bar = get_panel_surf(892, 54, fill_lum=10, fill_alpha=220, border_lum=132, radius=8)
        screen.blit(top_bar, (ox + 194, 8))

        for i, ((en_lbl, ru_lbl), rc) in enumerate(zip(self.CATEGORIES, self._cat_rects())):
            sel = i == self.category
            pygame.draw.rect(screen, (236, 236, 236) if sel else (26, 26, 26), rc, border_radius=5)
            pygame.draw.rect(screen, (250, 250, 250) if sel else (82, 82, 82), rc, 1, border_radius=5)
            lbl = render_text_cached(ui.font_tiny, f"[{i + 1}] {(ru_lbl if lang == 'ru' else en_lbl)[:12]}", (12, 12, 12) if sel else PALETTE["text_main"])
            screen.blit(lbl, (rc.centerx - lbl.get_width() // 2, rc.y + 6))

        cur_key = self.current_item()
        items = self._category_items()
        ai_lbl = ("AI PAUSED [P]" if self.freeze_ai else "AI LIVE [P]") if lang == "en" else ("ИИ НА ПАУЗЕ [P]" if self.freeze_ai else "ИИ АКТИВЕН [P]")
        grid_lbl = ("GRID ON [G]" if self.grid_snap else "GRID FREE [G]") if lang == "en" else ("СЕТКА ВКЛ [G]" if self.grid_snap else "СЕТКА СВОБ [G]")
        info_txt = (
            f"ITEM [{self.item_idx + 1}/{len(items)}]: {cur_key.upper()}   |   [ / ] / Wheel   |   LMB Place  ·  RMB Erase   |   {grid_lbl}   ·   {ai_lbl}   ·   [F2] Exit"
        )
        info_s = render_text_cached(ui.font_tiny, info_txt, PALETTE["text_main"])
        screen.blit(info_s, (ox + 210, 44))


_BLOCKED_CODE_IMPORTS = frozenset({
    "os",
    "sys",
    "subprocess",
    "shutil",
    "socket",
    "urllib",
    "http",
    "requests",
    "pathlib",
    "ctypes",
})


class HiddenCodeEditor:
    """In-game monochrome Python code editor invoked strictly via console command `code_editor`.
    Includes AST syntax validation, restricted import check, and rollback snapshot stack."""

    DEFAULT_SOURCE = (
        "# DARKVAULT Hidden Script Buffer\n"
        "# Invoked only via console: /code_editor\n"
        "# Available vars: game, player, room, math, random\n"
        "player.coins = max(player.coins, 10)\n"
    )

    def __init__(self):
        self.open = False
        self.lines = self.DEFAULT_SOURCE.splitlines()
        self.backup_stack = []
        self.cursor_row = len(self.lines) - 1
        self.cursor_col = len(self.lines[-1]) if self.lines else 0
        self.scroll_row = 0
        self.status_msg = "READY — [F5] Run+Save  [F6] Rollback  [F9] Check  [ESC] Close"
        self.status_ok = True
        self._cursor_tick = 0.0

    def get_source(self):
        return "\n".join(self.lines)

    def set_source(self, text):
        raw_lines = str(text or "").replace("\r\n", "\n").split("\n")
        self.lines = raw_lines if raw_lines else [""]
        self.cursor_row = max(0, min(len(self.lines) - 1, self.cursor_row))
        self.cursor_col = max(0, min(len(self.lines[self.cursor_row]), self.cursor_col))

    def toggle(self, force=None):
        self.open = (not self.open) if force is None else bool(force)
        if self.open:
            try:
                pygame.key.start_text_input()
            except Exception:
                pass
        else:
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass

    def check_syntax(self, src=None):
        code = self.get_source() if src is None else str(src)
        try:
            tree = ast.parse(code, filename="<darkvault_code_editor>", mode="exec")
        except SyntaxError as exc:
            msg = f"SYNTAX ERROR line {exc.lineno}: {exc.msg}"
            self.status_msg = msg
            self.status_ok = False
            return False, msg
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in _BLOCKED_CODE_IMPORTS:
                        msg = f"BLOCKED IMPORT: '{root}' is disabled in safe code editor."
                        self.status_msg = msg
                        self.status_ok = False
                        return False, msg
            elif isinstance(node, ast.ImportFrom):
                root = (node.module or "").split(".")[0]
                if root in _BLOCKED_CODE_IMPORTS:
                    msg = f"BLOCKED IMPORT: '{root}' is disabled in safe code editor."
                    self.status_msg = msg
                    self.status_ok = False
                    return False, msg
        try:
            compile(tree, "<darkvault_code_editor>", "exec")
        except Exception as exc:
            msg = f"COMPILE ERROR: {exc}"
            self.status_msg = msg
            self.status_ok = False
            return False, msg
        msg = f"SYNTAX OK ({len(self.lines)} lines)."
        self.status_msg = msg
        self.status_ok = True
        return True, msg

    def apply(self, game):
        src = self.get_source()
        ok, msg = self.check_syntax(src)
        if not ok:
            return False, msg
        player = getattr(game, "player", None)
        snap_state = None
        if player is not None:
            snap_state = {
                "hp": player.hp,
                "max_hp": player.max_hp,
                "coins": player.coins,
                "damage": player.damage,
                "speed": player.speed,
            }
        self.backup_stack.append((list(self.lines), snap_state))
        if len(self.backup_stack) > 12:
            self.backup_stack = self.backup_stack[-12:]
        if hasattr(game, "mark_test_run"):
            game.mark_test_run("code_editor")
        safe_builtins = {
            k: getattr(builtins, k)
            for k in ("abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "len", "list", "max", "min", "range", "round", "set", "sorted", "str", "sum", "tuple", "zip")
            if hasattr(builtins, k)
        }
        env = {
            "__builtins__": safe_builtins,
            "game": game,
            "player": player,
            "room": getattr(game, "current_room", None),
            "math": math,
            "random": random,
        }
        try:
            exec(compile(src, "<darkvault_code_editor>", "exec"), env, env)
        except Exception as exc:
            self.status_msg = f"RUNTIME ERROR: {exc} (use [F6] Rollback)"
            self.status_ok = False
            return False, self.status_msg
        self.status_msg = "APPLIED OK — snapshot saved ([F6] Rollback)."
        self.status_ok = True
        return True, self.status_msg

    def rollback(self, game=None):
        if not self.backup_stack:
            self.status_msg = "NO SNAPSHOT TO ROLLBACK."
            self.status_ok = False
            return False, self.status_msg
        prev_lines, snap_state = self.backup_stack.pop()
        self.lines = list(prev_lines) if prev_lines else [""]
        self.cursor_row = min(self.cursor_row, len(self.lines) - 1)
        self.cursor_col = min(self.cursor_col, len(self.lines[self.cursor_row]))
        player = getattr(game, "player", None) if game is not None else None
        if player is not None and snap_state is not None:
            for k, v in snap_state.items():
                if hasattr(player, k):
                    setattr(player, k, v)
        self.status_msg = "ROLLED BACK TO PREVIOUS SNAPSHOT."
        self.status_ok = True
        return True, self.status_msg

    def handle_event(self, event, game):
        if not self.open:
            return False
        if event.type != pygame.KEYDOWN:
            return True
        k = event.key
        if k == pygame.K_ESCAPE:
            self.toggle(False)
            return True
        if k == pygame.K_F5:
            self.apply(game)
            return True
        if k == pygame.K_F6:
            self.rollback(game)
            return True
        if k == pygame.K_F9:
            self.check_syntax()
            return True
        line = self.lines[self.cursor_row]
        if k == pygame.K_UP:
            if self.cursor_row > 0:
                self.cursor_row -= 1
                self.cursor_col = min(self.cursor_col, len(self.lines[self.cursor_row]))
        elif k == pygame.K_DOWN:
            if self.cursor_row < len(self.lines) - 1:
                self.cursor_row += 1
                self.cursor_col = min(self.cursor_col, len(self.lines[self.cursor_row]))
        elif k == pygame.K_LEFT:
            if self.cursor_col > 0:
                self.cursor_col -= 1
            elif self.cursor_row > 0:
                self.cursor_row -= 1
                self.cursor_col = len(self.lines[self.cursor_row])
        elif k == pygame.K_RIGHT:
            if self.cursor_col < len(line):
                self.cursor_col += 1
            elif self.cursor_row < len(self.lines) - 1:
                self.cursor_row += 1
                self.cursor_col = 0
        elif k == pygame.K_HOME:
            self.cursor_col = 0
        elif k == pygame.K_END:
            self.cursor_col = len(line)
        elif k == pygame.K_RETURN:
            left, right = line[:self.cursor_col], line[self.cursor_col:]
            self.lines[self.cursor_row] = left
            self.lines.insert(self.cursor_row + 1, right)
            self.cursor_row += 1
            self.cursor_col = 0
        elif k == pygame.K_BACKSPACE:
            if self.cursor_col > 0:
                self.lines[self.cursor_row] = line[:self.cursor_col - 1] + line[self.cursor_col:]
                self.cursor_col -= 1
            elif self.cursor_row > 0:
                prev_len = len(self.lines[self.cursor_row - 1])
                self.lines[self.cursor_row - 1] += line
                del self.lines[self.cursor_row]
                self.cursor_row -= 1
                self.cursor_col = prev_len
        elif k == pygame.K_DELETE:
            if self.cursor_col < len(line):
                self.lines[self.cursor_row] = line[:self.cursor_col] + line[self.cursor_col + 1:]
            elif self.cursor_row < len(self.lines) - 1:
                self.lines[self.cursor_row] += self.lines.pop(self.cursor_row + 1)
        elif k == pygame.K_TAB:
            self.lines[self.cursor_row] = line[:self.cursor_col] + "    " + line[self.cursor_col:]
            self.cursor_col += 4
        else:
            uc = getattr(event, "unicode", "")
            if uc and uc.isprintable() and len(line) < 120:
                self.lines[self.cursor_row] = line[:self.cursor_col] + uc + line[self.cursor_col:]
                self.cursor_col += 1
        vis_rows = 18
        if self.cursor_row < self.scroll_row:
            self.scroll_row = self.cursor_row
        elif self.cursor_row >= self.scroll_row + vis_rows:
            self.scroll_row = self.cursor_row - vis_rows + 1
        return True

    def draw(self, screen, ui):
        if not self.open:
            return
        self._cursor_tick += 1.0
        vw = get_view_width()
        pw = min(980, vw - 64)
        ph = 490
        px = (vw - pw) // 2
        py = (SCREEN_HEIGHT - ph) // 2
        screen.blit(get_panel_surf(pw, ph, fill_lum=8, fill_alpha=246, border_lum=190, radius=10), (px, py))
        hdr = render_text_cached(
            ui.font_tiny,
            "HIDDEN CODE EDITOR (/code_editor)   |   [F5] APPLY   [F6] ROLLBACK   [F9] SYNTAX CHECK   [ESC] CLOSE",
            (230, 230, 230),
        )
        screen.blit(hdr, (px + 18, py + 12))
        box = pygame.Rect(px + 16, py + 36, pw - 32, ph - 82)
        pygame.draw.rect(screen, (14, 14, 14), box, border_radius=6)
        pygame.draw.rect(screen, (78, 78, 78), box, 1, border_radius=6)
        vis_rows = 18
        show_cur = int(self._cursor_tick * 0.08) % 2 == 0
        for i in range(vis_rows):
            r_idx = self.scroll_row + i
            if r_idx >= len(self.lines):
                break
            ry = box.y + 8 + i * 22
            ln_s = render_text_cached(ui.font_tiny, f"{r_idx + 1:02d}", (96, 96, 96))
            screen.blit(ln_s, (box.x + 8, ry + 2))
            txt = self.lines[r_idx]
            if r_idx == self.cursor_row and show_cur:
                txt = txt[:self.cursor_col] + "|" + txt[self.cursor_col:]
            code_s = render_text_cached(ui.font_small, txt[:108], (238, 238, 238))
            screen.blit(code_s, (box.x + 36, ry))
        st_col = (242, 242, 242) if self.status_ok else (188, 188, 188)
        st_bar = pygame.Rect(px + 16, py + ph - 36, pw - 32, 24)
        pygame.draw.rect(screen, (22, 22, 22), st_bar, border_radius=4)
        pygame.draw.rect(screen, (128, 128, 128) if self.status_ok else (228, 228, 228), st_bar, 1, border_radius=4)
        st_s = render_text_cached(ui.font_tiny, f"{self.status_msg}   |   Snapshots: {len(self.backup_stack)}"[:120], st_col)
        screen.blit(st_s, (st_bar.x + 10, st_bar.y + 5))

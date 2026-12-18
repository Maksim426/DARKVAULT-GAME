"""
DARKVAULT («Подземелье Тьмы») — система Присяг, Договоров и Карателей Нарушения (Alpha 2.3).
Каждая присяга даёт мощный бонус взамен на строгое правило забега.
При нарушении правила бонус снимается, накладывается проклятие, и в зал призывается Каратель.
"""

import math
import random

from enemy import create_enemy
from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    clamp,
)
from sound import play_sound

OATH_REGISTRY = {
    "ash_blade": {
        "id": "ash_blade",
        "name_ru": "Присяга Пепельного Клинка",
        "name_en": "Oath of the Ash Blade",
        "bonus_ru": "+2.4 Урон, +15% Крит, +1 Чёрное сердце",
        "bonus_en": "+2.4 DMG, +15% Crit, +1 Black Heart",
        "rule_ru": "Запрещено лечить красные сердца",
        "rule_en": "Never heal red hearts",
        "rule_key": "no_heal_red",
        "curse_ru": "Пепельная Казнь (-1.2 Урон до искупления)",
        "curse_en": "Ash Execution (-1.2 DMG until cleansed)",
        "dmg_bonus": 2.4,
        "crit_bonus": 0.15,
        "black_hp": 2,
    },
    "silent_step": {
        "id": "silent_step",
        "name_ru": "Присяга Безмолвного Шага",
        "name_en": "Oath of the Silent Step",
        "bonus_ru": "+0.9 Скорость, +25% темп огня, +Фонарь",
        "bonus_en": "+0.9 Speed, +25% Fire Rate, +Lantern",
        "rule_ru": "Запрещено ставить бомбы",
        "rule_en": "Never place a bomb",
        "rule_key": "no_bombs",
        "curse_ru": "След Преследователя (-0.5 Скорость + Мрак)",
        "curse_en": "Stalker's Hex (-0.5 Speed & Blindness)",
        "speed_bonus": 0.9,
        "fire_delay_mult": 0.78,
        "lantern_bonus": 0.45,
    },
    "gilded_scale": {
        "id": "gilded_scale",
        "name_ru": "Договор Золотой Весы",
        "name_en": "Pact of the Gilded Scale",
        "bonus_ru": "+12 Монет, Скидка 50%, урон от золота",
        "bonus_en": "+12 Coins, 50% Shop Discount, Gold DMG",
        "rule_ru": "Не опускаться ниже 10 монет",
        "rule_en": "Never drop below 10 coins",
        "rule_key": "min_10_coins",
        "curse_ru": "Долговое Клеймо (-1.0 Урон)",
        "curse_en": "Debt Brand (-1.0 DMG)",
        "coins_grant": 12,
        "coin_dmg_scale": 0.04,
    },
    "iron_resolve": {
        "id": "iron_resolve",
        "name_ru": "Присяга Железной Стойкости",
        "name_en": "Oath of Iron Resolve",
        "bonus_ru": "+2 Макс. сердца, +35% пробивания брони, +1 Душа",
        "bonus_en": "+2 Max Hearts, +35% Armor Pierce, +1 Soul",
        "rule_ru": "Не использовать рывок (Dash) в бою",
        "rule_en": "No Dash during active combat",
        "rule_key": "no_combat_dash",
        "curse_ru": "Оковы Нарушителя (Замедление + -1 Сердце)",
        "curse_en": "Fetters of Iron (Snared & -1 Heart)",
        "max_hp_bonus": 4,
        "armor_pierce": 0.35,
        "soul_hp": 2,
    },
    "unbroken_streak": {
        "id": "unbroken_streak",
        "name_ru": "Обет Непрерывной Серии",
        "name_en": "Vow of Unbroken Streak",
        "bonus_ru": "Мин. комбо x5, +30% Резонанс, +Заряд активки",
        "bonus_en": "Min x5 Combo, +30% Resonance, +Active Charge",
        "rule_ru": "Не активировать реликвию в бою",
        "rule_en": "Never trigger Active Relic in combat",
        "rule_key": "no_active_combat",
        "curse_ru": "Сломленный Импульс (Печать реликвий)",
        "curse_en": "Shattered Streak (Relics Sealed)",
        "combo_floor": 5,
        "resonance_mult": 1.30,
    },
}


def spawn_oath_punisher(player, room, floor_level=1):
    """Spawn a relentless elite Oathbreaker Punisher enemy into the room."""
    if room is None:
        return None
    px = float(getattr(player, "x", (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5))
    py = float(getattr(player, "y", (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5))
    ang = random.uniform(0.0, math.pi * 2.0)
    sx = clamp(px + math.cos(ang) * 185.0, PLAYABLE_LEFT + 34.0, PLAYABLE_RIGHT - 34.0)
    sy = clamp(py + math.sin(ang) * 145.0, PLAYABLE_TOP + 34.0, PLAYABLE_BOTTOM - 34.0)
    en_type = random.choice(("abyss_leaper", "whispering_phantom", "obsidian_automaton"))
    pun = create_enemy(en_type, sx, sy, max(2, int(floor_level) + 1), getattr(room, "floor_modifier", None))
    pun.hp = pun.max_hp = round(pun.max_hp * 1.45, 1)
    pun.speed *= 1.15
    pun.is_oath_punisher = True
    room.enemies.append(pun)
    room.cleared = False
    for d in getattr(room, "doors", {}).values():
        d.opened = False
    return pun


class OathManager:
    """Manages active Oaths/Pacts, rule enforcement, curses, and Punisher spawns."""

    def __init__(self):
        self.active_oaths = set()
        self.broken_oaths = set()
        self.cursed_oaths = set()
        self.punishers_spawned = 0
        self.last_violation_banner = None

    def reset(self):
        self.active_oaths.clear()
        self.broken_oaths.clear()
        self.cursed_oaths.clear()
        self.punishers_spawned = 0
        self.last_violation_banner = None

    def has_oath(self, oath_id):
        return oath_id in self.active_oaths

    def has_curse(self):
        return len(self.cursed_oaths) > 0

    def pledge(self, oath_id, player, lang="ru"):
        spec = OATH_REGISTRY.get(oath_id)
        if spec is None or player is None:
            return (False, "")
        if oath_id in self.active_oaths or oath_id in self.broken_oaths:
            return (False, spec["name_en"] if lang == "en" else spec["name_ru"])

        self.active_oaths.add(oath_id)
        if oath_id == "ash_blade":
            player.damage = round(player.damage + spec["dmg_bonus"], 2)
            player.black_hp += spec["black_hp"]
        elif oath_id == "silent_step":
            player.speed = round(player.speed + spec["speed_bonus"], 2)
            player.lantern_bonus = min(1.85, float(getattr(player, "lantern_bonus", 1.0)) + spec["lantern_bonus"])
            player.lantern_fuel = min(1.85, float(getattr(player, "lantern_fuel", 1.0)) + spec["lantern_bonus"])
        elif oath_id == "gilded_scale":
            player.coins += spec["coins_grant"]
            player.has_steam_sale = True
        elif oath_id == "iron_resolve":
            player.max_hp += spec["max_hp_bonus"]
            player.hp = min(player.max_hp, player.hp + spec["max_hp_bonus"])
            player.soul_hp += spec["soul_hp"]
        elif oath_id == "unbroken_streak":
            if hasattr(player, "combo") and player.combo.count < spec["combo_floor"]:
                player.combo.set_value(spec["combo_floor"])
            if hasattr(player, "recharge_active"):
                player.recharge_active(full=False)

        play_sound("item")
        nm = spec["name_en"] if lang == "en" else spec["name_ru"]
        return (True, nm)

    def get_modifiers(self, player=None):
        crit_b = 0.0
        ap_b = 0.0
        fd_mult = 1.0
        coin_dmg = 0.0
        combo_floor = 0
        res_mult = 1.0
        dmg_flat = 0.0

        if "ash_blade" in self.active_oaths:
            crit_b += OATH_REGISTRY["ash_blade"]["crit_bonus"]
        if "silent_step" in self.active_oaths:
            fd_mult *= OATH_REGISTRY["silent_step"]["fire_delay_mult"]
        if "gilded_scale" in self.active_oaths and player is not None:
            coin_dmg += min(4.0, float(getattr(player, "coins", 0)) * OATH_REGISTRY["gilded_scale"]["coin_dmg_scale"])
        if "iron_resolve" in self.active_oaths:
            ap_b += OATH_REGISTRY["iron_resolve"]["armor_pierce"]
        if "unbroken_streak" in self.active_oaths:
            combo_floor = max(combo_floor, OATH_REGISTRY["unbroken_streak"]["combo_floor"])
            res_mult *= OATH_REGISTRY["unbroken_streak"]["resonance_mult"]

        # Apply curse penalties if oaths were violated
        if "ash_blade" in self.cursed_oaths:
            dmg_flat -= 1.2
        if "gilded_scale" in self.cursed_oaths:
            dmg_flat -= 1.0

        return {
            "crit_bonus": crit_b,
            "armor_pierce": ap_b,
            "fire_delay_mult": fd_mult,
            "coin_dmg_bonus": coin_dmg,
            "combo_floor": combo_floor,
            "resonance_mult": res_mult,
            "dmg_penalty": dmg_flat,
            "curse_count": len(self.cursed_oaths),
        }

    def check_violation(self, event_name, player, room=None, floor_level=1, lang="ru"):
        """Check if event_name breaks an active oath. Returns list of broken oath IDs."""
        if not self.active_oaths or player is None:
            return []
        broken_now = []
        for oid in list(self.active_oaths):
            spec = OATH_REGISTRY.get(oid)
            if spec is None:
                continue
            rk = spec["rule_key"]
            violated = False
            if rk == "no_heal_red" and event_name == "heal_red":
                violated = True
            elif rk == "no_bombs" and event_name == "place_bomb":
                violated = True
            elif rk == "min_10_coins" and event_name == "coins_update" and int(getattr(player, "coins", 0)) < 10:
                violated = True
            elif rk == "no_combat_dash" and event_name == "combat_dash":
                violated = True
            elif rk == "no_active_combat" and event_name == "active_used_combat":
                violated = True

            if not violated:
                continue

            self.active_oaths.discard(oid)
            self.broken_oaths.add(oid)
            self.cursed_oaths.add(oid)
            broken_now.append(oid)

            # Revert granted stat boosts & apply Oathbreaker curse
            if oid == "ash_blade":
                player.damage = max(1.5, round(player.damage - spec["dmg_bonus"], 2))
                if hasattr(player, "apply_combat_debuff"):
                    player.apply_combat_debuff("sealed", 150.0)
            elif oid == "silent_step":
                player.speed = max(2.2, round(player.speed - spec["speed_bonus"] - 0.35, 2))
                if hasattr(player, "apply_combat_debuff"):
                    player.apply_combat_debuff("blind", 120.0)
            elif oid == "gilded_scale":
                if "steam_sale" not in getattr(player, "collected_ids", ()):
                    player.has_steam_sale = False
                if hasattr(player, "apply_combat_debuff"):
                    player.apply_combat_debuff("inverted", 90.0)
            elif oid == "iron_resolve":
                player.max_hp = max(2, player.max_hp - 2)
                player.hp = min(player.hp, player.max_hp)
                if hasattr(player, "apply_combat_debuff"):
                    player.apply_combat_debuff("snared", 140.0)
            elif oid == "unbroken_streak":
                if hasattr(player, "combo"):
                    player.combo.break_on_damage()
                if hasattr(player, "apply_combat_debuff"):
                    player.apply_combat_debuff("sealed", 180.0)

            spawn_oath_punisher(player, room, floor_level=floor_level)
            self.punishers_spawned += 1
            play_sound("hurt")
            onm = spec["name_en"] if lang == "en" else spec["name_ru"]
            cnm = spec["curse_en"] if lang == "en" else spec["curse_ru"]
            hdr = f"ПРИСЯГА НАРУШЕНА: {onm}" if lang == "ru" else f"OATH BROKEN: {onm}"
            sub = f"Каратель призван · {cnm}" if lang == "ru" else f"Punisher Summoned · {cnm}"
            self.last_violation_banner = (hdr, sub)

        return broken_now

    def cleanse_curses(self, player=None, lang="ru"):
        count = len(self.cursed_oaths)
        if count <= 0:
            return (False, "")
        if "silent_step" in self.cursed_oaths and player is not None:
            player.speed = round(player.speed + 0.35, 2)
        self.cursed_oaths.clear()
        if player is not None:
            player.sealed_timer = 0.0
            player.snared_timer = 0.0
            player.inverted_timer = 0.0
            player.blind_timer = 0.0
            player.soul_hp += 2
        play_sound("haggle_ok")
        msg = "Проклятие Нарушителя снято!" if lang == "ru" else "Oathbreaker Curse Cleansed!"
        return (True, msg)

    def get_summary_lines(self, lang="ru"):
        lines = []
        for oid in sorted(self.active_oaths):
            sp = OATH_REGISTRY.get(oid)
            if sp:
                nm = sp["name_en"] if lang == "en" else sp["name_ru"]
                rl = sp["rule_en"] if lang == "en" else sp["rule_ru"]
                lines.append(("active", f"{nm}: {rl}"))
        for oid in sorted(self.cursed_oaths):
            sp = OATH_REGISTRY.get(oid)
            if sp:
                cm = sp["curse_en"] if lang == "en" else sp["curse_ru"]
                lines.append(("curse", cm))
        return lines

    def to_dict(self):
        return {
            "active_oaths": sorted(self.active_oaths),
            "broken_oaths": sorted(self.broken_oaths),
            "cursed_oaths": sorted(self.cursed_oaths),
            "punishers_spawned": int(self.punishers_spawned),
        }

    def from_dict(self, data):
        if not isinstance(data, dict):
            self.reset()
            return
        self.active_oaths = set(str(x) for x in data.get("active_oaths", []) if x in OATH_REGISTRY)
        self.broken_oaths = set(str(x) for x in data.get("broken_oaths", []) if x in OATH_REGISTRY)
        self.cursed_oaths = set(str(x) for x in data.get("cursed_oaths", []) if x in OATH_REGISTRY)
        self.punishers_spawned = int(data.get("punishers_spawned", 0))
        self.last_violation_banner = None

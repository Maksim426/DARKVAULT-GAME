"""
DARKVAULT («Подземелье Тьмы») — единый источник данных, живая анимированная сцена
просмотра героя и полноэкранный экран выбора персонажа (синхронизировано с Энциклопедией).
"""

import math
import pygame

from bullet import Projectile
from hero_visuals import (
    HERO_SILHOUETTES,
    HERO_WEAPON_PROFILES,
    draw_humanoid_hero,
    get_hero_weapon_profile,
)
from heroes import (
    HERO_ROSTER,
    count_unlocked_heroes,
    get_hero,
    get_hero_unlock_progress,
    get_hero_unlock_text,
    is_hero_unlocked,
)
from i18n import get_lang, tr
from items import ITEM_REGISTRY, tr_item_name
from settings import (
    PALETTE,
    blit_text_fitted,
    clamp,
    draw_aa_circle,
    draw_aa_ellipse,
    draw_aa_poly,
    draw_aa_ring,
    fit_text_surf,
    get_glow_surf,
    get_panel_surf,
    get_particle_surf,
    get_shadow_surf,
    get_world_offset_x,
    gray,
    render_text_cached,
)


ANIM_MODES = ("idle", "move", "dash", "attack")

ANIM_MODE_LABELS = {
    "idle": ("СТОЙКА", "IDLE"),
    "move": ("ШАГ", "MOVE"),
    "dash": ("РЫВОК", "DASH"),
    "attack": ("АТАКА", "ATTACK"),
}

ARCHETYPE_LABELS = {
    "trenchcoat": ("Стрелок / Следопыт", "Ranger / Tracker"),
    "plate": ("Страж / Бастион", "Warden / Bastion"),
    "robe": ("Мистик / Провидец", "Mystic / Seer"),
    "rogue": ("Тень / Ловкач", "Shadow / Rogue"),
    "vestment": ("Хранитель / Жрец", "Keeper / Cleric"),
    "shroud": ("Призрак / Вестник", "Specter / Herald"),
    "duelist": ("Дуэлянт / Клинок", "Duelist / Blade"),
    "alchemist": ("Алхимик / Тактик", "Alchemist / Tactician"),
    "skeleton": ("Ревенант / Жнец", "Revenant / Reaper"),
}

WEAPON_STYLE_LABELS = {
    "bolt": ("Пробивной болт", "Piercing Bolt"),
    "lance": ("Тяжёлое копьё", "Heavy Lance"),
    "stiletto": ("Стилет тени", "Shadow Stiletto"),
    "chrono_needle": ("Игла времени", "Chrono Needle"),
    "rapier": ("Шпага казни", "Execution Rapier"),
    "radiant_spear": ("Лучевое копьё", "Radiant Spear"),
    "dagger": ("Кинжал засады", "Ambush Dagger"),
    "crescent_blade": ("Дуговой клинок", "Crescent Blade"),
    "katana_arc": ("Рассекающая дуга", "Katana Arc"),
    "scythe": ("Коса-бумеранг", "Scythe Boomerang"),
    "pulse_wave": ("Импульсная волна", "Pulse Wave"),
    "shock_wave": ("Ударная волна", "Shock Wave"),
    "soul_pulse": ("Импульс души", "Soul Pulse"),
    "prism_ray": ("Призменный луч", "Prism Ray"),
    "coin_shot": ("Залп монет", "Coin Salvo"),
    "venom_flask": ("Колба яда", "Venom Flask"),
    "spark_orb": ("Сфера искр", "Spark Orb"),
    "echo_bolt": ("Эхо-заряд", "Echo Bolt"),
    "bone_cleaver": ("Костяной тесак", "Bone Cleaver"),
    "arc_trident": ("Грозовой трезубец", "Arc Trident"),
    "brimstone_lance": ("Серное копьё", "Brimstone Lance"),
    "void_vortex": ("Вихрь пустоты", "Void Vortex"),
    "default": ("Боевой заряд", "Combat Charge"),
}

HERO_EXTRA_EN = {
    "isaac": ("Ashen Drifter", "Balanced delver: every 4th shot fires a piercing Ash Bolt (+45% DMG). Starts with Reforge Cube."),
    "magdalene": ("Bloodwarden", "4 Red Hearts, 1 protective orbital, Chalice of Life healing, and Crimson Aegis poise."),
    "cain": ("Shadow Rogue", "High speed, innate wall-ricochet shots, 22% crit chance (1.75x DMG), and +2 Luck."),
    "judas": ("Eclipse Executioner", "Glass-cannon duelist with high base DMG, Tome of Fury, and 18% critical execution chance."),
    "azazel": ("Brimstone Herald", "Innate flight over pits, 3 Black Hearts, piercing sulfur waves, and close-range chain arcs."),
    "lost": ("Hollow Specter", "Flight, spectral-piercing twin salvo, and Shield Mantle per room—1 unshielded hit is lethal."),
    "eve": ("Raven Witch", "Blood Blade + homing shadow feathers; at 1 red heart unleashes Eclipse Form surge."),
    "samson": ("Iron Berserker", "Scarred Fury (+0.75 DMG per hit taken on the floor) and a crushing dash-strike."),
    "lazarus": ("Ashborn", "Second Wind resurrection with shockwave, piercing bolts, and massive post-revive power."),
    "eden": ("Chaos Seer", "Randomized stats, active/passive relics, and a random combat gift each run."),
    "lilith": ("Echo Summoner", "Fires homing bolts through an Echo Familiar; Echo Box doubles familiars for the room."),
    "apollyon": ("Void Devourer", "Absorbs unwanted relics into permanent stats and fires piercing gravity-vortex shots."),
    "bethany": ("Spark Weaver", "Grimoire of Sparks spawns orbital wisps that intercept bullets, plus spectral shots."),
    "forgotten": ("Bone Sentinel", "Heavy bone scythe cleave shredding foes and bullets alike; high base DMG and poise."),
    "keeper": ("Gilded Specter", "Triple salvo + Gilded Token. Damage scales with coins held; every 5 coins heals Soul HP."),
    "nocturne": ("Shadow Blinker", "Spectral bouncing shots & rapid dash unleashing 4 spectral needles + blast."),
    "chrono": ("Time Warden", "Slows enemy bullets & Pocket Watch freezes all foes in the room for 4 seconds."),
    "alchemist": ("Plague Brewer", "Splitting poison shots, explosion healing, 4 bombs & Philosopher Vial."),
    "warden": ("Iron Bastion", "4 Red Hearts, Holy Mantle, 2 orbitals & Iron Vow knockback shockwave."),
    "veil": ("Phantom Stalker", "Extended stealth [V], x2.5 ambush strikes, and piercing dash-strike."),
    "maelstrom": ("Storm Herald", "Launches gravity-vortex orbs and chain lightning arcs that pull foes together."),
    "seraph": ("Fallen Seraph", "Flight, homing radiant shots, bright lantern & Soul HP regen every 2 rooms."),
}


def _wrap_text(text, font, max_w):
    words = str(text or "").split()
    lines = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if font.size(test)[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def get_hero_display_info(hero_or_id, lang="ru"):
    """Return canonical localized display data shared by Hero Select and Codex."""
    hero = get_hero(hero_or_id) if isinstance(hero_or_id, str) else hero_or_id
    hid = hero["id"]
    is_en = lang == "en"
    ex = HERO_EXTRA_EN.get(hid, (hero.get("title", ""), hero.get("desc", "")))

    name = hero.get("name_en", hero["name"]) if is_en else hero["name"]
    title = ex[0] if is_en else hero["title"]
    lore = ex[1] if is_en else hero["desc"]

    sil = HERO_SILHOUETTES.get(hid, HERO_SILHOUETTES["isaac"])
    arch_key = sil.get("arch", "trenchcoat")
    arch_pair = ARCHETYPE_LABELS.get(arch_key, ("Странник", "Wanderer"))
    archetype = arch_pair[1] if is_en else arch_pair[0]

    wpn = get_hero_weapon_profile(hid)
    weapon_name = wpn["name_en"] if is_en else wpn["name_ru"]
    weapon_desc = wpn["desc_en"] if is_en else wpn["desc_ru"]
    w_style = wpn.get("style", "default")
    ws_pair = WEAPON_STYLE_LABELS.get(w_style, WEAPON_STYLE_LABELS["default"])
    weapon_style_label = ws_pair[1] if is_en else ws_pair[0]

    active_id = hero.get("starting_active")
    active_it = ITEM_REGISTRY.get(active_id) if active_id else None
    passives = [tr_item_name(ITEM_REGISTRY[pid]) for pid in hero.get("starting_passive", []) if pid in ITEM_REGISTRY]
    act_str = tr_item_name(active_it) if active_it else ("None" if is_en else "Нет")
    pas_str = ", ".join(passives) if passives else ("None" if is_en else "Нет")

    traits = []
    if hero.get("has_flight"):
        traits.append("Flight" if is_en else "Полёт")
    if hero.get("has_piercing") or "piercing" in wpn.get("flags", ()):
        traits.append("Piercing" if is_en else "Пронзание")
    if "bouncing" in wpn.get("flags", ()):
        traits.append("Ricochet" if is_en else "Рикошет")
    if "homing" in wpn.get("flags", ()):
        traits.append("Homing" if is_en else "Наведение")
    if "spectral" in wpn.get("flags", ()):
        traits.append("Spectral" if is_en else "Призрачный")
    if "chain_arc" in wpn.get("flags", ()):
        traits.append("Chain Arc" if is_en else "Цепная дуга")
    if "vortex" in wpn.get("flags", ()):
        traits.append("Vortex" if is_en else "Вихрь")
    if "poison" in wpn.get("flags", ()):
        traits.append("Venom" if is_en else "Яд")
    if "boomerang" in wpn.get("flags", ()):
        traits.append("Boomerang" if is_en else "Бумеранг")
    if hid == "eden":
        traits.append("Randomized" if is_en else "Случайный старт")
    if hid == "lost":
        traits.append("1-Hit Fragile" if is_en else "Смерть от 1 удара")
    trait_str = " · ".join(traits[:4]) if traits else ("Standard charges" if is_en else "Стандартные заряды")

    total_hp = int(hero["hp"]) + int(hero["soul_hp"]) + int(hero["black_hp"])
    hp_hearts = total_hp / 2.0
    hp_detail = f"{hero['hp']} / {hero['soul_hp']}S / {hero['black_hp']}B"

    dmg = float(hero["damage"])
    fire_delay = float(hero["fire_delay"])
    speed = float(hero["speed"])
    shot_speed = float(hero["shot_speed"])
    shot_range = float(hero["shot_range"])
    rof = round(60.0 / max(4.0, fire_delay), 2)

    stats_rows = [
        ("HP / HEARTS" if is_en else "ОЗ / ЩИТЫ", hp_detail),
        ("DMG / DELAY" if is_en else "УРОН / ТЕМП", f"{dmg:.1f}  ·  {int(round(fire_delay))}"),
        ("SPD / RANGE" if is_en else "СКОР. / ДАЛЬН.", f"{speed:.1f}  ·  {int(round(shot_range))}"),
        ("RESOURCES" if is_en else "ПРИПАСЫ", f"{hero['coins']}C · {hero['bombs']}B · {hero['keys']}K · LCK {hero['luck']}"),
    ]

    stat_bars = [
        ("HP" if is_en else "ОЗ / ЩИТЫ", f"{hp_hearts:.1f}".rstrip("0").rstrip(".") + f" ({hp_detail})", clamp(total_hp / 10.0, 0.08, 1.0)),
        ("DMG" if is_en else "УРОН", f"{dmg:.1f}  (×{wpn['dmg_mult']:.2f})", clamp((dmg * wpn["dmg_mult"]) / 6.5, 0.12, 1.0)),
        ("RATE" if is_en else "ТЕМП", f"{rof:.1f}/s  (del {int(round(fire_delay))})", clamp((26.0 - fire_delay) / 18.0, 0.14, 1.0)),
        ("SPEED" if is_en else "СКОРОСТЬ", f"{speed:.2f}", clamp((speed - 2.2) / 3.0, 0.15, 1.0)),
        ("RANGE" if is_en else "ДАЛЬНОСТЬ", f"{int(round(shot_range * wpn['range_mult']))}", clamp((shot_range * wpn["range_mult"]) / 540.0, 0.16, 1.0)),
    ]

    ability_line = (
        f"WEAPON: {weapon_name} — {weapon_desc}  |  ACTIVE: {act_str}  |  PASSIVE: {pas_str}  |  TRAITS: {trait_str}"
        if is_en
        else f"ОРУЖИЕ: {weapon_name} — {weapon_desc}  |  АКТИВНАЯ: {act_str}  |  ПАССИВНАЯ: {pas_str}  |  ОСОБЕННОСТЬ: {trait_str}"
    )

    return {
        "hero": hero,
        "id": hid,
        "name": name,
        "title": title,
        "archetype": archetype,
        "arch_key": arch_key,
        "lore": lore,
        "weapon": wpn,
        "weapon_name": weapon_name,
        "weapon_desc": weapon_desc,
        "weapon_style": w_style,
        "weapon_style_label": weapon_style_label,
        "active_str": act_str,
        "passive_str": pas_str,
        "traits": traits,
        "trait_str": trait_str,
        "hp_hearts": hp_hearts,
        "hp_detail": hp_detail,
        "damage": dmg,
        "fire_delay": fire_delay,
        "rof": rof,
        "speed": speed,
        "shot_speed": shot_speed,
        "shot_range": shot_range,
        "coins": hero["coins"],
        "bombs": hero["bombs"],
        "keys": hero["keys"],
        "luck": hero["luck"],
        "stats_rows": stats_rows,
        "stat_bars": stat_bars,
        "ability_line": ability_line,
        "footer": f"ТЕГ: {hid.upper()}  ·  SHOT SPD {shot_speed:.1f}  ·  {archetype.upper()}" if not is_en else f"TAG: {hid.upper()}  ·  SHOT SPD {shot_speed:.1f}  ·  {archetype.upper()}",
    }


class HeroStagePreview:
    """Live animated noir stage rendering a humanoid hero and live weapon attacks."""

    def __init__(self, hero_id="isaac", mode="idle", auto_demo=False):
        self.hero_id = hero_id
        self.mode = mode if mode in ANIM_MODES else "idle"
        self.auto_demo = bool(auto_demo)
        self.auto_timer = 0.0
        self.age = 0.0
        self.walk_phase = 0.0
        self.floor_scroll = 0.0
        self.dash_cycle = 0.0
        self.dash_active = False
        self.dash_offset = 0.0
        self.afterimages = []
        self.attack_timer = 0.0
        self.attack_cooldown = 0.0
        self.attack_duration = 16.0
        self.swing_dir = 1.0
        self.shot_counter = 0
        self.muzzle_flash = 0.0
        self.target_hit_flash = 0.0
        self.projectiles = []
        self.sparks = []
        self.dust = []
        self.cloak_nodes = []
        self._last_stage_w = 360.0

    def set_hero(self, hero_id, reset_mode=False):
        if hero_id != self.hero_id:
            self.hero_id = hero_id
            self.projectiles.clear()
            self.sparks.clear()
            self.dust.clear()
            self.afterimages.clear()
            self.cloak_nodes.clear()
            self.attack_timer = 0.0
            self.attack_cooldown = 8.0 if self.mode == "attack" else 0.0
            self.muzzle_flash = 0.0
            self.target_hit_flash = 0.0
            self.shot_counter = 0
            self.dash_cycle = 0.0
            self.dash_offset = 0.0
            if reset_mode:
                self.mode = "idle"

    def set_mode(self, mode, disable_auto=True):
        if mode not in ANIM_MODES:
            return
        self.mode = mode
        if disable_auto:
            self.auto_demo = False
        self.dash_cycle = 0.0
        self.dash_offset = 0.0
        self.dash_active = False
        if mode == "attack":
            self.attack_cooldown = 2.0
            self.trigger_attack()

    def trigger_attack(self):
        hero = get_hero(self.hero_id)
        wpn = get_hero_weapon_profile(self.hero_id)
        self.swing_dir = -self.swing_dir
        self.attack_duration = max(12.0, min(24.0, float(hero["fire_delay"]) * 0.95))
        self.attack_timer = self.attack_duration
        self.muzzle_flash = 8.0
        self.shot_counter += 1

        flags = set(wpn.get("flags", ()))
        pierce_every = int(wpn.get("pierce_every", 0) or 0)
        is_special_pierce = pierce_every > 0 and (self.shot_counter % pierce_every == 0)

        base_count = 1 + int(wpn.get("extra_count", 0) or 0)
        count = max(1, min(5, base_count))
        spread_base = 0.17 * float(wpn.get("spread_mult", 1.0) or 1.0)
        spd = max(4.2, min(11.5, float(hero["shot_speed"]) * float(wpn.get("speed_mult", 1.0)) * 0.85))
        rad = max(5.5, min(14.0, 7.5 + float(wpn.get("radius_bonus", 0.0)) * 1.15))
        max_rng = max(150.0, min(310.0, self._last_stage_w * 0.66))

        for i in range(count):
            ang = 0.0
            if count > 1:
                ang = (i - (count - 1) * 0.5) * spread_base
            vx = math.cos(ang) * spd
            vy = math.sin(ang) * spd
            p = Projectile(
                0.0,
                0.0,
                vx,
                vy,
                damage=float(hero["damage"]) * float(wpn.get("dmg_mult", 1.0)),
                max_range=max_rng,
                radius=rad + (1.6 if is_special_pierce else 0.0),
                color=hero.get("color_shot", (236, 236, 236)),
                piercing=bool(hero.get("has_piercing") or "piercing" in flags or is_special_pierce),
                bouncing="bouncing" in flags,
                homing="homing" in flags,
                splitting="splitting" in flags,
                spectral="spectral" in flags,
                poison="poison" in flags,
                holy="holy" in flags,
                bone="bone" in flags,
                boomerang="boomerang" in flags,
                shockwave="shockwave" in flags,
                vortex="vortex" in flags,
                chain_arc="chain_arc" in flags,
                ambush="ambush" in flags,
                weapon_style=wpn.get("style", "default"),
                wave_amp=float(wpn.get("wave_amp", 0.0)),
                wave_freq=float(wpn.get("wave_freq", 0.0)),
                accel=float(wpn.get("accel", 0.0)),
                owner_x=0.0,
                owner_y=0.0,
            )
            self.projectiles.append(p)

    def update(self, dt=1.0):
        step = clamp(float(dt), 0.0, 3.0)
        self.age += 0.06 * step
        if self.muzzle_flash > 0.0:
            self.muzzle_flash = max(0.0, self.muzzle_flash - step)
        if self.target_hit_flash > 0.0:
            self.target_hit_flash = max(0.0, self.target_hit_flash - step)

        if self.auto_demo:
            self.auto_timer += step
            cycle_len = 155.0
            phase_idx = int(self.auto_timer // cycle_len) % len(ANIM_MODES)
            next_mode = ANIM_MODES[phase_idx]
            if next_mode != self.mode:
                self.mode = next_mode
                self.dash_cycle = 0.0
                if next_mode == "attack":
                    self.attack_cooldown = 4.0

        hero = get_hero(self.hero_id)
        if self.mode == "move":
            self.walk_phase += 0.145 * step
            self.floor_scroll = (self.floor_scroll + 2.8 * step) % 44.0
            self.dash_active = False
            self.dash_offset *= 0.84 ** step
            if int(self.walk_phase * 2.2) != int((self.walk_phase - 0.145 * step) * 2.2):
                self.dust.append([-8.0, 34.0, -1.6, -0.35, 14.0, 4.2])
        elif self.mode == "dash":
            self.dash_cycle = (self.dash_cycle + step) % 64.0
            self.walk_phase += 0.12 * step
            if self.dash_cycle < 18.0:
                t = self.dash_cycle / 18.0
                self.dash_active = True
                self.dash_offset = -38.0 + 78.0 * (1.0 - (1.0 - t) ** 3)
                self.floor_scroll = (self.floor_scroll + 9.4 * step) % 44.0
                if int(self.dash_cycle) % 3 == 0:
                    self.afterimages.append([self.dash_offset, 11.0])
                if int(self.dash_cycle) % 2 == 0:
                    self.dust.append([self.dash_offset - 16.0, 28.0 + (self.dash_cycle % 5) * 1.4, -3.2, -0.25, 14.0, 5.2])
            else:
                self.dash_active = False
                self.dash_offset *= 0.88 ** step
                self.floor_scroll = (self.floor_scroll + 1.1 * step) % 44.0
        else:
            self.dash_active = False
            self.dash_offset *= 0.84 ** step

        if self.mode == "attack":
            self.attack_cooldown -= step
            if self.attack_cooldown <= 0.0:
                self.trigger_attack()
                self.attack_cooldown = max(18.0, min(42.0, float(hero["fire_delay"]) * 1.55))

        if self.attack_timer > 0.0:
            self.attack_timer = max(0.0, self.attack_timer - step)

        # Update local-space demo projectiles (origin = muzzle, target rune near right side)
        target_x = max(92.0, self._last_stage_w * 0.44)
        alive_p = []
        for p in self.projectiles:
            p.age += step
            p.spin += 0.25 * step
            if len(p.trail) >= 5:
                p.trail.pop(0)
            p.trail.append((p.x, p.y))

            if p.accel != 0.0:
                sn = math.hypot(p.vx, p.vy)
                if sn > 0.2:
                    fac = max(0.55, min(1.65, 1.0 + p.accel * step))
                    ns = max(3.2, min(14.5, sn * fac))
                    p.vx = (p.vx / sn) * ns
                    p.vy = (p.vy / sn) * ns

            if p.boomerang and p.traveled > p.max_range * 0.48:
                dx = -p.x
                dy = -p.y
                d = math.hypot(dx, dy) or 1.0
                p.vx += (dx / d) * 0.72 * step
                p.vy += (dy / d) * 0.72 * step

            if p.homing and p.x < target_x:
                dx = target_x - p.x
                dy = 0.0 - p.y
                ang_cur = math.atan2(p.vy, p.vx)
                ang_tar = math.atan2(dy, dx)
                diff = (ang_tar - ang_cur + math.pi) % (2.0 * math.pi) - math.pi
                sn = math.hypot(p.vx, p.vy) or 6.0
                an = ang_cur + clamp(diff, -0.08 * step, 0.08 * step)
                p.vx = math.cos(an) * sn
                p.vy = math.sin(an) * sn

            dx = p.vx * step
            dy = p.vy * step
            if p.wave_amp > 0.0 and p.wave_freq > 0.0:
                dy += math.cos(p.age * p.wave_freq) * p.wave_amp * 0.45 * step

            p.x += dx
            p.y += dy
            p.traveled += math.hypot(dx, dy)

            if p.bouncing and abs(p.y) > 48.0 and p.bounces_left > 0:
                p.vy = -p.vy
                p.y = clamp(p.y, -48.0, 48.0)
                p.bounces_left -= 1

            hit_target = (p.x >= target_x and abs(p.y) < 38.0 and not p.boomerang)
            if hit_target:
                self.target_hit_flash = 8.0
                for si in range(5):
                    ang = math.pi + (si - 2) * 0.42 + math.sin(self.age + si) * 0.15
                    spd_s = 1.6 + (si % 3) * 0.9
                    self.sparks.append([target_x, p.y, math.cos(ang) * spd_s, math.sin(ang) * spd_s, 12.0, 2.4])
                if not p.piercing:
                    p.alive = False

            if p.boomerang and p.traveled > p.max_range * 0.58 and p.x <= 6.0:
                p.alive = False
            if p.x > target_x + 48.0 or p.traveled >= p.max_range:
                p.alive = False
            if p.alive:
                alive_p.append(p)
        self.projectiles = alive_p[-28:]

        new_sparks = []
        for sp in self.sparks:
            sp[0] += sp[2] * step
            sp[1] += sp[3] * step
            sp[4] -= step
            if sp[4] > 0.0:
                new_sparks.append(sp)
        self.sparks = new_sparks[-36:]

        new_dust = []
        for ds in self.dust:
            ds[0] += ds[2] * step
            ds[1] += ds[3] * step
            ds[4] -= step
            if ds[4] > 0.0:
                new_dust.append(ds)
        self.dust = new_dust[-24:]

        new_ai = []
        for ai in self.afterimages:
            ai[1] -= step
            if ai[1] > 0.0:
                new_ai.append(ai)
        self.afterimages = new_ai[-8:]

    def draw(self, screen, rect, scale=2.6, locked=False, show_badge=False, compact=False):
        self._last_stage_w = max(180.0, float(rect.w))
        hero = get_hero(self.hero_id)
        body_lum = gray(hero["color_body"])[0]
        cloak_lum = gray(hero["color_cloak"])[0]
        acc_lum = gray(hero["color_accent"])[0]
        if locked:
            body_lum = int(body_lum * 0.46)
            cloak_lum = int(cloak_lum * 0.44)
            acc_lum = int(acc_lum * 0.52)

        pygame.draw.rect(screen, (9, 9, 9), rect, border_radius=10)
        prev_clip = screen.get_clip()
        screen.set_clip(rect.inflate(-4, -4))

        cx = rect.centerx
        floor_y = rect.y + int(rect.h * (0.72 if not compact else 0.74))

        # Carved dark noir vault arch in background
        arch_w = int(rect.w * 0.68)
        arch_h = int(rect.h * 0.78)
        arch_rc = pygame.Rect(cx - arch_w // 2, floor_y - arch_h + 18, arch_w, arch_h)
        pygame.draw.rect(screen, (15, 15, 15), arch_rc, border_top_left_radius=arch_w // 2, border_top_right_radius=arch_w // 2)
        pygame.draw.rect(screen, (34, 34, 34), arch_rc, 1, border_top_left_radius=arch_w // 2, border_top_right_radius=arch_w // 2)

        # Stone wall horizontal grooves
        for wy in range(rect.y + 24, floor_y, 28):
            pygame.draw.line(screen, (19, 19, 19), (rect.x + 6, wy), (rect.right - 6, wy), 1)

        # Atmospheric radial spotlight
        glow_r = max(48, int(min(rect.w, rect.h) * (0.48 if not compact else 0.52)))
        gl_a = 44 if locked else (74 if self.mode == "attack" else 60)
        gl = get_glow_surf(glow_r, 236, gl_a)
        hero_base_x = rect.x + rect.w * (0.31 if (self.mode == "attack" or self.projectiles) else 0.50)
        hero_x = hero_base_x + self.dash_offset * (0.55 if compact else 0.9)
        hero_y = floor_y - 18.0 * scale * 0.58
        screen.blit(gl, (int(hero_x - gl.get_width() * 0.5), int(hero_y - gl.get_height() * 0.52)))

        # Perspective stone floor band with parallax scroll during move/dash
        pygame.draw.rect(screen, (14, 14, 14), (rect.x, floor_y, rect.w, rect.bottom - floor_y))
        pygame.draw.line(screen, (52, 52, 52), (rect.x, floor_y), (rect.right, floor_y), 1)
        pygame.draw.line(screen, (26, 26, 26), (rect.x, floor_y + 18), (rect.right, floor_y + 18), 1)
        if not compact:
            pygame.draw.line(screen, (20, 20, 20), (rect.x, floor_y + 42), (rect.right, floor_y + 42), 1)
        tile_step = 44
        off = int(self.floor_scroll)
        for gx in range(rect.x - tile_step, rect.right + tile_step * 2, tile_step):
            tx = gx - off
            bx = int(cx + (tx - cx) * 1.38)
            pygame.draw.line(screen, (28, 28, 28), (tx, floor_y), (bx, rect.bottom), 1)

        # Floating ambient ash motes
        mote_cnt = 5 if compact else 9
        for mi in range(mote_cnt):
            mx = rect.x + ((mi * 73 + int(self.age * (14 + (mi % 3) * 6))) % max(10, rect.w))
            my = rect.y + 16 + ((mi * 41 + int(math.sin(self.age * 0.8 + mi) * 14)) % max(12, floor_y - rect.y - 20))
            ma = 46 + (mi % 3) * 24
            ps = get_particle_surf(1 if mi % 2 else 2, 224, ma)
            screen.blit(ps, (int(mx), int(my)))

        # Ground dust puffs
        for ds in self.dust:
            frac = clamp(ds[4] / 14.0, 0.0, 1.0)
            pr = max(1, int(ds[5] * (1.2 - frac * 0.35)))
            ps = get_particle_surf(pr, 198, int(105 * frac))
            dx = hero_base_x + ds[0]
            dy = floor_y + (ds[1] - 32.0) * 0.45
            screen.blit(ps, (int(dx - ps.get_width() * 0.5), int(dy - ps.get_height() * 0.5)))

        # Target dummy rune when showing attack/projectiles
        muzzle_x = hero_x + 15.5 * scale
        muzzle_y = hero_y - 2.0 * scale
        if self.mode == "attack" or self.projectiles:
            target_x = muzzle_x + max(92.0, self._last_stage_w * 0.44)
            target_x = min(rect.right - (22 if compact else 32), target_x)
            target_y = muzzle_y
            t_col = (252, 252, 252) if self.target_hit_flash > 0.0 else (112, 112, 112)
            t_r = (13 if compact else 18) + (3 if self.target_hit_flash > 0.0 else 0)
            draw_aa_ring(screen, t_col, target_x, target_y, t_r, 2 if self.target_hit_flash > 0.0 else 1)
            draw_aa_ring(screen, (68, 68, 68) if self.target_hit_flash <= 0.0 else (230, 230, 230), target_x, target_y, max(5, t_r - 7), 1)
            draw_aa_circle(screen, t_col, target_x, target_y, 2.8)
            pygame.draw.line(screen, (48, 48, 48), (int(target_x), int(target_y + t_r)), (int(target_x), int(floor_y + 4)), 1)

        # Grounded elliptical shadow under the hero
        sh_w = int(round(36 * scale * (1.16 if self.dash_active else 1.0)))
        sh_h = max(6, int(round(12 * scale)))
        sh = get_shadow_surf(sh_w, sh_h, 136 if not hero.get("has_flight") else 92)
        screen.blit(sh, (int(hero_x - sh.get_width() * 0.5), int(floor_y - sh.get_height() * 0.36)))

        # Dash afterimages
        for ai_off, ai_life in self.afterimages:
            frac = clamp(ai_life / 11.0, 0.0, 1.0)
            ax = hero_base_x + ai_off * (0.55 if compact else 0.9)
            al = int(78 * frac)
            draw_aa_ellipse(screen, (al, al, al), ax, hero_y - 2.0 * scale, 10.0 * scale, 18.0 * scale)

        # Facing vector & squash-stretch
        if self.mode in ("move", "dash", "attack") or self.attack_timer > 0.0:
            fx, fy = 0.96, 0.22
        else:
            fx = 0.28 + math.sin(self.age * 0.72) * 0.16
            fy = 0.92

        atk_p = (self.attack_timer / max(1.0, self.attack_duration)) if self.attack_timer > 0.0 else 0.0
        sx_m = 1.0
        sy_m = 1.0
        if self.dash_active:
            sx_m, sy_m = 1.12, 0.90
        elif atk_p > 0.0:
            sx_m = 1.0 + 0.06 * math.sin(atk_p * math.pi)
            sy_m = 1.0 - 0.04 * math.sin(atk_p * math.pi)

        anim_state = "dash" if self.dash_active else ("attack" if atk_p > 0.0 else self.mode)
        if anim_state == "attack" and atk_p <= 0.0:
            anim_state = "idle"

        draw_humanoid_hero(
            screen,
            self.hero_id,
            hero_x,
            hero_y,
            body_lum,
            cloak_lum,
            acc_lum,
            scale=scale,
            scale_x=sx_m,
            scale_y=sy_m,
            fx=fx,
            fy=fy,
            walk_phase=self.walk_phase,
            idle_phase=self.age * 1.15,
            anim_state=anim_state,
            attack_progress=atk_p,
            swing_dir=self.swing_dir,
            dash_active=self.dash_active,
            hurt_active=False,
            has_flight=bool(hero.get("has_flight", False)),
            cloak_nodes=None,
            air_z=0.0,
            show_weapon=True,
        )

        # Muzzle flash
        if self.muzzle_flash > 0.0:
            mf = self.muzzle_flash / 8.0
            mgl = get_glow_surf(max(10, int(18 * scale * mf)), 252, int(145 * mf))
            screen.blit(mgl, (int(muzzle_x - mgl.get_width() * 0.5), int(muzzle_y - mgl.get_height() * 0.5)))
            draw_aa_ring(screen, (246, 246, 246), muzzle_x, muzzle_y, max(4, int(11 * (1.2 - mf * 0.5))), 1)

        # Real weapon projectiles translated into stage coordinates
        for p in self.projectiles:
            ox, oy = p.x, p.y
            otrail = p.trail
            p.x = muzzle_x + ox
            p.y = muzzle_y + oy
            p.trail = [(muzzle_x + tx, muzzle_y + ty) for (tx, ty) in otrail]
            try:
                p.draw(screen)
            finally:
                p.x = ox
                p.y = oy
                p.trail = otrail

        # Impact sparks
        for sp in self.sparks:
            frac = clamp(sp[4] / 12.0, 0.0, 1.0)
            ps = get_particle_surf(max(1, int(sp[5] * frac + 0.5)), 250, int(215 * frac))
            sx = min(rect.right - 14, muzzle_x + sp[0])
            sy = muzzle_y + sp[1]
            screen.blit(ps, (int(sx - ps.get_width() * 0.5), int(sy - ps.get_height() * 0.5)))

        screen.set_clip(prev_clip)
        pygame.draw.rect(screen, (96, 96, 96) if not locked else (64, 64, 64), rect, 1, border_radius=10)

        if show_badge and self.auto_demo:
            b_rc = pygame.Rect(rect.right - 64, rect.y + 8, 56, 18)
            pygame.draw.rect(screen, (20, 20, 20), b_rc, border_radius=4)
            pygame.draw.rect(screen, (92, 92, 92), b_rc, 1, border_radius=4)


class HeroSelectScreen:
    """Full-screen expressive Hero Selection Showcase synchronized with Codex."""

    VISIBLE_ROWS = 12

    def __init__(self):
        self.selected_idx = 0
        self.scroll_idx = 0
        self.for_p2 = False
        self.stage = HeroStagePreview(HERO_ROSTER[0]["id"], mode="idle", auto_demo=True)
        self.hover_row = -1
        self.hover_scroll = 0
        self.hover_anim_btn = -1
        self.hover_auto_btn = False
        self.hover_launch = False
        self.hover_codex = False
        self.hover_back = False
        self.hover_stage_arrow = 0
        self._drag_y = None

    def open(self, hero_idx=0, for_p2=False):
        self.selected_idx = int(hero_idx) % len(HERO_ROSTER)
        self.for_p2 = bool(for_p2)
        self._sync_scroll()
        self.stage.set_hero(HERO_ROSTER[self.selected_idx]["id"])
        self.hover_row = -1
        self.hover_anim_btn = -1
        self.hover_launch = False
        self.hover_codex = False
        self.hover_back = False
        self._drag_y = None

    def _ox(self):
        return get_world_offset_x()

    def _panel_rect(self):
        return pygame.Rect(self._ox() + 50, 36, 1180, 648)

    def _back_rect(self):
        p = self._panel_rect()
        return pygame.Rect(p.right - 156, p.y + 18, 134, 34)

    def _row_rects(self, count):
        p = self._panel_rect()
        rx = p.x + 22
        rw = 228
        return [pygame.Rect(rx, p.y + 92 + i * 42, rw, 36) for i in range(count)]

    def _scroll_btn_rects(self):
        p = self._panel_rect()
        sx = p.x + 256
        return (
            pygame.Rect(sx, p.y + 92, 24, 24),
            pygame.Rect(sx, p.y + 566, 24, 24),
        )

    def _stage_rect(self):
        p = self._panel_rect()
        return pygame.Rect(p.x + 298, p.y + 92, 404, 412)

    def _stage_arrow_rects(self):
        sr = self._stage_rect()
        return (
            pygame.Rect(sr.x + 12, sr.centery - 22, 34, 44),
            pygame.Rect(sr.right - 46, sr.centery - 22, 34, 44),
        )

    def _anim_btn_rects(self):
        sr = self._stage_rect()
        by = sr.bottom + 12
        gap = 6
        auto_w = 68
        bw = (sr.w - auto_w - gap * 4) // 4
        btns = [pygame.Rect(sr.x + i * (bw + gap), by, bw, 34) for i in range(4)]
        auto_rc = pygame.Rect(sr.right - auto_w, by, auto_w, 34)
        return btns, auto_rc

    def _action_rects(self):
        p = self._panel_rect()
        ix = p.x + 722
        iw = p.right - 22 - ix
        by = p.bottom - 62
        codex_w = 152
        launch_rc = pygame.Rect(ix, by, iw - codex_w - 10, 44)
        codex_rc = pygame.Rect(launch_rc.right + 10, by, codex_w, 44)
        return launch_rc, codex_rc

    def _sync_scroll(self):
        total = len(HERO_ROSTER)
        max_sc = max(0, total - self.VISIBLE_ROWS)
        if self.selected_idx < self.scroll_idx:
            self.scroll_idx = self.selected_idx
        elif self.selected_idx >= self.scroll_idx + self.VISIBLE_ROWS:
            self.scroll_idx = self.selected_idx - self.VISIBLE_ROWS + 1
        self.scroll_idx = int(clamp(self.scroll_idx, 0, max_sc))

    def _select(self, new_idx):
        self.selected_idx = int(new_idx) % len(HERO_ROSTER)
        self._sync_scroll()
        self.stage.set_hero(HERO_ROSTER[self.selected_idx]["id"])

    def _scroll_list(self, delta):
        total = len(HERO_ROSTER)
        max_sc = max(0, total - self.VISIBLE_ROWS)
        self.scroll_idx = int(clamp(self.scroll_idx + int(delta), 0, max_sc))

    def update(self, dt=1.0):
        self.stage.set_hero(HERO_ROSTER[self.selected_idx]["id"])
        self.stage.update(dt)

    def handle_event(self, event, active_acc):
        """Return tuple (action, payload) or None.
        Actions: 'back', 'launch', 'pick_p2', 'codex', 'changed'
        """
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                return ("back", self.selected_idx)
            if event.key in (pygame.K_UP, pygame.K_w, pygame.K_LEFT, pygame.K_a):
                self._select(self.selected_idx - 1)
                return ("changed", self.selected_idx)
            if event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_RIGHT, pygame.K_d):
                self._select(self.selected_idx + 1)
                return ("changed", self.selected_idx)
            if event.key == pygame.K_1:
                self.stage.set_mode("idle")
                return None
            if event.key == pygame.K_2:
                self.stage.set_mode("move")
                return None
            if event.key == pygame.K_3:
                self.stage.set_mode("dash")
                return None
            if event.key == pygame.K_4:
                self.stage.set_mode("attack")
                return None
            if event.key == pygame.K_SPACE:
                self.stage.auto_demo = False
                self.stage.trigger_attack()
                return None
            if event.key == pygame.K_TAB:
                self.stage.auto_demo = not self.stage.auto_demo
                return None
            if event.key == pygame.K_RETURN:
                hid = HERO_ROSTER[self.selected_idx]["id"]
                if is_hero_unlocked(hid, active_acc):
                    return ("pick_p2" if self.for_p2 else "launch", self.selected_idx)
                return ("locked", self.selected_idx)
            if event.key == pygame.K_c:
                return ("codex", HERO_ROSTER[self.selected_idx]["id"])

        elif event.type == pygame.MOUSEMOTION:
            pos = getattr(event, "pos", None)
            if pos is None:
                return None
            mx, my = pos
            self.hover_back = self._back_rect().collidepoint(mx, my)
            up_rc, dn_rc = self._scroll_btn_rects()
            self.hover_scroll = -1 if up_rc.collidepoint(mx, my) else (1 if dn_rc.collidepoint(mx, my) else 0)
            vis_len = min(self.VISIBLE_ROWS, len(HERO_ROSTER) - self.scroll_idx)
            self.hover_row = -1
            for vi, rc in enumerate(self._row_rects(vis_len)):
                if rc.collidepoint(mx, my):
                    self.hover_row = self.scroll_idx + vi
                    break
            l_arr, r_arr = self._stage_arrow_rects()
            self.hover_stage_arrow = -1 if l_arr.collidepoint(mx, my) else (1 if r_arr.collidepoint(mx, my) else 0)
            anim_btns, auto_rc = self._anim_btn_rects()
            self.hover_anim_btn = next((i for i, rc in enumerate(anim_btns) if rc.collidepoint(mx, my)), -1)
            self.hover_auto_btn = auto_rc.collidepoint(mx, my)
            launch_rc, codex_rc = self._action_rects()
            self.hover_launch = launch_rc.collidepoint(mx, my)
            self.hover_codex = codex_rc.collidepoint(mx, my)

            buttons = getattr(event, "buttons", ())
            if self._drag_y is not None and buttons[:1] == (1,):
                dy = my - self._drag_y
                if abs(dy) >= 24:
                    step = -1 if dy > 0 else 1
                    self._scroll_list(step * max(1, abs(dy) // 24))
                    self._drag_y = my

        elif event.type == pygame.MOUSEWHEEL:
            self._scroll_list(-2 if getattr(event, "y", 0) > 0 else 2)

        elif event.type == pygame.MOUSEBUTTONUP and getattr(event, "button", 0) == 1:
            self._drag_y = None

        elif event.type == pygame.MOUSEBUTTONDOWN:
            btn = getattr(event, "button", 0)
            if btn == 4:
                self._scroll_list(-2)
            elif btn == 5:
                self._scroll_list(2)
            elif btn == 1:
                pos = getattr(event, "pos", None)
                if pos is None:
                    return None
                mx, my = pos
                if self._back_rect().collidepoint(mx, my):
                    return ("back", self.selected_idx)
                up_rc, dn_rc = self._scroll_btn_rects()
                if up_rc.collidepoint(mx, my):
                    self._scroll_list(-4)
                    return None
                if dn_rc.collidepoint(mx, my):
                    self._scroll_list(4)
                    return None
                l_arr, r_arr = self._stage_arrow_rects()
                if l_arr.collidepoint(mx, my):
                    self._select(self.selected_idx - 1)
                    return ("changed", self.selected_idx)
                if r_arr.collidepoint(mx, my):
                    self._select(self.selected_idx + 1)
                    return ("changed", self.selected_idx)
                anim_btns, auto_rc = self._anim_btn_rects()
                for i, rc in enumerate(anim_btns):
                    if rc.collidepoint(mx, my):
                        self.stage.set_mode(ANIM_MODES[i])
                        return None
                if auto_rc.collidepoint(mx, my):
                    self.stage.auto_demo = not self.stage.auto_demo
                    return None
                if self._stage_rect().collidepoint(mx, my):
                    self.stage.auto_demo = False
                    self.stage.trigger_attack()
                    return None
                launch_rc, codex_rc = self._action_rects()
                if launch_rc.collidepoint(mx, my):
                    hid = HERO_ROSTER[self.selected_idx]["id"]
                    if is_hero_unlocked(hid, active_acc):
                        return ("pick_p2" if self.for_p2 else "launch", self.selected_idx)
                    return ("locked", self.selected_idx)
                if codex_rc.collidepoint(mx, my):
                    return ("codex", HERO_ROSTER[self.selected_idx]["id"])
                vis_len = min(self.VISIBLE_ROWS, len(HERO_ROSTER) - self.scroll_idx)
                for vi, rc in enumerate(self._row_rects(vis_len)):
                    if rc.collidepoint(mx, my):
                        self._select(self.scroll_idx + vi)
                        self._drag_y = my
                        return ("changed", self.selected_idx)
        return None

    def draw(self, screen, ui, active_acc, game_mode_label=""):
        lang = get_lang()
        is_en = lang == "en"
        p = self._panel_rect()
        screen.fill((7, 7, 7))
        panel = get_panel_surf(p.w, p.h, 13, 244, 112, 12)
        screen.blit(panel, p.topleft)

        unlocked_tot = count_unlocked_heroes(active_acc)
        slot_tag = "[P2] " if self.for_p2 else ""
        hdr_title = (
            f"{slot_tag}HERO SELECTION  ({self.selected_idx + 1}/{len(HERO_ROSTER)})"
            if is_en
            else f"{slot_tag}ВЫБОР ПЕРСОНАЖА  ({self.selected_idx + 1}/{len(HERO_ROSTER)})"
        )
        screen.blit(fit_text_surf(ui.font_big, hdr_title, PALETTE["text_main"], 620), (p.x + 24, p.y + 18))

        sub_line = (
            f"UNLOCKED: {unlocked_tot}/{len(HERO_ROSTER)}" + (f"  ·  MODE: {game_mode_label}" if game_mode_label else "")
            if is_en
            else f"ОТКРЫТО: {unlocked_tot}/{len(HERO_ROSTER)}" + (f"  ·  РЕЖИМ: {game_mode_label}" if game_mode_label else "")
        )
        screen.blit(fit_text_surf(ui.font_tiny, sub_line, PALETTE["text_muted"], 760), (p.x + 24, p.y + 52))

        back_r = self._back_rect()
        pygame.draw.rect(screen, (236, 236, 236) if self.hover_back else (26, 26, 26), back_r, border_radius=6)
        pygame.draw.rect(screen, (250, 250, 250) if self.hover_back else (96, 96, 96), back_r, 1, border_radius=6)
        blit_text_fitted(screen, back_r, ui.font_small, tr("tutorial_back"), (14, 14, 14) if self.hover_back else PALETTE["text_main"], pad_x=8)

        pygame.draw.line(screen, (44, 44, 44), (p.x + 20, p.y + 76), (p.right - 20, p.y + 76), 1)

        # Left column: compact 22-hero roster list
        start = self.scroll_idx
        visible = HERO_ROSTER[start:start + self.VISIBLE_ROWS]
        for vi, h in enumerate(visible):
            real_idx = start + vi
            rc = self._row_rects(len(visible))[vi]
            sel = real_idx == self.selected_idx
            hov = real_idx == self.hover_row
            h_unl = is_hero_unlocked(h["id"], active_acc)
            fill = (238, 238, 238) if sel else ((48, 48, 48) if hov else (21, 21, 21))
            border = (252, 252, 252) if sel else ((118, 118, 118) if hov else (50, 50, 50))
            pygame.draw.rect(screen, fill, rc, border_radius=6)
            pygame.draw.rect(screen, border, rc, 1, border_radius=6)

            num_col = (40, 40, 40) if sel else (106, 106, 106)
            num_s = render_text_cached(ui.font_tiny, f"{real_idx + 1:02d}", num_col)
            screen.blit(num_s, (rc.x + 8, rc.centery - num_s.get_height() // 2))

            disp_name = h.get("name_en", h["name"]) if is_en else h["name"]
            txt_col = (12, 12, 12) if sel else (PALETTE["text_main"] if h_unl else (112, 112, 112))
            name_rc = pygame.Rect(rc.x + 30, rc.y, rc.w - (62 if not h_unl else 38), rc.h)
            blit_text_fitted(screen, name_rc, ui.font_small, disp_name, txt_col, align="left", pad_x=4)
            if not h_unl:
                lk_col = (34, 34, 34) if sel else (142, 142, 142)
                lk_s = render_text_cached(ui.font_tiny, "LOCK", lk_col)
                screen.blit(lk_s, (rc.right - lk_s.get_width() - 8, rc.centery - lk_s.get_height() // 2))

        # Scrollbar + up/down arrows
        up_rc, dn_rc = self._scroll_btn_rects()
        for dir_s, b_rc, b_lbl in ((-1, up_rc, "▲"), (1, dn_rc, "▼")):
            hov_s = self.hover_scroll == dir_s
            pygame.draw.rect(screen, (236, 236, 236) if hov_s else (26, 26, 26), b_rc, border_radius=5)
            pygame.draw.rect(screen, (250, 250, 250) if hov_s else (84, 84, 84), b_rc, 1, border_radius=5)
            t_s = render_text_cached(ui.font_tiny, b_lbl, (14, 14, 14) if hov_s else PALETTE["text_main"])
            screen.blit(t_s, (b_rc.centerx - t_s.get_width() // 2, b_rc.centery - t_s.get_height() // 2))
        sb_x = up_rc.centerx - 3
        sb_y = up_rc.bottom + 8
        sb_h = max(40, dn_rc.top - sb_y - 8)
        pygame.draw.rect(screen, (24, 24, 24), (sb_x, sb_y, 6, sb_h), border_radius=3)
        knob_h = max(32, int(sb_h * (self.VISIBLE_ROWS / float(max(1, len(HERO_ROSTER))))))
        max_sc = max(1, len(HERO_ROSTER) - self.VISIBLE_ROWS)
        knob_y = sb_y + int((sb_h - knob_h) * (self.scroll_idx / float(max_sc)))
        pygame.draw.rect(screen, (168, 168, 168), (sb_x, knob_y, 6, knob_h), border_radius=3)

        # Center column: LARGE live animated hero showcase stage
        cur_hero = HERO_ROSTER[self.selected_idx]
        unlocked = is_hero_unlocked(cur_hero["id"], active_acc)
        info = get_hero_display_info(cur_hero, lang)
        sr = self._stage_rect()
        self.stage.draw(screen, sr, scale=3.15, locked=(not unlocked), show_badge=False, compact=False)

        # Top overlay caption inside stage (active animation state + weapon style)
        mode_lbl = ANIM_MODE_LABELS[self.stage.mode][1 if is_en else 0]
        cap_txt = f"{mode_lbl}  ·  {info['weapon_style_label'].upper()}"
        cap_s = fit_text_surf(ui.font_tiny, cap_txt, (196, 196, 196), sr.w - 32)
        cap_bg = pygame.Rect(sr.x + 12, sr.y + 10, cap_s.get_width() + 16, 20)
        pygame.draw.rect(screen, (14, 14, 14), cap_bg, border_radius=4)
        pygame.draw.rect(screen, (68, 68, 68), cap_bg, 1, border_radius=4)
        screen.blit(cap_s, (cap_bg.x + 8, cap_bg.centery - cap_s.get_height() // 2))

        if not unlocked:
            lk_txt = f"[ {tr('menu_hero_locked')} ]"
            lk_s = fit_text_surf(ui.font_tiny, lk_txt, (242, 242, 242), sr.w - 40)
            lk_rc = pygame.Rect(sr.centerx - lk_s.get_width() // 2 - 10, sr.bottom - 34, lk_s.get_width() + 20, 22)
            pygame.draw.rect(screen, (14, 14, 14), lk_rc, border_radius=5)
            pygame.draw.rect(screen, (186, 186, 186), lk_rc, 1, border_radius=5)
            screen.blit(lk_s, (lk_rc.x + 10, lk_rc.centery - lk_s.get_height() // 2))

        # Left/right quick-switch arrows on stage edges
        l_arr, r_arr = self._stage_arrow_rects()
        for dv, arc, atxt in ((-1, l_arr, "<"), (1, r_arr, ">")):
            hov_a = self.hover_stage_arrow == dv
            pygame.draw.rect(screen, (236, 236, 236) if hov_a else (20, 20, 20), arc, border_radius=6)
            pygame.draw.rect(screen, (252, 252, 252) if hov_a else (88, 88, 88), arc, 1, border_radius=6)
            blit_text_fitted(screen, arc, ui.font_big, atxt, (12, 12, 12) if hov_a else PALETTE["text_main"], pad_x=4)

        # Animation switcher bar under stage
        anim_btns, auto_rc = self._anim_btn_rects()
        for i, (mkey, brc) in enumerate(zip(ANIM_MODES, anim_btns)):
            active_m = self.stage.mode == mkey and not self.stage.auto_demo
            demo_m = self.stage.mode == mkey and self.stage.auto_demo
            hov_m = self.hover_anim_btn == i
            fill = (238, 238, 238) if active_m else ((64, 64, 64) if (demo_m or hov_m) else (22, 22, 22))
            border = (252, 252, 252) if (active_m or demo_m) else ((136, 136, 136) if hov_m else (64, 64, 64))
            pygame.draw.rect(screen, fill, brc, border_radius=6)
            pygame.draw.rect(screen, border, brc, 1, border_radius=6)
            lbl = f"{i + 1} {ANIM_MODE_LABELS[mkey][1 if is_en else 0]}"
            blit_text_fitted(screen, brc, ui.font_tiny, lbl, (12, 12, 12) if active_m else PALETTE["text_main"], pad_x=4)

        a_on = self.stage.auto_demo
        pygame.draw.rect(screen, (226, 226, 226) if a_on else ((48, 48, 48) if self.hover_auto_btn else (20, 20, 20)), auto_rc, border_radius=6)
        pygame.draw.rect(screen, (252, 252, 252) if (a_on or self.hover_auto_btn) else (66, 66, 66), auto_rc, 1, border_radius=6)
        blit_text_fitted(screen, auto_rc, ui.font_tiny, "AUTO" if is_en else "АВТО", (12, 12, 12) if a_on else PALETTE["text_main"], pad_x=4)

        stage_hint = (
            "Click stage / SPACE — Fire weapon  ·  1-4 — Animation  ·  TAB — Auto"
            if is_en
            else "Клик по сцене / SPACE — Выстрел  ·  1-4 — Анимация  ·  TAB — Авто"
        )
        screen.blit(fit_text_surf(ui.font_tiny, stage_hint, PALETTE["text_dim"], sr.w), (sr.x, auto_rc.bottom + 10))

        # Right column: Structured info blocks
        ix = p.x + 722
        iw = p.right - 22 - ix

        # Block 1: Name, Title & Role/Archetype
        b1_rc = pygame.Rect(ix, p.y + 92, iw, 92)
        pygame.draw.rect(screen, (18, 18, 18), b1_rc, border_radius=8)
        pygame.draw.rect(screen, (64, 64, 64), b1_rc, 1, border_radius=8)
        name_col = PALETTE["text_main"] if unlocked else (168, 168, 168)
        screen.blit(fit_text_surf(ui.font_huge, info["name"].upper(), name_col, iw - 28, max_h=30), (ix + 14, b1_rc.y + 10))
        screen.blit(fit_text_surf(ui.font_med, info["title"], PALETTE["accent_soft"], iw - 28, max_h=20), (ix + 14, b1_rc.y + 42))
        arch_lbl = f"АРХЕТИП: {info['archetype']}  ·  {info['trait_str']}" if not is_en else f"ROLE: {info['archetype']}  ·  {info['trait_str']}"
        screen.blit(fit_text_surf(ui.font_tiny, arch_lbl, PALETTE["text_muted"], iw - 28, max_h=16), (ix + 14, b1_rc.y + 66))

        # Block 2: Unique Weapon & Attack Mechanic + Starting Relics
        b2_rc = pygame.Rect(ix, b1_rc.bottom + 10, iw, 114)
        pygame.draw.rect(screen, (20, 20, 20), b2_rc, border_radius=8)
        pygame.draw.rect(screen, (88, 88, 88), b2_rc, 1, border_radius=8)
        w_hdr = f"ОРУЖИЕ  ·  {info['weapon_style_label'].upper()}" if not is_en else f"WEAPON  ·  {info['weapon_style_label'].upper()}"
        screen.blit(fit_text_surf(ui.font_tiny, w_hdr, PALETTE["text_dim"], iw - 28), (ix + 14, b2_rc.y + 8))
        screen.blit(fit_text_surf(ui.font_med, info["weapon_name"], (246, 246, 246), iw - 28, max_h=20), (ix + 14, b2_rc.y + 24))
        w_lines = _wrap_text(info["weapon_desc"], ui.font_small, iw - 28)[:2]
        for wi, wln in enumerate(w_lines):
            screen.blit(fit_text_surf(ui.font_small, wln, (218, 218, 218), iw - 28, max_h=17), (ix + 14, b2_rc.y + 48 + wi * 18))
        rel_line = (
            f"РЕЛИКВИИ: {info['active_str']}  |  {info['passive_str']}"
            if not is_en
            else f"RELICS: {info['active_str']}  |  {info['passive_str']}"
        )
        screen.blit(fit_text_surf(ui.font_tiny, rel_line, PALETTE["text_muted"], iw - 28, max_h=15), (ix + 14, b2_rc.bottom - 22))

        # Block 3: Key Stats with monochrome bars + Starting Resources
        b3_rc = pygame.Rect(ix, b2_rc.bottom + 10, iw, 152)
        pygame.draw.rect(screen, (18, 18, 18), b3_rc, border_radius=8)
        pygame.draw.rect(screen, (58, 58, 58), b3_rc, 1, border_radius=8)
        st_hdr = "КЛЮЧЕВЫЕ ХАРАКТЕРИСТИКИ" if not is_en else "KEY ATTRIBUTES"
        screen.blit(fit_text_surf(ui.font_tiny, st_hdr, PALETTE["text_dim"], iw - 28), (ix + 14, b3_rc.y + 8))

        bar_x = ix + 112
        bar_w = iw - 238
        for bi, (lbl, val_txt, frac) in enumerate(info["stat_bars"]):
            ry = b3_rc.y + 28 + bi * 20
            screen.blit(fit_text_surf(ui.font_tiny, lbl, PALETTE["text_muted"], 94), (ix + 14, ry + 1))
            pygame.draw.rect(screen, (30, 30, 30), (bar_x, ry + 4, bar_w, 9), border_radius=4)
            pygame.draw.rect(screen, (72, 72, 72), (bar_x, ry + 4, bar_w, 9), 1, border_radius=4)
            fw = max(2, int((bar_w - 2) * frac))
            pygame.draw.rect(screen, (232, 232, 232) if unlocked else (128, 128, 128), (bar_x + 1, ry + 5, fw, 7), border_radius=3)
            vs = fit_text_surf(ui.font_tiny, val_txt, PALETTE["text_main"], 108)
            screen.blit(vs, (b3_rc.right - 14 - vs.get_width(), ry + 1))

        res_line = (
            f"ПРИПАСЫ:  {info['coins']}C · {info['bombs']}B · {info['keys']}K · LCK {info['luck']} · SHOT SPD {info['shot_speed']:.1f}"
            if not is_en
            else f"RESOURCES:  {info['coins']}C · {info['bombs']}B · {info['keys']}K · LCK {info['luck']} · SHOT SPD {info['shot_speed']:.1f}"
        )
        screen.blit(fit_text_surf(ui.font_tiny, res_line, PALETTE["accent_soft"], iw - 28), (ix + 14, b3_rc.bottom - 20))

        # Block 4: Brief Lore (or Unlock requirement bar + lore)
        b4_rc = pygame.Rect(ix, b3_rc.bottom + 10, iw, 94)
        pygame.draw.rect(screen, (18, 18, 18), b4_rc, border_radius=8)
        pygame.draw.rect(screen, (58, 58, 58), b4_rc, 1, border_radius=8)
        if not unlocked:
            _u, cur_p, tgt_p = get_hero_unlock_progress(cur_hero["id"], active_acc)
            req_txt = get_hero_unlock_text(cur_hero["id"], lang)
            hdr_u = f"ОТКРЫТИЕ ({cur_p}/{tgt_p}): {req_txt}" if not is_en else f"UNLOCK ({cur_p}/{tgt_p}): {req_txt}"
            screen.blit(fit_text_surf(ui.font_tiny, hdr_u, (236, 236, 236), iw - 28), (ix + 14, b4_rc.y + 8))
            pb_w = iw - 28
            pygame.draw.rect(screen, (30, 30, 30), (ix + 14, b4_rc.y + 27, pb_w, 7), border_radius=3)
            pygame.draw.rect(screen, (92, 92, 92), (ix + 14, b4_rc.y + 27, pb_w, 7), 1, border_radius=3)
            pfw = int((pb_w - 2) * clamp(cur_p / float(max(1, tgt_p)), 0.0, 1.0))
            if pfw > 0:
                pygame.draw.rect(screen, (226, 226, 226), (ix + 15, b4_rc.y + 28, max(1, pfw), 5), border_radius=2)
            for li, ln in enumerate(_wrap_text(info["lore"], ui.font_small, iw - 28)[:2]):
                screen.blit(fit_text_surf(ui.font_small, ln, PALETTE["text_dim"], iw - 28, max_h=17), (ix + 14, b4_rc.y + 42 + li * 19))
        else:
            lore_hdr = "КРАТКИЙ ЛОР" if not is_en else "LORE"
            screen.blit(fit_text_surf(ui.font_tiny, lore_hdr, PALETTE["text_dim"], iw - 28), (ix + 14, b4_rc.y + 8))
            for li, ln in enumerate(_wrap_text(info["lore"], ui.font_small, iw - 28)[:3]):
                screen.blit(fit_text_surf(ui.font_small, ln, (220, 220, 220), iw - 28, max_h=18), (ix + 14, b4_rc.y + 27 + li * 20))

        # Bottom action buttons: Launch Run + Open in Encyclopedia
        launch_rc, codex_rc = self._action_rects()
        if unlocked:
            l_fill = (252, 252, 252) if self.hover_launch else (232, 232, 232)
            l_border = (255, 255, 255)
            l_txt_col = (10, 10, 10)
            l_lbl = (
                ("SELECT HERO P2  [ENTER]" if is_en else "ВЫБРАТЬ ГЕРОЯ P2  [ENTER]")
                if self.for_p2
                else ("LAUNCH RUN  [ENTER]" if is_en else "ЗАПУСТИТЬ ЗАБЕГ  [ENTER]")
            )
        else:
            l_fill = (32, 32, 32)
            l_border = (86, 86, 86)
            l_txt_col = (146, 146, 146)
            l_lbl = "LOCKED" if is_en else "ГЕРОЙ ЗАБЛОКИРОВАН"
        pygame.draw.rect(screen, l_fill, launch_rc, border_radius=8)
        pygame.draw.rect(screen, l_border, launch_rc, 1, border_radius=8)
        blit_text_fitted(screen, launch_rc, ui.font_med, l_lbl, l_txt_col, pad_x=10)

        c_fill = (236, 236, 236) if self.hover_codex else (26, 26, 26)
        c_border = (250, 250, 250) if self.hover_codex else (98, 98, 98)
        pygame.draw.rect(screen, c_fill, codex_rc, border_radius=8)
        pygame.draw.rect(screen, c_border, codex_rc, 1, border_radius=8)
        blit_text_fitted(
            screen,
            codex_rc,
            ui.font_small,
            "CODEX  [C]" if is_en else "ЭНЦИКЛОПЕДИЯ",
            (12, 12, 12) if self.hover_codex else PALETTE["text_main"],
            pad_x=8,
        )

        # Bottom left hint
        foot_hint = (
            "W/S / A/D / Wheel — Hero   |   ENTER — Start   |   C — Codex   |   ESC — Menu"
            if is_en
            else "W/S / A/D / Колесо — Герой   |   ENTER — Старт   |   C — Энциклопедия   |   ESC — Меню"
        )
        screen.blit(fit_text_surf(ui.font_tiny, foot_hint, PALETTE["text_dim"], 680), (p.x + 24, p.bottom - 26))

"""
DARKVAULT («Подземелье Тьмы») — система вербовки NPC и тактического ИИ отряда (Alpha 2.3).
Поддерживает:
- Вербовку подходящих NPC из 21-персонажного ростера.
- Индивидуальные кулдауны, GCD и разнообразие боевых ролей спутников.
- Уклонение от опасных зон на полу (FloorHazard), снарядов и препятствий.
- Команды отряда: follow, guard, hold, dismiss (горячая клавиша и консоль companion_cmd).
"""

import math
import random
import pygame

from bullet import Projectile, RingParticle, SplashParticle
from npc_visuals import draw_humanoid_npc
from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    clamp,
    draw_aa_ring,
    get_shadow_surf,
    render_text_cached,
)
from sound import play_sound

COMPANION_COMMANDS = ("follow", "guard", "hold", "dismiss")
MAX_COMPANIONS = 3

COMPANION_ARCHETYPES = {
    "pale_wanderer": {
        "name_ru": "Бледный Странник",
        "name_en": "Pale Wanderer",
        "role": "lantern_warden",
        "style": "ranged",
        "cooldown": 44.0,
        "gcd": 18.0,
        "dmg_mult": 0.65,
        "shot_spd": 7.6,
        "range": 320.0,
        "color": (248, 248, 248),
        "lantern_bonus": 0.25,
    },
    "silent_shadow": {
        "name_ru": "Безмолвная Тень",
        "name_en": "Silent Shadow",
        "role": "rift_blade",
        "style": "melee",
        "cooldown": 38.0,
        "gcd": 16.0,
        "dmg_mult": 1.15,
        "shot_spd": 8.0,
        "range": 140.0,
        "color": (210, 210, 210),
    },
    "ancient_oracle": {
        "name_ru": "Древний Оракул",
        "name_en": "Ancient Oracle",
        "role": "ash_seer",
        "style": "ranged",
        "cooldown": 52.0,
        "gcd": 20.0,
        "dmg_mult": 0.72,
        "shot_spd": 6.4,
        "range": 360.0,
        "homing": True,
        "color": (242, 242, 242),
    },
    "coin_beggar": {
        "name_ru": "Монетный Нищий",
        "name_en": "Coin Beggar",
        "role": "copper_slinger",
        "style": "ranged",
        "cooldown": 34.0,
        "gcd": 14.0,
        "dmg_mult": 0.52,
        "shot_spd": 8.2,
        "range": 290.0,
        "color": (232, 232, 232),
    },
    "devil_beggar": {
        "name_ru": "Тёмный Нищий",
        "name_en": "Devil Beggar",
        "role": "crimson_acolyte",
        "style": "ranged",
        "cooldown": 46.0,
        "gcd": 18.0,
        "dmg_mult": 0.92,
        "shot_spd": 7.8,
        "range": 310.0,
        "piercing": True,
        "color": (192, 192, 192),
    },
    "key_master": {
        "name_ru": "Мастер Ключей",
        "name_en": "Key Master",
        "role": "vault_sentinel",
        "style": "ranged",
        "cooldown": 48.0,
        "gcd": 18.0,
        "dmg_mult": 0.78,
        "shot_spd": 8.8,
        "range": 330.0,
        "piercing": True,
        "spectral": True,
        "color": (244, 244, 244),
    },
    "bomb_bum": {
        "name_ru": "Подрывник",
        "name_en": "Bomb Scavenger",
        "role": "powderwright",
        "style": "ranged",
        "cooldown": 66.0,
        "gcd": 22.0,
        "dmg_mult": 1.05,
        "shot_spd": 6.2,
        "range": 280.0,
        "explosive": True,
        "color": (224, 224, 224),
    },
    "rotten_beggar": {
        "name_ru": "Собиратель Спор",
        "name_en": "Rotten Beggar",
        "role": "spore_brewer",
        "style": "ranged",
        "cooldown": 46.0,
        "gcd": 16.0,
        "dmg_mult": 0.62,
        "shot_spd": 6.8,
        "range": 300.0,
        "poison": True,
        "color": (206, 206, 206),
    },
    "battery_bum": {
        "name_ru": "Сборщик Батарей",
        "name_en": "Battery Bum",
        "role": "arc_coil",
        "style": "ranged",
        "cooldown": 50.0,
        "gcd": 18.0,
        "dmg_mult": 0.68,
        "shot_spd": 8.6,
        "range": 320.0,
        "chain_arc": True,
        "color": (250, 250, 250),
    },
    "relic_beggar": {
        "name_ru": "Искатель Реликвий",
        "name_en": "Relic Beggar",
        "role": "runic_scholar",
        "style": "ranged",
        "cooldown": 46.0,
        "gcd": 18.0,
        "dmg_mult": 0.76,
        "shot_spd": 7.4,
        "range": 320.0,
        "homing": True,
        "color": (240, 240, 240),
    },
    "blood_bank_keeper": {
        "name_ru": "Хранитель Крови",
        "name_en": "Blood Bank Keeper",
        "role": "crimson_medic",
        "style": "ranged",
        "cooldown": 50.0,
        "gcd": 20.0,
        "dmg_mult": 0.64,
        "shot_spd": 7.9,
        "range": 300.0,
        "medic_interval": 720.0,
        "color": (228, 228, 228),
    },
    "shopkeeper": {
        "name_ru": "Телохранитель Лавки",
        "name_en": "Vault Guard",
        "role": "vault_guard",
        "style": "ranged",
        "cooldown": 54.0,
        "gcd": 20.0,
        "dmg_mult": 0.95,
        "shot_spd": 9.2,
        "range": 340.0,
        "color": (238, 238, 238),
    },
}


def find_free_companion_pos(player, room=None, slot_index=0, base_dist=44.0, occupied=None, radius=15.0):
    """Find a valid free playable coordinate near player, clear of walls, blocking obstacles, hazards, and sibling companions."""
    pad = float(radius) + 10.0
    min_x, max_x = PLAYABLE_LEFT + pad, PLAYABLE_RIGHT - pad
    min_y, max_y = PLAYABLE_TOP + pad, PLAYABLE_BOTTOM - pad
    px = clamp(float(getattr(player, "x", (min_x + max_x) * 0.5)), min_x, max_x)
    py = clamp(float(getattr(player, "y", (min_y + max_y) * 0.5)), min_y, max_y)
    # Prefer positions pointing toward the room center when player is near a doorway/wall
    rcx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
    rcy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
    base_ang = math.atan2(rcy - py, rcx - px)
    if abs(rcx - px) < 20.0 and abs(rcy - py) < 20.0:
        base_ang = 2.35
    slot_offsets = (0.0, 0.72, -0.72, 1.44, -1.44, 2.15, -2.15, math.pi)
    start_idx = int(slot_index) % len(slot_offsets)
    ordered_offs = slot_offsets[start_idx:] + slot_offsets[:start_idx]
    obstacles = [o for o in getattr(room, "obstacles", ()) if getattr(o, "alive", False) and getattr(o, "blocks_movement", False)] if room is not None else []
    hazards = [h for h in getattr(room, "floor_hazards", ()) if getattr(h, "alive", False)] if room is not None else []
    taken = list(occupied or ())

    def _is_clear(cx, cy, check_hazards=True):
        if cx < min_x or cx > max_x or cy < min_y or cy > max_y:
            return False
        for obs in obstacles:
            if obs.rect.inflate(int(radius * 2 + 6), int(radius * 2 + 6)).collidepoint(cx, cy):
                return False
        if check_hazards:
            for hz in hazards:
                hr = float(getattr(hz, "radius", 36.0)) + radius + 8.0
                if (cx - hz.x) ** 2 + (cy - hz.y) ** 2 < hr * hr:
                    return False
        for tx, ty in taken:
            if (cx - tx) ** 2 + (cy - ty) ** 2 < (radius * 2.1) ** 2:
                return False
        return True

    for dist in (base_dist, base_dist + 22.0, base_dist + 46.0, 26.0):
        for off in ordered_offs:
            ang = base_ang + off
            cx = clamp(px + math.cos(ang) * dist, min_x, max_x)
            cy = clamp(py + math.sin(ang) * dist, min_y, max_y)
            if _is_clear(cx, cy, check_hazards=True):
                return cx, cy

    # Fallback: ignore hazards but still avoid solid obstacles and walls
    for dist in (base_dist, base_dist + 26.0, 24.0):
        for off in ordered_offs:
            ang = base_ang + off
            cx = clamp(px + math.cos(ang) * dist, min_x, max_x)
            cy = clamp(py + math.sin(ang) * dist, min_y, max_y)
            if _is_clear(cx, cy, check_hazards=False):
                return cx, cy

    return px, py


def reindex_companions(player):
    """Remove dead companions, deduplicate by npc_key, enforce MAX_COMPANIONS, and assign contiguous slot_index."""
    if player is None or not hasattr(player, "companions"):
        return []
    seen = set()
    cleaned = []
    for comp in player.companions:
        if not getattr(comp, "alive", False):
            continue
        key = str(getattr(comp, "npc_key", "pale_wanderer"))
        if key in seen:
            comp.alive = False
            continue
        seen.add(key)
        cleaned.append(comp)
    if len(cleaned) > MAX_COMPANIONS:
        for old_c in cleaned[:-MAX_COMPANIONS]:
            old_c.alive = False
        cleaned = cleaned[-MAX_COMPANIONS:]
    for idx, comp in enumerate(cleaned):
        comp.slot_index = idx
    player.companions = cleaned
    return cleaned


def sync_companions_to_room(player, room):
    """Strictly bind all active squad companions to player's new room on transitions, floor changes, or save loads."""
    if player is None:
        return []
    if room is not None:
        player.current_room = room
    cleaned = reindex_companions(player)
    occupied = []
    for idx, comp in enumerate(cleaned):
        comp.reset_for_room(player, room, slot_index=idx, occupied=occupied)
        occupied.append((comp.x, comp.y))
    return cleaned


class NpcCompanion:
    """Recruited NPC squadmate with hazard avoidance, attack cooldowns, room binding, and tactical commands."""

    def __init__(self, npc_key, x, y, command="follow", slot_index=0, room_ref=None):
        self.npc_key = npc_key if npc_key in COMPANION_ARCHETYPES else "pale_wanderer"
        self.spec = COMPANION_ARCHETYPES[self.npc_key]
        self.radius = 15.0
        pad = self.radius + 8.0
        self.x = clamp(float(x), PLAYABLE_LEFT + pad, PLAYABLE_RIGHT - pad)
        self.y = clamp(float(y), PLAYABLE_TOP + pad, PLAYABLE_BOTTOM - pad)
        self.vx = 0.0
        self.vy = 0.0
        self.alive = True
        self.command = command if command in ("follow", "guard", "hold") else "follow"
        self.hold_x = float(self.x)
        self.hold_y = float(self.y)
        self.slot_index = int(slot_index)
        self.room_ref = room_ref
        self.age = random.uniform(0.0, 6.28)
        self.attack_cd = random.uniform(8.0, 20.0)
        self.gcd_timer = 0.0
        self.telegraph_timer = 0.0
        self.dodge_cd = 0.0
        self.support_cd = float(self.spec.get("medic_interval", 480.0))
        self.facing = (1.0, 0.0)
        self.pending_target = None
        self.hit_flash = 0.0
        self.dodged_hazards = 0
        self.sync_bond = 0.0
        self.sync_flash_timer = 0.0
        self.sync_finisher_pos = None
        self.sync_finishers_count = 0

    def reset_for_room(self, player, room, slot_index=None, occupied=None):
        """Immediately relocate companion to a valid free tile near player and purge all stale room state."""
        if slot_index is not None:
            self.slot_index = int(slot_index)
        self.room_ref = room
        nx, ny = find_free_companion_pos(player, room, slot_index=self.slot_index, occupied=occupied, radius=self.radius)
        self.x = nx
        self.y = ny
        self.vx = 0.0
        self.vy = 0.0
        self.hold_x = nx
        self.hold_y = ny
        if self.command == "hold":
            self.command = "follow"
        self.pending_target = None
        self.telegraph_timer = 0.0
        self.dodge_cd = 0.0
        self.attack_cd = max(float(self.attack_cd), 10.0)
        self.gcd_timer = max(float(self.gcd_timer), 4.0)

    def _push_clear_of_obstacles(self, room):
        """Keep companion strictly inside playable bounds and outside solid obstacle rects."""
        pad = self.radius + 6.0
        self.x = clamp(self.x, PLAYABLE_LEFT + pad, PLAYABLE_RIGHT - pad)
        self.y = clamp(self.y, PLAYABLE_TOP + pad, PLAYABLE_BOTTOM - pad)
        if room is None:
            return
        for obs in getattr(room, "obstacles", ()):
            if not getattr(obs, "alive", False) or not getattr(obs, "blocks_movement", False):
                continue
            r = obs.rect
            closest_x = clamp(self.x, r.left, r.right)
            closest_y = clamp(self.y, r.top, r.bottom)
            dx = self.x - closest_x
            dy = self.y - closest_y
            dist_sq = dx * dx + dy * dy
            if dist_sq < self.radius * self.radius:
                if dist_sq > 1e-4:
                    dist = math.sqrt(dist_sq)
                    push = self.radius - dist + 0.5
                    self.x += (dx / dist) * push
                    self.y += (dy / dist) * push
                else:
                    # Inside rect center: eject toward nearest edge
                    ox = self.x - r.centerx
                    oy = self.y - r.centery
                    if abs(ox) >= abs(oy):
                        self.x = (r.right + self.radius + 1.0) if ox >= 0 else (r.left - self.radius - 1.0)
                    else:
                        self.y = (r.bottom + self.radius + 1.0) if oy >= 0 else (r.top - self.radius - 1.0)
        self.x = clamp(self.x, PLAYABLE_LEFT + pad, PLAYABLE_RIGHT - pad)
        self.y = clamp(self.y, PLAYABLE_TOP + pad, PLAYABLE_BOTTOM - pad)

    def set_command(self, cmd):
        c = str(cmd or "").strip().lower()
        if c == "dismiss":
            self.alive = False
            self.pending_target = None
            return "dismiss"
        if c in ("follow", "guard", "hold"):
            self.command = c
            if c == "hold":
                self.hold_x = float(self.x)
                self.hold_y = float(self.y)
            return c
        return self.command

    def display_name(self, lang="ru"):
        return self.spec["name_en"] if lang == "en" else self.spec["name_ru"]

    def get_light_source(self):
        if not self.alive:
            return None
        if self.npc_key == "pale_wanderer":
            return (self.x, self.y - 6.0, 128.0, 175)
        return (self.x, self.y - 4.0, 74.0, 110)

    def _avoidance_vector(self, room, enemy_projectiles):
        ax, ay = 0.0, 0.0
        if room is not None:
            for hz in getattr(room, "floor_hazards", ()):
                if not getattr(hz, "alive", False):
                    continue
                dx = self.x - hz.x
                dy = self.y - hz.y
                d = math.hypot(dx, dy) or 0.01
                safe_r = float(getattr(hz, "radius", 40.0)) + self.radius + 14.0
                if d < safe_r:
                    weight = (safe_r - d) / max(1.0, safe_r)
                    ax += (dx / d) * (1.8 + weight * 2.8)
                    ay += (dy / d) * (1.8 + weight * 2.8)
                    self.dodged_hazards += 1
            for obs in getattr(room, "obstacles", ()):
                if not getattr(obs, "alive", False) or not getattr(obs, "blocks_movement", False):
                    continue
                ox, oy = obs.rect.centerx, obs.rect.centery
                dx = self.x - ox
                dy = self.y - oy
                d = math.hypot(dx, dy) or 0.01
                safe_r = max(obs.rect.width, obs.rect.height) * 0.55 + self.radius + 4.0
                if d < safe_r:
                    ax += (dx / d) * 1.4
                    ay += (dy / d) * 1.4
        for pr in (enemy_projectiles or ()):
            if not getattr(pr, "alive", False):
                continue
            dx = self.x - pr.x
            dy = self.y - pr.y
            d = math.hypot(dx, dy) or 0.01
            if d < 52.0:
                pvx = float(getattr(pr, "vx", 0.0))
                pvy = float(getattr(pr, "vy", 0.0))
                # Step perpendicular to incoming bullet vector + slight repulsion
                px, py = -pvy, pvx
                pl = math.hypot(px, py) or 1.0
                side = 1.0 if (dx * px + dy * py) >= 0.0 else -1.0
                ax += (px / pl) * side * 1.9 + (dx / d) * 1.1
                ay += (py / pl) * side * 1.9 + (dy / d) * 1.1
        return ax, ay

    def _pick_target(self, player, room, enemies):
        cands = [e for e in (enemies or ()) if getattr(e, "alive", False) and not getattr(e, "disguised", False)]
        if room is not None:
            for tt in getattr(room, "combat_totems", ()):
                if getattr(tt, "alive", False):
                    cands.append(tt)
        if not cands:
            return None
        if self.command == "guard" and player is not None:
            return min(cands, key=lambda t: (t.x - player.x) ** 2 + (t.y - player.y) ** 2)
        return min(cands, key=lambda t: (t.x - self.x) ** 2 + (t.y - self.y) ** 2)

    def _execute_attack(self, player, target, room, player_shots, particles):
        if target is None or not getattr(target, "alive", False):
            return
        dx = target.x - self.x
        dy = target.y - self.y
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        self.facing = (ux, uy)
        base_dmg = float(player.get_effective_damage()) if player is not None else 3.5
        dmg = max(1.4, base_dmg * float(self.spec.get("dmg_mult", 0.7)))

        if self.spec.get("style") == "melee":
            # Shadow dash-slash strike
            lunge = min(56.0, max(16.0, d * 0.75))
            self.x = clamp(self.x + ux * lunge, PLAYABLE_LEFT + self.radius + 4, PLAYABLE_RIGHT - self.radius - 4)
            self.y = clamp(self.y + uy * lunge, PLAYABLE_TOP + self.radius + 4, PLAYABLE_BOTTOM - self.radius - 4)
            self._push_clear_of_obstacles(room)
            hp_b = float(getattr(target, "hp", 0.0))
            try:
                target.take_damage(dmg, ux * 3.8, uy * 3.8, armor_pierce=0.30)
            except TypeError:
                target.take_damage(dmg)
            if player is not None and hasattr(player, "combo"):
                player.combo.register_hit(1)
            if particles is not None:
                from bullet import DamageNumberParticle
                dealt = max(0.5, hp_b - float(getattr(target, "hp", hp_b))) if hp_b > 0 else dmg
                particles.append(RingParticle(target.x, target.y, 26, (238, 238, 238), 10, 2))
                particles.append(DamageNumberParticle(target.x, target.y - float(getattr(target, "radius", 14.0)), dealt))
            play_sound("melee_swing", min_interval=0.14)
        else:
            spd = float(self.spec.get("shot_spd", 7.6))
            proj = Projectile(
                self.x + ux * 10.0,
                self.y + uy * 10.0,
                ux * spd,
                uy * spd,
                dmg,
                float(self.spec.get("range", 310.0)),
                color=self.spec.get("color", (240, 240, 240)),
                radius=4.5,
                homing=bool(self.spec.get("homing", False)),
                spectral=bool(self.spec.get("spectral", False)),
                piercing=bool(self.spec.get("piercing", False)),
                poison=bool(self.spec.get("poison", False)),
                owner_x=self.x,
                owner_y=self.y,
                explosive=bool(self.spec.get("explosive", False)),
                chain_arc=bool(self.spec.get("chain_arc", False)),
                armor_pierce=0.35 if self.spec.get("piercing", False) else 0.0,
            )
            proj.owner = player
            proj.from_companion = True
            if player_shots is not None:
                player_shots.append(proj)
            if particles is not None:
                particles.append(SplashParticle(self.x + ux * 10.0, self.y + uy * 10.0, ux * 1.4, uy * 1.4, (236, 236, 236), 3, 10))
            play_sound("shoot", min_interval=0.12)

        self.attack_cd = float(self.spec.get("cooldown", 46.0))
        self.gcd_timer = float(self.spec.get("gcd", 18.0))
        self.sync_bond = min(100.0, self.sync_bond + 22.0)

    def _try_sync_finisher(self, player, target, room, particles):
        if player is None or target is None or not getattr(target, "alive", False):
            return False
        if self.sync_bond < 100.0:
            return False
        hp_cur = float(getattr(target, "hp", 0.0))
        hp_max = max(1.0, float(getattr(target, "max_hp", hp_cur or 1.0)))
        if hp_cur > hp_max * 0.45 and hp_cur > 14.0:
            return False
        if math.hypot(target.x - self.x, target.y - self.y) > 340.0:
            return False
        fin_dmg = max(12.0, float(player.get_effective_damage()) * 3.2)
        try:
            target.take_damage(fin_dmg, 0.0, 0.0, armor_pierce=1.0)
        except TypeError:
            target.take_damage(fin_dmg)
        self.sync_bond = 0.0
        self.sync_flash_timer = 14.0
        self.sync_finisher_pos = (float(target.x), float(target.y))
        self.sync_finishers_count += 1
        if hasattr(player, "combo"):
            player.combo.register_hit(3)
        if particles is not None:
            particles.append(RingParticle(target.x, target.y, 58, (252, 252, 252), 14, 2))
            particles.append(RingParticle(target.x, target.y, 34, (215, 215, 220), 10, 1))
        play_sound("boss_die", min_interval=0.25)
        return True

    def update(self, player, room, enemies, enemy_projectiles=None, player_shots=None, particles=None, dt=1.0):
        if not self.alive or player is None:
            return
        if room is not None and self.room_ref is not room:
            self.reset_for_room(player, room)
        self.age += 0.09 * dt
        if self.hit_flash > 0.0:
            self.hit_flash = max(0.0, self.hit_flash - dt)
        if self.attack_cd > 0.0:
            self.attack_cd = max(0.0, self.attack_cd - dt)
        if self.gcd_timer > 0.0:
            self.gcd_timer = max(0.0, self.gcd_timer - dt)
        if self.dodge_cd > 0.0:
            self.dodge_cd = max(0.0, self.dodge_cd - dt)
        if self.sync_flash_timer > 0.0:
            self.sync_flash_timer = max(0.0, self.sync_flash_timer - dt)
            if self.sync_flash_timer <= 0.0:
                self.sync_finisher_pos = None

        # Medic out-of-combat utility
        if self.npc_key == "blood_bank_keeper" and player.max_hp > 0 and player.hp < player.max_hp:
            self.support_cd -= dt
            if self.support_cd <= 0.0 and not any(getattr(e, "alive", False) for e in (enemies or ())):
                player.hp = min(player.max_hp, player.hp + 1)
                self.support_cd = float(self.spec.get("medic_interval", 720.0))
                if particles is not None:
                    particles.append(RingParticle(player.x, player.y, 28, (242, 242, 242), 12, 1))

        target = self._pick_target(player, room, enemies)
        if target is not None and math.hypot(player.x - self.x, player.y - self.y) <= 210.0:
            self.sync_bond = min(100.0, self.sync_bond + 0.14 * dt)
            if self.sync_bond >= 100.0:
                self._try_sync_finisher(player, target, room, particles)

        # Compute tactical goal position
        angle_slot = self.slot_index * 2.09 + 2.35
        orbit_r = 52.0
        goal_x = player.x + math.cos(angle_slot) * orbit_r
        goal_y = player.y + math.sin(angle_slot) * orbit_r

        if self.command == "hold":
            goal_x, goal_y = self.hold_x, self.hold_y
        elif self.command == "guard" and target is not None:
            tdx = target.x - player.x
            tdy = target.y - player.y
            td = math.hypot(tdx, tdy) or 1.0
            goal_x = player.x + (tdx / td) * 44.0
            goal_y = player.y + (tdy / td) * 44.0
        elif self.command == "follow" and target is not None and self.spec.get("style") == "melee":
            goal_x = target.x - math.cos(angle_slot) * 24.0
            goal_y = target.y - math.sin(angle_slot) * 24.0

        dx = goal_x - self.x
        dy = goal_y - self.y
        dist = math.hypot(dx, dy)
        mvx, mvy = 0.0, 0.0
        max_spd = 3.25 if self.command != "hold" else 2.65
        if dist > 6.0:
            mvx = (dx / dist) * min(max_spd, dist * 0.14)
            mvy = (dy / dist) * min(max_spd, dist * 0.14)

        avx, avy = self._avoidance_vector(room, enemy_projectiles)
        mvx += avx * 2.2
        mvy += avy * 2.2
        mag = math.hypot(mvx, mvy)
        if mag > 4.2:
            mvx = (mvx / mag) * 4.2
            mvy = (mvy / mag) * 4.2

        self.vx = mvx
        self.vy = mvy
        self.x += self.vx * dt
        self.y += self.vy * dt
        self._push_clear_of_obstacles(room)

        # Telegraph & fire with individual cooldowns + GCD (strictly validate target belongs to current room)
        if self.telegraph_timer > 0.0:
            cancelled = False
            if self.pending_target is not None:
                valid_tgt = False
                if getattr(self.pending_target, "alive", False):
                    if self.pending_target in (enemies or ()):
                        valid_tgt = True
                    elif room is not None and self.pending_target in getattr(room, "combat_totems", ()):
                        valid_tgt = True
                if not valid_tgt:
                    self.pending_target = None
                    self.telegraph_timer = 0.0
                    cancelled = True
            if not cancelled:
                self.telegraph_timer = max(0.0, self.telegraph_timer - dt)
                if self.telegraph_timer <= 0.0:
                    atk_tgt = self.pending_target if (self.pending_target is not None and getattr(self.pending_target, "alive", False)) else target
                    self.pending_target = None
                    if atk_tgt is not None:
                        self._execute_attack(player, atk_tgt, room, player_shots, particles)
        elif target is not None and self.attack_cd <= 0.0 and self.gcd_timer <= 0.0:
            reach = float(self.spec.get("range", 300.0)) + (60.0 if self.spec.get("style") == "melee" else 0.0)
            if math.hypot(target.x - self.x, target.y - self.y) <= reach:
                self.pending_target = target
                self.telegraph_timer = 7.0

    def draw(self, screen):
        if not self.alive:
            return
        sh = get_shadow_surf(30, 11, 110)
        screen.blit(sh, (int(round(self.x - sh.get_width() * 0.5)), int(round(self.y + 13 - sh.get_height() * 0.5))))
        # Distinct monochrome ally sigil ring + diamond anchor beneath feet
        ring_lum = 246 if self.command == "guard" else (208 if self.command == "hold" else 166)
        draw_aa_ring(screen, (ring_lum, ring_lum, ring_lum), int(round(self.x)), int(round(self.y + 10)), 15, 1)
        dia_pts = [(self.x, self.y + 10 - 19), (self.x + 19, self.y + 10), (self.x, self.y + 10 + 19), (self.x - 19, self.y + 10)]
        pygame.draw.aalines(screen, (max(80, ring_lum - 60), max(80, ring_lum - 60), max(80, ring_lum - 60)), True, dia_pts)
        if self.telegraph_timer > 0.0:
            fx, fy = self.facing
            draw_aa_ring(screen, (252, 252, 252), int(round(self.x)), int(round(self.y)), int(14 + (7.0 - self.telegraph_timer) * 1.8), 1)
            pygame.draw.aaline(screen, (242, 242, 242), (self.x, self.y - 2), (self.x + fx * 24.0, self.y - 2 + fy * 24.0))
        draw_humanoid_npc(screen, self.npc_key, self.x, self.y, scale=0.84, age=self.age, activated=True, near_player=True)

        # Tiny monochrome ally badge (◆F / ◆G / ◆H)
        from social_systems import get_font
        tag = {"follow": "F", "guard": "G", "hold": "H"}.get(self.command, "F")
        ts = render_text_cached(get_font(10, bold=True), tag, (244, 244, 244))
        bx, by = int(self.x - 8), int(self.y - 33)
        pygame.draw.rect(screen, (14, 14, 16), (bx, by, 16, 13), border_radius=3)
        pygame.draw.rect(screen, (ring_lum, ring_lum, ring_lum), (bx, by, 16, 13), 1, border_radius=3)
        screen.blit(ts, (int(self.x - ts.get_width() * 0.5), by + 1))
        # Compact monochrome Sync Bond bar beneath companion badge
        bar_w = 24
        bx_bar = int(self.x - bar_w * 0.5)
        by_bar = by - 5
        pygame.draw.rect(screen, (20, 20, 22), (bx_bar, by_bar, bar_w, 3))
        fill_w = int(bar_w * max(0.0, min(1.0, self.sync_bond / 100.0)))
        if fill_w > 0:
            fill_col = (255, 255, 255) if self.sync_bond >= 100.0 else (188, 188, 194)
            pygame.draw.rect(screen, fill_col, (bx_bar, by_bar, fill_w, 3))
        if self.sync_flash_timer > 0.0 and self.sync_finisher_pos is not None:
            tx, ty = self.sync_finisher_pos
            pygame.draw.aaline(screen, (255, 255, 255), (self.x, self.y - 4), (tx, ty))
            draw_aa_ring(screen, (252, 252, 252), int(round(tx)), int(round(ty)), int(22 + (14.0 - self.sync_flash_timer) * 2.5), 2)

    def to_dict(self):
        return {
            "npc_key": self.npc_key,
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "command": self.command,
            "hold_x": round(self.hold_x, 1),
            "hold_y": round(self.hold_y, 1),
            "slot_index": int(self.slot_index),
        }

    @classmethod
    def from_dict(cls, data):
        c = cls(
            str(data.get("npc_key", "pale_wanderer")),
            float(data.get("x", 0.0)),
            float(data.get("y", 0.0)),
            command=str(data.get("command", "follow")),
            slot_index=int(data.get("slot_index", 0)),
        )
        c.hold_x = float(data.get("hold_x", c.x))
        c.hold_y = float(data.get("hold_y", c.y))
        return c


def recruit_npc_companion(player, npc_key, room=None, source_obj=None):
    """Recruit an NPC into player's active companion squad (max MAX_COMPANIONS)."""
    if player is None:
        return None
    if not hasattr(player, "companions"):
        player.companions = []
    cur_room = room if room is not None else getattr(player, "current_room", None)
    active = reindex_companions(player)
    # Avoid duplicate companion of same npc_key if already present
    for existing in active:
        if existing.npc_key == npc_key:
            existing.room_ref = cur_room
            return existing
    if len(player.companions) >= MAX_COMPANIONS:
        player.companions.pop(0)
        reindex_companions(player)
    occ = [(c.x, c.y) for c in player.companions if getattr(c, "alive", False)]
    sx, sy = find_free_companion_pos(player, cur_room, slot_index=len(player.companions), occupied=occ)
    comp = NpcCompanion(npc_key, sx, sy, command="follow", slot_index=len(player.companions), room_ref=cur_room)
    player.companions.append(comp)
    reindex_companions(player)
    if npc_key == "ancient_oracle":
        player.compass_reveal = True
    elif npc_key == "pale_wanderer":
        player.lantern_bonus = min(1.8, float(getattr(player, "lantern_bonus", 1.0)) + 0.15)
    if source_obj is not None:
        source_obj.alive = False
        if hasattr(source_obj, "used"):
            source_obj.used = True
    return comp


def apply_companion_command(player, command, target_idx=None, lang="ru"):
    """Issue follow / guard / hold / dismiss / cycle to active companions."""
    if player is None or not hasattr(player, "companions"):
        return (False, "Отряд пуст." if lang == "ru" else "No companions in squad.")
    active = [c for c in player.companions if getattr(c, "alive", False)]
    if not active:
        return (False, "Отряд пуст." if lang == "ru" else "No companions in squad.")
    raw = str(command or "cycle").strip().lower()
    if raw == "cycle":
        order = ("follow", "guard", "hold")
        cur = active[0].command
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "follow"
        raw = nxt
    if raw not in COMPANION_COMMANDS:
        return (False, f"Unknown command: {raw}")

    targets = active
    if target_idx is not None and 0 <= int(target_idx) < len(active):
        targets = [active[int(target_idx)]]

    for c in targets:
        c.set_command(raw)
    reindex_companions(player)

    labels_ru = {
        "follow": "Отряд: СЛЕДОВАТЬ (Follow)",
        "guard": "Отряд: ЗАЩИТА (Guard)",
        "hold": "Отряд: ДЕРЖАТЬ ПОЗИЦИЮ (Hold)",
        "dismiss": "Спутник отпущен (Dismiss)",
    }
    labels_en = {
        "follow": "Squad Order: FOLLOW",
        "guard": "Squad Order: GUARD",
        "hold": "Squad Order: HOLD POSITION",
        "dismiss": "Companion Dismissed",
    }
    msg = (labels_ru if lang == "ru" else labels_en).get(raw, raw)
    return (True, msg)

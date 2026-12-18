import math
import random
import pygame
from bullet import EnemyProjectile
from combat_core import (
    CombatTotem,
    FloorHazard,
    build_enemy_scheduler,
    get_enemy_combat_style,
)
from enemy_visuals import draw_angular_enemy
from sound import play_sound
from settings import (
    ENEMY_BASE_STATS,
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    _prune_cache,
    angle_slerp,
    clamp,
    draw_aa_circle,
    draw_aa_ellipse,
    draw_aa_poly,
    draw_aa_ring,
    draw_dynamic_shadow,
    get_disc_sprite,
    get_glow_surf,
    get_particle_surf,
    get_shadow_surf,
    register_render_cache,
    render_4x_smooth,
    spring_step,
)


_ALLY_CACHE = register_render_cache({})


def _get_ally_sprite(kind):
    spr = _ALLY_CACHE.get(kind)
    if spr is not None:
        return spr
    _prune_cache(_ALLY_CACHE, 16)
    s = 4.0
    if kind == "blue_fly":
        def _draw(hi, hw, hh):
            cx, cy = hw * 0.5, hh * 0.5
            draw_aa_ellipse(hi, (238, 238, 238, 255), cx - 5 * s, cy - 4 * s, 4 * s, 2 * s)
            draw_aa_ellipse(hi, (238, 238, 238, 255), cx + 5 * s, cy - 4 * s, 4 * s, 2 * s)
            draw_aa_circle(hi, (242, 242, 242, 255), cx, cy, 6 * s)
            draw_aa_circle(hi, (22, 22, 22, 255), cx, cy, 4 * s)

        spr = render_4x_smooth(22, 22, _draw, blur_radius=0.2)
    elif kind == "blue_spider":
        def _draw(hi, hw, hh):
            cx, cy = hw * 0.5, hh * 0.5
            for side in (-1, 1):
                pygame.draw.line(hi, (228, 228, 228, 255), (int(cx), int(cy)), (int(cx + side * 8 * s), int(cy - 4 * s)), int(2 * s))
                pygame.draw.line(hi, (228, 228, 228, 255), (int(cx), int(cy)), (int(cx + side * 8 * s), int(cy + 4 * s)), int(2 * s))
            draw_aa_circle(hi, (242, 242, 242, 255), cx, cy, 6 * s)
            draw_aa_circle(hi, (24, 24, 24, 255), cx, cy, 4 * s)

        spr = render_4x_smooth(22, 22, _draw, blur_radius=0.2)
    elif kind == "ghost":
        def _draw(hi, hw, hh):
            cx, cy = hw * 0.5, hh * 0.5
            draw_aa_circle(hi, (236, 236, 236, 255), cx, cy, 10 * s)
            draw_aa_ring(hi, (250, 250, 250, 255), cx, cy, 12 * s, int(s))
            draw_aa_circle(hi, (20, 20, 20, 255), cx - 3 * s, cy - 2 * s, 2 * s)
            draw_aa_circle(hi, (20, 20, 20, 255), cx + 3 * s, cy - 2 * s, 2 * s)

        spr = render_4x_smooth(28, 28, _draw, blur_radius=0.2)
    else:
        def _draw(hi, hw, hh):
            cx, cy = hw * 0.5, hh * 0.5
            draw_aa_circle(hi, (248, 248, 248, 255), cx, cy, 3.2 * s)
            draw_aa_circle(hi, (16, 16, 16, 255), cx, cy, 1.4 * s)

        spr = render_4x_smooth(10, 10, _draw, blur_radius=0.15)
    _ALLY_CACHE[kind] = spr
    return spr

REGULAR_ENEMY_TYPES = [
    "fly",
    "spider",
    "pooter",
    "gaper",
    "maggot",
    "clot",
    "hopper",
    "horf",
    "bony",
    "vis",
    "boil",
    "leech",
    "shadow_weaver",
    "whispering_phantom",
    "mimic_double",
    "many_eyed_watcher",
    "ash_stalker",
    "obsidian_automaton",
    "thread_serpent",
    "abyss_leaper",
    "mortar_cultist",
    "cinder_bomber",
    "pulse_sentinel",
]

def draw_enemy_visual(
    screen,
    enemy_type,
    x,
    y,
    r,
    age=0.0,
    flash=False,
    facing_angle=0.0,
    disguised=False,
    trail=None,
    slam_ring=0.0,
    air_z=0.0,
    light_sources=None,
    telegraph=0.0,
    death_progress=0.0,
):
    draw_angular_enemy(
        screen,
        enemy_type,
        x,
        y,
        r,
        age=age,
        flash=flash,
        facing_angle=facing_angle,
        disguised=disguised,
        trail=trail,
        slam_ring=slam_ring,
        air_z=air_z,
        light_sources=light_sources,
        telegraph=telegraph,
        death_progress=death_progress,
    )


class Enemy:
    def __init__(self, x, y, enemy_type="gaper", hp=20, speed=2.0, radius=16, flying=False, split_tier=0):
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.enemy_type = enemy_type
        self.hp = float(hp)
        self.max_hp = float(hp)
        self.speed = float(speed)
        self.radius = float(radius)
        self.flying = bool(flying)
        self.split_tier = int(split_tier)
        self.alive = True
        self.hit_flash = 0.0
        self.poison_timer = 0.0
        self.knockback_x = 0.0
        self.knockback_y = 0.0
        self.age = random.uniform(0.0, 20.0)
        self.ai_timer = random.randint(20, 75)
        self.shoot_cd = random.randint(45, 110)
        self.orbital_hit_cd = 0.0
        self.dir_angle = random.uniform(0.0, math.pi * 2.0)
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.scale_vel = 0.0
        self.disguised = enemy_type == "mimic_double"
        self.trail = [(self.x, self.y) for _ in range(7)]
        self.slam_ring = 0.0
        self.air_z = 0.0
        self.jump_timer = 0.0
        self.fuse_timer = 0.0
        self.pending_slam = None
        self.pending_explosion = None
        self.pending_shockwave = None
        self.death_timer = 0.0
        self.death_max = 18.0
        self.tp_cd = random.uniform(135.0, 210.0)
        self.tp_timer = 0.0
        self.tp_target = None
        self.buff_timer = 0.0
        self.shield_linked_timer = 0.0
        self.combat_style = get_enemy_combat_style(enemy_type)
        self.mechanic_id = self.combat_style["mechanic_id"]
        self.scheduler = build_enemy_scheduler(enemy_type)
        self.telegraph_angle = self.dir_angle
        self.telegraph_target = None
        self.last_damage_dealt = 0.0
        self._dash_vx = 0.0
        self._dash_vy = 0.0

    def is_vulnerable(self):
        return bool(self.alive and self.scheduler.is_vulnerable())

    def take_damage(self, dmg, kx=0.0, ky=0.0, armor_pierce=0.0):
        actual = float(dmg)
        ap = clamp(float(armor_pierce), 0.0, 1.0)
        if self.enemy_type == "maggot" and (kx != 0.0 or ky != 0.0):
            fx = math.cos(self.dir_angle)
            fy = math.sin(self.dir_angle)
            kd = math.hypot(kx, ky) or 1.0
            if (kx / kd) * fx + (ky / kd) * fy > 0.35:
                mit = 0.45 * (1.0 - ap)
                actual = max(0.5, actual * (1.0 - mit))
        if self.shield_linked_timer > 0.0:
            shield_mit = 0.42 * (1.0 - ap)
            actual = max(0.5, actual * (1.0 - shield_mit))
        if self.is_vulnerable():
            actual *= self.scheduler.counter_mult
        self.hp -= actual
        self.last_damage_dealt = actual
        self.hit_flash = 6.0
        self.scale_vel += 0.16
        if self.disguised:
            self.disguised = False
        self.knockback_x += kx
        self.knockback_y += ky
        if self.hp <= 0:
            self.alive = False
            self.death_timer = self.death_max
            if self.enemy_type == "cinder_bomber" and self.pending_explosion is None:
                self.pending_explosion = (self.x, self.y, 76.0, 1)
        return actual

    def get_split_children(self):
        if self.enemy_type == "clot" and self.split_tier == 0:
            children = []
            for ox in (-16.0, 16.0):
                ch = Enemy(
                    clamp(self.x + ox, PLAYABLE_LEFT + 20, PLAYABLE_RIGHT - 20),
                    self.y,
                    enemy_type="clot",
                    hp=max(8, int(round(self.max_hp * 0.48))),
                    speed=self.speed * 1.25,
                    radius=max(10.0, self.radius * 0.72),
                    flying=False,
                    split_tier=1,
                )
                ch.knockback_x = ox * 0.18
                children.append(ch)
            return children
        return []

    def get_light_source(self):
        if not self.alive:
            return None
        if self.enemy_type in ("many_eyed_watcher", "whispering_phantom", "obsidian_automaton"):
            rad = 115 if self.enemy_type == "many_eyed_watcher" else 92
            return (self.x, self.y, rad, 134)
        return None

    def _fire_rim(self, enemy_projectiles, ang, spd, radius=6.0, homing=False):
        off = self.radius * 0.85
        sx = clamp(self.x + math.cos(ang) * off, PLAYABLE_LEFT + 6.0, PLAYABLE_RIGHT - 6.0)
        sy = clamp(self.y + math.sin(ang) * off, PLAYABLE_TOP + 6.0, PLAYABLE_BOTTOM - 6.0)
        enemy_projectiles.append(
            EnemyProjectile(sx, sy, math.cos(ang) * spd, math.sin(ang) * spd, radius=radius, homing=homing)
        )

    def _step_teleport(self, player, room, dt, silent, min_dist=130.0, max_dist=250.0):
        if self.tp_timer > 0.0 and self.tp_target is not None:
            self.tp_timer -= dt
            if self.tp_timer <= 0.0:
                tx, ty = self.tp_target
                self.x = tx
                self.y = ty
                self.trail = [(self.x, self.y) for _ in self.trail]
                self.tp_target = None
                self.slam_ring = 18.0
                self.scale_vel += 0.22
                self.tp_cd = random.uniform(145.0, 225.0)
                if not silent:
                    play_sound("enemy_dash", min_interval=0.18)
                return True
            return False
        self.tp_cd -= dt
        if self.tp_cd <= 0.0:
            base_a = math.atan2(self.y - player.y, self.x - player.x) + random.uniform(-1.55, 1.55)
            rad = random.uniform(min_dist, max_dist)
            tx = clamp(player.x + math.cos(base_a) * rad, PLAYABLE_LEFT + self.radius + 18.0, PLAYABLE_RIGHT - self.radius - 18.0)
            ty = clamp(player.y + math.sin(base_a) * rad, PLAYABLE_TOP + self.radius + 18.0, PLAYABLE_BOTTOM - self.radius - 18.0)
            self.tp_target = (tx, ty)
            self.tp_timer = 28.0
        return False

    def _pulse_ally_haste(self, room, radius=220.0, duration=120.0):
        if room is None:
            return
        for ally in getattr(room, "enemies", ()):
            if ally is self or not getattr(ally, "alive", False):
                continue
            if math.hypot(ally.x - self.x, ally.y - self.y) <= radius:
                ally.buff_timer = max(float(getattr(ally, "buff_timer", 0.0)), duration)

    def _move_with_room(self, room, dx, dy):
        self.x += dx
        self.y += dy
        r = self.radius
        if self.x - r < PLAYABLE_LEFT:
            self.x = PLAYABLE_LEFT + r
            self.dir_angle = math.pi - self.dir_angle
        elif self.x + r > PLAYABLE_RIGHT:
            self.x = PLAYABLE_RIGHT - r
            self.dir_angle = math.pi - self.dir_angle
        if self.y - r < PLAYABLE_TOP:
            self.y = PLAYABLE_TOP + r
            self.dir_angle = -self.dir_angle
        elif self.y + r > PLAYABLE_BOTTOM:
            self.y = PLAYABLE_BOTTOM - r
            self.dir_angle = -self.dir_angle

        if not self.flying and self.air_z < 8.0 and room is not None:
            for _pass in range(2):
                for obs in room.obstacles:
                    if not obs.alive or not obs.blocks_movement:
                        continue
                    rx = max(obs.rect.left, min(self.x, obs.rect.right))
                    ry = max(obs.rect.top, min(self.y, obs.rect.bottom))
                    ox = self.x - rx
                    oy = self.y - ry
                    dist = math.hypot(ox, oy)
                    if dist < r:
                        if dist > 0.001:
                            push = r - dist
                            self.x += (ox / dist) * push
                            self.y += (oy / dist) * push
                        else:
                            d_left = abs(self.x - obs.rect.left)
                            d_right = abs(obs.rect.right - self.x)
                            d_top = abs(self.y - obs.rect.top)
                            d_bot = abs(obs.rect.bottom - self.y)
                            m_min = min(d_left, d_right, d_top, d_bot)
                            if m_min == d_left:
                                self.x = obs.rect.left - r - 1.0
                            elif m_min == d_right:
                                self.x = obs.rect.right + r + 1.0
                            elif m_min == d_top:
                                self.y = obs.rect.top - r - 1.0
                            else:
                                self.y = obs.rect.bottom + r + 1.0
            self.x = max(PLAYABLE_LEFT + r, min(PLAYABLE_RIGHT - r, self.x))
            self.y = max(PLAYABLE_TOP + r, min(PLAYABLE_BOTTOM - r, self.y))

    def update(self, player, room, enemy_projectiles, dt=1.0, skatole_active=False):
        if not self.alive:
            return
        self.age += 0.14 * dt
        if self.hit_flash > 0:
            self.hit_flash = max(0.0, self.hit_flash - dt)
        if self.slam_ring > 0:
            self.slam_ring = max(0.0, self.slam_ring - dt)
        if self.orbital_hit_cd > 0:
            self.orbital_hit_cd = max(0.0, self.orbital_hit_cd - dt)
        if self.poison_timer > 0:
            self.poison_timer -= dt
            self.hp -= 0.08 * dt
            if self.hp <= 0:
                self.alive = False
                return

        self.scale_x, self.scale_vel = spring_step(self.scale_x, self.scale_vel, 1.0, 0.22, 0.72, dt)
        self.scale_y = 2.0 - self.scale_x

        if abs(self.knockback_x) > 0.05 or abs(self.knockback_y) > 0.05:
            self._move_with_room(room, self.knockback_x * dt, self.knockback_y * dt)
            damp = 0.78 ** dt
            self.knockback_x *= damp
            self.knockback_y *= damp

        # Soft neighbor separation so enemies fan out & flank instead of stacking
        if room is not None and self.enemy_type != "boil":
            sep_x = sep_y = 0.0
            my_r = self.radius
            for other in getattr(room, "enemies", ()):
                if other is self or not getattr(other, "alive", False):
                    continue
                sdx = self.x - other.x
                sdy = self.y - other.y
                min_d = my_r + getattr(other, "radius", 14.0) + 8.0
                if abs(sdx) < min_d and abs(sdy) < min_d:
                    sd = math.hypot(sdx, sdy)
                    if 0.01 < sd < min_d:
                        push = (min_d - sd) / min_d
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
            if sep_x or sep_y:
                self._move_with_room(room, sep_x * 0.85 * dt, sep_y * 0.85 * dt)

        is_cloaked = getattr(player, "invis_timer", 0.0) > 0.0
        if is_cloaked:
            wander_a = self.age * 0.45 + (id(self) % 7)
            dx = math.cos(wander_a) * 120.0
            dy = math.sin(wander_a) * 120.0
            dist = 320.0
            ux, uy = math.cos(wander_a) * 0.35, math.sin(wander_a) * 0.35
            target_ang = math.atan2(uy, ux)
            self.dir_angle = angle_slerp(self.dir_angle, target_ang, 0.04 * dt)
        else:
            dx = player.x - self.x
            dy = player.y - self.y
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            target_ang = math.atan2(dy, dx)
            self.dir_angle = angle_slerp(self.dir_angle, target_ang, 0.10 * dt)

        if self.enemy_type in ("whispering_phantom", "thread_serpent", "ash_stalker"):
            prev = (self.x, self.y)
            new_tr = []
            for tx, ty in self.trail:
                tdx, tdy = prev[0] - tx, prev[1] - ty
                td = math.hypot(tdx, tdy) or 1.0
                if td > 10.0:
                    tx += (tdx / td) * (td - 10.0)
                    ty += (tdy / td) * (td - 10.0)
                new_tr.append((tx, ty))
                prev = (tx, ty)
            self.trail = new_tr

        floor_lvl = int(getattr(room, "floor_level", 1) or 1) if room is not None else 1
        silent = bool(getattr(player, "preview_mode", False))
        if self.shield_linked_timer > 0.0:
            self.shield_linked_timer = max(0.0, self.shield_linked_timer - dt)
        if self.buff_timer > 0.0:
            self.buff_timer = max(0.0, self.buff_timer - dt)
            dt_move = dt * 1.26
            speed_mult = 1.22
        else:
            dt_move = dt
            speed_mult = 1.0

        # Mimic ambush reveal check
        if self.enemy_type == "mimic_double" and self.disguised:
            if not is_cloaked and dist < 165.0:
                self.disguised = False
                self.scale_vel = 0.25
                if not silent:
                    play_sound("enemy_dash", min_interval=0.15)
            else:
                return

        # Keep cinder_bomber fuse synced nicely if player gets very close
        if self.enemy_type == "cinder_bomber" and not is_cloaked and dist < 108.0 and not self.scheduler.is_busy():
            self.scheduler.cooldowns["arm_fuse"] = 0.0
            self.scheduler.gcd_timer = min(self.scheduler.gcd_timer, 4.0)

        # Build preferred skills (e.g. avoid spamming extra totems if cap already active)
        preferred = None
        if self.enemy_type == "obsidian_automaton":
            has_shield_totem = room is not None and any(
                getattr(t, "alive", True) and getattr(t, "kind", "") == "shield_link"
                for t in getattr(room, "combat_totems", ())
            )
            preferred = ["pulse_barrage"] if has_shield_totem else ["deploy_shield_totem", "pulse_barrage"]
        elif self.enemy_type == "pulse_sentinel":
            has_haste_totem = room is not None and any(
                getattr(t, "alive", True) and getattr(t, "kind", "") == "haste_beacon"
                for t in getattr(room, "combat_totems", ())
            )
            preferred = ["shock_nova"] if has_haste_totem else ["deploy_haste_totem", "shock_nova"]

        can_act = (not is_cloaked) and (not (self.enemy_type == "fly" and skatole_active))
        events = self.scheduler.update(
            dt=dt_move,
            combat_phase=1,
            can_act=can_act,
            speed_mult=speed_mult,
            preferred_skills=preferred,
        )

        # Handle phase transition events (telegraph setup & strike execution across all 23 unique styles)
        for ev_name, sid in events:
            if ev_name == "telegraph_start":
                self._on_telegraph_start(sid, player, dx, dy, dist, floor_lvl)
            elif ev_name == "strike_start":
                self._on_strike_start(sid, player, room, enemy_projectiles, dx, dy, ux, uy, dist, floor_lvl, silent)
            elif ev_name == "recovery_start":
                self.telegraph_target = None
                if self.enemy_type in ("hopper", "abyss_leaper") and self.air_z > 0.0:
                    self._finish_leap(room, enemy_projectiles, is_cloaked, floor_lvl, silent)

        # Continuous per-frame movement & active phase kinematics
        self._step_movement_and_active_phase(
            player, room, enemy_projectiles, dt, dt_move, dx, dy, ux, uy, dist, is_cloaked, skatole_active, floor_lvl, silent
        )

    def _on_telegraph_start(self, sid, player, dx, dy, dist, floor_lvl):
        base_a = math.atan2(dy, dx)
        if sid == "ricochet_bone":
            lead_t = (dist / 6.0) * (0.48 if floor_lvl >= 2 else 0.20)
            tx = player.x + getattr(player, "vx", 0.0) * lead_t
            ty = player.y + getattr(player, "vy", 0.0) * lead_t
            self.telegraph_angle = math.atan2(ty - self.y, tx - self.x)
        elif sid == "cardinal_ram":
            if abs(dx) > abs(dy):
                self.telegraph_angle = 0.0 if dx >= 0.0 else math.pi
            else:
                self.telegraph_angle = (math.pi * 0.5) if dy >= 0.0 else (-math.pi * 0.5)
        else:
            self.telegraph_angle = base_a

        if sid in ("leap_slam", "vortex_leap"):
            tx = clamp(player.x + random.uniform(-20.0, 20.0), PLAYABLE_LEFT + 28.0, PLAYABLE_RIGHT - 28.0)
            ty = clamp(player.y + random.uniform(-20.0, 20.0), PLAYABLE_TOP + 28.0, PLAYABLE_BOTTOM - 28.0)
            self.telegraph_target = (tx, ty)
        elif sid in ("acid_lob", "siege_salvo"):
            tx = clamp(player.x + random.uniform(-24.0, 24.0), PLAYABLE_LEFT + 28.0, PLAYABLE_RIGHT - 28.0)
            ty = clamp(player.y + random.uniform(-24.0, 24.0), PLAYABLE_TOP + 28.0, PLAYABLE_BOTTOM - 28.0)
            self.telegraph_target = (tx, ty)
        elif sid in ("dark_blink", "phase_flank"):
            ang = math.atan2(self.y - player.y, self.x - player.x) + (math.pi if sid == "phase_flank" else random.uniform(-1.4, 1.4))
            rad = random.uniform(115.0, 200.0) if sid == "phase_flank" else random.uniform(140.0, 235.0)
            tx = clamp(player.x + math.cos(ang) * rad, PLAYABLE_LEFT + self.radius + 18.0, PLAYABLE_RIGHT - self.radius - 18.0)
            ty = clamp(player.y + math.sin(ang) * rad, PLAYABLE_TOP + self.radius + 18.0, PLAYABLE_BOTTOM - self.radius - 18.0)
            self.telegraph_target = (tx, ty)
        else:
            self.telegraph_target = None

    def _on_strike_start(self, sid, player, room, enemy_projectiles, dx, dy, ux, uy, dist, floor_lvl, silent):
        ang = self.telegraph_angle
        if sid in ("swarm_dive", "web_pounce", "frenzy_lunge", "cardinal_ram", "drain_dash", "hex_lunge", "ember_streak"):
            spd_mult = 2.35 if sid in ("ember_streak", "drain_dash") else (2.05 if sid == "frenzy_lunge" else 1.85)
            self._dash_vx = math.cos(ang) * self.speed * spd_mult
            self._dash_vy = math.sin(ang) * self.speed * spd_mult
            self.scale_x = 1.24
            if sid == "web_pounce" and floor_lvl >= 3:
                for off in (-0.20, 0.20):
                    enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(ang + off) * 4.4, math.sin(ang + off) * 4.4, radius=5.0))
            elif sid == "hex_lunge":
                offs = (-0.28, 0.0, 0.28) if floor_lvl >= 3 else (-0.18, 0.18)
                for off in offs:
                    self._fire_rim(enemy_projectiles, ang + off, 4.9, radius=6.0)
            elif sid == "ember_streak" and room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("ash_ember", self.x, self.y, radius=32.0, ttl=195.0, active_delay=8.0))
            elif sid == "frenzy_lunge" and floor_lvl >= 3:
                for k in range(4):
                    self._fire_rim(enemy_projectiles, ang + k * (math.pi * 0.5), 3.8, radius=5.5)
            elif sid == "swarm_dive" and floor_lvl >= 3:
                for off in (-0.26, 0.26):
                    self._fire_rim(enemy_projectiles, ang + off + math.pi, 3.6, radius=4.8)
            if not silent:
                play_sound("enemy_dash", min_interval=0.14)
            return

        if sid == "drop_web":
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("web_snare", self.x, self.y, radius=44.0, ttl=260.0, active_delay=8.0))
            self.slam_ring = 14.0
            return

        if sid == "cone_spit":
            offs = (-0.20, 0.0, 0.20) if floor_lvl >= 3 else (-0.14, 0.14)
            for off in offs:
                self._fire_rim(enemy_projectiles, ang + off, 4.6, radius=6.0)
            self.knockback_x -= math.cos(ang) * 2.1
            self.knockback_y -= math.sin(ang) * 2.1
            self.scale_x = 0.80
            if not silent:
                play_sound("enemy_spit", min_interval=0.14)
            return

        if sid == "cross_volley":
            phase_rot = (math.pi * 0.25) if (int(self.age) % 2 == 1) else 0.0
            for k in range(4):
                a = k * (math.pi * 0.5) + phase_rot
                enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(a) * 4.0, math.sin(a) * 4.0, radius=5.5))
            if floor_lvl >= 3:
                enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(ang) * 3.6, math.sin(ang) * 3.6, radius=6.0, homing=True))
            if not silent:
                play_sound("enemy_spit", min_interval=0.14)
            return

        if sid in ("leap_slam", "vortex_leap"):
            tx, ty = self.telegraph_target if self.telegraph_target is not None else (player.x, player.y)
            dur = max(16.0, self.scheduler.phase_max)
            self._dash_vx = (tx - self.x) / dur
            self._dash_vy = (ty - self.y) / dur
            self.jump_timer = dur
            if not silent:
                play_sound("enemy_jump", min_interval=0.16)
            return

        if sid == "snap_salvo":
            offs = (-0.22, 0.0, 0.22) if floor_lvl >= 3 else (0.0,)
            for off in offs:
                self._fire_rim(enemy_projectiles, ang + off, 5.0, radius=6.4)
            self.knockback_x -= math.cos(ang) * 2.4
            self.knockback_y -= math.sin(ang) * 2.4
            self.scale_x = 0.78
            if not silent:
                play_sound("enemy_spit", min_interval=0.14)
            return

        if sid == "ricochet_bone":
            offs = (-0.14, 0.14) if floor_lvl >= 3 else (0.0,)
            for off in offs:
                self._fire_rim(enemy_projectiles, ang + off, 5.6, radius=6.5)
            self.scale_x = 1.18
            if not silent:
                play_sound("enemy_bone", min_interval=0.14)
            return

        if sid == "rail_beam":
            steps = 4 if floor_lvl >= 3 else 3
            for step_i in range(steps):
                self._fire_rim(enemy_projectiles, ang, 4.9 + step_i * 1.05, radius=6.8)
            if floor_lvl >= 3:
                for off in (-0.26, 0.26):
                    self._fire_rim(enemy_projectiles, ang + off, 5.2, radius=5.8)
            self.knockback_x -= math.cos(ang) * 2.8
            self.knockback_y -= math.sin(ang) * 2.8
            self.scale_x = 0.76
            if not silent:
                play_sound("enemy_pulse", min_interval=0.16)
            return

        if sid == "spore_ring":
            self.slam_ring = 20.0
            self.scale_x = 0.74
            cnt = 8 if floor_lvl >= 3 else 6
            for i in range(cnt):
                a = i * (2.0 * math.pi / cnt) + self.age * 0.25
                self._fire_rim(enemy_projectiles, a, 4.2 if (i % 2 == 0) else 3.6, radius=5.5)
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("acid_pool", self.x, self.y, radius=46.0, ttl=240.0, active_delay=12.0))
            if not silent:
                play_sound("enemy_spit", min_interval=0.16)
            return

        if sid == "acid_lob":
            tx, ty = self.telegraph_target if self.telegraph_target is not None else (player.x, player.y)
            enemy_projectiles.append(
                EnemyProjectile(
                    self.x, self.y, 0.0, 0.0, radius=7.0, lobbed=True,
                    target_x=tx, target_y=ty, blast_radius=46.0, total_frames=40.0,
                )
            )
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("acid_pool", tx, ty, radius=42.0, ttl=210.0, active_delay=40.0))
            if not silent:
                play_sound("enemy_spit", min_interval=0.16)
            return

        if sid == "shadow_fan":
            spreads = (-0.32, -0.14, 0.0, 0.14, 0.32) if floor_lvl >= 4 else (-0.24, 0.0, 0.24)
            for idx_s, spread in enumerate(spreads):
                use_h = floor_lvl >= 3 and (idx_s == 0 or idx_s == len(spreads) - 1)
                self._fire_rim(enemy_projectiles, ang + spread, 4.3, radius=6.0, homing=use_h)
            if not silent:
                play_sound("enemy_phantom", min_interval=0.14)
            return

        if sid == "dark_blink":
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("darkness_pool", self.x, self.y, radius=48.0, ttl=240.0, active_delay=10.0))
            if self.telegraph_target is not None:
                self.x, self.y = self.telegraph_target
                self.trail = [(self.x, self.y) for _ in self.trail]
            self.slam_ring = 18.0
            if not silent:
                play_sound("enemy_dash", min_interval=0.16)
            return

        if sid == "silence_bolt":
            if floor_lvl >= 3:
                for off in (-0.32, 0.32):
                    self._fire_rim(enemy_projectiles, ang + off, 4.4, radius=6.4, homing=True)
            else:
                self._fire_rim(enemy_projectiles, ang, 4.6, radius=6.4, homing=True)
            if room is not None and hasattr(room, "add_floor_hazard"):
                sx = clamp(player.x + random.uniform(-16.0, 16.0), PLAYABLE_LEFT + 28.0, PLAYABLE_RIGHT - 28.0)
                sy = clamp(player.y + random.uniform(-16.0, 16.0), PLAYABLE_TOP + 28.0, PLAYABLE_BOTTOM - 28.0)
                room.add_floor_hazard(FloorHazard("seal_sigil", sx, sy, radius=34.0, ttl=140.0, active_delay=26.0))
            if dist <= 115.0 and hasattr(player, "apply_combat_debuff"):
                player.apply_combat_debuff("sealed", 85.0)
            if not silent:
                play_sound("enemy_phantom", min_interval=0.16)
            return

        if sid == "phase_flank":
            if self.telegraph_target is not None:
                self.x, self.y = self.telegraph_target
                self.trail = [(self.x, self.y) for _ in self.trail]
            self.slam_ring = 16.0
            ba = math.atan2(player.y - self.y, player.x - self.x)
            self._fire_rim(enemy_projectiles, ba, 4.5, radius=6.0, homing=True)
            if not silent:
                play_sound("enemy_phantom", min_interval=0.16)
            return

        if sid == "invert_pulse":
            self.slam_ring = 24.0
            if dist <= 135.0 and hasattr(player, "apply_combat_debuff"):
                player.apply_combat_debuff("inverted", 110.0)
            for k in range(6):
                self._fire_rim(enemy_projectiles, k * (math.pi / 3.0), 3.9, radius=5.5)
            if not silent:
                play_sound("enemy_pulse", min_interval=0.18)
            return

        if sid == "spiral_stare":
            arms = 8 if floor_lvl >= 3 else 6
            for i in range(arms):
                a = self.age * 0.6 + i * (2.0 * math.pi / arms)
                spd = 4.5 if (floor_lvl >= 2 and i % 2 == 0) else 3.7
                self._fire_rim(enemy_projectiles, a, spd, radius=6.0)
            if not silent:
                play_sound("enemy_pulse", min_interval=0.16)
            return

        if sid == "blind_flare":
            self.slam_ring = 26.0
            if dist <= 185.0 and hasattr(player, "apply_combat_debuff"):
                player.apply_combat_debuff("blind", 125.0)
            for i in range(8):
                self._fire_rim(enemy_projectiles, i * (math.pi * 0.25), 3.8, radius=5.5)
            if not silent:
                play_sound("enemy_pulse", min_interval=0.16)
            return

        if sid == "deploy_shield_totem":
            self.slam_ring = 22.0
            if room is not None and hasattr(room, "add_combat_totem"):
                tx = clamp(self.x + random.uniform(-44.0, 44.0), PLAYABLE_LEFT + 44.0, PLAYABLE_RIGHT - 44.0)
                ty = clamp(self.y + random.uniform(-44.0, 44.0), PLAYABLE_TOP + 44.0, PLAYABLE_BOTTOM - 44.0)
                room.add_combat_totem(CombatTotem("shield_link", tx, ty, hp=16.0 + floor_lvl * 3.0, link_radius=245.0))
            if not silent:
                play_sound("enemy_pulse", min_interval=0.18)
            return

        if sid == "pulse_barrage":
            self.slam_ring = 24.0
            self._pulse_ally_haste(room, radius=240.0, duration=120.0)
            cnt = 12 if floor_lvl >= 3 else 10
            for i in range(cnt):
                a = i * (2.0 * math.pi / cnt) + self.age * 0.2
                self._fire_rim(enemy_projectiles, a, 4.5 if (i % 2 == 0) else 3.7, radius=6.0)
            if not silent:
                play_sound("enemy_pulse", min_interval=0.18)
            return

        if sid == "silk_needles":
            for side in (-1.0, 1.0):
                pa = self.dir_angle + side * (math.pi * 0.5)
                enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(pa) * 4.3, math.sin(pa) * 4.3, radius=5.5))
            if not silent:
                play_sound("enemy_split", min_interval=0.16)
            return

        if sid == "weave_snare":
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("spike_snare", self.x, self.y, radius=38.0, ttl=280.0, active_delay=20.0))
            self.slam_ring = 16.0
            return

        if sid == "siege_salvo":
            shells = 2 if floor_lvl >= 3 else 1
            for sh_i in range(shells):
                spread_r = 22.0 if sh_i == 0 else 56.0
                if sh_i == 0 and self.telegraph_target is not None:
                    tx, ty = self.telegraph_target
                else:
                    tx = clamp(player.x + random.uniform(-spread_r, spread_r), PLAYABLE_LEFT + 28.0, PLAYABLE_RIGHT - 28.0)
                    ty = clamp(player.y + random.uniform(-spread_r, spread_r), PLAYABLE_TOP + 28.0, PLAYABLE_BOTTOM - 28.0)
                t_frames = 44.0 + sh_i * 8.0
                enemy_projectiles.append(
                    EnemyProjectile(
                        self.x, self.y, (tx - self.x) / t_frames, (ty - self.y) / t_frames,
                        radius=7.5, lobbed=True, target_x=tx, target_y=ty, blast_radius=56.0, total_frames=t_frames,
                    )
                )
                if room is not None and hasattr(room, "add_floor_hazard"):
                    room.add_floor_hazard(FloorHazard("mortar_zone", tx, ty, radius=54.0, ttl=24.0, active_delay=t_frames))
            if not silent:
                play_sound("enemy_mortar", min_interval=0.18)
            return

        if sid == "arm_fuse":
            self.slam_ring = 24.0
            if dist <= 102.0:
                self.alive = False
                self.pending_explosion = (self.x, self.y, 84.0, 1)
            else:
                for k in range(6):
                    a = k * (math.pi / 3.0)
                    enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(a) * 4.0, math.sin(a) * 4.0, radius=5.5))
                if room is not None and hasattr(room, "add_floor_hazard"):
                    room.add_floor_hazard(FloorHazard("ash_ember", self.x, self.y, radius=40.0, ttl=190.0, active_delay=10.0))
                if not silent:
                    play_sound("enemy_fuse", min_interval=0.20)
            return

        if sid == "deploy_haste_totem":
            self.slam_ring = 22.0
            if room is not None and hasattr(room, "add_combat_totem"):
                tx = clamp(self.x + random.uniform(-42.0, 42.0), PLAYABLE_LEFT + 44.0, PLAYABLE_RIGHT - 44.0)
                ty = clamp(self.y + random.uniform(-42.0, 42.0), PLAYABLE_TOP + 44.0, PLAYABLE_BOTTOM - 44.0)
                room.add_combat_totem(CombatTotem("haste_beacon", tx, ty, hp=14.0 + floor_lvl * 3.0, link_radius=235.0))
            if not silent:
                play_sound("enemy_pulse", min_interval=0.18)
            return

        if sid == "shock_nova":
            self.slam_ring = 24.0
            self.pending_shockwave = (self.x, self.y, 134.0)
            self._pulse_ally_haste(room, radius=210.0, duration=115.0)
            cnt = 8 if floor_lvl >= 3 else 6
            for i in range(cnt):
                a = i * (2.0 * math.pi / cnt) + self.age * 0.25
                self._fire_rim(enemy_projectiles, a, 4.4 if (i % 2 == 0) else 3.6, radius=5.5)
            if not silent:
                play_sound("enemy_pulse", min_interval=0.18)
            return

    def _finish_leap(self, room, enemy_projectiles, is_cloaked, floor_lvl, silent):
        self.air_z = 0.0
        self.jump_timer = 0.0
        if self.enemy_type == "abyss_leaper":
            self.slam_ring = 24.0
            self.pending_slam = (self.x, self.y, 82.0, 1)
            if room is not None and hasattr(room, "add_floor_hazard"):
                room.add_floor_hazard(FloorHazard("gravity_vortex", self.x, self.y, radius=88.0, ttl=165.0, active_delay=12.0, pull_force=1.45))
            if floor_lvl >= 3 and not is_cloaked:
                for i in range(6):
                    a = i * (math.pi / 3.0) + self.age * 0.3
                    enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(a) * 4.2, math.sin(a) * 4.2, radius=6.0))
            if not silent:
                play_sound("boss_slam", min_interval=0.22)
        elif self.enemy_type == "hopper":
            self.slam_ring = 16.0
            if floor_lvl >= 3 and not is_cloaked:
                for k in range(4):
                    a = k * (math.pi * 0.5) + math.pi * 0.25
                    enemy_projectiles.append(EnemyProjectile(self.x, self.y, math.cos(a) * 3.9, math.sin(a) * 3.9, radius=5.5))

    def _step_movement_and_active_phase(
        self, player, room, enemy_projectiles, dt, dt_move, dx, dy, ux, uy, dist, is_cloaked, skatole_active, floor_lvl, silent
    ):
        state = self.scheduler.phase_state
        sid = self.scheduler.active_skill.skill_id if self.scheduler.active_skill is not None else ""

        # Telegraph pause/stance & active strike kinematics
        if state == "telegraph":
            self.scale_x = 1.0 + 0.16 * self.scheduler.telegraph_progress()
            if self.enemy_type in ("fly", "pooter", "whispering_phantom", "thread_serpent"):
                self._move_with_room(room, ux * self.speed * 0.25 * dt_move, uy * self.speed * 0.25 * dt_move)
            return

        if state == "strike":
            if sid in ("leap_slam", "vortex_leap"):
                dur = max(16.0, self.scheduler.phase_max)
                prog = clamp(self.scheduler.phase_elapsed / dur, 0.0, 1.0)
                peak = 62.0 if self.enemy_type == "abyss_leaper" else 36.0
                self.air_z = math.sin(prog * math.pi) * peak
                self._move_with_room(room, self._dash_vx * dt, self._dash_vy * dt)
                return
            if sid in ("swarm_dive", "web_pounce", "frenzy_lunge", "cardinal_ram", "drain_dash", "hex_lunge", "ember_streak"):
                self._move_with_room(room, self._dash_vx * dt_move, self._dash_vy * dt_move)
                if sid == "ember_streak" and room is not None and hasattr(room, "add_floor_hazard") and int(self.scheduler.phase_elapsed) % 7 == 0:
                    room.add_floor_hazard(FloorHazard("ash_ember", self.x, self.y, radius=28.0, ttl=170.0, active_delay=8.0))
                if sid == "drain_dash" and not is_cloaked and dist <= self.radius + getattr(player, "radius", 14.0) + 6.0:
                    self.hp = min(self.max_hp, self.hp + 1.5 * dt)
                return

        self.air_z = 0.0
        move_scale = 0.45 if state == "recovery" else 1.0

        if self.enemy_type == "shadow_weaver":
            orbit_x = ux * self.speed * 0.65 - uy * 0.95 * math.sin(self.age * 0.4)
            orbit_y = uy * self.speed * 0.65 + ux * 0.95 * math.sin(self.age * 0.4)
            self._move_with_room(room, orbit_x * move_scale * dt_move, orbit_y * move_scale * dt_move)
        elif self.enemy_type == "whispering_phantom":
            sway = math.sin(self.age * 1.1) * 1.35
            self._move_with_room(room, (ux * self.speed - uy * sway) * move_scale * dt_move, (uy * self.speed + ux * sway) * move_scale * dt_move)
        elif self.enemy_type == "mimic_double":
            self._move_with_room(room, ux * self.speed * 0.95 * move_scale * dt_move, uy * self.speed * 0.95 * move_scale * dt_move)
        elif self.enemy_type == "many_eyed_watcher":
            drift_x = math.cos(self.age * 0.28) * self.speed * 0.75 + ux * 0.45
            drift_y = math.sin(self.age * 0.34) * self.speed * 0.75 + uy * 0.45
            self._move_with_room(room, drift_x * move_scale * dt_move, drift_y * move_scale * dt_move)
        elif self.enemy_type == "ash_stalker":
            self._move_with_room(room, ux * self.speed * 0.85 * move_scale * dt_move, uy * self.speed * 0.85 * move_scale * dt_move)
        elif self.enemy_type == "obsidian_automaton":
            self._move_with_room(room, math.cos(self.age * 0.2) * 0.6 * move_scale * dt_move, math.sin(self.age * 0.3) * 0.6 * move_scale * dt_move)
        elif self.enemy_type == "thread_serpent":
            wave = math.sin(self.age * 1.7) * 1.15
            ang = self.dir_angle + wave * 0.55
            self._move_with_room(room, math.cos(ang) * self.speed * move_scale * dt_move, math.sin(ang) * self.speed * move_scale * dt_move)
        elif self.enemy_type == "fly":
            fx, fy = (-ux * 0.5, -uy * 0.5) if skatole_active else (ux, uy)
            wobble = math.sin(self.age * 1.4) * 0.9
            self.vx = (fx * self.speed - fy * wobble) * move_scale * dt_move
            self.vy = (fy * self.speed + fx * wobble) * move_scale * dt_move
            self._move_with_room(room, self.vx, self.vy)
        elif self.enemy_type == "spider":
            jitter = math.sin(self.age * 2.1 + (id(self) % 5)) * 1.05
            self._move_with_room(room, (ux * self.speed * 0.85 - uy * jitter) * move_scale * dt_move, (uy * self.speed * 0.85 + ux * jitter) * move_scale * dt_move)
        elif self.enemy_type == "pooter":
            target_d = 185.0
            mv = 1.0 if dist > target_d else (-0.85 if dist < 118 else 0.0)
            strafe = math.sin(self.age * 0.85 + (id(self) % 5)) * 0.82
            self._move_with_room(room, (ux * self.speed * mv - uy * self.speed * strafe) * move_scale * dt_move, (uy * self.speed * mv + ux * self.speed * strafe) * move_scale * dt_move)
        elif self.enemy_type == "gaper":
            rage = 1.38 if (not is_cloaked and self.hp < self.max_hp * 0.65) else 1.0
            flank = math.sin(self.age * 0.7 + (id(self) % 4)) * 0.32
            self._move_with_room(room, (ux * self.speed * rage - uy * self.speed * flank) * move_scale * dt_move, (uy * self.speed * rage + ux * self.speed * flank) * move_scale * dt_move)
        elif self.enemy_type == "maggot":
            if abs(dx) > abs(dy):
                self._move_with_room(room, (1.0 if dx > 0 else -1.0) * self.speed * 0.85 * move_scale * dt_move, 0.0)
            else:
                self._move_with_room(room, 0.0, (1.0 if dy > 0 else -1.0) * self.speed * 0.85 * move_scale * dt_move)
        elif self.enemy_type == "clot":
            self._move_with_room(room, ux * self.speed * 0.72 * move_scale * dt_move, uy * self.speed * 0.72 * move_scale * dt_move)
        elif self.enemy_type == "hopper":
            self._move_with_room(room, ux * self.speed * 0.35 * move_scale * dt_move, uy * self.speed * 0.35 * move_scale * dt_move)
        elif self.enemy_type == "horf":
            hop_lat = math.sin(self.age * 1.3 + (id(self) % 6)) * 0.55
            self._move_with_room(room, -uy * hop_lat * move_scale * dt_move, ux * hop_lat * move_scale * dt_move)
        elif self.enemy_type == "bony":
            move_mul = -0.90 if (not is_cloaked and dist < 135.0) else (0.78 if dist > 235.0 else 0.12)
            orbit_dir = 1.0 if (id(self) % 2 == 0) else -1.0
            orbit = orbit_dir * 0.68 * math.cos(self.age * 0.42)
            self._move_with_room(room, (ux * self.speed * move_mul - uy * self.speed * orbit) * move_scale * dt_move, (uy * self.speed * move_mul + ux * self.speed * orbit) * move_scale * dt_move)
        elif self.enemy_type == "vis":
            flank_v = math.sin(self.age * 0.65) * 0.45
            self._move_with_room(room, (ux * self.speed * 0.64 - uy * self.speed * flank_v) * move_scale * dt_move, (uy * self.speed * 0.64 + ux * self.speed * flank_v) * move_scale * dt_move)
        elif self.enemy_type == "boil":
            pass
        elif self.enemy_type == "leech":
            mag = 1.18 if dist < 210.0 else 0.92
            sway = math.sin(self.age * 1.5) * 0.45
            self._move_with_room(room, (ux * self.speed * mag - uy * sway) * move_scale * dt_move, (uy * self.speed * mag + ux * sway) * move_scale * dt_move)
        elif self.enemy_type == "abyss_leaper":
            self._move_with_room(room, ux * self.speed * 0.45 * move_scale * dt_move, uy * self.speed * 0.45 * move_scale * dt_move)
        elif self.enemy_type == "mortar_cultist":
            move_mul = -0.65 if (not is_cloaked and dist < 170.0) else (0.55 if dist > 300.0 else 0.0)
            self._move_with_room(room, ux * self.speed * move_mul * move_scale * dt_move, uy * self.speed * move_mul * move_scale * dt_move)
        elif self.enemy_type == "cinder_bomber":
            spd_mul = 1.25 if dist < 170.0 else 1.0
            self._move_with_room(room, ux * self.speed * spd_mul * move_scale * dt_move, uy * self.speed * spd_mul * move_scale * dt_move)
        elif self.enemy_type == "pulse_sentinel":
            orb_x = ux * self.speed * 0.45 - uy * self.speed * 0.75 * math.sin(self.age * 0.35)
            orb_y = uy * self.speed * 0.45 + ux * self.speed * 0.75 * math.sin(self.age * 0.35)
            self._move_with_room(room, orb_x * move_scale * dt_move, orb_y * move_scale * dt_move)
        else:
            self._move_with_room(room, ux * self.speed * move_scale * dt_move, uy * self.speed * move_scale * dt_move)

    def _compute_telegraph(self):
        if self.disguised:
            return 0.0
        if self.scheduler.is_telegraphing():
            return self.scheduler.telegraph_progress()
        return 0.0

    def draw_floor_telegraph(self, screen):
        if not self.alive or self.disguised:
            return
        if self.scheduler.is_telegraphing():
            prog = self.scheduler.telegraph_progress()
            shape = self.scheduler.telegraph_shape()
            lum = int(152 + 100 * prog)
            col = (lum, lum, lum)
            ang = self.telegraph_angle
            ux, uy = math.cos(ang), math.sin(ang)
            px, py = -uy, ux

            if shape in ("dash", "line", "beam"):
                length = 330.0 if shape == "beam" else (145.0 if shape == "dash" else 220.0)
                w = 12.0 if shape == "beam" else (10.0 if shape == "dash" else 4.0)
                if shape in ("dash", "beam"):
                    p1 = (self.x + px * w, self.y + py * w)
                    p2 = (self.x - px * w, self.y - py * w)
                    p3 = (self.x + ux * length - px * w, self.y + uy * length - py * w)
                    p4 = (self.x + ux * length + px * w, self.y + uy * length + py * w)
                    pygame.draw.aalines(screen, col, True, [p1, p2, p3, p4])
                    # Advancing charge bar + lane directional chevrons
                    fill_len = length * prog
                    pygame.draw.line(screen, (248, 248, 248), (int(self.x), int(self.y)), (int(self.x + ux * fill_len), int(self.y + uy * fill_len)), 2)
                    for ci in range(3):
                        cd = length * (0.28 + ci * 0.28)
                        cx_c, cy_c = self.x + ux * cd, self.y + uy * cd
                        c_pts = [(cx_c - ux * 6 + px * 6, cy_c - uy * 6 + py * 6), (cx_c + ux * 6, cy_c + uy * 6), (cx_c - ux * 6 - px * 6, cy_c - uy * 6 - py * 6)]
                        pygame.draw.aalines(screen, (226, 226, 226) if cd <= fill_len else (120, 120, 120), False, c_pts)
                else:
                    pygame.draw.aaline(screen, col, (self.x, self.y), (self.x + ux * length, self.y + uy * length))
                    tx, ty = self.x + ux * length, self.y + uy * length
                    pygame.draw.aalines(screen, col, True, [(tx, ty - 5), (tx + 5, ty), (tx, ty + 5), (tx - 5, ty)])
            elif shape == "circle":
                tx, ty = self.telegraph_target if self.telegraph_target is not None else (self.x, self.y)
                rad = 56 if self.enemy_type == "mortar_cultist" else 48
                draw_aa_ring(screen, col, int(tx), int(ty), rad, 2)
                inner_r = max(6, int(rad * (1.0 - 0.76 * prog)))
                draw_aa_ring(screen, (248, 248, 248), int(tx), int(ty), inner_r, 1)
                pygame.draw.line(screen, col, (int(tx - 8), int(ty)), (int(tx + 8), int(ty)), 1)
                pygame.draw.line(screen, col, (int(tx), int(ty - 8)), (int(tx), int(ty + 8)), 1)
                if math.hypot(tx - self.x, ty - self.y) > 12.0:
                    pygame.draw.aaline(screen, (145, 145, 145), (self.x, self.y), (tx, ty))
            elif shape == "cross":
                rot = (math.pi * 0.25) if (int(self.age) % 2 == 1 and self.enemy_type == "clot") else 0.0
                for k in range(4):
                    a = rot + k * (math.pi * 0.5)
                    ex, ey = self.x + math.cos(a) * 96.0, self.y + math.sin(a) * 96.0
                    pygame.draw.aaline(screen, col, (self.x, self.y), (ex, ey))
                    draw_aa_poly(screen, col, [(ex, ey - 4), (ex + 4, ey), (ex, ey + 4), (ex - 4, ey)])
            else:
                rad = int(self.radius + 16 + 26 * prog)
                draw_aa_ring(screen, col, int(self.x), int(self.y), rad, 2)
        elif self.scheduler.is_vulnerable():
            # Crisp recovery / counter-attack indicator beneath vulnerable enemy
            r_v = int(self.radius + 9)
            draw_aa_ring(screen, (238, 238, 238), int(self.x), int(self.y + 4), r_v, 1)
            pts = [
                (self.x, self.y + 4 - r_v - 3),
                (self.x + r_v + 3, self.y + 4),
                (self.x, self.y + 4 + r_v + 3),
                (self.x - r_v - 3, self.y + 4),
            ]
            pygame.draw.aalines(screen, (168, 168, 168), True, pts)

    def draw(self, screen, light_sources=None):
        if not self.alive:
            if self.death_timer > 0.0:
                prog = 1.0 - (self.death_timer / max(1.0, self.death_max))
                draw_enemy_visual(
                    screen,
                    self.enemy_type,
                    self.x,
                    self.y,
                    max(10, int(round(self.radius * 1.15))),
                    age=self.age,
                    death_progress=prog,
                )
                self.death_timer = max(0.0, self.death_timer - 1.0)
            return
        r = max(10, int(round(self.radius * 1.15 * (0.9 + 0.1 * self.scale_x))))
        draw_enemy_visual(
            screen,
            self.enemy_type,
            self.x,
            self.y,
            r,
            age=self.age,
            flash=(self.hit_flash > 0),
            facing_angle=self.dir_angle,
            disguised=self.disguised,
            trail=self.trail,
            slam_ring=self.slam_ring,
            air_z=self.air_z,
            light_sources=light_sources,
            telegraph=self._compute_telegraph(),
        )

        if self.shield_linked_timer > 0.0:
            draw_aa_ring(screen, (242, 242, 242), int(self.x), int(self.y - self.air_z), r + 6, 2)
            hex_pts = [(self.x + math.cos(self.age * 0.6 + k * math.pi / 3.0) * (r + 10), self.y - self.air_z + math.sin(self.age * 0.6 + k * math.pi / 3.0) * (r + 10)) for k in range(6)]
            pygame.draw.aalines(screen, (186, 186, 186), True, hex_pts)

        if self.tp_timer > 0.0 and self.tp_target is not None:
            # Faceted diamond teleport destination beacon (zero circles)
            tx, ty = self.tp_target
            tp_prog = clamp(1.0 - self.tp_timer / 28.0, 0.0, 1.0)
            rad_b = 18.0 - 8.0 * tp_prog
            lum_b = int(175 + 78 * tp_prog)
            dia = [
                (tx, ty - rad_b),
                (tx + rad_b, ty),
                (tx, ty + rad_b),
                (tx - rad_b, ty),
            ]
            pygame.draw.aalines(screen, (lum_b, lum_b, lum_b), True, dia)
            pygame.draw.aaline(screen, (115, 115, 115), (self.x, self.y), (tx, ty))

        if self.buff_timer > 0.0:
            cy_b = self.y - r - 18
            chev = [(self.x - 5, cy_b + 3), (self.x, cy_b - 2), (self.x + 5, cy_b + 3)]
            pygame.draw.aalines(screen, (246, 246, 246), False, chev)

        # Crisp monochrome status debuff indicators on enemy (poison / freeze / burn / charm)
        dy_st = self.y - self.air_z
        if getattr(self, "poison_timer", 0.0) > 0.0:
            for k in range(2):
                px_d = self.x - 6 + k * 12
                py_d = dy_st - r - 6 - ((self.age * 3.0 + k * 3.0) % 6.0)
                draw_aa_poly(screen, (196, 196, 196), [(px_d, py_d - 3), (px_d + 2.5, py_d), (px_d, py_d + 3), (px_d - 2.5, py_d)])
        if getattr(self, "freeze_timer", 0.0) > 0.0:
            draw_aa_poly(screen, (242, 242, 242), [(self.x - r * 0.6, dy_st + 8), (self.x + r * 0.6, dy_st + 8), (self.x + r * 0.4, dy_st - r * 0.4), (self.x - r * 0.4, dy_st - r * 0.4)])
        if getattr(self, "burn_timer", 0.0) > 0.0:
            draw_aa_poly(screen, (248, 248, 248), [(self.x, dy_st - r - 14), (self.x + 4, dy_st - r - 7), (self.x, dy_st - r - 4), (self.x - 4, dy_st - r - 7)])

        if self.hp < self.max_hp:
            hover_y = (-6.0 + math.sin(self.age * 2.0) * 3.0) if self.flying else math.sin(self.age * 1.8) * 1.1
            dy = self.y + hover_y - self.air_z
            bw = max(22, int(r * 1.85))
            bx = int(self.x - bw // 2)
            by = int(dy - r - 12)
            pygame.draw.rect(screen, (16, 16, 16), (bx - 1, by - 1, bw + 2, 5))
            fill_w = max(1, int(bw * max(0.0, self.hp / self.max_hp)))
            pygame.draw.rect(screen, (226, 226, 226), (bx, by, fill_w, 3))


class BlueFly:
    def __init__(self, x, y, damage=5.0):
        self.x = float(x)
        self.y = float(y)
        self.damage = float(damage)
        self.radius = 7.0
        self.alive = True
        self.age = random.uniform(0.0, 6.28)

    def update(self, player, enemies, dt=1.0):
        if not self.alive:
            return
        self.age += 0.24 * dt
        target = None
        best = 9999.0
        for e in enemies:
            if not getattr(e, "alive", True):
                continue
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d < best:
                best = d
                target = e
        if target is not None:
            dx = target.x - self.x
            dy = target.y - self.y
            d = math.hypot(dx, dy) or 1.0
            self.x += (dx / d) * 4.5 * dt
            self.y += (dy / d) * 4.5 * dt
            if d < target.radius + self.radius + 4:
                target.take_damage(self.damage)
                self.alive = False
        else:
            ang = self.age * 0.65
            tx = player.x + math.cos(ang) * 42
            ty = player.y + math.sin(ang) * 42
            self.x += (tx - self.x) * 0.10 * dt
            self.y += (ty - self.y) * 0.10 * dt

    def draw(self, screen):
        if not self.alive:
            return
        gl = get_glow_surf(14, 240, 66)
        screen.blit(gl, (int(round(self.x - gl.get_width() * 0.5)), int(round(self.y - gl.get_height() * 0.5))))
        spr = _get_ally_sprite("blue_fly")
        screen.blit(spr, (int(round(self.x - spr.get_width() * 0.5)), int(round(self.y - spr.get_height() * 0.5))))


class BlueSpider:
    def __init__(self, x, y, damage=6.0):
        self.x = float(x)
        self.y = float(y)
        self.damage = float(damage)
        self.radius = 8.0
        self.alive = True
        self.age = random.uniform(0.0, 6.28)

    def update(self, player, enemies, dt=1.0):
        if not self.alive:
            return
        self.age += 0.25 * dt
        target = None
        best = 9999.0
        for e in enemies:
            if not getattr(e, "alive", True):
                continue
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d < best:
                best = d
                target = e
        if target is not None:
            dx = target.x - self.x
            dy = target.y - self.y
            d = math.hypot(dx, dy) or 1.0
            self.x += (dx / d) * 4.2 * dt
            self.y += (dy / d) * 4.2 * dt
            if d < target.radius + self.radius + 4:
                target.take_damage(self.damage)
                self.alive = False
        else:
            tx = player.x + math.cos(self.age * 0.4) * 52
            ty = player.y + math.sin(self.age * 0.4) * 52
            self.x += (tx - self.x) * 0.08 * dt
            self.y += (ty - self.y) * 0.08 * dt

    def draw(self, screen):
        if not self.alive:
            return
        spr = _get_ally_sprite("blue_spider")
        screen.blit(spr, (int(round(self.x - spr.get_width() * 0.5)), int(round(self.y - spr.get_height() * 0.5))))


class Ghost:
    def __init__(self, x, y, damage=3.0, duration=480):
        self.x = float(x)
        self.y = float(y)
        self.damage = float(damage)
        self.duration = float(duration)
        self.radius = 12.0
        self.alive = True
        self.age = 0.0
        self.hit_cd = 0.0

    def update(self, enemies, dt=1.0):
        if not self.alive:
            return
        self.age += 0.16 * dt
        if self.hit_cd > 0:
            self.hit_cd = max(0.0, self.hit_cd - dt)
        self.duration -= dt
        if self.duration <= 0:
            self.alive = False
            return
        target = None
        best = 9999.0
        for e in enemies:
            if not getattr(e, "alive", True):
                continue
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d < best:
                best = d
                target = e
        if target is not None:
            dx = target.x - self.x
            dy = target.y - self.y
            d = math.hypot(dx, dy) or 1.0
            self.x += (dx / d) * 3.6 * dt
            self.y += (dy / d) * 3.6 * dt
            if d < target.radius + self.radius and self.hit_cd <= 0:
                target.take_damage(self.damage)
                self.hit_cd = 18.0

    def draw(self, screen):
        if not self.alive:
            return
        gl = get_glow_surf(22, 245, 72)
        screen.blit(gl, (int(round(self.x - gl.get_width() * 0.5)), int(round(self.y - gl.get_height() * 0.5))))
        spr = _get_ally_sprite("ghost")
        screen.blit(spr, (int(round(self.x - spr.get_width() * 0.5)), int(round(self.y - spr.get_height() * 0.5))))


def create_enemy(enemy_type, x, y, floor_level=1, floor_modifier=None):
    stats = ENEMY_BASE_STATS.get(enemy_type, ENEMY_BASE_STATS["gaper"])
    scale = 1.0 + max(0, floor_level - 1) * 0.22
    spd_mult = 1.0
    if floor_modifier is not None:
        scale *= floor_modifier.get("hp_mult", 1.0)
        spd_mult = floor_modifier.get("spd_mult", 1.0)
    flying = enemy_type in ("fly", "pooter", "boil", "whispering_phantom", "many_eyed_watcher", "obsidian_automaton", "pulse_sentinel")
    return Enemy(
        x,
        y,
        enemy_type=enemy_type,
        hp=round(stats["hp"] * scale),
        speed=stats["speed"] * spd_mult,
        radius=stats["radius"],
        flying=flying,
    )

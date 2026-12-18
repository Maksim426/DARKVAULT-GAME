import math
import random
import pygame
from settings import (
    PALETTE,
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    _prune_cache,
    draw_aa_circle,
    draw_aa_poly,
    draw_aa_ring,
    get_disc_sprite,
    get_glow_surf,
    get_particle_surf,
    get_shadow_surf,
    gray,
    m,
    register_render_cache,
    render_4x_smooth,
    render_text_cached,
)


_ENEMY_PROJ_CACHE = register_render_cache({})


def _get_enemy_proj_sprite(r):
    ir = max(4, int(round(r)))
    surf = _ENEMY_PROJ_CACHE.get(ir)
    if surf is not None:
        return surf
    _prune_cache(_ENEMY_PROJ_CACHE, 64)
    size = (ir + 3) * 2

    def _draw(hi, hw, hh):
        cx = cy = hw * 0.5
        hr = ir * 4.0
        draw_aa_circle(hi, (244, 244, 244, 255), cx, cy, hr + 4.0)
        draw_aa_circle(hi, (22, 22, 22, 255), cx, cy, max(4.0, hr - 4.0))
        draw_aa_circle(hi, (236, 236, 236, 255), cx - hr * 0.25, cy - hr * 0.25, max(2.0, hr * 0.28))

    surf = render_4x_smooth(size, size, _draw, blur_radius=0.25)
    _ENEMY_PROJ_CACHE[ir] = surf
    return surf


class SplashParticle:
    def __init__(self, x, y, vx, vy, color, radius=3, life=16):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.color = gray(color)
        self.radius = max(1, int(round(radius)))
        self.life = int(life)
        self.max_life = max(1, int(life))
        self.alive = True

    def update(self, dt=1.0):
        self.x += self.vx * dt
        self.y += self.vy * dt
        damp = 0.92 ** dt
        self.vx *= damp
        self.vy *= damp
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        r = max(1, int(round(self.radius * (0.45 + 0.55 * ratio))))
        alpha = int(230 * ratio)
        surf = get_particle_surf(r, self.color[0], alpha)
        screen.blit(surf, (int(round(self.x - surf.get_width() * 0.5)), int(round(self.y - surf.get_height() * 0.5))))


class DustParticle(SplashParticle):
    def __init__(self, x, y, vx, vy, color=(196, 196, 196), radius=3, life=24):
        super().__init__(x, y, vx, vy, color, radius, life)

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        r = max(1, int(round(self.radius * (0.55 + 0.45 * ratio))))
        alpha = int(165 * ratio)
        surf = get_particle_surf(r, self.color[0], alpha)
        screen.blit(surf, (int(round(self.x - surf.get_width() * 0.5)), int(round(self.y - surf.get_height() * 0.5))))


class AfterimageParticle:
    def __init__(self, x, y, radius, color=(210, 210, 210), life=12):
        self.x = float(x)
        self.y = float(y)
        self.radius = max(2, int(round(radius)))
        self.color = gray(color)
        self.life = int(life)
        self.max_life = max(1, int(life))
        self.alive = True

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        alpha = int(128 * ratio)
        surf = get_particle_surf(self.radius, self.color[0], alpha)
        screen.blit(surf, (int(round(self.x - surf.get_width() * 0.5)), int(round(self.y - surf.get_height() * 0.5))))


_SHARD_MAT_STYLE = {
    "stone": (162, 198, 224, 4),
    "wood": (138, 174, 196, 3),
    "ceramic": (196, 232, 248, 3),
    "bone": (208, 236, 250, 4),
    "iron": (146, 188, 240, 4),
}


class ShardParticle:
    """Spinning angular debris shard with short z-bounce for shattered props."""

    def __init__(self, x, y, vx, vy, material="stone", size=5, life=24):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.z = random.uniform(3.0, 9.0)
        self.vz = random.uniform(1.8, 3.6)
        self.material = material if material in _SHARD_MAT_STYLE else "stone"
        lo, mid, hi, sides = _SHARD_MAT_STYLE[self.material]
        self.lum = random.choice((lo, mid, hi))
        self.size = max(2.5, float(size))
        self.sides = sides
        self.angle = random.uniform(0.0, math.pi * 2.0)
        self.spin = random.uniform(-0.38, 0.38)
        self.life = float(life)
        self.max_life = max(1.0, float(life))
        self.alive = True
        self.bounced = False
        self.shape = []
        for i in range(sides):
            a = (i / float(sides)) * math.pi * 2.0 + random.uniform(-0.26, 0.26)
            rr = self.size * (random.uniform(0.65, 1.25) if self.material != "wood" else (1.45 if i % 2 == 0 else 0.55))
            self.shape.append((a, rr))

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False
            return
        self.x += self.vx * dt
        self.y += self.vy * dt
        damp = 0.93 ** dt
        self.vx *= damp
        self.vy *= damp
        self.z += self.vz * dt
        self.vz -= 0.28 * dt
        if self.z <= 0.0:
            self.z = 0.0
            if not self.bounced and abs(self.vz) > 0.7:
                self.vz = abs(self.vz) * 0.38
                self.vx *= 0.62
                self.vy *= 0.62
                self.spin *= 0.55
                self.bounced = True
            else:
                self.vz = 0.0
                self.vx *= 0.78 ** dt
                self.vy *= 0.78 ** dt
                self.spin *= 0.7 ** dt
        self.angle += self.spin * dt

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        dy = self.y - self.z
        pts = []
        scale = 0.6 + 0.4 * min(1.0, ratio * 2.2)
        for a, rr in self.shape:
            ang = a + self.angle
            pts.append((self.x + math.cos(ang) * rr * scale, dy + math.sin(ang) * rr * scale))
        if len(pts) >= 3:
            lum = int(max(44, min(252, self.lum * (0.45 + 0.55 * ratio))))
            draw_aa_poly(screen, (lum, lum, lum), pts)
            pygame.draw.polygon(screen, (14, 14, 14), [(int(px), int(py)) for px, py in pts], 1)


_OBS_SHARD_MAT = {
    "urn": "ceramic",
    "crate": "wood",
    "poop": "bone",
    "barrier": "iron",
    "turret": "iron",
    "rock": "stone",
    "tinted_rock": "stone",
    "broken_wall": "stone",
}


def spawn_obstacle_shards(particles, x, y, kind="rock", count=8):
    mat = _OBS_SHARD_MAT.get(str(kind or "rock").lower(), "stone")
    for _ in range(max(1, int(count))):
        ang = random.uniform(0.0, math.pi * 2.0)
        spd = random.uniform(1.3, 4.1)
        sz = random.uniform(3.2, 6.2)
        life = random.randint(18, 30)
        particles.append(ShardParticle(x, y, math.cos(ang) * spd, math.sin(ang) * spd, material=mat, size=sz, life=life))


class RingParticle:
    def __init__(self, x, y, max_radius=44, color=(240, 240, 240), life=16, width=2):
        self.x = float(x)
        self.y = float(y)
        self.max_radius = float(max_radius)
        self.color = gray(color)
        self.life = int(life)
        self.max_life = max(1, int(life))
        self.width = max(1, int(width))
        self.alive = True

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        progress = 1.0 - max(0.0, min(1.0, self.life / self.max_life))
        cur_r = max(3, int(round(4 + self.max_radius * progress)))
        lum = int(max(40, min(250, self.color[0] * (1.0 - progress * 0.65))))
        draw_aa_ring(screen, (lum, lum, lum), self.x, self.y, cur_r, self.width)


class LightningArcParticle:
    def __init__(self, x1, y1, x2, y2, life=10):
        self.x1 = float(x1)
        self.y1 = float(y1)
        self.x2 = float(x2)
        self.y2 = float(y2)
        self.life = float(life)
        self.max_life = max(1.0, float(life))
        self.alive = True
        mid_x = (self.x1 + self.x2) * 0.5
        mid_y = (self.y1 + self.y2) * 0.5
        dx = self.x2 - self.x1
        dy = self.y2 - self.y1
        perp_x = -dy * 0.22
        perp_y = dx * 0.22
        self.pts = [
            (self.x1, self.y1),
            (self.x1 * 0.65 + self.x2 * 0.35 + perp_x, self.y1 * 0.65 + self.y2 * 0.35 + perp_y),
            (mid_x - perp_x * 0.7, mid_y - perp_y * 0.7),
            (self.x1 * 0.3 + self.x2 * 0.7 + perp_x * 0.45, self.y1 * 0.3 + self.y2 * 0.7 + perp_y * 0.45),
            (self.x2, self.y2),
        ]

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        lum = int(160 + 95 * ratio)
        pygame.draw.lines(screen, (lum, lum, lum), False, [(int(px), int(py)) for px, py in self.pts], 2)



class ShellCasingParticle:
    def __init__(self, x, y, vx, vy, lum=226, life=36.0):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.z = 7.0
        self.vz = random.uniform(1.6, 2.7)
        self.angle = random.uniform(0.0, math.pi * 2.0)
        self.spin = random.uniform(-0.42, 0.42)
        self.lum = int(max(120, min(252, lum)))
        self.life = float(life)
        self.max_life = float(life)
        self.alive = True
        self.bounced = False

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False
            return
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.94 ** dt
        self.vy *= 0.94 ** dt
        self.z += self.vz * dt
        self.vz -= 0.24 * dt
        if self.z <= 0.0:
            self.z = 0.0
            if not self.bounced and abs(self.vz) > 0.65:
                self.vz = abs(self.vz) * 0.42
                self.vx *= 0.62
                self.vy *= 0.62
                self.spin *= 0.55
                self.bounced = True
            else:
                self.vz = 0.0
                self.vx *= 0.80 ** dt
                self.vy *= 0.80 ** dt
                self.spin *= 0.72 ** dt
        self.angle += self.spin * dt

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        dy = self.y - self.z
        ux = math.cos(self.angle) * 2.7
        uy = math.sin(self.angle) * 2.7
        col = int(self.lum * (0.45 + 0.55 * ratio))
        pygame.draw.line(screen, (14, 14, 14), (int(self.x - ux), int(dy - uy)), (int(self.x + ux), int(dy + uy)), 3)
        pygame.draw.line(screen, (col, col, col), (int(self.x - ux), int(dy - uy)), (int(self.x + ux), int(dy + uy)), 1)


class MuzzleFlashParticle:
    def __init__(self, x, y, angle, size=10.0, life=4.5):
        self.x = float(x)
        self.y = float(y)
        self.angle = float(angle)
        self.size = float(size)
        self.life = float(life)
        self.max_life = float(life)
        self.alive = True

    def update(self, dt=1.0):
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / self.max_life))
        ln = self.size * (0.65 + 0.65 * ratio)
        ux, uy = math.cos(self.angle), math.sin(self.angle)
        px, py = -uy, ux
        gl = get_glow_surf(max(6, int(ln * 1.35)), 255, int(130 * ratio))
        screen.blit(gl, (int(self.x - gl.get_width() * 0.5), int(self.y - gl.get_height() * 0.5)))
        # Directional 3-prong noir muzzle flash
        pts = [
            (self.x - ux * 1.5, self.y - uy * 1.5),
            (self.x + ux * (ln * 0.42) + px * (ln * 0.34), self.y + uy * (ln * 0.42) + py * (ln * 0.34)),
            (self.x + ux * ln, self.y + uy * ln),
            (self.x + ux * (ln * 0.42) - px * (ln * 0.34), self.y + uy * (ln * 0.42) - py * (ln * 0.34)),
        ]
        lum = int(205 + 50 * ratio)
        draw_aa_poly(screen, (lum, lum, lum), pts)
        draw_aa_circle(screen, (255, 255, 255), self.x + ux * 1.8, self.y + uy * 1.8, max(1.5, ln * 0.22))


_DMG_FONT_CACHE = register_render_cache({})


def _get_dmg_font(size, bold=False):
    key = (int(size), bool(bold))
    cached = _DMG_FONT_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_DMG_FONT_CACHE, 16)
    try:
        f = pygame.font.SysFont("dejavusans,liberationsans,arial,helvetica,sans-serif", int(size), bold=bool(bold))
    except Exception:
        f = pygame.font.Font(None, max(12, int(size)))
    _DMG_FONT_CACHE[key] = f
    return f


class DamageNumberParticle:
    def __init__(self, x, y, amount, is_crit=False, is_counter=False, is_armor_pierce=False, is_shockwave=False):
        self.x = float(x) + random.uniform(-8.0, 8.0)
        self.y = float(y) - random.uniform(6.0, 14.0)
        self.vx = random.uniform(-0.32, 0.32)
        self.vy = -1.65 if (is_crit or is_counter) else -1.25
        val = max(0.1, float(amount))
        num_txt = f"{val:.1f}" if abs(val - round(val)) >= 0.05 else f"{int(round(val))}"
        prefix = "*" if is_shockwave else ""
        suffix = ""
        if is_crit:
            suffix += "!"
        if is_counter:
            suffix += " ^"
        elif is_armor_pierce:
            suffix += " AP"
        self.text = f"{prefix}{num_txt}{suffix}"
        self.is_crit = bool(is_crit or is_counter)
        self.is_counter = bool(is_counter)
        self.is_shockwave = bool(is_shockwave)
        self.life = 34.0 if self.is_crit else 26.0
        self.max_life = self.life
        self.alive = True
        self._font = _get_dmg_font(18 if self.is_crit else 14, bold=self.is_crit)

    def update(self, dt=1.0):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy *= 0.93 ** dt
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False

    def draw(self, screen):
        if not self.alive:
            return
        ratio = max(0.0, min(1.0, self.life / max(1.0, self.max_life)))
        base_lum = 252 if (self.is_crit or self.is_shockwave) else 232
        lum = int(max(96, base_lum * (0.45 + 0.55 * ratio)))
        fg = render_text_cached(self._font, self.text, (lum, lum, lum))
        bg = render_text_cached(self._font, self.text, (10, 10, 10))
        tx = int(round(self.x - fg.get_width() * 0.5))
        ty = int(round(self.y - fg.get_height() * 0.5))
        screen.blit(bg, (tx - 1, ty))
        screen.blit(bg, (tx + 1, ty))
        screen.blit(bg, (tx, ty - 1))
        screen.blit(bg, (tx, ty + 1))
        screen.blit(fg, (tx, ty))


class Projectile:
    def __init__(
        self,
        x,
        y,
        vx,
        vy,
        damage=3.5,
        max_range=420.0,
        radius=7.0,
        color=None,
        piercing=False,
        bouncing=False,
        homing=False,
        splitting=False,
        spectral=False,
        poison=False,
        holy=False,
        bone=False,
        brimstone=False,
        boomerang=False,
        coal=False,
        explosive=False,
        lobbed=False,
        shockwave=False,
        blast_radius=62.0,
        vortex=False,
        chain_arc=False,
        ambush=False,
        owner_x=None,
        owner_y=None,
        weapon_style="default",
        wave_amp=0.0,
        wave_freq=0.0,
        accel=0.0,
        ammo_type="default",
        armor_pierce=0.0,
        knockback_mult=1.0,
        can_hit_owner=False,
        is_crit=False,
    ):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.damage = float(damage)
        self.max_range = float(max_range)
        self.radius = float(radius)
        self.color = gray(color) if color else PALETTE["shots"]
        self.piercing = bool(piercing)
        self.bouncing = bool(bouncing)
        self.homing = bool(homing)
        self.splitting = bool(splitting)
        self.spectral = bool(spectral)
        self.poison = bool(poison)
        self.holy = bool(holy)
        self.bone = bool(bone)
        self.brimstone = bool(brimstone)
        self.boomerang = bool(boomerang)
        self.coal = bool(coal)
        self.explosive = bool(explosive)
        self.lobbed = bool(lobbed)
        self.shockwave = bool(shockwave)
        self.blast_radius = float(blast_radius)
        self.vortex = bool(vortex)
        self.chain_arc = bool(chain_arc)
        self.ambush = bool(ambush)
        self.weapon_style = str(weapon_style or "default")
        self.ammo_type = str(ammo_type or "default")
        self.armor_pierce = float(armor_pierce)
        self.knockback_mult = float(knockback_mult)
        self.can_hit_owner = bool(can_hit_owner)
        self.is_crit = bool(is_crit)
        self.bounces_done = 0
        self.owner_hit_grace = 0.0
        self.ricochet_spark = False
        self.wave_amp = float(wave_amp)
        self.wave_freq = float(wave_freq)
        self.accel = float(accel)
        self.explode_on_death = bool(self.explosive or self.lobbed)
        self.should_explode = False
        self.air_z = 0.0
        self.lob_peak = min(84.0, max(44.0, self.max_range * 0.16)) if self.lobbed else 0.0
        self.owner_x = x if owner_x is None else owner_x
        self.owner_y = y if owner_y is None else owner_y
        self.traveled = 0.0
        self.age = 0.0
        self.alive = True
        self.hit_ids = set()
        self.bounces_left = 2 if bouncing else 0
        self.trail = []
        self.spin = 0.0

    def update(self, room, enemies=None, dt=1.0, player_pos=None):
        if not self.alive:
            return
        self.age += dt
        if self.owner_hit_grace > 0.0:
            self.owner_hit_grace = max(0.0, self.owner_hit_grace - dt)
        self.spin += 0.25 * dt
        if len(self.trail) >= 6:
            self.trail.pop(0)
        self.trail.append((self.x, self.y))

        if not (math.isfinite(self.x) and math.isfinite(self.y) and math.isfinite(self.vx) and math.isfinite(self.vy)):
            self.alive = False
            return

        if self.homing and enemies:
            best_e = None
            best_d2 = 210.0 * 210.0
            for e in enemies:
                if not getattr(e, "alive", True) or id(e) in self.hit_ids:
                    continue
                dx_h = e.x - self.x
                dy_h = e.y - self.y
                d2 = dx_h * dx_h + dy_h * dy_h
                if d2 < best_d2:
                    best_d2 = d2
                    best_e = e
            if best_e is not None:
                spd = math.hypot(self.vx, self.vy) or 6.5
                ang_cur = math.atan2(self.vy, self.vx)
                ang_tar = math.atan2(best_e.y - self.y, best_e.x - self.x)
                diff = (ang_tar - ang_cur + math.pi) % (2.0 * math.pi) - math.pi
                ang_new = ang_cur + max(-0.09 * dt, min(0.09 * dt, diff))
                self.vx = math.cos(ang_new) * spd
                self.vy = math.sin(ang_new) * spd

        if self.vortex and enemies:
            for e in enemies:
                if not getattr(e, "alive", True):
                    continue
                dx = self.x - e.x
                dy = self.y - e.y
                d2 = dx * dx + dy * dy
                if 16.0 < d2 < 145.0 * 145.0:
                    d = math.sqrt(d2)
                    pull = (1.0 - d / 145.0) * 1.45 * dt
                    e.x = max(PLAYABLE_LEFT + 16, min(PLAYABLE_RIGHT - 16, e.x + (dx / d) * pull))
                    e.y = max(PLAYABLE_TOP + 16, min(PLAYABLE_BOTTOM - 16, e.y + (dy / d) * pull))

        if self.boomerang and self.traveled > self.max_range * 0.40 and player_pos is not None:
            px, py = player_pos
            dx, dy = px - self.x, py - self.y
            d = math.hypot(dx, dy) or 1.0
            cur_spd = max(6.8, math.hypot(self.vx, self.vy))
            self.vx += (dx / d) * 0.65 * dt
            self.vy += (dy / d) * 0.65 * dt
            ns = math.hypot(self.vx, self.vy) or 1.0
            if ns > cur_spd * 1.15:
                scale = (cur_spd * 1.15) / ns
                self.vx *= scale
                self.vy *= scale

        if self.accel != 0.0:
            spd_now = math.hypot(self.vx, self.vy)
            if spd_now > 0.2:
                factor = max(0.45, min(1.85, 1.0 + self.accel * dt))
                n_spd = max(3.0, min(18.5, spd_now * factor))
                self.vx = (self.vx / spd_now) * n_spd
                self.vy = (self.vy / spd_now) * n_spd

        wx_off = 0.0
        wy_off = 0.0
        if self.wave_amp != 0.0 and self.wave_freq != 0.0:
            spd_now = math.hypot(self.vx, self.vy) or 1.0
            px, py = -self.vy / spd_now, self.vx / spd_now
            wv = math.cos(self.age * self.wave_freq) * self.wave_amp * dt
            wx_off = px * wv
            wy_off = py * wv

        dx_tot = self.vx * dt + wx_off
        dy_tot = self.vy * dt + wy_off
        step_dist = math.hypot(dx_tot, dy_tot)
        max_sub = max(5.0, self.radius * 0.9)
        n_sub = max(1, min(6, int(math.ceil(step_dist / max_sub)))) if (step_dist > max_sub and not self.spectral) else 1
        sub_dx = dx_tot / n_sub
        sub_dy = dy_tot / n_sub
        sub_travel = step_dist / n_sub

        hit_wall = False
        did_bounce = False
        pad_r = max(2, int(round(self.radius * 0.65)))
        for _sub in range(n_sub):
            self.x += sub_dx
            self.y += sub_dy
            self.traveled += sub_travel

            if self.lobbed:
                prog = min(1.0, self.traveled / max(1.0, self.max_range))
                self.air_z = math.sin(prog * math.pi) * self.lob_peak
            else:
                self.air_z = 0.0

            if self.x - self.radius < PLAYABLE_LEFT:
                self.x = PLAYABLE_LEFT + self.radius
                if self.bounces_left > 0:
                    self.vx = abs(self.vx)
                    self.bounces_left -= 1
                    did_bounce = True
                else:
                    hit_wall = True
            elif self.x + self.radius > PLAYABLE_RIGHT:
                self.x = PLAYABLE_RIGHT - self.radius
                if self.bounces_left > 0:
                    self.vx = -abs(self.vx)
                    self.bounces_left -= 1
                    did_bounce = True
                else:
                    hit_wall = True

            if self.y - self.radius < PLAYABLE_TOP:
                self.y = PLAYABLE_TOP + self.radius
                if self.bounces_left > 0:
                    self.vy = abs(self.vy)
                    self.bounces_left -= 1
                    did_bounce = True
                else:
                    hit_wall = True
            elif self.y + self.radius > PLAYABLE_BOTTOM:
                self.y = PLAYABLE_BOTTOM - self.radius
                if self.bounces_left > 0:
                    self.vy = -abs(self.vy)
                    self.bounces_left -= 1
                    did_bounce = True
                else:
                    hit_wall = True

            if not self.spectral and self.air_z < 12.0 and not hit_wall and room is not None:
                for obs in room.obstacles:
                    if not obs.alive or not obs.blocks_shots:
                        continue
                    rx = max(obs.rect.left, min(self.x, obs.rect.right))
                    ry = max(obs.rect.top, min(self.y, obs.rect.bottom))
                    ox = self.x - rx
                    oy = self.y - ry
                    if ox * ox + oy * oy <= pad_r * pad_r:
                        if obs.kind in ("poop", "urn", "barrier", "turret", "broken_wall", "crate"):
                            if obs.damage(1) and hasattr(room, "pending_shards"):
                                room.pending_shards.append((obs.rect.centerx, obs.rect.centery, obs.kind))
                        if self.bounces_left > 0:
                            if abs(self.x - obs.rect.centerx) > abs(self.y - obs.rect.centery):
                                self.vx = -self.vx
                                self.x += 4.0 if self.vx > 0 else -4.0
                            else:
                                self.vy = -self.vy
                                self.y += 4.0 if self.vy > 0 else -4.0
                            self.bounces_left -= 1
                            did_bounce = True
                        else:
                            hit_wall = True
                        break
            if hit_wall or did_bounce:
                break

        if did_bounce:
            self.bounces_done += 1
            self.can_hit_owner = True
            self.owner_hit_grace = 7.0
            self.ricochet_spark = True
            self.hit_ids.clear()

        if hit_wall or self.traveled >= self.max_range:
            if self.explode_on_death:
                self.should_explode = True
            self.alive = False

    def get_effective_damage(self):
        dmg = self.damage
        if self.coal:
            dmg *= 1.0 + min(1.4, self.traveled / 340.0)
        return dmg

    def get_light_source(self):
        if not self.alive:
            return None
        rad = 68.0 + self.radius * 4.5
        alpha = 84
        if self.holy or self.explosive or self.ambush:
            rad += 34.0
            alpha = 128
        elif self.brimstone or self.vortex or self.chain_arc:
            rad += 22.0
            alpha = 108
        return (self.x, self.y - float(getattr(self, "air_z", 0.0)), rad, alpha)

    def draw(self, screen):
        if not self.alive:
            return
        r = max(4, int(round(self.radius)))
        progress = min(1.0, self.traveled / max(1.0, self.max_range))
        drop_y = ((progress ** 2.2) * 8.0) if not self.lobbed else (-self.air_z)
        sh_scale = max(0.55, 1.0 - self.air_z / 120.0)
        sh = get_shadow_surf(int(r * 2.1 * sh_scale), max(4, int(r * 0.9 * sh_scale)), 88)
        screen.blit(sh, (int(round(self.x - sh.get_width() * 0.5)), int(round(self.y + r + 5 - sh.get_height() * 0.5))))

        if self.lobbed:
            prog = min(1.0, self.traveled / max(1.0, self.max_range))
            rem = max(0.0, self.max_range - self.traveled)
            spd = max(0.01, math.hypot(self.vx, self.vy))
            tx = max(PLAYABLE_LEFT + 12, min(PLAYABLE_RIGHT - 12, self.x + (self.vx / spd) * rem))
            ty = max(PLAYABLE_TOP + 12, min(PLAYABLE_BOTTOM - 12, self.y + (self.vy / spd) * rem))
            ring_lum = int(130 + 115 * prog)
            draw_aa_ring(screen, (ring_lum, ring_lum, ring_lum), tx, ty, max(8, int(round(self.blast_radius * 0.38))), 1)

        for idx, (tx, ty) in enumerate(self.trail):
            frac = (idx + 1) / (len(self.trail) + 1)
            tr_r = max(1, int(r * 0.45 * frac))
            p_surf = get_particle_surf(tr_r, 224, int(110 * frac))
            screen.blit(p_surf, (int(round(tx - p_surf.get_width() * 0.5)), int(round(ty + drop_y - p_surf.get_height() * 0.5))))

        draw_y = self.y + drop_y
        glow_r = int(r * (2.8 if (self.holy or self.explosive) else 2.3))
        gl = get_glow_surf(glow_r, 245, 92 if (self.holy or self.explosive) else 54)
        screen.blit(gl, (int(round(self.x - gl.get_width() * 0.5)), int(round(draw_y - gl.get_height() * 0.5))))

        if self.holy:
            draw_aa_ring(screen, (250, 250, 250), self.x, draw_y, r + 9, 1)
        if self.shockwave:
            draw_aa_ring(screen, (224, 224, 224), self.x, draw_y, r + 4 + int((self.age * 0.5) % 4), 1)
        if self.vortex:
            draw_aa_ring(screen, (206, 206, 206), self.x, draw_y, r + 6 + int(2 * math.sin(self.age * 0.25)), 1)
            sa = self.spin * 1.5
            draw_aa_circle(screen, (242, 242, 242), self.x + math.cos(sa) * (r + 5), draw_y + math.sin(sa) * (r + 5), 2)
            draw_aa_circle(screen, (164, 164, 164), self.x - math.cos(sa) * (r + 5), draw_y - math.sin(sa) * (r + 5), 2)
        if self.chain_arc:
            a1 = self.spin * 2.1
            pygame.draw.line(
                screen,
                (244, 244, 244),
                (int(self.x - math.cos(a1) * (r + 4)), int(draw_y - math.sin(a1) * (r + 4))),
                (int(self.x + math.cos(a1) * (r + 4)), int(draw_y + math.sin(a1) * (r + 4))),
                1,
            )
        if self.ambush:
            draw_aa_ring(screen, (254, 254, 254), self.x, draw_y, r + 5, 2)
        if self.bounces_done >= 1 and self.can_hit_owner:
            # Visual warning halo for live ricochet projectile that can damage the player
            pulse = 1.0 if int(self.age * 0.45) % 2 == 0 else 0.0
            warn_r = r + 5 + int(pulse * 2)
            draw_aa_ring(screen, (18, 18, 18), self.x, draw_y, warn_r + 1, 2)
            draw_aa_ring(screen, (255, 255, 255) if pulse else (188, 188, 188), self.x, draw_y, warn_r, 1)
            for ni in range(4):
                na = self.spin * 1.4 + ni * (math.pi * 0.5)
                nx1 = self.x + math.cos(na) * (warn_r - 1.5)
                ny1 = draw_y + math.sin(na) * (warn_r - 1.5)
                nx2 = self.x + math.cos(na) * (warn_r + 3.2)
                ny2 = draw_y + math.sin(na) * (warn_r + 3.2)
                pygame.draw.line(screen, (250, 250, 250), (int(nx1), int(ny1)), (int(nx2), int(ny2)), 1)

        if self.bone:
            cos_a = math.cos(self.spin)
            sin_a = math.sin(self.spin)
            hl = r * 1.35
            x1, y1 = self.x - cos_a * hl, draw_y - sin_a * hl
            x2, y2 = self.x + cos_a * hl, draw_y + sin_a * hl
            pygame.draw.line(screen, (18, 18, 18), (int(x1), int(y1)), (int(x2), int(y2)), max(4, r))
            pygame.draw.line(screen, (242, 242, 242), (int(x1), int(y1)), (int(x2), int(y2)), max(2, r - 2))
            for kx, ky in ((x1, y1), (x2, y2)):
                draw_aa_circle(screen, (20, 20, 20), kx, ky, max(3, r * 0.62))
                draw_aa_circle(screen, (245, 245, 245), kx, ky, max(2, r * 0.45))
            return

        if self.brimstone:
            ang = math.atan2(self.vy, self.vx)
            pts = []
            for i in range(6):
                a = ang + i * (math.pi / 3.0) + self.spin * 0.4
                rad = r * (1.5 if i % 2 == 0 else 0.72)
                pts.append((self.x + math.cos(a) * rad, draw_y + math.sin(a) * rad))
            draw_aa_poly(screen, (20, 20, 20), pts)
            draw_aa_circle(screen, (238, 238, 238), self.x, draw_y, max(2, int(r * 0.65)))
            return

        lum = 252 if self.ambush else (246 if self.holy else (218 if self.brimstone else max(226, self.color[0])))
        ws = self.weapon_style
        ang = math.atan2(self.vy, self.vx)
        ux, uy = math.cos(ang), math.sin(ang)
        px, py = -uy, ux

        if ws in ("bolt", "lance", "stiletto", "chrono_needle", "rapier", "radiant_spear", "dagger"):
            length = r * (2.25 if ws in ("rapier", "radiant_spear", "chrono_needle", "lance") else 1.75)
            bw = r * (0.42 if ws in ("chrono_needle", "rapier", "stiletto") else 0.58)
            tip = (self.x + ux * length, draw_y + uy * length)
            tail = (self.x - ux * (length * 0.8), draw_y - uy * (length * 0.8))
            poly_out = [
                tip,
                (self.x + px * (bw + 1.8), draw_y + py * (bw + 1.8)),
                tail,
                (self.x - px * (bw + 1.8), draw_y - py * (bw + 1.8)),
            ]
            poly_in = [
                tip,
                (self.x + px * bw, draw_y + py * bw),
                (self.x - ux * (length * 0.55), draw_y - uy * (length * 0.55)),
                (self.x - px * bw, draw_y - py * bw),
            ]
            draw_aa_poly(screen, (14, 14, 14), poly_out)
            draw_aa_poly(screen, (lum, lum, lum), poly_in)
            if ws == "radiant_spear":
                draw_aa_ring(screen, (250, 250, 250), self.x, draw_y, r + 2, 1)
            return

        if ws in ("crescent_blade", "katana_arc"):
            span = r * (1.85 if ws == "crescent_blade" else 1.65)
            thick = r * (0.68 if ws == "crescent_blade" else 0.44)
            pts = [
                (self.x + px * span - ux * thick, draw_y + py * span - uy * thick),
                (self.x + ux * (thick * 1.45), draw_y + uy * (thick * 1.45)),
                (self.x - px * span - ux * thick, draw_y - py * span - uy * thick),
                (self.x + ux * (thick * 0.25), draw_y + uy * (thick * 0.25)),
            ]
            draw_aa_poly(screen, (14, 14, 14), [
                (self.x + px * (span + 2.2) - ux * (thick + 1.6), draw_y + py * (span + 2.2) - uy * (thick + 1.6)),
                (self.x + ux * (thick * 1.8 + 1.5), draw_y + uy * (thick * 1.8 + 1.5)),
                (self.x - px * (span + 2.2) - ux * (thick + 1.6), draw_y - py * (span + 2.2) - uy * (thick + 1.6)),
                (self.x, draw_y),
            ])
            draw_aa_poly(screen, (250, 250, 250), pts)
            return

        if ws == "scythe":
            sa = self.spin * 1.9
            su, sv = math.cos(sa), math.sin(sa)
            sp, sq = -sv, su
            rad_s = r * 1.45
            blade = [
                (self.x - su * rad_s, draw_y - sv * rad_s),
                (self.x + sp * rad_s * 0.9, draw_y + sq * rad_s * 0.9),
                (self.x + su * rad_s, draw_y + sv * rad_s),
                (self.x + sp * rad_s * 0.25, draw_y + sq * rad_s * 0.25),
            ]
            draw_aa_poly(screen, (14, 14, 14), blade)
            draw_aa_ring(screen, (238, 238, 238), self.x, draw_y, int(rad_s * 0.78), 2)
            return

        if ws in ("pulse_wave", "shock_wave", "soul_pulse"):
            draw_aa_ring(screen, (14, 14, 14), self.x, draw_y, r + 3, 3)
            draw_aa_ring(screen, (248, 248, 248), self.x, draw_y, r + 2, 2)
            draw_aa_circle(screen, (lum, lum, lum), self.x, draw_y, max(2.5, r * 0.56))
            return

        if ws == "prism_ray":
            pts = [
                (self.x + ux * r * 1.5, draw_y + uy * r * 1.5),
                (self.x + px * r * 0.95, draw_y + py * r * 0.95),
                (self.x - ux * r * 1.5, draw_y - uy * r * 1.5),
                (self.x - px * r * 0.95, draw_y - py * r * 0.95),
            ]
            draw_aa_poly(screen, (14, 14, 14), pts)
            draw_aa_circle(screen, (254, 254, 254), self.x, draw_y, max(2, r * 0.52))
            return

        if ws == "coin_shot":
            draw_aa_circle(screen, (14, 14, 14), self.x, draw_y, r + 1.4)
            draw_aa_circle(screen, (236, 236, 236), self.x, draw_y, max(2, r * 0.88))
            pygame.draw.line(screen, (34, 34, 34), (int(self.x), int(draw_y - r * 0.48)), (int(self.x), int(draw_y + r * 0.48)), 1)
            return

        ammo = self.ammo_type
        if ammo == "auto_fmj":
            # Crisp tracer streak + jacketed FMJ bullet silhouette
            t_len = r * 3.1
            pygame.draw.line(
                screen,
                (176, 176, 176),
                (int(self.x - ux * t_len), int(draw_y - uy * t_len)),
                (int(self.x), int(draw_y)),
                max(1, int(r * 0.36)),
            )
            bw = max(2.0, r * 0.46)
            bl = r * 1.55
            casing = [
                (self.x + ux * bl, draw_y + uy * bl),
                (self.x + ux * (bl * 0.25) + px * (bw + 1.1), draw_y + uy * (bl * 0.25) + py * (bw + 1.1)),
                (self.x - ux * (bl * 0.72) + px * (bw + 0.9), draw_y - uy * (bl * 0.72) + py * (bw + 0.9)),
                (self.x - ux * (bl * 0.72) - px * (bw + 0.9), draw_y - uy * (bl * 0.72) - py * (bw + 0.9)),
                (self.x + ux * (bl * 0.25) - px * (bw + 1.1), draw_y + uy * (bl * 0.25) - py * (bw + 1.1)),
            ]
            draw_aa_poly(screen, (14, 14, 14), casing)
            core = [
                (self.x + ux * (bl * 0.9), draw_y + uy * (bl * 0.9)),
                (self.x + ux * (bl * 0.2) + px * bw * 0.75, draw_y + uy * (bl * 0.2) + py * bw * 0.75),
                (self.x - ux * (bl * 0.52) + px * bw * 0.65, draw_y - uy * (bl * 0.52) + py * bw * 0.65),
                (self.x - ux * (bl * 0.52) - px * bw * 0.65, draw_y - uy * (bl * 0.52) - py * bw * 0.65),
                (self.x + ux * (bl * 0.2) - px * bw * 0.75, draw_y + uy * (bl * 0.2) - py * bw * 0.75),
            ]
            draw_aa_poly(screen, (248, 248, 248), core)
            return

        if ammo == "heavy_slug":
            bw = max(2.8, r * 0.72)
            bl = r * 1.48
            slug_out = [
                (self.x + ux * bl, draw_y + uy * bl),
                (self.x + ux * (bl * 0.35) + px * (bw + 1.5), draw_y + uy * (bl * 0.35) + py * (bw + 1.5)),
                (self.x - ux * (bl * 0.85) + px * (bw + 1.1), draw_y - uy * (bl * 0.85) + py * (bw + 1.1)),
                (self.x - ux * (bl * 0.85) - px * (bw + 1.1), draw_y - uy * (bl * 0.85) - py * (bw + 1.1)),
                (self.x + ux * (bl * 0.35) - px * (bw + 1.5), draw_y + uy * (bl * 0.35) - py * (bw + 1.5)),
            ]
            draw_aa_poly(screen, (14, 14, 14), slug_out)
            draw_aa_poly(screen, (218, 218, 218), [
                (self.x + ux * (bl * 0.82), draw_y + uy * (bl * 0.82)),
                (self.x + px * bw * 0.8, draw_y + py * bw * 0.8),
                (self.x - ux * (bl * 0.62) + px * bw * 0.7, draw_y - uy * (bl * 0.62) + py * bw * 0.7),
                (self.x - ux * (bl * 0.62) - px * bw * 0.7, draw_y - uy * (bl * 0.62) - py * bw * 0.7),
                (self.x - px * bw * 0.8, draw_y - py * bw * 0.8),
            ])
            pygame.draw.line(screen, (254, 254, 254), (int(self.x - ux * 1.5), int(draw_y - uy * 1.5)), (int(self.x + ux * (bl * 0.65)), int(draw_y + uy * (bl * 0.65))), 2)
            return

        if ammo == "scatter_pellet":
            pts = [
                (self.x + ux * r * 1.25, draw_y + uy * r * 1.25),
                (self.x + px * r * 0.78, draw_y + py * r * 0.78),
                (self.x - ux * r * 1.1, draw_y - uy * r * 1.1),
                (self.x - px * r * 0.78, draw_y - py * r * 0.78),
            ]
            draw_aa_poly(screen, (14, 14, 14), pts)
            draw_aa_circle(screen, (244, 244, 244), self.x, draw_y, max(2.0, r * 0.56))
            return

        if ammo == "arc_cell":
            draw_aa_ring(screen, (16, 16, 16), self.x, draw_y, r + 2, 2)
            draw_aa_circle(screen, (246, 246, 246), self.x, draw_y, max(2.5, r * 0.72))
            for sgn in (-1, 1):
                za = ang + sgn * 0.8 + math.sin(self.age * 0.8) * 0.3
                pygame.draw.line(
                    screen,
                    (254, 254, 254),
                    (int(self.x), int(draw_y)),
                    (int(self.x - math.cos(za) * (r * 1.85)), int(draw_y - math.sin(za) * (r * 1.85))),
                    1,
                )
            return

        disc = get_disc_sprite(r, lum, outline_lum=18, hi_lum=255)
        screen.blit(disc, (int(round(self.x - disc.get_width() * 0.5)), int(round(draw_y - disc.get_height() * 0.5))))
        if self.explosive or self.lobbed or ws == "venom_flask" or ammo == "venom_vial":
            draw_aa_circle(screen, (24, 24, 24), self.x, draw_y, max(2, int(r * 0.48)))
            spark_l = 255 if int(self.age * 0.5) % 2 == 0 else 190
            draw_aa_circle(screen, (spark_l, spark_l, spark_l), self.x + r * 0.2, draw_y - r * 0.2, max(1.5, r * 0.25))
        if self.homing or ws in ("spark_orb", "echo_bolt") or ammo in ("plasma_orb", "seeker_shard"):
            draw_aa_ring(screen, m(252), self.x, draw_y, r + 2, 1)


class EnemyProjectile:
    def __init__(
        self,
        x,
        y,
        vx,
        vy,
        radius=6.0,
        damage=1,
        color=None,
        max_range=540.0,
        homing=False,
        lobbed=False,
        target_x=None,
        target_y=None,
        blast_radius=52.0,
        total_frames=46.0,
    ):
        self.x = float(x)
        self.y = float(y)
        self.start_x = float(x)
        self.start_y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.radius = float(radius)
        self.damage = int(damage)
        self.color = gray(color) if color else PALETTE["enemy_shot"]
        self.max_range = float(max_range)
        self.homing = bool(homing)
        self.lobbed = bool(lobbed)
        self.target_x = float(x if target_x is None else max(PLAYABLE_LEFT + 18, min(PLAYABLE_RIGHT - 18, target_x)))
        self.target_y = float(y if target_y is None else max(PLAYABLE_TOP + 18, min(PLAYABLE_BOTTOM - 18, target_y)))
        self.blast_radius = float(blast_radius)
        self.total_frames = max(16.0, float(total_frames))
        self.elapsed = 0.0
        self.air_z = 0.0
        self.just_landed = False
        self.traveled = 0.0
        self.alive = True
        self.age = 0.0

    def update(self, room, dt=1.0, player_pos=None):
        if not self.alive:
            return
        self.age += dt
        if self.lobbed:
            self.elapsed += dt
            prog = min(1.0, self.elapsed / self.total_frames)
            self.x = self.start_x + (self.target_x - self.start_x) * prog
            self.y = self.start_y + (self.target_y - self.start_y) * prog
            self.air_z = math.sin(prog * math.pi) * 92.0
            if prog >= 1.0:
                self.air_z = 0.0
                self.just_landed = True
                self.alive = False
            return

        if self.homing and player_pos is not None:
            px, py = player_pos
            spd = math.hypot(self.vx, self.vy) or 4.0
            ang_cur = math.atan2(self.vy, self.vx)
            ang_tar = math.atan2(py - self.y, px - self.x)
            diff = (ang_tar - ang_cur + math.pi) % (2.0 * math.pi) - math.pi
            ang_new = ang_cur + max(-0.045 * dt, min(0.045 * dt, diff))
            self.vx = math.cos(ang_new) * spd
            self.vy = math.sin(ang_new) * spd

        nx = self.x + self.vx * dt
        ny = self.y + self.vy * dt
        self.traveled += math.hypot(nx - self.x, ny - self.y)
        self.x = nx
        self.y = ny

        if (
            self.x - self.radius < PLAYABLE_LEFT
            or self.x + self.radius > PLAYABLE_RIGHT
            or self.y - self.radius < PLAYABLE_TOP
            or self.y + self.radius > PLAYABLE_BOTTOM
            or self.traveled >= self.max_range
        ):
            self.alive = False
            return

        if room is not None:
            for obs in room.obstacles:
                if obs.alive and obs.blocks_shots and obs.rect.collidepoint(self.x, self.y):
                    if obs.kind in ("broken_wall", "crate", "barrier"):
                        if obs.damage(1) and hasattr(room, "pending_shards"):
                            room.pending_shards.append((obs.rect.centerx, obs.rect.centery, obs.kind))
                    self.alive = False
                    return

    def get_light_source(self):
        if not self.alive:
            return None
        return (self.x, self.y - self.air_z, max(54.0, self.radius * 7.5), 76)

    def draw(self, screen):
        if not self.alive:
            return
        if self.lobbed:
            prog = min(1.0, self.elapsed / max(1.0, self.total_frames))
            ring_r = max(10, int(round(self.blast_radius * (1.0 - 0.35 * prog))))
            lum = int(145 + 105 * prog)
            draw_aa_ring(screen, (lum, lum, lum), self.target_x, self.target_y, ring_r, 1)
            pygame.draw.line(screen, (lum, lum, lum), (int(self.target_x - 7), int(self.target_y)), (int(self.target_x + 7), int(self.target_y)), 1)
            pygame.draw.line(screen, (lum, lum, lum), (int(self.target_x), int(self.target_y - 7)), (int(self.target_x), int(self.target_y + 7)), 1)
        r = max(4, int(round(self.radius)))
        sh_scale = max(0.5, 1.0 - self.air_z / 130.0)
        sh = get_shadow_surf(int(r * 2.0 * sh_scale), max(4, int(r * 0.85 * sh_scale)), 92)
        screen.blit(sh, (int(round(self.x - sh.get_width() * 0.5)), int(round(self.y + r + 4 - sh.get_height() * 0.5))))

        dy = self.y - self.air_z
        pulse = round((0.5 + 0.5 * math.sin(self.age * 0.35)) * 3.0) / 3.0
        gl = get_glow_surf(int(r * 2.3), 235, int(48 + 30 * pulse))
        screen.blit(gl, (int(round(self.x - gl.get_width() * 0.5)), int(round(dy - gl.get_height() * 0.5))))

        spr = _get_enemy_proj_sprite(r)
        screen.blit(spr, (int(round(self.x - spr.get_width() * 0.5)), int(round(dy - spr.get_height() * 0.5))))

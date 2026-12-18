"""
DARKVAULT («Подземелье Тьмы») — боевое ядро Alpha 2.1:
- ComboTracker: серия попаданий игрока, таймер удержания, пороги x5 / x10 / x20.
- AttackScheduler: очереди атак врагов и боссов, GCD, индивидуальные КД,
  строгие фазы (telegraph -> strike -> recovery), защита от зацикливания.
- FloorHazard и CombatTotem: монохромные напольные зоны и разрушаемые тотемы.
- ENEMY_COMBAT_STYLES: 23 уникальных стиля для 23 обычных врагов без повторов.
- Интеграция многофазных профилей для всех 66 боссов.
"""

import math
import random
import pygame

from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    clamp,
    draw_aa_poly,
    draw_aa_ring,
)


class ComboTracker:
    """Tracks player hit streak without taking damage and derives tier buffs."""

    def __init__(self, max_timer=240.0):
        self.count = 0
        self.best_count = 0
        self.max_timer = float(max(30.0, max_timer))
        self.timer = 0.0
        self.shockwave_cd = 0.0
        self.pulse_anim = 0.0
        self.break_flash = 0.0

    def register_hit(self, hits=1):
        amt = max(1, int(hits))
        self.count = min(999, self.count + amt)
        if self.count > self.best_count:
            self.best_count = self.count
        self.timer = self.max_timer
        self.pulse_anim = 12.0
        return self.count

    def break_on_damage(self):
        prev = self.count
        if prev > 0:
            self.break_flash = 18.0
        self.count = 0
        self.timer = 0.0
        self.pulse_anim = 0.0
        return prev

    def set_value(self, value):
        val = max(0, min(999, int(value)))
        self.count = val
        if val > self.best_count:
            self.best_count = val
        self.timer = self.max_timer if val > 0 else 0.0
        self.pulse_anim = 12.0 if val > 0 else 0.0
        return self.count

    def tick(self, dt=1.0):
        if self.shockwave_cd > 0.0:
            self.shockwave_cd = max(0.0, self.shockwave_cd - dt)
        if self.pulse_anim > 0.0:
            self.pulse_anim = max(0.0, self.pulse_anim - dt)
        if self.break_flash > 0.0:
            self.break_flash = max(0.0, self.break_flash - dt)
        if self.count > 0:
            self.timer -= dt
            if self.timer <= 0.0:
                self.count = 0
                self.timer = 0.0

    @property
    def tier(self):
        if self.count >= 20:
            return 3
        if self.count >= 10:
            return 2
        if self.count >= 5:
            return 1
        return 0

    def timer_ratio(self):
        if self.count <= 0 or self.max_timer <= 0.0:
            return 0.0
        return clamp(self.timer / self.max_timer, 0.0, 1.0)

    def multiplier(self):
        if self.count <= 0:
            return 1.0
        return round(1.0 + min(1.5, self.count * 0.03), 3)

    def can_trigger_shockwave(self):
        return self.count >= 20 and self.shockwave_cd <= 0.0

    def consume_shockwave(self, cd=22.0):
        self.shockwave_cd = max(6.0, float(cd))

    def get_buffs(self):
        c = self.count
        t = self.tier
        return {
            "count": c,
            "tier": t,
            "damage_mult": self.multiplier(),
            "fire_delay_mult": 0.78 if c >= 20 else (0.84 if c >= 10 else (0.88 if c >= 5 else 1.0)),
            "melee_cd_mult": 0.76 if c >= 20 else (0.84 if c >= 5 else 1.0),
            "crit_bonus": 0.25 if c >= 20 else (0.18 if c >= 10 else 0.0),
            "armor_pierce_bonus": 0.45 if c >= 20 else (0.30 if c >= 10 else 0.0),
            "shockwave": c >= 20,
            "x5_active": c >= 5,
            "x10_active": c >= 10,
            "x20_active": c >= 20,
        }


class SkillSpec:
    __slots__ = (
        "skill_id",
        "windup",
        "strike",
        "recovery",
        "cooldown",
        "weight",
        "min_phase",
        "max_phase",
        "telegraph_shape",
    )

    def __init__(
        self,
        skill_id,
        windup=18.0,
        strike=8.0,
        recovery=24.0,
        cooldown=70.0,
        weight=1.0,
        min_phase=1,
        max_phase=3,
        telegraph_shape="ring",
    ):
        self.skill_id = str(skill_id)
        self.windup = max(6.0, float(windup))
        self.strike = max(1.0, float(strike))
        self.recovery = max(12.0, float(recovery))
        self.cooldown = max(10.0, float(cooldown))
        self.weight = max(0.05, float(weight))
        self.min_phase = int(min_phase)
        self.max_phase = int(max_phase)
        self.telegraph_shape = str(telegraph_shape)


class AttackScheduler:
    """
    Deterministic 3-phase action queue with individual skill cooldowns,
    global cooldown (GCD), explicit recovery windows, and anti-loop guards.
    """

    def __init__(self, gcd=20.0, queue_cap=3, initial_delay=28.0, counter_mult=1.45):
        self.skills = {}
        self.cooldowns = {}
        self.gcd_max = max(6.0, float(gcd))
        self.gcd_timer = max(0.0, float(initial_delay))
        self.queue_cap = max(1, int(queue_cap))
        self.counter_mult = max(1.0, float(counter_mult))
        self.queue = []

        self.phase_state = "idle"  # idle | telegraph | strike | recovery
        self.active_skill = None
        self.phase_timer = 0.0
        self.phase_max = 1.0
        self.phase_elapsed = 0.0
        self.last_skill_id = None
        self.repeat_streak = 0
        self.completed_cycles = 0

    def register_skill(
        self,
        skill_id,
        windup=18.0,
        strike=8.0,
        recovery=24.0,
        cooldown=70.0,
        weight=1.0,
        min_phase=1,
        max_phase=3,
        telegraph_shape="ring",
    ):
        spec = SkillSpec(
            skill_id=skill_id,
            windup=windup,
            strike=strike,
            recovery=recovery,
            cooldown=cooldown,
            weight=weight,
            min_phase=min_phase,
            max_phase=max_phase,
            telegraph_shape=telegraph_shape,
        )
        self.skills[spec.skill_id] = spec
        self.cooldowns.setdefault(spec.skill_id, random.uniform(6.0, min(28.0, spec.cooldown * 0.45)))
        return spec

    def reset_for_phase(self, boss_phase=1, clear_queue=True):
        if clear_queue:
            self.queue.clear()
        self.gcd_timer = min(self.gcd_timer, 12.0)
        # Do not leave enemy/boss frozen mid-windup during phase shift
        if self.phase_state in ("telegraph", "strike"):
            self._enter_recovery()

    def enqueue(self, skill_id):
        if skill_id not in self.skills:
            return False
        if len(self.queue) >= self.queue_cap:
            return False
        if self.queue and self.queue[-1] == skill_id and len(self.skills) > 1:
            return False
        self.queue.append(skill_id)
        return True

    def is_telegraphing(self):
        return self.phase_state == "telegraph"

    def is_striking(self):
        return self.phase_state == "strike"

    def is_vulnerable(self):
        return self.phase_state == "recovery"

    def is_busy(self):
        return self.phase_state != "idle"

    def telegraph_shape(self):
        if self.active_skill is not None:
            return self.active_skill.telegraph_shape
        return "ring"

    def telegraph_progress(self):
        if self.phase_state != "telegraph" or self.phase_max <= 0.0:
            return 0.0
        return clamp(1.0 - (self.phase_timer / self.phase_max), 0.0, 1.0)

    def recovery_progress(self):
        if self.phase_state != "recovery" or self.phase_max <= 0.0:
            return 0.0
        return clamp(1.0 - (self.phase_timer / self.phase_max), 0.0, 1.0)

    def _enter_telegraph(self, spec, speed_mult=1.0):
        self.active_skill = spec
        self.phase_state = "telegraph"
        dur = max(6.0, spec.windup / max(0.5, speed_mult))
        self.phase_max = dur
        self.phase_timer = dur
        self.phase_elapsed = 0.0

    def _enter_strike(self):
        if self.active_skill is None:
            self.phase_state = "idle"
            self.phase_timer = 0.0
            self.phase_max = 1.0
            self.phase_elapsed = 0.0
            return
        self.phase_state = "strike"
        dur = max(1.0, self.active_skill.strike)
        self.phase_max = dur
        self.phase_timer = dur
        self.phase_elapsed = 0.0
        self.cooldowns[self.active_skill.skill_id] = self.active_skill.cooldown
        if self.active_skill.skill_id == self.last_skill_id:
            self.repeat_streak += 1
        else:
            self.last_skill_id = self.active_skill.skill_id
            self.repeat_streak = 1

    def _enter_recovery(self):
        self.phase_state = "recovery"
        dur = max(12.0, self.active_skill.recovery if self.active_skill is not None else 22.0)
        self.phase_max = dur
        self.phase_timer = dur
        self.phase_elapsed = 0.0
        self.gcd_timer = max(self.gcd_timer, self.gcd_max)

    def _finish_recovery(self):
        self.phase_state = "idle"
        self.active_skill = None
        self.phase_timer = 0.0
        self.phase_max = 1.0
        self.phase_elapsed = 0.0
        self.completed_cycles += 1

    def _pick_ready_skill(self, combat_phase=1, preferred_skills=None, rng=None):
        r = rng if rng is not None else random
        ready = []
        for sid, spec in self.skills.items():
            if not (spec.min_phase <= combat_phase <= spec.max_phase):
                continue
            if preferred_skills is not None and sid not in preferred_skills:
                continue
            if self.cooldowns.get(sid, 0.0) <= 0.0:
                ready.append(spec)
        if not ready and preferred_skills is not None:
            for sid, spec in self.skills.items():
                if spec.min_phase <= combat_phase <= spec.max_phase and self.cooldowns.get(sid, 0.0) <= 0.0:
                    ready.append(spec)
        if not ready:
            return None
        # Anti-spam: avoid repeating the same skill consecutively when alternatives are ready
        if self.last_skill_id and len(ready) > 1 and self.repeat_streak >= 1:
            filtered = [s for s in ready if s.skill_id != self.last_skill_id]
            if filtered:
                ready = filtered
        weights = [s.weight for s in ready]
        total = sum(weights)
        if total <= 0.0:
            return ready[0]
        pick = r.uniform(0.0, total)
        acc = 0.0
        for s in ready:
            acc += s.weight
            if pick <= acc:
                return s
        return ready[-1]

    def update(self, dt=1.0, combat_phase=1, can_act=True, speed_mult=1.0, preferred_skills=None, rng=None):
        """Advance cooldowns, GCD, and 3-phase execution. Returns list of (event_name, skill_id)."""
        events = []
        step = max(0.0, float(dt))
        if step <= 0.0:
            return events

        for sid in list(self.cooldowns.keys()):
            if self.cooldowns[sid] > 0.0:
                self.cooldowns[sid] = max(0.0, self.cooldowns[sid] - step)
        if self.gcd_timer > 0.0 and self.phase_state == "idle":
            self.gcd_timer = max(0.0, self.gcd_timer - step)

        # Anti-infinite-loop watchdog
        watchdog_limit = max(36.0, self.phase_max * 2.4 + 32.0)

        if self.phase_state == "telegraph":
            self.phase_timer -= step
            self.phase_elapsed += step
            if self.phase_timer <= 0.0 or self.phase_elapsed >= watchdog_limit:
                self._enter_strike()
                if self.active_skill is not None:
                    events.append(("strike_start", self.active_skill.skill_id))
            return events

        if self.phase_state == "strike":
            self.phase_timer -= step
            self.phase_elapsed += step
            if self.phase_timer <= 0.0 or self.phase_elapsed >= watchdog_limit:
                sid = self.active_skill.skill_id if self.active_skill is not None else ""
                self._enter_recovery()
                events.append(("recovery_start", sid))
            return events

        if self.phase_state == "recovery":
            self.phase_timer -= step
            self.phase_elapsed += step
            if self.phase_timer <= 0.0 or self.phase_elapsed >= watchdog_limit:
                sid = self.active_skill.skill_id if self.active_skill is not None else ""
                self._finish_recovery()
                events.append(("recovery_end", sid))
            return events

        # Idle state: populate bounded queue and start next queued skill once GCD is ready
        if not can_act or not self.skills:
            return events

        if len(self.queue) < self.queue_cap and self.gcd_timer <= 8.0:
            cand = self._pick_ready_skill(combat_phase=combat_phase, preferred_skills=preferred_skills, rng=rng)
            if cand is not None:
                self.enqueue(cand.skill_id)

        if self.gcd_timer <= 0.0 and self.queue:
            next_id = self.queue.pop(0)
            spec = self.skills.get(next_id)
            if spec is not None and self.cooldowns.get(next_id, 0.0) <= 0.0:
                self._enter_telegraph(spec, speed_mult=speed_mult)
                events.append(("telegraph_start", spec.skill_id))
        return events


class FloorHazard:
    """Persistent monochrome floor hazard zone spawned by enemies & bosses."""

    def __init__(self, kind, x, y, radius=42.0, ttl=240.0, active_delay=18.0, pull_force=0.0):
        self.kind = str(kind)
        self.x = clamp(float(x), PLAYABLE_LEFT + 18.0, PLAYABLE_RIGHT - 18.0)
        self.y = clamp(float(y), PLAYABLE_TOP + 18.0, PLAYABLE_BOTTOM - 18.0)
        self.radius = max(14.0, float(radius))
        self.ttl = max(18.0, float(ttl))
        self.max_ttl = self.ttl
        self.active_delay = max(0.0, float(active_delay))
        self.max_delay = max(1.0, self.active_delay)
        self.pull_force = float(pull_force)
        self.tick_cd = 0.0
        self.alive = True
        self.age = 0.0
        self.detonated = False

    def is_armed(self):
        return self.active_delay <= 0.0

    def update(self, dt=1.0, players=None):
        if not self.alive:
            return []
        self.age += dt
        if self.active_delay > 0.0:
            self.active_delay = max(0.0, self.active_delay - dt)
            if self.active_delay <= 0.0 and self.kind == "mortar_zone":
                return self._detonate_mortar(players or ())
            return []

        self.ttl -= dt
        if self.ttl <= 0.0:
            self.alive = False
            return []
        if self.tick_cd > 0.0:
            self.tick_cd = max(0.0, self.tick_cd - dt)

        events = []
        for cp in (players or ()):
            if cp is None or getattr(cp, "is_dead", lambda: False)():
                continue
            if getattr(cp, "air_z", 0.0) > 8.0 or getattr(cp, "noclip", False):
                continue
            dx = self.x - cp.x
            dy = self.y - cp.y
            d = math.hypot(dx, dy)
            if d > self.radius + getattr(cp, "radius", 14.0) * 0.55:
                continue

            if self.kind in ("web_snare", "spike_snare"):
                if hasattr(cp, "apply_combat_debuff"):
                    cp.apply_combat_debuff("snared", 36.0 if self.kind == "spike_snare" else 28.0)
                if self.kind == "spike_snare" and self.tick_cd <= 0.0:
                    if cp.take_damage(1):
                        events.append(("player_damaged", cp))
                    self.tick_cd = 48.0
            elif self.kind in ("acid_pool", "ash_ember"):
                if self.tick_cd <= 0.0:
                    if cp.take_damage(1):
                        events.append(("player_damaged", cp))
                    self.tick_cd = 42.0 if self.kind == "ash_ember" else 50.0
            elif self.kind == "darkness_pool":
                if hasattr(cp, "apply_combat_debuff"):
                    cp.apply_combat_debuff("blind", 40.0)
                cp.lantern_fuel = max(0.18, float(getattr(cp, "lantern_fuel", 1.0)) - 0.004 * dt)
                if self.tick_cd <= 0.0:
                    if cp.take_damage(1):
                        events.append(("player_damaged", cp))
                    self.tick_cd = 58.0
            elif self.kind == "gravity_vortex":
                if d > 8.0 and getattr(cp, "dash_timer", 0.0) <= 0.0:
                    pull = max(0.75, self.pull_force or 1.45) * dt
                    pr = cp.get_effective_radius() if hasattr(cp, "get_effective_radius") else 14.0
                    cp.x = clamp(cp.x + (dx / d) * pull, PLAYABLE_LEFT + pr, PLAYABLE_RIGHT - pr)
                    cp.y = clamp(cp.y + (dy / d) * pull, PLAYABLE_TOP + pr, PLAYABLE_BOTTOM - pr)
            elif self.kind == "seal_sigil":
                if hasattr(cp, "apply_combat_debuff"):
                    cp.apply_combat_debuff("sealed", 90.0)
                self.alive = False
                break
        return events

    def _detonate_mortar(self, players):
        if self.detonated:
            self.alive = False
            return []
        self.detonated = True
        self.ttl = min(self.ttl, 10.0)
        events = [("mortar_blast", self)]
        for cp in players:
            if cp is None or getattr(cp, "is_dead", lambda: False)():
                continue
            if getattr(cp, "air_z", 0.0) > 8.0 or getattr(cp, "noclip", False):
                continue
            if math.hypot(cp.x - self.x, cp.y - self.y) <= self.radius + getattr(cp, "radius", 14.0) * 0.6:
                if cp.take_damage(1):
                    events.append(("player_damaged", cp))
        return events

    def draw(self, screen, time_acc=0.0):
        if not self.alive:
            return
        cx, cy = int(round(self.x)), int(round(self.y))
        fade = clamp(self.ttl / 30.0, 0.25, 1.0)
        pulse = 0.5 + 0.5 * math.sin(time_acc * 0.22 + self.age * 0.16)

        if not self.is_armed():
            prog = clamp(1.0 - self.active_delay / self.max_delay, 0.0, 1.0)
            lum = int(148 + 106 * prog)
            draw_aa_ring(screen, (lum, lum, lum), cx, cy, max(8, int(self.radius)), 2)
            inner_r = max(4, int(self.radius * (1.0 - prog)))
            draw_aa_ring(screen, (232, 232, 232), cx, cy, inner_r, 1)
            for k in range(4):
                a = k * (math.pi * 0.5) + self.age * 0.04
                x1, y1 = cx + math.cos(a) * (self.radius * 0.68), cy + math.sin(a) * (self.radius * 0.68)
                x2, y2 = cx + math.cos(a) * (self.radius + 4.0), cy + math.sin(a) * (self.radius + 4.0)
                pygame.draw.line(screen, (lum, lum, lum), (int(x1), int(y1)), (int(x2), int(y2)), 1)
            if self.kind == "mortar_zone":
                r_i = int(self.radius * 0.65)
                pygame.draw.line(screen, (lum, lum, lum), (cx - r_i, cy), (cx + r_i, cy), 1)
                pygame.draw.line(screen, (lum, lum, lum), (cx, cy - r_i), (cx, cy + r_i), 1)
                draw_aa_poly(screen, (242, 242, 242), [(cx, cy - 6), (cx + 6, cy), (cx, cy + 6), (cx - 6, cy)])
            return

        if self.kind in ("acid_pool", "ash_ember", "darkness_pool"):
            lum_outer = int((194 if self.kind == "ash_ember" else (154 if self.kind == "acid_pool" else 92)) * fade)
            lum_fill = 12 if self.kind == "darkness_pool" else (30 if self.kind == "acid_pool" else 24)
            sides = 10
            pts = [
                (
                    cx + math.cos(i * 2.0 * math.pi / sides + 0.15) * (self.radius * (0.88 + 0.11 * math.sin(i * 2.3 + self.age * 0.10))),
                    cy + math.sin(i * 2.0 * math.pi / sides + 0.15) * (self.radius * 0.80),
                )
                for i in range(sides)
            ]
            draw_aa_poly(screen, (lum_fill, lum_fill, lum_fill), pts)
            inner_pts = [(cx + (px - cx) * 0.66, cy + (py - cy) * 0.66) for px, py in pts]
            draw_aa_poly(screen, (max(6, lum_fill - 8), max(6, lum_fill - 8), max(6, lum_fill - 8)), inner_pts)
            pygame.draw.aalines(screen, (lum_outer, lum_outer, lum_outer), True, pts)
            if self.kind == "acid_pool":
                for k in range(4):
                    ang = self.age * 0.06 + k * 1.57
                    phase_b = (self.age * 0.08 + k * 0.27) % 1.0
                    rx = cx + math.cos(ang) * self.radius * (0.28 + 0.32 * (k % 2))
                    ry = cy + math.sin(ang) * self.radius * (0.24 + 0.24 * ((k + 1) % 2))
                    br = max(2, int(2 + 6 * phase_b))
                    bl = int((218 - 80 * phase_b) * fade)
                    draw_aa_ring(screen, (bl, bl, bl), int(rx), int(ry), br, 1)
            elif self.kind == "ash_ember":
                for k in range(5):
                    ang = self.age * 0.05 + k * 1.25
                    dist = self.radius * (0.22 + 0.14 * k)
                    ex = cx + math.cos(ang) * dist
                    ey = cy + math.sin(ang) * dist * 0.82 - ((self.age * 0.5 + k * 4.0) % 10.0)
                    sz = 3.0 + pulse * 2.2
                    bl = int(238 * fade)
                    draw_aa_poly(screen, (bl, bl, bl), [(ex, ey - sz), (ex + sz * 0.7, ey), (ex, ey + sz), (ex - sz * 0.7, ey)])
            else:
                # darkness_pool void tendril rings
                for ri in range(2):
                    rr = max(6, int(self.radius * (0.38 + 0.28 * ri) * (0.94 + 0.08 * math.sin(self.age * 0.14 + ri))))
                    draw_aa_ring(screen, (int(134 * fade), int(134 * fade), int(134 * fade)), cx, cy, rr, 1)
        elif self.kind in ("web_snare", "spike_snare"):
            lum = int((228 if self.kind == "spike_snare" else 196) * fade)
            spokes = 8 if self.kind == "spike_snare" else 6
            for i in range(spokes):
                a = i * (2.0 * math.pi / spokes)
                ex = cx + math.cos(a) * self.radius
                ey = cy + math.sin(a) * self.radius * 0.86
                pygame.draw.aaline(screen, (lum, lum, lum), (cx, cy), (ex, ey))
                if self.kind == "spike_snare":
                    bx = cx + math.cos(a) * (self.radius * 0.74)
                    by = cy + math.sin(a) * (self.radius * 0.64)
                    draw_aa_poly(screen, (244, 244, 244), [(bx, by - 3), (bx + 3, by), (bx, by + 3), (bx - 3, by)])
            draw_aa_ring(screen, (lum, lum, lum), cx, cy, max(8, int(self.radius * 0.56)), 1)
            draw_aa_ring(screen, (max(48, lum - 46), max(48, lum - 46), max(48, lum - 46)), cx, cy, max(10, int(self.radius * 0.90)), 1)
        elif self.kind == "gravity_vortex":
            draw_aa_circle(screen, (10, 10, 10), cx, cy, max(5, int(self.radius * 0.28)))
            for ring_i in range(3):
                rr = max(6, int(self.radius * (0.34 + ring_i * 0.26) * (1.0 - 0.14 * pulse)))
                lum = int((240 - ring_i * 44) * fade)
                draw_aa_ring(screen, (lum, lum, lum), cx, cy, rr, 1)
            for k in range(4):
                ang = -self.age * 0.12 + k * (math.pi * 0.5)
                r1 = self.radius * (0.92 - ((self.age * 0.04 + k * 0.25) % 0.68))
                px = cx + math.cos(ang) * r1
                py = cy + math.sin(ang) * r1 * 0.85
                draw_aa_poly(screen, (int(238 * fade), int(238 * fade), int(238 * fade)), [(px, py - 2.5), (px + 2.5, py), (px, py + 2.5), (px - 2.5, py)])
        else:
            lum = int(240 * fade)
            draw_aa_ring(screen, (lum, lum, lum), cx, cy, max(8, int(self.radius)), 2)
            r_d = max(6, int(self.radius * 0.65))
            pygame.draw.aalines(screen, (lum, lum, lum), True, [(cx, cy - r_d), (cx + r_d, cy), (cx, cy + r_d), (cx - r_d, cy)])


class CombatTotem:
    """Destructible monochrome pylon linked to nearby enemies."""

    def __init__(self, kind, x, y, hp=18.0, radius=15.0, link_radius=235.0, ttl=540.0):
        self.kind = str(kind)  # shield_link | haste_beacon | ward_pylon
        self.x = clamp(float(x), PLAYABLE_LEFT + 32.0, PLAYABLE_RIGHT - 32.0)
        self.y = clamp(float(y), PLAYABLE_TOP + 32.0, PLAYABLE_BOTTOM - 32.0)
        self.hp = float(max(4.0, hp))
        self.max_hp = float(self.hp)
        self.radius = float(radius)
        self.link_radius = float(link_radius)
        self.ttl = float(ttl)
        self.hit_flash = 0.0
        self.alive = True
        self.age = 0.0
        self.pulse_cd = 60.0

    def take_damage(self, dmg, kx=0.0, ky=0.0):
        if not self.alive:
            return
        self.hp -= float(max(0.5, dmg))
        self.hit_flash = 6.0
        if self.hp <= 0.0:
            self.alive = False

    def update(self, dt=1.0, enemies=None):
        if not self.alive:
            return
        self.age += dt
        if self.hit_flash > 0.0:
            self.hit_flash = max(0.0, self.hit_flash - dt)
        self.ttl -= dt
        if self.ttl <= 0.0:
            self.alive = False
            return
        self.pulse_cd -= dt
        for en in (enemies or ()):
            if not getattr(en, "alive", False):
                continue
            if math.hypot(en.x - self.x, en.y - self.y) <= self.link_radius:
                if self.kind == "shield_link":
                    en.shield_linked_timer = max(float(getattr(en, "shield_linked_timer", 0.0)), 18.0)
                elif self.kind == "haste_beacon":
                    en.buff_timer = max(float(getattr(en, "buff_timer", 0.0)), 22.0)
                elif self.kind == "ward_pylon" and self.pulse_cd <= 0.0:
                    en.hp = min(en.max_hp, en.hp + en.max_hp * 0.05)
        if self.pulse_cd <= 0.0:
            self.pulse_cd = 90.0

    def draw(self, screen, enemies=None, time_acc=0.0):
        if not self.alive:
            return
        cx, cy = int(round(self.x)), int(round(self.y))
        pulse = 0.5 + 0.5 * math.sin(time_acc * 0.18 + self.age * 0.15)
        # Spawn summon surge ring on entry
        if self.age < 24.0:
            sp = self.age / 24.0
            s_lum = int(248 * (1.0 - sp))
            draw_aa_ring(screen, (s_lum, s_lum, s_lum), cx, cy + 4, int(12 + sp * 46), 2)

        # Draw monochrome tether rays + travelling energy pulses to linked allies
        t_phase = (self.age * 0.045) % 1.0
        for en in (enemies or ()):
            if not getattr(en, "alive", False):
                continue
            if math.hypot(en.x - self.x, en.y - self.y) <= self.link_radius:
                col_l = 188 if self.kind == "shield_link" else 222
                pygame.draw.line(screen, (48, 48, 48), (cx, cy - 8), (int(en.x), int(en.y)), 3)
                pygame.draw.aaline(screen, (col_l, col_l, col_l), (cx, cy - 8), (int(en.x), int(en.y)))
                px = cx + (en.x - cx) * t_phase
                py = (cy - 8) + (en.y - (cy - 8)) * t_phase
                draw_aa_poly(screen, (252, 252, 252), [(px, py - 3), (px + 3, py), (px, py + 3), (px - 3, py)])

        # Rotating floor summon circle & outer aura ring
        ring_lum = int(132 + 78 * pulse)
        draw_aa_ring(screen, (ring_lum, ring_lum, ring_lum), cx, cy + 4, int(self.radius + 9 + pulse * 3), 1)
        sq_r = self.radius + 5
        rot_a = self.age * 0.04
        sq_pts = [(cx + math.cos(rot_a + i * math.pi * 0.5) * sq_r, cy + 4 + math.sin(rot_a + i * math.pi * 0.5) * (sq_r * 0.72)) for i in range(4)]
        pygame.draw.aalines(screen, (112, 112, 112), True, sq_pts)

        # Crisp faceted monochrome pylon body (pure white flash on hit)
        is_flash = self.hit_flash > 0.0
        body_lum = 254 if is_flash else (218 if self.kind == "shield_link" else 238)
        fill_col = (248, 248, 248) if is_flash else (16, 16, 16)
        base_pts = [
            (cx - 10, cy + 8),
            (cx - 13, cy),
            (cx - 8, cy - 12),
            (cx, cy - 19),
            (cx + 8, cy - 12),
            (cx + 13, cy),
            (cx + 10, cy + 8),
        ]
        draw_aa_poly(screen, fill_col, base_pts)
        pygame.draw.aalines(screen, (body_lum, body_lum, body_lum), True, base_pts)
        core_y = cy - 2 - int(pulse * 2.0)
        core_pts = [(cx, core_y - 9), (cx + 6, core_y), (cx, core_y + 7), (cx - 6, core_y)]
        draw_aa_poly(screen, (18, 18, 18) if is_flash else (body_lum, body_lum, body_lum), core_pts)

        # 3 hovering orbital rune diamonds around totem crown
        for oi in range(3):
            oa = self.age * 0.07 + oi * (2.0 * math.pi / 3.0)
            ox = cx + math.cos(oa) * (self.radius + 7)
            oy = (cy - 10) + math.sin(oa) * 6.0
            draw_aa_poly(screen, (body_lum, body_lum, body_lum), [(ox, oy - 3.5), (ox + 2.5, oy), (ox, oy + 3.5), (ox - 2.5, oy)])

        # HP bar above totem
        bw = 26
        bx = cx - bw // 2
        by = cy - 28
        pygame.draw.rect(screen, (14, 14, 14), (bx - 1, by - 1, bw + 2, 5))
        fw = max(1, int(bw * clamp(self.hp / self.max_hp, 0.0, 1.0)))
        pygame.draw.rect(screen, (238, 238, 238), (bx, by, fw, 3))


# 23 Unique Regular Enemy Combat Mechanics (ZERO duplicate mechanic_id values)
ENEMY_COMBAT_STYLES = {
    "fly": {
        "mechanic_id": "orbit_swarm_dive",
        "role": "skirmisher",
        "gcd": 22.0,
        "skills": [("swarm_dive", 16.0, 10.0, 22.0, 68.0, 1.0, "dash")],
    },
    "spider": {
        "mechanic_id": "web_snare_pounce",
        "role": "trapper",
        "gcd": 20.0,
        "skills": [
            ("web_pounce", 15.0, 10.0, 24.0, 56.0, 1.2, "dash"),
            ("drop_web", 14.0, 4.0, 20.0, 120.0, 0.8, "ring"),
        ],
    },
    "pooter": {
        "mechanic_id": "recoil_burst_spit",
        "role": "kiter",
        "gcd": 24.0,
        "skills": [("cone_spit", 18.0, 5.0, 26.0, 74.0, 1.0, "line")],
    },
    "gaper": {
        "mechanic_id": "berserk_crimson_lunge",
        "role": "berserker",
        "gcd": 22.0,
        "skills": [("frenzy_lunge", 18.0, 12.0, 28.0, 78.0, 1.0, "dash")],
    },
    "maggot": {
        "mechanic_id": "armored_cardinal_ram",
        "role": "juggernaut",
        "gcd": 20.0,
        "skills": [("cardinal_ram", 18.0, 14.0, 30.0, 66.0, 1.0, "dash")],
    },
    "clot": {
        "mechanic_id": "mitosis_cross_volley",
        "role": "splitter",
        "gcd": 24.0,
        "skills": [("cross_volley", 18.0, 6.0, 26.0, 64.0, 1.0, "cross")],
    },
    "hopper": {
        "mechanic_id": "parabolic_leap_slam",
        "role": "leaper",
        "gcd": 22.0,
        "skills": [("leap_slam", 16.0, 24.0, 26.0, 62.0, 1.0, "circle")],
    },
    "horf": {
        "mechanic_id": "charged_mortar_lob",
        "role": "turret",
        "gcd": 22.0,
        "skills": [("snap_salvo", 18.0, 5.0, 26.0, 66.0, 1.0, "line")],
    },
    "bony": {
        "mechanic_id": "predictive_ricochet_bone",
        "role": "marksman",
        "gcd": 22.0,
        "skills": [("ricochet_bone", 16.0, 5.0, 24.0, 60.0, 1.0, "line")],
    },
    "vis": {
        "mechanic_id": "telegraphed_rail_beam",
        "role": "beam_sniper",
        "gcd": 26.0,
        "skills": [("rail_beam", 24.0, 8.0, 32.0, 88.0, 1.0, "beam")],
    },
    "boil": {
        "mechanic_id": "acid_spore_pool",
        "role": "area_hazard",
        "gcd": 24.0,
        "skills": [
            ("spore_ring", 20.0, 6.0, 28.0, 84.0, 1.1, "ring"),
            ("acid_lob", 18.0, 6.0, 24.0, 110.0, 0.9, "circle"),
        ],
    },
    "leech": {
        "mechanic_id": "magnetic_dash_drain",
        "role": "lifestealer",
        "gcd": 22.0,
        "skills": [("drain_dash", 16.0, 12.0, 28.0, 72.0, 1.0, "dash")],
    },
    "shadow_weaver": {
        "mechanic_id": "darkness_pool_blink",
        "role": "shadow_caster",
        "gcd": 24.0,
        "skills": [
            ("shadow_fan", 18.0, 6.0, 26.0, 76.0, 1.1, "line"),
            ("dark_blink", 22.0, 6.0, 24.0, 130.0, 0.85, "circle"),
        ],
    },
    "whispering_phantom": {
        "mechanic_id": "phasic_silence_echo",
        "role": "silencer",
        "gcd": 24.0,
        "skills": [
            ("silence_bolt", 20.0, 6.0, 28.0, 88.0, 1.1, "line"),
            ("phase_flank", 20.0, 6.0, 24.0, 135.0, 0.8, "circle"),
        ],
    },
    "mimic_double": {
        "mechanic_id": "ambush_control_hex",
        "role": "hex_ambusher",
        "gcd": 22.0,
        "skills": [
            ("hex_lunge", 16.0, 10.0, 26.0, 68.0, 1.1, "dash"),
            ("invert_pulse", 20.0, 6.0, 30.0, 145.0, 0.8, "ring"),
        ],
    },
    "many_eyed_watcher": {
        "mechanic_id": "blind_flare_spiral",
        "role": "controller",
        "gcd": 24.0,
        "skills": [
            ("spiral_stare", 18.0, 6.0, 26.0, 74.0, 1.1, "ring"),
            ("blind_flare", 24.0, 6.0, 30.0, 148.0, 0.8, "ring"),
        ],
    },
    "ash_stalker": {
        "mechanic_id": "ash_ember_wake",
        "role": "trail_charger",
        "gcd": 20.0,
        "skills": [("ember_streak", 16.0, 12.0, 26.0, 62.0, 1.0, "dash")],
    },
    "obsidian_automaton": {
        "mechanic_id": "ward_totem_summon",
        "role": "totem_engineer",
        "gcd": 26.0,
        "skills": [
            ("deploy_shield_totem", 22.0, 6.0, 28.0, 185.0, 1.2, "ring"),
            ("pulse_barrage", 20.0, 6.0, 28.0, 82.0, 1.0, "cross"),
        ],
    },
    "thread_serpent": {
        "mechanic_id": "tether_trap_weave",
        "role": "snare_weaver",
        "gcd": 22.0,
        "skills": [
            ("silk_needles", 16.0, 6.0, 24.0, 74.0, 1.0, "line"),
            ("weave_snare", 16.0, 5.0, 24.0, 118.0, 0.9, "circle"),
        ],
    },
    "abyss_leaper": {
        "mechanic_id": "gravity_vortex_slam",
        "role": "vortex_bruiser",
        "gcd": 24.0,
        "skills": [("vortex_leap", 18.0, 30.0, 30.0, 82.0, 1.0, "circle")],
    },
    "mortar_cultist": {
        "mechanic_id": "siege_carpet_barrage",
        "role": "artillery",
        "gcd": 26.0,
        "skills": [("siege_salvo", 22.0, 6.0, 30.0, 92.0, 1.0, "circle")],
    },
    "cinder_bomber": {
        "mechanic_id": "volatile_fuse_detonation",
        "role": "demolition",
        "gcd": 22.0,
        "skills": [("arm_fuse", 28.0, 6.0, 20.0, 90.0, 1.0, "circle")],
    },
    "pulse_sentinel": {
        "mechanic_id": "haste_beacon_nova",
        "role": "beacon_support",
        "gcd": 26.0,
        "skills": [
            ("deploy_haste_totem", 20.0, 6.0, 28.0, 180.0, 1.15, "ring"),
            ("shock_nova", 22.0, 6.0, 28.0, 86.0, 1.0, "ring"),
        ],
    },
}


def get_enemy_combat_style(enemy_type):
    return ENEMY_COMBAT_STYLES.get(enemy_type, ENEMY_COMBAT_STYLES["gaper"])


def build_enemy_scheduler(enemy_type):
    cfg = get_enemy_combat_style(enemy_type)
    sched = AttackScheduler(gcd=cfg["gcd"], queue_cap=2, initial_delay=random.uniform(16.0, 42.0), counter_mult=1.45)
    for sid, windup, strike, recovery, cd, weight, shape in cfg["skills"]:
        sched.register_skill(
            sid,
            windup=windup,
            strike=strike,
            recovery=recovery,
            cooldown=cd,
            weight=weight,
            min_phase=1,
            max_phase=3,
            telegraph_shape=shape,
        )
    return sched


def build_boss_scheduler(boss_key, style="jumper", combat_role="cardinal", profile=None):
    """Build deterministic 3-phase AttackScheduler tailored to each boss's archetype & profile."""
    prof = profile or {}
    sched = AttackScheduler(gcd=24.0, queue_cap=3, initial_delay=26.0, counter_mult=1.35)

    # Core movement / primary pattern skills scaled across Phases 1..3
    if style in ("charger", "horseman"):
        sched.register_skill("dash", windup=18.0, strike=12.0, recovery=26.0, cooldown=52.0, weight=1.4, min_phase=1, max_phase=3, telegraph_shape="dash")
    elif style == "jumper" or boss_key == "mom":
        sched.register_skill("leap", windup=20.0, strike=30.0, recovery=30.0, cooldown=64.0, weight=1.3, min_phase=1, max_phase=3, telegraph_shape="circle")
    elif style == "worm":
        sched.register_skill("worm_surge", windup=16.0, strike=12.0, recovery=24.0, cooldown=48.0, weight=1.4, min_phase=1, max_phase=3, telegraph_shape="dash")

    # Directional / beam patterns
    beam_pat = prof.get("beam_pattern", "none")
    if combat_role == "cardinal" or beam_pat != "none" or style in ("angel", "demon", "eclipse", "architect", "turret", "bullet_hell", "delirium"):
        sched.register_skill("beam_plus", windup=24.0, strike=10.0, recovery=28.0, cooldown=82.0, weight=1.1, min_phase=1, max_phase=3, telegraph_shape="beam")
        sched.register_skill("beam_x", windup=22.0, strike=10.0, recovery=26.0, cooldown=78.0, weight=1.15, min_phase=2, max_phase=3, telegraph_shape="beam")

    # Thrower / artillery / spiral / homing / predictive coverage
    sched.register_skill("mortar", windup=18.0, strike=8.0, recovery=24.0, cooldown=68.0, weight=1.15 if combat_role == "thrower" else 0.9, min_phase=1, max_phase=3, telegraph_shape="circle")
    sched.register_skill("predictive", windup=15.0, strike=6.0, recovery=22.0, cooldown=56.0, weight=1.0, min_phase=1, max_phase=3, telegraph_shape="line")
    sched.register_skill("spiral", windup=18.0, strike=8.0, recovery=26.0, cooldown=74.0, weight=1.05, min_phase=1, max_phase=3, telegraph_shape="ring")
    sched.register_skill("homing", windup=20.0, strike=8.0, recovery=28.0, cooldown=90.0, weight=0.95, min_phase=2, max_phase=3, telegraph_shape="ring")

    # Signature phase skills (P1 -> P2 -> P3 progression)
    sched.register_skill("signature_p1", windup=20.0, strike=10.0, recovery=28.0, cooldown=96.0, weight=1.35, min_phase=1, max_phase=1, telegraph_shape="ring")
    sched.register_skill("signature_p2", windup=18.0, strike=10.0, recovery=26.0, cooldown=78.0, weight=1.55, min_phase=2, max_phase=2, telegraph_shape="ring")
    sched.register_skill("signature_p3", windup=16.0, strike=12.0, recovery=26.0, cooldown=64.0, weight=1.75, min_phase=3, max_phase=3, telegraph_shape="ring")

    return sched

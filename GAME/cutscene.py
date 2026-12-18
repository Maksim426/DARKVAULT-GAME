"""
DARKVAULT («Подземелье Тьмы») — движок режиссируемых кат-сцен (Alpha 2.3).
CutsceneManager управляет чёрными кинематографическими полосами, плавной камерой
к боссу/алтарю/НПС, обменом репликами с печатной машинкой и монохромными анимациями.
"""

import math
import random
import pygame
from bosses import draw_boss_visual
from heroes import get_hero
from i18n import get_lang, tr_boss, tr_boss_subtitle
from npc_visuals import draw_humanoid_npc
from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    clamp,
    draw_aa_circle,
    draw_aa_poly,
    draw_aa_ring,
    ease_in_out,
    ease_out_cubic,
    get_glow_surf,
    get_particle_surf,
    get_view_width,
    gray,
    render_text_cached,
)
from sound import play_sound


def draw_hero_portrait(screen, hero_id, cx, cy, scale=1.0, age=0.0):
    from hero_visuals import draw_humanoid_hero
    hero = get_hero(hero_id)
    s = float(scale) * 1.15
    body_lum = gray(hero["color_body"])[0]
    cloak_lum = gray(hero["color_cloak"])[0]
    acc_lum = gray(hero["color_accent"])[0]
    gl = get_glow_surf(max(18, int(round(48 * scale))), 236, 52)
    screen.blit(gl, (int(cx - gl.get_width() * 0.5), int(cy - gl.get_height() * 0.5)))
    draw_humanoid_hero(
        screen,
        hero_id,
        cx,
        cy + 10.0 * scale,
        body_lum,
        cloak_lum,
        acc_lum,
        scale=s,
        fx=0.35,
        fy=0.92,
        idle_phase=age,
        anim_state="idle",
        has_flight=bool(hero.get("has_flight", False)),
        show_weapon=True,
    )


def draw_boss_portrait(screen, boss_key, cx, cy, scale=1.0, age=0.0):
    r = max(14, int(round(32 * scale)))
    draw_boss_visual(screen, boss_key, cx, cy, r, age=age, flash=False, phase=1)


def draw_ending_illustration(screen, ending_id, hero_id, cx, cy, w, h, timer=0.0):
    """Render bespoke monochrome scene artwork for each of DARKVAULT's 5 canonical endings."""
    eid = str(ending_id or "iron_tyrant")
    w = max(80, int(round(w)))
    h = max(60, int(round(h)))
    hw = w * 0.5
    hh = h * 0.5
    sc = min(w / 220.0, h / 140.0)
    ink = (8, 8, 8)
    hi = (248, 248, 248)
    mid = (168, 168, 168)
    dim = (84, 84, 84)
    dark = (26, 26, 26)
    pulse = 0.5 + 0.5 * math.sin(timer * 0.08)

    # Atmospheric stage panel backdrop
    bg_rc = pygame.Rect(int(cx - hw), int(cy - hh), w, h)
    pygame.draw.rect(screen, (12, 12, 14), bg_rc, border_radius=4)
    gl = get_glow_surf(max(20, int(round(min(hw, hh) * 0.95))), 236, int(36 + 18 * pulse))
    screen.blit(gl, (int(cx - gl.get_width() * 0.5), int(cy - gl.get_height() * 0.5)))

    if eid == "oathkeeper_ascension":
        # Ascending steps + unbroken circular Oath Seal + balanced scales + summit star
        for step_i in range(4):
            sw_s = w * (0.64 - step_i * 0.12)
            sy_s = cy + hh * (0.62 - step_i * 0.14)
            pygame.draw.rect(screen, (38 + step_i * 18, 38 + step_i * 18, 38 + step_i * 18), (int(cx - sw_s * 0.5), int(sy_s), max(8, int(sw_s)), max(4, int(10 * sc))))
        seal_r = max(16, int(round(min(hw, hh) * 0.54)))
        draw_aa_ring(screen, hi, cx, cy - 8 * sc, seal_r, 2)
        draw_aa_ring(screen, mid, cx, cy - 8 * sc, max(10, seal_r - int(10 * sc)), 1)
        # Balanced scales beams
        beam_w = 34 * sc
        beam_y = cy - 18 * sc
        pygame.draw.line(screen, hi, (int(cx - beam_w), int(beam_y)), (int(cx + beam_w), int(beam_y)), 2)
        pygame.draw.line(screen, mid, (int(cx), int(beam_y - 12 * sc)), (int(cx), int(beam_y + 18 * sc)), 2)
        for sd in (-1, 1):
            px = cx + sd * beam_w
            pygame.draw.line(screen, mid, (int(px), int(beam_y)), (int(px - 7 * sc), int(beam_y + 18 * sc)), 1)
            pygame.draw.line(screen, mid, (int(px), int(beam_y)), (int(px + 7 * sc), int(beam_y + 18 * sc)), 1)
            draw_aa_poly(screen, hi, [(px - 9 * sc, beam_y + 18 * sc), (px + 9 * sc, beam_y + 18 * sc), (px + 5 * sc, beam_y + 23 * sc), (px - 5 * sc, beam_y + 23 * sc)])
        # Apex four-point star
        draw_aa_poly(screen, hi, [(cx, cy - seal_r - 16 * sc), (cx + 4 * sc, cy - seal_r - 8 * sc), (cx, cy - seal_r), (cx - 4 * sc, cy - seal_r - 8 * sc)])

    elif eid == "merciful_dawn":
        # Open vaulted cathedral gates + radial dawn shafts + companion silhouettes
        arch_w = w * 0.44
        arch_h = h * 0.72
        ay_bot = cy + hh * 0.68
        ay_top = ay_bot - arch_h
        # Radial dawn beams streaming outward
        for bi in range(-3, 4):
            ang = -math.pi * 0.5 + bi * 0.22 + math.sin(timer * 0.03 + bi) * 0.03
            r_len = min(hw, hh) * 1.05
            pygame.draw.line(screen, (92 + (3 - abs(bi)) * 34, 92 + (3 - abs(bi)) * 34, 92 + (3 - abs(bi)) * 34), (int(cx), int(ay_bot - arch_h * 0.45)), (int(cx + math.cos(ang) * r_len), int(ay_bot - arch_h * 0.45 + math.sin(ang) * r_len)), 2 if bi == 0 else 1)
        # Arch pillars & swung-open doors
        pygame.draw.rect(screen, dim, (int(cx - arch_w * 0.5), int(ay_top + 12 * sc), max(4, int(8 * sc)), max(12, int(arch_h - 12 * sc))))
        pygame.draw.rect(screen, dim, (int(cx + arch_w * 0.5 - 8 * sc), int(ay_top + 12 * sc), max(4, int(8 * sc)), max(12, int(arch_h - 12 * sc))))
        draw_aa_poly(screen, mid, [(cx - arch_w * 0.54, ay_top + 14 * sc), (cx, ay_top - 4 * sc), (cx + arch_w * 0.54, ay_top + 14 * sc), (cx + arch_w * 0.36, ay_top + 18 * sc), (cx, ay_top + 6 * sc), (cx - arch_w * 0.36, ay_top + 18 * sc)])
        for sd in (-1, 1):
            # Swung open gate leaf + companion silhouette
            dx = cx + sd * arch_w * 0.55
            draw_aa_poly(screen, dark, [(dx, ay_top + 16 * sc), (dx + sd * 18 * sc, ay_top + 22 * sc), (dx + sd * 18 * sc, ay_bot), (dx, ay_bot - 4 * sc)])
            pygame.draw.aalines(screen, mid, True, [(dx, ay_top + 16 * sc), (dx + sd * 18 * sc, ay_top + 22 * sc), (dx + sd * 18 * sc, ay_bot), (dx, ay_bot - 4 * sc)])
            comp_x = cx + sd * (24 * sc)
            draw_aa_circle(screen, hi, comp_x, ay_bot - 20 * sc, 4.5 * sc)
            draw_aa_poly(screen, mid, [(comp_x - 5 * sc, ay_bot), (comp_x + 5 * sc, ay_bot), (comp_x + 3 * sc, ay_bot - 15 * sc), (comp_x - 3 * sc, ay_bot - 15 * sc)])

    elif eid == "symbiotic_sovereign":
        # Crowned sovereign orb-lattice surrounded by eclipsed kneeling vessels
        base_y = cy + hh * 0.64
        draw_aa_ring(screen, hi, cx, cy - 6 * sc, max(14, int(round(min(hw, hh) * 0.48))), 2)
        draw_aa_ring(screen, dim, cx, cy - 6 * sc, max(18, int(round(min(hw, hh) * 0.66))), 1)
        # Crown crest above center
        cr_y = cy - 30 * sc
        draw_aa_poly(screen, hi, [(cx - 18 * sc, cr_y + 8 * sc), (cx - 22 * sc, cr_y - 8 * sc), (cx - 8 * sc, cr_y + 1 * sc), (cx, cr_y - 14 * sc), (cx + 8 * sc, cr_y + 1 * sc), (cx + 22 * sc, cr_y - 8 * sc), (cx + 18 * sc, cr_y + 8 * sc)])
        # Orbiting eclipsed masks/vessels
        for vi in range(4):
            ang = timer * 0.03 + vi * (math.pi * 0.5) + math.pi * 0.25
            vx = cx + math.cos(ang) * (w * 0.26)
            vy = cy + math.sin(ang) * (h * 0.24)
            draw_aa_poly(screen, mid, [(vx, vy - 8 * sc), (vx + 6 * sc, vy), (vx, vy + 8 * sc), (vx - 6 * sc, vy)])
            draw_aa_circle(screen, ink, vx, vy, 2.2 * sc)
        pygame.draw.line(screen, mid, (int(cx - hw * 0.65), int(base_y)), (int(cx + hw * 0.65), int(base_y)), 1)

    elif eid == "abyssal_resonator":
        # Converging harmonic rift ellipses & tuning rings warping the gate
        for ri in range(4):
            rad_x = (18 + ri * 14 + math.sin(timer * 0.09 - ri * 0.8) * 3.0) * sc
            rad_y = rad_x * 0.68
            col_r = hi if ri == 0 else (mid if ri % 2 == 1 else dim)
            draw_aa_poly(screen, col_r, [(cx, cy - rad_y), (cx + rad_x, cy), (cx, cy + rad_y), (cx - rad_x, cy)])
            draw_aa_ring(screen, col_r, cx, cy, max(8, int(round(rad_y))), 1)
        # Fractured tuning forks flanking core
        for sd in (-1, 1):
            fx_t = cx + sd * (w * 0.28)
            pygame.draw.line(screen, hi, (int(fx_t), int(cy - 28 * sc)), (int(fx_t), int(cy + 26 * sc)), 2)
            pygame.draw.line(screen, mid, (int(fx_t), int(cy)), (int(cx + sd * 14 * sc), int(cy)), 1)

    else:  # iron_tyrant
        # Monolith obsidian throne + crossed greatswords + shattered crowns on steps
        th_y = cy + hh * 0.64
        # Crossed giant blades behind throne
        for sd in (-1, 1):
            pygame.draw.line(screen, mid, (int(cx - sd * 44 * sc), int(cy + 34 * sc)), (int(cx + sd * 48 * sc), int(cy - 44 * sc)), max(2, int(round(3 * sc))))
            pygame.draw.line(screen, hi, (int(cx - sd * 36 * sc), int(cy + 26 * sc)), (int(cx + sd * 48 * sc), int(cy - 44 * sc)), 1)
        # Tall obsidian monolith throne
        throne = [
            (cx - 20 * sc, th_y),
            (cx - 16 * sc, cy - 34 * sc),
            (cx, cy - 52 * sc),
            (cx + 16 * sc, cy - 34 * sc),
            (cx + 20 * sc, th_y),
        ]
        draw_aa_poly(screen, dark, throne)
        pygame.draw.aalines(screen, hi, True, throne)
        # Throne dais steps + shattered crown shards at foot
        pygame.draw.rect(screen, (48, 48, 48), (int(cx - 38 * sc), int(th_y - 6 * sc), max(12, int(76 * sc)), max(4, int(8 * sc))))
        for s_off in (-24, 18):
            sx_c = cx + s_off * sc
            draw_aa_poly(screen, mid, [(sx_c - 6 * sc, th_y - 6 * sc), (sx_c - 3 * sc, th_y - 12 * sc), (sx_c, th_y - 8 * sc), (sx_c + 4 * sc, th_y - 13 * sc), (sx_c + 6 * sc, th_y - 6 * sc)])

    # Subtle hero silhouette anchor on pedestal inside larger illustrations
    if sc >= 0.72:
        draw_hero_portrait(screen, hero_id, cx, cy + 12 * sc, scale=max(0.7, 1.35 * sc), age=timer * 0.08)

    pygame.draw.rect(screen, (112, 112, 112), bg_rc, 1, border_radius=4)


def _wrap_cutscene_lines(font, text, max_w):
    words = str(text or "").split()
    if not words:
        return [""]
    lines = []
    cur = words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if font.size(cand)[0] <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


class CutsceneManager:
    """Directed cinematic scene runner with letterbox bars, smooth camera pan, and scripted dialogue beats."""

    def __init__(
        self,
        kind="boss_encounter",
        hero_id="isaac",
        boss_key=None,
        npc_key="pale_wanderer",
        oath_id=None,
        focus_pos=None,
        player_pos=None,
        script_beats=None,
        duration=None,
        ending_summary=None,
    ):
        self.kind = str(kind)
        self.hero_id = str(hero_id or "isaac")
        self.boss_key = boss_key
        self.npc_key = str(npc_key or "pale_wanderer")
        self.oath_id = oath_id
        self.ending_summary = dict(ending_summary) if isinstance(ending_summary, dict) else None
        self.timer = 0.0
        self.finished = False
        self._bg_w = 0
        self._slash_bg = None
        self._last_beat_idx = -1
        self._last_blip_char = 0

        cx_mid = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
        cy_mid = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
        self.player_pos = tuple(player_pos) if player_pos is not None else (cx_mid - 140.0, cy_mid)
        self.focus_pos = tuple(focus_pos) if focus_pos is not None else (cx_mid + 40.0, cy_mid - 20.0)

        h_obj = get_hero(self.hero_id)
        lang = get_lang()
        self.hero_name = (h_obj.get("name_en", h_obj["name"]) if lang == "en" else h_obj["name"]).upper()
        self.boss_name = tr_boss(boss_key) if boss_key else ""
        self.boss_sub = tr_boss_subtitle(boss_key) if boss_key else ""

        self.beats = list(script_beats) if script_beats else self._build_default_beats(lang)
        if duration is not None:
            self.duration = float(duration)
        else:
            self.duration = 175.0 if self.kind == "ending" else (165.0 if self.kind == "boss_encounter" else 155.0)

        vw = get_view_width()
        self.ash = [
            {
                "x": random.uniform(0, vw),
                "y": random.uniform(0, SCREEN_HEIGHT),
                "vx": random.uniform(-0.85, 0.85),
                "vy": random.uniform(-1.15, -0.25),
                "r": random.choice([1, 2, 3]),
                "a": random.randint(60, 155),
            }
            for _ in range(46)
        ]
        self._ensure_bg(vw)

    def _build_default_beats(self, lang):
        ru = str(lang or "ru").lower().startswith("ru")
        if self.kind == "ending":
            es = self.ending_summary or {}
            title = str(es.get("title") or ("ФИНАЛ СПУСКА" if ru else "FINALE"))
            epilogue = str(es.get("epilogue") or ("Путь через Хранилище завершён." if ru else "Your path through the Vault concludes."))
            return [
                {
                    "start": 8.0,
                    "end": 170.0,
                    "speaker": title.upper(),
                    "side": "target",
                    "text": epilogue,
                }
            ]
        if self.kind == "oath_ceremony":
            from oaths import OATH_REGISTRY
            from social_systems import NPC_DIALOGUE_DB

            oath = OATH_REGISTRY.get(self.oath_id, {})
            npc_meta = NPC_DIALOGUE_DB.get(self.npc_key, NPC_DIALOGUE_DB["pale_wanderer"])
            npc_name = npc_meta["name"][0] if ru else npc_meta["name"][1]
            o_name = oath.get("name_ru" if ru else "name_en", "Присяга" if ru else "Oath")
            o_rule = oath.get("rule_ru" if ru else "rule_en", "")
            o_bonus = oath.get("bonus_ru" if ru else "bonus_en", "")
            return [
                {
                    "start": 8.0,
                    "end": 72.0,
                    "speaker": npc_name.upper(),
                    "side": "target",
                    "text": (
                        f"Да будет так. «{o_name}» вступает в силу. Дар: {o_bonus}."
                        if ru
                        else f"So be it. «{o_name}» is sealed. Boon: {o_bonus}."
                    ),
                },
                {
                    "start": 74.0,
                    "end": 152.0,
                    "speaker": self.hero_name,
                    "side": "hero",
                    "text": (
                        f"Клянусь соблюдать условие: {o_rule}. Пусть явится Каратель, если я отступлю."
                        if ru
                        else f"I swear to uphold: {o_rule}. May the Punisher hunt me if I falter."
                    ),
                },
            ]

        # Boss encounter scripted lines
        bname = self.boss_name or ("СТРАЖ" if ru else "WARDEN")
        from boss_profiles import get_boss_profile
        prof = get_boss_profile(self.boss_key) if self.boss_key else {}
        taunt = prof.get("taunt_p1") or (
            "Шаг в мой зал — последний, путник." if ru else "Step into my hall, traveler — it will be your last."
        )
        return [
            {
                "start": 16.0,
                "end": 80.0,
                "speaker": bname.upper(),
                "side": "target",
                "text": str(taunt),
            },
            {
                "start": 82.0,
                "end": 158.0,
                "speaker": self.hero_name,
                "side": "hero",
                "text": (
                    "Твои удары читаются на полу. Я выстою и заберу проход дальше."
                    if ru
                    else "Your strikes telegraph cleanly on the stone. I will endure and claim the floor beyond."
                ),
            },
        ]

    def _ensure_bg(self, vw):
        if self._slash_bg is not None and self._bg_w == vw:
            return
        self._bg_w = vw
        surf = pygame.Surface((vw, SCREEN_HEIGHT))
        surf.fill((7, 7, 7))
        pygame.draw.polygon(surf, (20, 20, 20), [(0, 125), (vw, 228), (vw, 495), (0, 595)])
        pygame.draw.line(surf, (196, 196, 196), (0, 125), (vw, 228), 2)
        pygame.draw.line(surf, (196, 196, 196), (0, 595), (vw, 495), 2)
        pygame.draw.line(surf, (242, 242, 242), (vw // 2 - 44, 96), (vw // 2 + 44, 624), 3)
        self._slash_bg = surf

    def get_camera_offset(self):
        """Smooth cinematic camera pan from player toward boss/altar and back."""
        if self.duration <= 1.0:
            return (0.0, 0.0)
        prog = clamp(self.timer / self.duration, 0.0, 1.0)
        # Pan toward target during [0..0.28], hold at [0.28..0.76], return [0.76..1.0]
        if prog < 0.28:
            w = ease_in_out(prog / 0.28)
        elif prog < 0.76:
            w = 1.0
        else:
            w = 1.0 - ease_in_out((prog - 0.76) / 0.24)
        dx = clamp((self.player_pos[0] - self.focus_pos[0]) * 0.26, -120.0, 120.0)
        dy = clamp((self.player_pos[1] - self.focus_pos[1]) * 0.26, -78.0, 78.0)
        return (dx * w, dy * w)

    def current_beat(self):
        for idx, b in enumerate(self.beats):
            if float(b.get("start", 0.0)) <= self.timer <= float(b.get("end", self.duration)):
                return idx, b
        if self.beats and self.timer >= float(self.beats[-1].get("start", 0.0)):
            return len(self.beats) - 1, self.beats[-1]
        return -1, None

    def update(self, dt=1.0):
        if self.finished:
            return
        vw = get_view_width()
        self.timer += dt
        for p in self.ash:
            p["x"] = (p["x"] + p["vx"] * dt) % vw
            p["y"] = (p["y"] + p["vy"] * dt) % SCREEN_HEIGHT

        b_idx, beat = self.current_beat()
        if b_idx != self._last_beat_idx and beat is not None:
            self._last_beat_idx = b_idx
            self._last_blip_char = 0
            play_sound("chat_ping", min_interval=0.14)
        elif beat is not None:
            elapsed = max(0.0, self.timer - float(beat.get("start", 0.0)))
            vis_chars = int(elapsed * 1.15)
            if vis_chars > self._last_blip_char + 3 and vis_chars <= len(str(beat.get("text", ""))):
                self._last_blip_char = vis_chars
                play_sound("computer_beep", min_interval=0.07)

        if self.timer >= self.duration:
            self.finished = True

    def skip(self):
        self.finished = True

    def draw(self, screen, font_big, font_med, font_small, world_surface=None):
        vw = get_view_width()
        if world_surface is not None:
            cam_dx, cam_dy = self.get_camera_offset()
            screen.fill((5, 5, 5))
            screen.blit(world_surface, (int(round(cam_dx)), int(round(cam_dy))))
            dim = pygame.Surface((vw, SCREEN_HEIGHT), pygame.SRCALPHA)
            dim.fill((6, 6, 6, 132))
            screen.blit(dim, (0, 0))
        else:
            self._ensure_bg(vw)
            screen.blit(self._slash_bg, (0, 0))

        for p in self.ash:
            ps = get_particle_surf(p["r"], 226, p["a"])
            screen.blit(ps, (int(p["x"]), int(p["y"])))

        t = min(1.0, self.timer / 26.0)
        ease = ease_out_cubic(t)
        cx_mid = vw // 2
        cy = SCREEN_HEIGHT // 2 - 22

        if self.kind == "ending":
            es = self.ending_summary or {}
            eid = str(es.get("id", "iron_tyrant"))
            ill_w = min(460, vw - 140)
            ill_h = 250
            draw_ending_illustration(screen, eid, self.hero_id, cx_mid, cy - 6, ill_w, ill_h, timer=self.timer)
            ru_end = str(get_lang() or "ru").lower().startswith("ru")
            end_title = str(es.get("title") or ("ФИНАЛ" if ru_end else "ENDING")).upper()
            et_s = render_text_cached(font_big, end_title, (254, 254, 254))
            screen.blit(et_s, (cx_mid - et_s.get_width() // 2, cy - ill_h // 2 - 44))
        elif self.kind == "oath_ceremony":
            # Ritual sigil rings & dual portraits (Hero left, NPC/Altar right)
            sig_r = int(86 + 18 * math.sin(self.timer * 0.14))
            draw_aa_ring(screen, (238, 238, 238), cx_mid, cy, sig_r, 2)
            draw_aa_ring(screen, (148, 148, 148), cx_mid, cy, sig_r - 22, 1)
            pts = [
                (cx_mid + math.cos(self.timer * 0.04 + k * math.pi / 3.0) * sig_r,
                 cy + math.sin(self.timer * 0.04 + k * math.pi / 3.0) * sig_r)
                for k in range(6)
            ]
            pygame.draw.aalines(screen, (210, 210, 210), True, pts)
            hx = int((cx_mid - 260) - (1.0 - ease) * 300)
            nx = int((cx_mid + 260) + (1.0 - ease) * 300)
            draw_hero_portrait(screen, self.hero_id, hx, cy, scale=2.1, age=self.timer * 0.08)
            draw_humanoid_npc(screen, self.npc_key, nx, cy + 16, scale=2.3, age=self.timer * 0.08, activated=True)

            from oaths import OATH_REGISTRY
            oath = OATH_REGISTRY.get(self.oath_id, {})
            ru = str(get_lang() or "ru").lower().startswith("ru")
            onm = oath.get("name_ru" if ru else "name_en", "OATH SEALED")
            o_lbl = render_text_cached(font_big, str(onm).upper(), (252, 252, 252))
            screen.blit(o_lbl, (cx_mid - o_lbl.get_width() // 2, cy - sig_r - 48))
        else:
            hx = int((cx_mid - 310) - (1.0 - ease) * 400)
            bx = int((cx_mid + 310) + (1.0 - ease) * 400)
            draw_hero_portrait(screen, self.hero_id, hx, cy, scale=2.2, age=self.timer * 0.08)
            if self.boss_key:
                draw_boss_portrait(screen, self.boss_key, bx, cy, scale=2.45, age=self.timer * 0.08)

            pulse_a = int(56 + 26 * math.sin(self.timer * 0.22))
            vs_gl = get_glow_surf(74, 244, pulse_a)
            screen.blit(vs_gl, (cx_mid - vs_gl.get_width() // 2, cy - vs_gl.get_height() // 2))
            vs_surf = render_text_cached(font_big, "VS", (252, 252, 252))
            screen.blit(vs_surf, (cx_mid - vs_surf.get_width() // 2, cy - 28))

            h_lbl = render_text_cached(font_med, self.hero_name, (228, 228, 228))
            screen.blit(h_lbl, (hx - h_lbl.get_width() // 2, cy + 94))
            b_lbl = render_text_cached(font_big, self.boss_name, (250, 250, 250))
            screen.blit(b_lbl, (bx - b_lbl.get_width() // 2, cy + 92))
            sub_lbl = render_text_cached(font_small, self.boss_sub, (186, 186, 186))
            screen.blit(sub_lbl, (bx - sub_lbl.get_width() // 2, cy + 132))

        # Cinematic monochrome letterbox bars
        bar_h = int(62 * min(1.0, self.timer / 12.0))
        pygame.draw.rect(screen, (3, 3, 3), (0, 0, vw, bar_h))
        pygame.draw.rect(screen, (3, 3, 3), (0, SCREEN_HEIGHT - bar_h, vw, bar_h))
        pygame.draw.line(screen, (132, 132, 132), (0, bar_h), (vw, bar_h), 1)
        pygame.draw.line(screen, (132, 132, 132), (0, SCREEN_HEIGHT - bar_h), (vw, SCREEN_HEIGHT - bar_h), 1)

        ru = str(get_lang() or "ru").lower().startswith("ru")
        if self.kind == "ending":
            es = self.ending_summary or {}
            hdr_txt = str(es.get("subtitle") or ("Хроника Финала" if ru else "Vault Ending"))
        elif self.kind == "oath_ceremony":
            hdr_txt = "Обряды Хранилища · Присяга" if ru else "Vault Rite · Sacred Oath"
        else:
            hdr_txt = "СТРАЖ ЯРУСА" if ru else "BOSS ENCOUNTER"
        hdr_s = render_text_cached(font_small, f"◆  {hdr_txt.upper()}  ◆", (206, 206, 206))
        screen.blit(hdr_s, (cx_mid - hdr_s.get_width() // 2, max(12, bar_h // 2 - hdr_s.get_height() // 2)))

        # Dialogue box with typewriter effect above bottom letterbox bar
        _, beat = self.current_beat()
        if beat is not None:
            dlg_w = min(760, vw - 60)
            dlg_h = 84
            dlg_x = (vw - dlg_w) // 2
            dlg_y = SCREEN_HEIGHT - bar_h - dlg_h - 14
            box = pygame.Rect(dlg_x, dlg_y, dlg_w, dlg_h)
            pygame.draw.rect(screen, (10, 10, 12), box, border_radius=6)
            pygame.draw.rect(screen, (236, 236, 236), box, 2, border_radius=6)

            spk = str(beat.get("speaker", "")).strip()
            spk_s = render_text_cached(font_small, spk, (250, 250, 250))
            screen.blit(spk_s, (box.x + 16, box.y + 9))
            elapsed = max(0.0, self.timer - float(beat.get("start", 0.0)))
            raw_txt = str(beat.get("text", ""))
            vis_count = min(len(raw_txt), max(1, int(elapsed * 1.15)))
            typed = raw_txt[:vis_count]
            lines = _wrap_cutscene_lines(font_small, typed, dlg_w - 32)[:2]
            for li, ln in enumerate(lines):
                ls = font_small.render(ln, True, (226, 226, 226))
                screen.blit(ls, (box.x + 16, box.y + 32 + li * 21))

        skip_txt = "[ПРОБЕЛ / ESC / ТАП] ПРОПУСТИТЬ" if ru else "[SPACE / ESC / TAP] SKIP"
        skip_s = render_text_cached(font_small, skip_txt, (150, 150, 150))
        screen.blit(skip_s, (cx_mid - skip_s.get_width() // 2, SCREEN_HEIGHT - bar_h + max(8, bar_h // 2 - skip_s.get_height() // 2)))


class BossCutscene(CutsceneManager):
    """Backward-compatible BossCutscene subclass powered by CutsceneManager."""

    def __init__(self, hero_id, boss_key, focus_pos=None, player_pos=None):
        super().__init__(
            kind="boss_encounter",
            hero_id=hero_id,
            boss_key=boss_key,
            focus_pos=focus_pos,
            player_pos=player_pos,
        )

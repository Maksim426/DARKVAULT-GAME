import math
import random
import pygame
from bosses import draw_boss_visual
from heroes import get_hero
from i18n import get_lang, tr_boss, tr_boss_subtitle
from settings import (
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    draw_aa_circle,
    draw_aa_ellipse,
    draw_aa_poly,
    draw_aa_ring,
    get_disc_sprite,
    get_glow_surf,
    get_particle_surf,
    get_view_width,
    gray,
    render_text_cached,
)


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



class BossCutscene:
    def __init__(self, hero_id, boss_key):
        self.hero_id = hero_id
        self.boss_key = boss_key
        self.timer = 0.0
        self.duration = 145.0
        self.finished = False
        self._bg_w = 0
        self._slash_bg = None
        h_obj = get_hero(hero_id)
        self.hero_name = (h_obj.get("name_en", h_obj["name"]) if get_lang() == "en" else h_obj["name"]).upper()
        self.boss_name = tr_boss(boss_key)
        self.boss_sub = tr_boss_subtitle(boss_key)
        vw = get_view_width()
        self.ash = [
            {
                "x": random.uniform(0, vw),
                "y": random.uniform(0, SCREEN_HEIGHT),
                "vx": random.uniform(-0.8, 0.8),
                "vy": random.uniform(-1.1, -0.3),
                "r": random.choice([1, 2, 3]),
                "a": random.randint(60, 150),
            }
            for _ in range(44)
        ]
        self._ensure_bg(vw)

    def _ensure_bg(self, vw):
        if self._slash_bg is not None and self._bg_w == vw:
            return
        self._bg_w = vw
        surf = pygame.Surface((vw, SCREEN_HEIGHT))
        surf.fill((7, 7, 7))
        pygame.draw.polygon(surf, (22, 22, 22), [(0, 130), (vw, 235), (vw, 495), (0, 590)])
        pygame.draw.line(surf, (196, 196, 196), (0, 130), (vw, 235), 2)
        pygame.draw.line(surf, (196, 196, 196), (0, 590), (vw, 495), 2)
        pygame.draw.line(surf, (242, 242, 242), (vw // 2 - 44, 96), (vw // 2 + 44, 624), 3)
        self._slash_bg = surf

    def update(self, dt=1.0):
        vw = get_view_width()
        self.timer += dt
        for p in self.ash:
            p["x"] = (p["x"] + p["vx"] * dt) % vw
            p["y"] = (p["y"] + p["vy"] * dt) % SCREEN_HEIGHT
        if self.timer >= self.duration:
            self.finished = True

    def skip(self):
        self.finished = True

    def draw(self, screen, font_big, font_med, font_small):
        vw = get_view_width()
        self._ensure_bg(vw)
        screen.blit(self._slash_bg, (0, 0))
        for p in self.ash:
            ps = get_particle_surf(p["r"], 226, p["a"])
            screen.blit(ps, (int(p["x"]), int(p["y"])))

        t = min(1.0, self.timer / 26.0)
        ease = 1.0 - (1.0 - t) ** 3

        # Cinematic monochrome letterbox bars sliding in
        bar_h = int(58 * min(1.0, self.timer / 14.0))
        pygame.draw.rect(screen, (3, 3, 3), (0, 0, vw, bar_h))
        pygame.draw.rect(screen, (3, 3, 3), (0, SCREEN_HEIGHT - bar_h, vw, bar_h))
        pygame.draw.line(screen, (112, 112, 112), (0, bar_h), (vw, bar_h), 1)
        pygame.draw.line(screen, (112, 112, 112), (0, SCREEN_HEIGHT - bar_h), (vw, SCREEN_HEIGHT - bar_h), 1)

        cx_mid = vw // 2
        hx = int((cx_mid - 330) - (1.0 - ease) * 420)
        bx = int((cx_mid + 330) + (1.0 - ease) * 420)
        cy = SCREEN_HEIGHT // 2

        draw_hero_portrait(screen, self.hero_id, hx, cy - 10, scale=2.3)
        draw_boss_portrait(screen, self.boss_key, bx, cy - 10, scale=2.55, age=self.timer * 0.08)

        # Impact flash ring at the center VS divider
        pulse_a = int(56 + 26 * math.sin(self.timer * 0.22))
        vs_gl = get_glow_surf(74, 244, pulse_a)
        screen.blit(vs_gl, (cx_mid - vs_gl.get_width() // 2, cy - vs_gl.get_height() // 2))
        vs_surf = render_text_cached(font_big, "VS", (252, 252, 252))
        screen.blit(vs_surf, (cx_mid - vs_surf.get_width() // 2, cy - 28))

        hdr_txt = "BOSS ENCOUNTER" if get_lang() == "en" else "СТРАЖ ЯРУСА"
        hdr_s = render_text_cached(font_small, f"◆  {hdr_txt}  ◆", (196, 196, 196))
        screen.blit(hdr_s, (cx_mid - hdr_s.get_width() // 2, max(12, bar_h // 2 - hdr_s.get_height() // 2)))

        h_lbl = render_text_cached(font_med, self.hero_name, (228, 228, 228))
        screen.blit(h_lbl, (hx - h_lbl.get_width() // 2, cy + 98))

        b_lbl = render_text_cached(font_big, self.boss_name, (250, 250, 250))
        screen.blit(b_lbl, (bx - b_lbl.get_width() // 2, cy + 98))

        sub_lbl = render_text_cached(font_small, self.boss_sub, (186, 186, 186))
        screen.blit(sub_lbl, (bx - sub_lbl.get_width() // 2, cy + 138))

        skip_txt = "[SPACE / ESC / TAP] SKIP" if get_lang() == "en" else "[ПРОБЕЛ / ESC / ТАП] ПРОПУСТИТЬ"
        skip_s = render_text_cached(font_small, skip_txt, (142, 142, 142))
        screen.blit(skip_s, (cx_mid - skip_s.get_width() // 2, SCREEN_HEIGHT - bar_h + max(8, bar_h // 2 - skip_s.get_height() // 2)))

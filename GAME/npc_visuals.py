"""
DARKVAULT («Подземелье Тьмы») — процедурные человекоподобные спрайты
для всех 21 НПС (странники, нищие, торговцы, хранители и операторы станций).

Каждый НПС имеет узнаваемый нуарный силуэт: голова/капюшон/шляпа/маска,
воротник/шея, торс, плечи, руки с характерным предметом, ноги/подол плаща
и плавную анимацию дыхания/моргания.
"""

import math
import pygame

from settings import (
    draw_aa_circle,
    draw_aa_ellipse,
    draw_aa_poly,
    draw_aa_ring,
    get_disc_sprite,
    get_glow_surf,
)

# Профили всех 21 НПС + варианты торговца
NPC_VISUAL_PROFILES = {
    "pale_wanderer":     dict(kind="humanoid", coat=176, body=224, acc=248, hat="deep_hood",    face="glow",      prop="lantern_staff", stance="tall"),
    "silent_shadow":     dict(kind="humanoid", coat=36,  body=24,  acc=168, hat="sharp_cowl",   face="glow",      prop="shadow_blade",  stance="hover"),
    "ancient_oracle":    dict(kind="humanoid", coat=126, body=210, acc=244, hat="oracle_halo",  face="third_eye", prop="astrolabe",     stance="hover"),
    "coin_beggar":       dict(kind="humanoid", coat=112, body=198, acc=236, hat="flat_cap",     face="eyes",      prop="coin_cup",      stance="hunched"),
    "devil_beggar":      dict(kind="humanoid", coat=42,  body=58,  acc=220, hat="horned_hood",  face="glow",      prop="dark_chalice",  stance="tall"),
    "key_master":        dict(kind="humanoid", coat=136, body=204, acc=246, hat="tall_hat",     face="monocle",   prop="key_ring",      stance="normal"),
    "bomb_bum":          dict(kind="humanoid", coat=78,  body=174, acc=232, hat="goggles_cap",  face="goggles",   prop="fuse_bomb",     stance="broad"),
    "rotten_beggar":     dict(kind="humanoid", coat=68,  body=142, acc=194, hat="rag_hood",     face="hollow",    prop="spore_jar",     stance="hunched"),
    "battery_bum":       dict(kind="humanoid", coat=102, body=188, acc=252, hat="coil_helm",    face="visor",     prop="tesla_cell",    stance="normal"),
    "relic_beggar":      dict(kind="humanoid", coat=152, body=216, acc=248, hat="bishop_hood",  face="calm",      prop="relic_box",     stance="tall"),
    "blood_bank_keeper": dict(kind="humanoid", coat=92,  body=214, acc=238, hat="plague_mask",  face="respirator",prop="blood_vial",    stance="normal"),
    "shopkeeper":        dict(kind="humanoid", coat=124, body=206, acc=242, hat="bowler",       face="monocle",   prop="ledger",        stance="broad"),
    "keeper_classic":    dict(kind="humanoid", coat=124, body=206, acc=242, hat="bowler",       face="monocle",   prop="ledger",        stance="broad"),
    "keeper_greedy":     dict(kind="humanoid", coat=94,  body=196, acc=248, hat="tophat",       face="x_eyes",    prop="coin_bag",      stance="broad"),
    "keeper_silent":     dict(kind="humanoid", coat=48,  body=178, acc=212, hat="deep_hood",    face="blindfold", prop="scales",        stance="tall"),
    "keeper_twin":       dict(kind="humanoid", coat=146, body=222, acc=244, hat="twin_crown",   face="glow",      prop="twin_lantern",  stance="normal"),
    # Интерактивные станции с характерной фигурой/хранителем-автоматоном
    "lore_monolith":     dict(kind="station",  station="monolith",     coat=64,  acc=242),
    "slot_machine":      dict(kind="station",  station="slot",         coat=116, acc=240),
    "blood_donation":    dict(kind="station",  station="blood_altar",  coat=82,  acc=234),
    "fortune_teller":    dict(kind="station",  station="fortune",      coat=108, acc=250),
    "restock_machine":   dict(kind="station",  station="restock",      coat=132, acc=244),
    "crane_game":        dict(kind="station",  station="crane",        coat=118, acc=246),
    "donation_box":      dict(kind="station",  station="donation",     coat=96,  acc=238),
    "confessional":      dict(kind="station",  station="confessional", coat=58,  acc=246),
    "computer_terminal": dict(kind="station",  station="terminal",     coat=76,  acc=244),
}


def _c(v: float) -> tuple[int, int, int]:
    k = max(0, min(255, int(round(v))))
    return (k, k, k)


def _smooth_pts(pts, ratio=0.22, closed=True):
    n = len(pts)
    if n < 3:
        return pts
    out = []
    limit = n if closed else n - 1
    for i in range(limit):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        out.append((x0 + (x1 - x0) * ratio, y0 + (y1 - y0) * ratio))
        out.append((x0 + (x1 - x0) * (1.0 - ratio), y0 + (y1 - y0) * (1.0 - ratio)))
    return out


def _draw_arm(screen, p1, p2, w, lum):
    pygame.draw.line(screen, (10, 10, 10), (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), max(3, int(round(w + 2.4))))
    pygame.draw.line(screen, _c(lum), (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), max(2, int(round(w))))


def _draw_npc_figure(screen, x, y, s, age, prof, activated=False):
    ink = (10, 10, 10)
    coat = prof["coat"]
    body = prof["body"]
    acc = prof["acc"]
    stance = prof["stance"]

    hover = math.sin(age * 1.4) * 2.2 * s if stance == "hover" else 0.0
    breath = math.sin(age * 1.65) * 0.9 * s
    sway = math.sin(age * 0.9) * 0.9 * s

    sw = (13.4 if stance == "broad" else (10.6 if stance == "hunched" else 11.8)) * s
    ww = sw * 0.72
    th = (19.5 if stance == "tall" else (15.8 if stance == "hunched" else 17.6)) * s
    hr = 8.0 * s

    hip_y = y + 5.5 * s + hover
    sh_y = hip_y - th + breath
    cx = x + sway * 0.45

    # Soft contrast aura for readability
    gl = get_glow_surf(max(12, int(round(32 * s))), 228, 34 if not activated else 18)
    screen.blit(gl, (int(cx - gl.get_width() * 0.5), int(sh_y + th * 0.4 - gl.get_height() * 0.5)))

    # Grounded boots or spectral trailing hem
    if stance != "hover":
        for side in (-1, 1):
            bx = cx + side * 4.8 * s
            by = y + 17.6 * s
            _draw_arm(screen, (cx + side * 4.2 * s, hip_y), (bx, by), 3.3 * s, max(20, coat - 28))
            draw_aa_ellipse(screen, ink, bx, by + 0.8 * s, 4.0 * s, 2.5 * s)
            draw_aa_ellipse(screen, _c(min(176, coat + 12)), bx, by + 0.2 * s, 2.4 * s, 1.3 * s)

    # Full flowing draped cloak / lower robe hem with soft folds
    hem_y = y + (16.8 * s if stance != "hover" else 19.2 * s + hover)
    skirt_raw = [
        (cx - sw * 1.02, sh_y + 2.2 * s),
        (cx + sw * 1.02, sh_y + 2.2 * s),
        (cx + sw * 1.32 + sway * 0.55, hem_y - 2.2 * s),
        (cx + sw * 0.84 + sway * 0.45, hem_y + 0.9 * s),
        (cx, hem_y + (2.6 * s if stance == "hover" else 1.4 * s)),
        (cx - sw * 0.84 - sway * 0.45, hem_y + 0.9 * s),
        (cx - sw * 1.32 - sway * 0.55, hem_y - 2.2 * s),
    ]
    skirt_s = _smooth_pts(skirt_raw, 0.24, closed=True)
    draw_aa_poly(screen, ink, skirt_s)
    inner_skirt = _smooth_pts([
        (cx - sw * 0.88, sh_y + 3.4 * s),
        (cx + sw * 0.88, sh_y + 3.4 * s),
        (cx + sw * 1.14 + sway * 0.45, hem_y - 2.8 * s),
        (cx + sw * 0.62 + sway * 0.35, hem_y - 0.6 * s),
        (cx, hem_y + (0.8 * s if stance == "hover" else -0.2 * s)),
        (cx - sw * 0.62 - sway * 0.35, hem_y - 0.6 * s),
        (cx - sw * 1.14 - sway * 0.45, hem_y - 2.8 * s),
    ], 0.24, closed=True)
    draw_aa_poly(screen, _c(max(18, coat - 16)), inner_skirt)
    for fside in (-0.52, 0.52):
        fold_pts = [
            (cx + sw * fside * 0.62, sh_y + 6.0 * s),
            (cx + sw * fside * 0.88 + sway * 0.22, (sh_y + hem_y) * 0.54),
            (cx + sw * fside * 1.04 + sway * 0.36, hem_y - 2.0 * s),
        ]
        pygame.draw.aalines(screen, _c(min(220, coat + 16)), False, fold_pts)
    pygame.draw.aalines(screen, ink, True, skirt_s)

    # Torso jacket / vestment
    torso = [
        (cx - sw, sh_y),
        (cx + sw, sh_y),
        (cx + ww, hip_y),
        (cx - ww, hip_y),
    ]
    draw_aa_poly(screen, ink, [(cx - sw - 1.4 * s, sh_y - 1 * s), (cx + sw + 1.4 * s, sh_y - 1 * s), (cx + ww + 1.4 * s, hip_y + 1 * s), (cx - ww - 1.4 * s, hip_y + 1 * s)])
    draw_aa_poly(screen, _c(coat), torso)
    pygame.draw.line(screen, _c(min(248, coat + 44)), (int(cx - sw * 0.78), int(sh_y + 1.4 * s)), (int(cx + sw * 0.65), int(sh_y + 1.4 * s)), max(1, int(round(1.5 * s))))
    # Center stole / apron seam + belt
    pygame.draw.line(screen, _c(acc), (int(cx), int(sh_y + 2 * s)), (int(cx), int(hem_y - 2 * s)), max(1, int(round(1.4 * s))))
    pygame.draw.line(screen, ink, (int(cx - ww), int(hip_y - 1.8 * s)), (int(cx + ww), int(hip_y - 1.8 * s)), max(2, int(round(2.4 * s))))
    pygame.draw.rect(screen, _c(acc), (int(cx - 2 * s), int(hip_y - 3.2 * s), max(3, int(round(4 * s))), max(2, int(round(2.6 * s)))), border_radius=1)

    # Shoulders & collar
    for side in (-1, 1):
        draw_aa_circle(screen, ink, cx + side * sw, sh_y + 1.6 * s, 4.2 * s)
        draw_aa_circle(screen, _c(min(240, coat + 16)), cx + side * sw, sh_y + 1.6 * s, 3.0 * s)

    hx = cx + (1.6 * s if stance == "hunched" else 0.0)
    hy = sh_y - hr * 1.02 - (0.6 * s if stance == "hunched" else 2.2 * s)
    pygame.draw.rect(screen, ink, (int(cx - 3 * s), int(sh_y - 4 * s), max(4, int(round(6 * s))), max(4, int(round(5 * s)))))
    draw_aa_ellipse(screen, _c(max(24, coat - 22)), cx, sh_y - 0.5 * s, sw * 0.58, 2.8 * s)

    # Articulated arms + hands
    l_hand = (cx - sw - 2.2 * s, hip_y - 1.2 * s + breath * 0.6)
    r_hand = (cx + sw + 2.6 * s, hip_y - 2.6 * s - breath * 0.6)
    _draw_arm(screen, (cx - sw, sh_y + 2 * s), (cx - sw - 2.6 * s, sh_y + th * 0.52), 2.9 * s, max(20, coat - 8))
    _draw_arm(screen, (cx - sw - 2.6 * s, sh_y + th * 0.52), l_hand, 2.5 * s, max(20, coat - 8))
    _draw_arm(screen, (cx + sw, sh_y + 2 * s), (cx + sw + 2.8 * s, sh_y + th * 0.48), 2.9 * s, max(20, coat - 8))
    _draw_arm(screen, (cx + sw + 2.8 * s, sh_y + th * 0.48), r_hand, 2.5 * s, max(20, coat - 8))
    for hp in (l_hand, r_hand):
        draw_aa_circle(screen, ink, hp[0], hp[1], 2.9 * s)
        draw_aa_circle(screen, _c(body), hp[0], hp[1], 1.9 * s)

    # Head disc
    head_spr = get_disc_sprite(max(5, int(round(hr))), body, outline_lum=12, hi_lum=248)
    screen.blit(head_spr, (int(round(hx - head_spr.get_width() * 0.5)), int(round(hy - head_spr.get_height() * 0.5))))

    # Headgear
    hat = prof["hat"]
    if hat in ("deep_hood", "sharp_cowl", "rag_hood", "bishop_hood", "horned_hood", "oracle_halo"):
        peak = 1.85 if hat in ("sharp_cowl", "bishop_hood") else 1.48
        draw_aa_poly(screen, ink, [
            (hx - hr * 1.32, hy + hr * 0.65),
            (hx - hr * 1.18, hy - hr * 0.72),
            (hx, hy - hr * peak),
            (hx + hr * 1.18, hy - hr * 0.72),
            (hx + hr * 1.32, hy + hr * 0.65),
            (hx + hr * 0.80, hy - hr * 0.55),
            (hx, hy - hr * 0.95),
            (hx - hr * 0.80, hy - hr * 0.55),
        ])
        draw_aa_poly(screen, _c(min(238, coat + 22)), [
            (hx - hr * 1.08, hy + hr * 0.42),
            (hx - hr * 0.96, hy - hr * 0.66),
            (hx, hy - hr * (peak - 0.18)),
            (hx + hr * 0.96, hy - hr * 0.66),
            (hx + hr * 1.08, hy + hr * 0.42),
            (hx + hr * 0.78, hy - hr * 0.52),
            (hx, hy - hr * 0.90),
            (hx - hr * 0.78, hy - hr * 0.52),
        ])
        if hat == "horned_hood":
            for side in (-1, 1):
                draw_aa_poly(screen, (226, 226, 226), [(hx + side * hr * 0.6, hy - hr * 0.7), (hx + side * hr * 1.42, hy - hr * 1.65), (hx + side * hr * 0.95, hy - hr * 0.35)])
        elif hat == "oracle_halo":
            draw_aa_ring(screen, (244, 244, 244), hx, hy - hr * 0.2, max(6, int(round(13.5 * s))), 1)
            for ri in range(4):
                a = age * 0.7 + ri * (math.pi * 0.5)
                draw_aa_circle(screen, (254, 254, 254), hx + math.cos(a) * 13.5 * s, hy - hr * 0.2 + math.sin(a) * 13.5 * s, 1.4 * s)
    elif hat == "bowler":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.52, hr * 1.45, hr * 0.32)
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.98, hr * 0.96, hr * 0.62)
        draw_aa_ellipse(screen, (112, 112, 112), hx, hy - hr * 1.0, hr * 0.72, hr * 0.44)
    elif hat in ("tophat", "tall_hat"):
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.5, hr * 1.5, hr * 0.30)
        rc = pygame.Rect(int(hx - hr * 0.82), int(hy - hr * 2.0), max(6, int(round(hr * 1.64))), max(6, int(round(hr * 1.48))))
        pygame.draw.rect(screen, ink, rc, border_radius=2)
        pygame.draw.rect(screen, (74, 74, 74), rc.inflate(-3, -3), border_radius=1)
        pygame.draw.line(screen, _c(acc), (rc.left + 2, rc.bottom - 3), (rc.right - 2, rc.bottom - 3), 1)
    elif hat in ("flat_cap", "goggles_cap"):
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.62, hr * 1.25, hr * 0.48)
        draw_aa_ellipse(screen, (96, 96, 96), hx, hy - hr * 0.68, hr * 0.95, hr * 0.32)
    elif hat == "coil_helm":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.55, hr * 1.15, hr * 0.58)
        pygame.draw.line(screen, (248, 248, 248), (int(hx), int(hy - hr * 1.0)), (int(hx), int(hy - hr * 1.85)), max(1, int(round(1.8 * s))))
        draw_aa_circle(screen, (254, 254, 254), hx, hy - hr * 1.9, 2.2 * s)
    elif hat == "plague_mask":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.55, hr * 1.45, hr * 0.30)
        draw_aa_poly(screen, (238, 238, 238), [(hx - hr * 0.28, hy + hr * 0.1), (hx + hr * 0.95, hy + hr * 0.72), (hx + hr * 0.15, hy + hr * 0.55)])
    elif hat == "twin_crown":
        draw_aa_poly(screen, (244, 244, 244), [(hx - hr * 0.9, hy - hr * 0.6), (hx - hr * 0.5, hy - hr * 1.5), (hx, hy - hr * 0.8), (hx + hr * 0.5, hy - hr * 1.5), (hx + hr * 0.9, hy - hr * 0.6)])

    # Face + blink
    face = prof["face"]
    blink = math.sin(age * 0.47 + x * 0.1) > 0.985
    er = (0.7 if blink else 1.65) * s
    sep = hr * 0.35
    ec = (252, 252, 252) if (face in ("glow", "third_eye") or body < 90) else (16, 16, 16)
    if face == "blindfold":
        pygame.draw.rect(screen, ink, (int(hx - hr * 0.9), int(hy - hr * 0.22), max(6, int(round(hr * 1.8))), max(3, int(round(hr * 0.46)))), border_radius=1)
    elif face == "visor":
        pygame.draw.rect(screen, ink, (int(hx - hr * 0.75), int(hy - hr * 0.2), max(6, int(round(hr * 1.5))), max(3, int(round(hr * 0.4)))), border_radius=1)
        pygame.draw.line(screen, (252, 252, 252), (int(hx - hr * 0.5), int(hy)), (int(hx + hr * 0.5), int(hy)), 1)
    elif face == "x_eyes":
        for side in (-1, 1):
            ex = hx + side * sep
            pygame.draw.line(screen, ink, (int(ex - 1.6 * s), int(hy - 1.6 * s)), (int(ex + 1.6 * s), int(hy + 1.6 * s)), 1)
            pygame.draw.line(screen, ink, (int(ex + 1.6 * s), int(hy - 1.6 * s)), (int(ex - 1.6 * s), int(hy + 1.6 * s)), 1)
    elif face == "goggles":
        draw_aa_ring(screen, (248, 248, 248), hx - sep, hy, max(2, int(round(2.5 * s))), 1)
        draw_aa_ring(screen, (248, 248, 248), hx + sep, hy, max(2, int(round(2.5 * s))), 1)
    else:
        draw_aa_circle(screen, ec, hx - sep, hy, er)
        draw_aa_circle(screen, ec, hx + sep, hy, er)
        if face == "third_eye":
            draw_aa_circle(screen, (255, 255, 255), hx, hy - hr * 0.42, 1.3 * s)
        elif face == "monocle":
            draw_aa_ring(screen, (248, 248, 248), hx + sep, hy, max(2, int(round(2.8 * s))), 1)

    # Signature handheld prop
    prop = prof["prop"]
    rx, ry = r_hand
    if prop == "lantern_staff":
        _draw_arm(screen, (rx, y + 17 * s), (rx, sh_y - 12 * s), 2.0 * s, 210)
        lx, ly = rx + 5.0 * s, sh_y - 6.0 * s
        pygame.draw.line(screen, (216, 216, 216), (int(rx), int(sh_y - 12 * s)), (int(lx), int(ly - 3 * s)), 1)
        pygame.draw.rect(screen, ink, (int(lx - 3 * s), int(ly - 3 * s), max(4, int(round(6 * s))), max(5, int(round(7 * s)))), border_radius=1)
        draw_aa_circle(screen, (254, 254, 254), lx, ly + 0.5 * s, 2.0 * s)
    elif prop == "shadow_blade":
        draw_aa_poly(screen, ink, [(rx, ry), (rx + 9 * s, ry - 9 * s), (rx + 4 * s, ry + 2 * s)])
        draw_aa_poly(screen, (212, 212, 212), [(rx + 1 * s, ry), (rx + 7.5 * s, ry - 7.5 * s), (rx + 3.5 * s, ry + 1 * s)])
    elif prop == "astrolabe":
        draw_aa_ring(screen, (246, 246, 246), rx + 2 * s, ry - 3 * s, max(3, int(round(4.6 * s))), 1)
        draw_aa_circle(screen, (254, 254, 254), rx + 2 * s, ry - 3 * s, 1.8 * s)
    elif prop in ("coin_cup", "coin_bag"):
        draw_aa_circle(screen, ink, rx + 2 * s, ry + 1 * s, 4.2 * s)
        draw_aa_circle(screen, (238, 238, 238), rx + 2 * s, ry + 1 * s, 2.6 * s)
    elif prop in ("dark_chalice", "blood_vial"):
        draw_aa_poly(screen, ink, [(rx - 2 * s, ry - 4 * s), (rx + 5 * s, ry - 4 * s), (rx + 2 * s, ry + 2 * s)])
        draw_aa_circle(screen, (236, 236, 236), rx + 1.5 * s, ry - 3.5 * s, 1.8 * s)
    elif prop == "key_ring":
        draw_aa_ring(screen, (246, 246, 246), rx + 2 * s, ry + 2 * s, max(3, int(round(3.6 * s))), 1)
        pygame.draw.line(screen, (246, 246, 246), (int(rx + 2 * s), int(ry + 5.5 * s)), (int(rx + 2 * s), int(ry + 10 * s)), 1)
    elif prop == "fuse_bomb":
        draw_aa_circle(screen, ink, rx + 2 * s, ry + 1 * s, 4.8 * s)
        draw_aa_circle(screen, (72, 72, 72), rx + 2 * s, ry + 1 * s, 3.2 * s)
        draw_aa_circle(screen, (254, 254, 254), rx + 4.5 * s, ry - 4.0 * s, (1.4 + 0.5 * math.sin(age * 9.0)) * s)
    elif prop in ("spore_jar", "tesla_cell"):
        rc = pygame.Rect(int(rx - 1 * s), int(ry - 4 * s), max(4, int(round(6 * s))), max(6, int(round(8 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, (236, 236, 236) if prop == "tesla_cell" else (164, 164, 164), rc, border_radius=1)
    elif prop in ("relic_box", "ledger"):
        rc = pygame.Rect(int(rx - 1 * s), int(ry - 4 * s), max(5, int(round(7 * s))), max(5, int(round(7.5 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=1)
        pygame.draw.rect(screen, (222, 222, 222), rc, border_radius=1)
    elif prop == "scales":
        pygame.draw.line(screen, (240, 240, 240), (int(rx - 3 * s), int(ry - 4 * s)), (int(rx + 7 * s), int(ry - 4 * s)), 1)
        draw_aa_circle(screen, (232, 232, 232), rx - 3 * s, ry, 2.0 * s)
        draw_aa_circle(screen, (232, 232, 232), rx + 7 * s, ry, 2.0 * s)
    elif prop == "twin_lantern":
        for hp in (l_hand, r_hand):
            draw_aa_circle(screen, (252, 252, 252), hp[0], hp[1] + 2 * s, 2.4 * s)


def _draw_station_with_keeper(screen, station, x, y, s, age, activated, coat, acc):
    """Draw interactive sanctuary/arcade/monolith station with a crisp noir silhouette and keeper figure."""
    ink = (10, 10, 10)
    pulse = 0.5 + 0.5 * math.sin(age * 2.2)

    if station == "monolith":
        gl = get_glow_surf(max(14, int(round((34 + 4 * pulse) * s))), 242, 76 if activated else 44)
        screen.blit(gl, (int(x - gl.get_width() * 0.5), int(y - 6 * s - gl.get_height() * 0.5)))
        poly = [
            (x - 13 * s, y + 18 * s),
            (x - 11 * s, y - 16 * s),
            (x, y - 26 * s),
            (x + 11 * s, y - 16 * s),
            (x + 13 * s, y + 18 * s),
        ]
        draw_aa_poly(screen, ink, poly)
        draw_aa_poly(screen, _c(coat), [(x - 10.5 * s, y + 16 * s), (x - 8.8 * s, y - 14.5 * s), (x, y - 22.5 * s), (x + 8.8 * s, y - 14.5 * s), (x + 10.5 * s, y + 16 * s)])
        # Carved hooded sentinel relief inside monolith
        draw_aa_circle(screen, _c(acc if activated else 172), x, y - 9 * s, 4.0 * s)
        draw_aa_circle(screen, (252, 252, 252), x - 1.4 * s, y - 9 * s, 1.0 * s)
        draw_aa_circle(screen, (252, 252, 252), x + 1.4 * s, y - 9 * s, 1.0 * s)
        pygame.draw.line(screen, _c(acc if activated else 192), (int(x), int(y - 4 * s)), (int(x), int(y + 11 * s)), max(1, int(round(1.8 * s))))
        pygame.draw.line(screen, _c(acc if activated else 192), (int(x - 4.5 * s), int(y + 2 * s)), (int(x + 4.5 * s), int(y + 2 * s)), max(1, int(round(1.5 * s))))
        return

    # Base architectural cabinet / booth / pedestal
    w = (26 if station in ("confessional", "crane", "terminal") else 22) * s
    h = (32 if station in ("confessional", "slot", "fortune", "crane") else 26) * s
    rc = pygame.Rect(int(x - w * 0.5), int(y + 17 * s - h), max(10, int(round(w))), max(12, int(round(h))))
    pygame.draw.rect(screen, ink, rc.inflate(4, 4), border_radius=4)
    pygame.draw.rect(screen, _c(coat), rc, border_radius=3)
    pygame.draw.line(screen, _c(min(248, coat + 46)), (rc.left + 3, rc.top + 2), (rc.right - 3, rc.top + 2), 1)

    if station == "fortune":
        # Hooded automaton seer behind glass window + glowing orb
        win = pygame.Rect(rc.left + 3, rc.top + 4, max(6, rc.w - 6), max(8, int(rc.h * 0.56)))
        pygame.draw.rect(screen, (18, 18, 18), win, border_radius=2)
        draw_aa_circle(screen, (216, 216, 216), win.centerx, win.top + win.h * 0.36, 3.6 * s)
        draw_aa_poly(screen, (132, 132, 132), [(win.centerx - 5 * s, win.bottom - 1), (win.centerx + 5 * s, win.bottom - 1), (win.centerx + 3.5 * s, win.top + win.h * 0.58), (win.centerx - 3.5 * s, win.top + win.h * 0.58)])
        draw_aa_circle(screen, (254, 254, 254), win.centerx, win.bottom - 3.5 * s, (2.2 + pulse * 1.1) * s)
    elif station == "confessional":
        # Peaked cathedral roof + hooded priest silhouette behind lattice
        draw_aa_poly(screen, ink, [(rc.left - 3 * s, rc.top + 2), (rc.centerx, rc.top - 10 * s), (rc.right + 3 * s, rc.top + 2)])
        pygame.draw.line(screen, (248, 248, 248), (rc.centerx, int(rc.top - 8 * s)), (rc.centerx, int(rc.top - 1 * s)), max(1, int(round(1.6 * s))))
        pygame.draw.line(screen, (248, 248, 248), (int(rc.centerx - 3 * s), int(rc.top - 5 * s)), (int(rc.centerx + 3 * s), int(rc.top - 5 * s)), 1)
        win = pygame.Rect(rc.centerx - int(5 * s), rc.top + int(5 * s), max(6, int(10 * s)), max(8, int(12 * s)))
        pygame.draw.rect(screen, (16, 16, 16), win, border_radius=2)
        draw_aa_circle(screen, (248, 248, 248), win.centerx - 1.6 * s, win.centery - 1 * s, 1.1 * s)
        draw_aa_circle(screen, (248, 248, 248), win.centerx + 1.6 * s, win.centery - 1 * s, 1.1 * s)
    elif station == "slot":
        win = pygame.Rect(rc.left + 3, rc.top + 6, max(6, rc.w - 6), max(6, int(rc.h * 0.34)))
        pygame.draw.rect(screen, (20, 20, 20), win, border_radius=2)
        for i in range(3):
            rx = win.left + int((i + 0.5) * win.w / 3)
            draw_aa_circle(screen, (240, 240, 240), rx, win.centery, 2.0 * s)
        # Side lever arm
        pygame.draw.line(screen, (226, 226, 226), (rc.right + 1, rc.centery), (int(rc.right + 5 * s), int(rc.top + 6 * s)), max(1, int(round(1.8 * s))))
        draw_aa_circle(screen, (250, 250, 250), rc.right + 5 * s, rc.top + 5 * s, 2.2 * s)
    elif station == "blood_altar":
        pygame.draw.line(screen, (248, 248, 248), (rc.centerx, rc.top + 4), (rc.centerx, rc.bottom - 6), max(2, int(round(2.4 * s))))
        pygame.draw.line(screen, (248, 248, 248), (int(rc.centerx - 5 * s), rc.top + int(rc.h * 0.4)), (int(rc.centerx + 5 * s), rc.top + int(rc.h * 0.4)), max(2, int(round(2.4 * s))))
        draw_aa_circle(screen, (242, 242, 242), rc.centerx, rc.top - 4 * s, 3.6 * s)
    elif station == "crane":
        win = pygame.Rect(rc.left + 3, rc.top + 4, max(6, rc.w - 6), max(8, int(rc.h * 0.56)))
        pygame.draw.rect(screen, (22, 22, 22), win, border_radius=2)
        cx_c = win.centerx + math.sin(age * 1.4) * 4.0 * s
        pygame.draw.line(screen, (238, 238, 238), (int(cx_c), win.top + 1), (int(cx_c), int(win.top + win.h * 0.52)), 1)
        draw_aa_circle(screen, (248, 248, 248), cx_c, win.top + win.h * 0.56, 2.0 * s)
        draw_aa_circle(screen, (206, 206, 206), win.centerx - 3 * s, win.bottom - 3 * s, 2.2 * s)
        draw_aa_circle(screen, (232, 232, 232), win.centerx + 3 * s, win.bottom - 3 * s, 2.2 * s)
    elif station == "restock":
        draw_aa_ring(screen, (248, 248, 248), rc.centerx, rc.top + int(rc.h * 0.42), max(4, int(round(5.4 * s))), max(1, int(round(1.6 * s))))
        pygame.draw.rect(screen, (20, 20, 20), (rc.left + 4, rc.bottom - int(7 * s), max(4, rc.w - 8), max(3, int(4 * s))), border_radius=1)
    elif station == "donation":
        pygame.draw.rect(screen, (18, 18, 18), (rc.centerx - int(5 * s), rc.top + int(4 * s), max(6, int(10 * s)), max(2, int(2.6 * s))))
        draw_aa_circle(screen, (246, 246, 246), rc.centerx, rc.centery + 2 * s, 3.6 * s)
        draw_aa_circle(screen, (24, 24, 24), rc.centerx, rc.centery + 2 * s, 1.5 * s)
    elif station == "terminal":
        # CRT monitor screen matching draw_computer_screen_fx bounds
        scr = pygame.Rect(int(x - 12 * s), int(y - 16 * s), max(8, int(round(24 * s))), max(6, int(round(13 * s))))
        pygame.draw.rect(screen, ink, scr.inflate(4, 4), border_radius=2)
        pygame.draw.rect(screen, (18, 18, 18), scr, border_radius=1)
        pygame.draw.line(screen, (218, 218, 218), (scr.left + 3, scr.top + 3), (scr.right - 3, scr.top + 3), 1)


def draw_humanoid_npc(screen, key: str, x: float, y: float, scale: float = 1.0, age: float = 0.0, activated: bool = False):
    """Unified high-detail noir renderer for all 21 DARKVAULT NPCs and shopkeeper variants."""
    prof = NPC_VISUAL_PROFILES.get(key, NPC_VISUAL_PROFILES["pale_wanderer"])
    s = float(scale)
    if prof["kind"] == "humanoid":
        _draw_npc_figure(screen, x, y, s, age, prof, activated=activated)
    else:
        _draw_station_with_keeper(screen, prof["station"], x, y, s, age, activated, prof["coat"], prof["acc"])

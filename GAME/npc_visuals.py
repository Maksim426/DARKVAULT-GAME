"""
DARKVAULT («Подземелье Тьмы») — процедурные человекоподобные спрайты
для всех 21 НПС (странники, нищие, торговцы, хранители и операторы станций).

Каждый НПС имеет узнаваемый нуарный силуэт: многослойный плащ/одеяние,
аксессуары за спиной и на плечах, сочленённые конечности (бедро-колено-стопа),
выразительную голову с анимацией дыхания/моргания/кивка и анимированный предмет.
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
    "pale_wanderer":     dict(kind="humanoid", coat=176, body=224, acc=248, hat="deep_hood",    face="glow",       prop="lantern_staff", stance="tall"),
    "silent_shadow":     dict(kind="humanoid", coat=36,  body=24,  acc=168, hat="sharp_cowl",   face="glow",       prop="shadow_blade",  stance="hover"),
    "ancient_oracle":    dict(kind="humanoid", coat=126, body=210, acc=244, hat="oracle_halo",  face="third_eye",  prop="astrolabe",     stance="hover"),
    "coin_beggar":       dict(kind="humanoid", coat=112, body=198, acc=236, hat="flat_cap",     face="eyes",       prop="coin_cup",      stance="hunched"),
    "devil_beggar":      dict(kind="humanoid", coat=42,  body=58,  acc=220, hat="horned_hood",  face="glow",       prop="dark_chalice",  stance="tall"),
    "key_master":        dict(kind="humanoid", coat=136, body=204, acc=246, hat="tall_hat",     face="monocle",    prop="key_ring",      stance="normal"),
    "bomb_bum":          dict(kind="humanoid", coat=78,  body=174, acc=232, hat="goggles_cap",  face="goggles",    prop="fuse_bomb",     stance="broad"),
    "rotten_beggar":     dict(kind="humanoid", coat=68,  body=142, acc=194, hat="rag_hood",     face="hollow",     prop="spore_jar",     stance="hunched"),
    "battery_bum":       dict(kind="humanoid", coat=102, body=188, acc=252, hat="coil_helm",    face="visor",      prop="tesla_cell",    stance="normal"),
    "relic_beggar":      dict(kind="humanoid", coat=152, body=216, acc=248, hat="bishop_hood",  face="calm",       prop="relic_box",     stance="tall"),
    "blood_bank_keeper": dict(kind="humanoid", coat=92,  body=214, acc=238, hat="plague_mask",  face="respirator", prop="blood_vial",    stance="normal"),
    "shopkeeper":        dict(kind="humanoid", coat=124, body=206, acc=242, hat="bowler",       face="monocle",    prop="ledger",        stance="broad"),
    "keeper_classic":    dict(kind="humanoid", coat=124, body=206, acc=242, hat="bowler",       face="monocle",    prop="ledger",        stance="broad"),
    "keeper_greedy":     dict(kind="humanoid", coat=94,  body=196, acc=248, hat="tophat",       face="x_eyes",     prop="coin_bag",      stance="broad"),
    "keeper_silent":     dict(kind="humanoid", coat=48,  body=178, acc=212, hat="deep_hood",    face="blindfold",  prop="scales",        stance="tall"),
    "keeper_twin":       dict(kind="humanoid", coat=146, body=222, acc=244, hat="twin_crown",   face="glow",       prop="twin_lantern",  stance="normal"),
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


def _draw_npc_back_acc(screen, key, cx, sh_y, hip_y, sw, s, age, coat, acc):
    ink = (10, 10, 10)
    if key == "pale_wanderer":
        # Traveler backpack + rolled parchment scroll tucked on top
        pack = pygame.Rect(int(cx - sw * 1.16), int(sh_y + 2.0 * s), max(6, int(round(sw * 0.72))), max(8, int(round(12.5 * s))))
        pygame.draw.rect(screen, ink, pack.inflate(3, 3), border_radius=3)
        pygame.draw.rect(screen, _c(max(30, coat - 36)), pack, border_radius=2)
        pygame.draw.line(screen, _c(acc), (pack.left + 2, pack.top + 3), (pack.right - 2, pack.top + 3), max(1, int(round(1.3 * s))))
        # Rolled scroll above pack
        draw_aa_ellipse(screen, ink, cx - sw * 0.85, sh_y + 0.8 * s, 5.2 * s, 2.5 * s)
        draw_aa_ellipse(screen, (236, 236, 236), cx - sw * 0.85, sh_y + 0.8 * s, 4.0 * s, 1.5 * s)
    elif key == "ancient_oracle":
        # Counter-rotating celestial astrolabe rings behind shoulders
        oy = sh_y + 2.0 * s
        r_outer = max(8, int(round(17.5 * s)))
        r_inner = max(5, int(round(12.8 * s)))
        draw_aa_ring(screen, _c(acc), cx, oy, r_outer, max(1, int(round(1.3 * s))))
        draw_aa_ring(screen, _c(max(120, acc - 64)), cx, oy, r_inner, 1)
        for ri in range(6):
            ang = age * 0.55 + ri * (math.pi / 3.0)
            px = cx + math.cos(ang) * r_outer
            py = oy + math.sin(ang) * r_outer
            draw_aa_circle(screen, (248, 248, 248), px, py, 1.5 * s)
            if ri % 2 == 0:
                ang2 = -age * 0.8 + ri * (math.pi / 3.0)
                draw_aa_circle(screen, _c(acc), cx + math.cos(ang2) * r_inner, oy + math.sin(ang2) * r_inner, 1.2 * s)
    elif key == "silent_shadow":
        # Floating angular shadow glyphs & tattered wisp wings
        for side in (-1, 1):
            wing = [
                (cx + side * sw * 0.6, sh_y + 2 * s),
                (cx + side * (sw + 10.0 * s), sh_y - 3.5 * s + math.sin(age * 2.1 + side) * 2.2 * s),
                (cx + side * (sw + 6.5 * s), hip_y - 2 * s),
            ]
            draw_aa_poly(screen, ink, wing)
            pygame.draw.aalines(screen, _c(acc), True, wing)
        for ti in range(3):
            ta = age * 1.15 + ti * (2.0 * math.pi / 3.0)
            tx = cx + math.cos(ta) * (sw + 7.5 * s)
            ty = sh_y + 3.0 * s + math.sin(ta * 2.0) * 5.0 * s
            draw_aa_poly(screen, (226, 226, 226), [(tx, ty - 2.4 * s), (tx + 2.2 * s, ty + 1.8 * s), (tx - 2.2 * s, ty + 1.8 * s)])
    elif key == "devil_beggar":
        # Tattered scalloped demonic shoulder mantle + rising ember motes
        for side in (-1, 1):
            pts = [
                (cx + side * sw * 0.5, sh_y + 1 * s),
                (cx + side * (sw + 8.5 * s), sh_y - 2.5 * s),
                (cx + side * (sw + 5.0 * s), sh_y + 7.0 * s),
                (cx + side * (sw + 2.0 * s), hip_y + 2.0 * s),
            ]
            draw_aa_poly(screen, ink, pts)
            pygame.draw.line(screen, _c(acc), pts[0], pts[1], max(1, int(round(1.2 * s))))
        for ei in range(2):
            ep = (age * 1.4 + ei * 2.6) % 3.0
            ex = cx + math.sin(age * 1.8 + ei * 3.1) * (sw + 4.0 * s)
            ey = hip_y - ep * 8.0 * s
            draw_aa_circle(screen, (236, 236, 236), ex, ey, max(0.8, (1.6 - ep * 0.35)) * s)
    elif key == "battery_bum":
        # Twin copper-silver Tesla coils on shoulders + crackling arc
        tops = []
        for side in (-1, 1):
            tx = cx + side * (sw + 2.0 * s)
            by = sh_y + 3.5 * s
            ty = sh_y - 8.5 * s
            pygame.draw.line(screen, ink, (int(tx), int(by)), (int(tx), int(ty)), max(3, int(round(3.6 * s))))
            pygame.draw.line(screen, (196, 196, 196), (int(tx), int(by)), (int(tx), int(ty)), max(2, int(round(2.0 * s))))
            for ring_i in range(3):
                ry_r = by - (ring_i + 1) * 3.0 * s
                pygame.draw.line(screen, (248, 248, 248), (int(tx - 2.2 * s), int(ry_r)), (int(tx + 2.2 * s), int(ry_r)), 1)
            draw_aa_circle(screen, (254, 254, 254), tx, ty, 2.2 * s)
            tops.append((tx, ty))
        if math.sin(age * 11.0) > -0.15:
            mid_x = cx + math.sin(age * 17.0) * 3.0 * s
            mid_y = sh_y - 10.5 * s + math.cos(age * 19.0) * 2.0 * s
            pygame.draw.aalines(screen, (254, 254, 254), False, [tops[0], (mid_x, mid_y), tops[1]])
    elif key == "keeper_twin":
        # Twin arched sanctuary crest behind shoulders
        for side in (-1, 1):
            ax = cx + side * (sw + 4.5 * s)
            draw_aa_poly(screen, ink, [(cx + side * sw * 0.4, sh_y + 1 * s), (ax, sh_y - 7.5 * s), (cx + side * sw * 0.9, sh_y + 5 * s)])
            draw_aa_circle(screen, (244, 244, 244), ax, sh_y - 7.5 * s, 1.8 * s)


def _draw_npc_figure(screen, key, x, y, s, age, prof, activated=False, near_player=False, emotion="neutral"):
    ink = (10, 10, 10)
    coat = prof["coat"]
    body = prof["body"]
    acc = prof["acc"]
    stance = prof["stance"]
    emo = str(emotion or "neutral").lower()

    hover = math.sin(age * 1.4) * 2.4 * s if stance == "hover" else 0.0
    breath = math.sin(age * 1.65) * 0.95 * s
    sway = math.sin(age * 0.95) * 0.95 * s
    nod = math.sin(age * 2.8) * 0.85 * s if (near_player or emo in ("happy", "alert")) else 0.0

    sw = (13.4 if stance == "broad" else (10.6 if stance == "hunched" else 11.8)) * s
    ww = sw * 0.72
    th = (19.5 if stance == "tall" else (15.8 if stance == "hunched" else 17.6)) * s
    hr = 8.0 * s

    hip_y = y + 5.5 * s + hover
    sh_y = hip_y - th + breath
    cx = x + sway * 0.45

    # Proximity interaction halo on ground when player is nearby
    if near_player:
        ring_r = max(10, int(round((22.0 + 1.8 * math.sin(age * 3.8)) * s)))
        draw_aa_ring(screen, (242, 242, 242), x, y + 17.0 * s, ring_r, 1)

    # Soft contrast aura for readability (fixed cache keys -> zero per-frame smoothscale)
    gl = get_glow_surf(max(12, int(round(34 * s))), 228, 34 if not activated else 18)
    screen.blit(gl, (int(cx - gl.get_width() * 0.5), int(sh_y + th * 0.4 - gl.get_height() * 0.5)))

    # Back accessories behind torso/cloak
    _draw_npc_back_acc(screen, key, cx, sh_y, hip_y, sw, s, age, coat, acc)

    # Articulated 2-segment legs (hip -> knee -> boot) or spectral tendrils for hover stance
    if stance != "hover":
        wshift = math.sin(age * 1.1) * 0.65 * s
        for side in (-1, 1):
            hip_pt = (cx + side * 4.2 * s, hip_y)
            knee_pt = (cx + side * 4.6 * s + wshift * 0.45, hip_y + 6.4 * s)
            foot_pt = (cx + side * 5.0 * s + wshift * side * 0.25, y + 17.6 * s)
            _draw_arm(screen, hip_pt, knee_pt, 3.4 * s, max(20, coat - 26))
            _draw_arm(screen, knee_pt, foot_pt, 3.0 * s, max(18, coat - 34))
            draw_aa_ellipse(screen, ink, foot_pt[0], foot_pt[1] + 0.8 * s, 4.1 * s, 2.5 * s)
            draw_aa_ellipse(screen, _c(min(180, coat + 14)), foot_pt[0], foot_pt[1] + 0.2 * s, 2.5 * s, 1.3 * s)
    else:
        for ti in (-1, 0, 1):
            tx0 = cx + ti * 4.2 * s
            tx1 = tx0 + math.sin(age * 2.3 + ti * 1.4) * 3.2 * s
            ty1 = y + 22.5 * s + hover + abs(ti) * 1.2 * s
            pygame.draw.aalines(screen, _c(acc), False, [(tx0, hip_y + 4 * s), ((tx0 + tx1) * 0.5, y + 17 * s + hover), (tx1, ty1)])
            draw_aa_circle(screen, (238, 238, 238), tx1, ty1, 1.1 * s)

    # Full flowing draped cloak / lower robe hem with soft folds
    hem_y = y + (16.8 * s if stance != "hover" else 19.2 * s + hover)
    skirt_raw = [
        (cx - sw * 1.02, sh_y + 2.2 * s),
        (cx + sw * 1.02, sh_y + 2.2 * s),
        (cx + sw * 1.34 + sway * 0.55, hem_y - 2.2 * s),
        (cx + sw * 0.84 + sway * 0.45, hem_y + 0.9 * s),
        (cx, hem_y + (2.8 * s if stance == "hover" else 1.4 * s)),
        (cx - sw * 0.84 - sway * 0.45, hem_y + 0.9 * s),
        (cx - sw * 1.34 - sway * 0.55, hem_y - 2.2 * s),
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

    # Outfit variety on torso (lapels, patches, shoulder scarf, satchel strap, buttons)
    if key in ("shopkeeper", "keeper_classic", "keeper_greedy", "key_master"):
        # Waistcoat lapels & buttons + pocket chain
        pygame.draw.line(screen, (236, 236, 236), (int(cx - 4.0 * s), int(sh_y + 1.5 * s)), (int(cx), int(sh_y + 8.5 * s)), 1)
        pygame.draw.line(screen, (236, 236, 236), (int(cx + 4.0 * s), int(sh_y + 1.5 * s)), (int(cx), int(sh_y + 8.5 * s)), 1)
        for bi in range(3):
            draw_aa_circle(screen, _c(acc), cx, sh_y + (5.2 + bi * 3.4) * s, 1.15 * s)
        pygame.draw.aalines(screen, (236, 236, 236), False, [(cx + 1.0 * s, hip_y - 2.4 * s), (cx + 4.2 * s, hip_y - 0.5 * s), (cx + ww * 0.72, hip_y - 2.6 * s)])
    elif key in ("coin_beggar", "rotten_beggar", "bomb_bum"):
        # Patched quilted coat squares & cross-stitched hem
        patch = pygame.Rect(int(cx - sw * 0.68), int(sh_y + 4.0 * s), max(4, int(round(5.4 * s))), max(4, int(round(4.6 * s))))
        pygame.draw.rect(screen, _c(max(18, coat - 28)), patch, border_radius=1)
        pygame.draw.rect(screen, _c(min(220, coat + 36)), patch, 1, border_radius=1)
        pygame.draw.line(screen, _c(acc), (patch.left + 1, patch.top + 1), (patch.right - 1, patch.bottom - 1), 1)
    elif key in ("blood_bank_keeper", "relic_beggar", "pale_wanderer"):
        # Diagonal leather satchel cross-strap & buckle
        pygame.draw.line(screen, ink, (int(cx - sw * 0.85), int(sh_y + 1.5 * s)), (int(cx + ww * 0.8), int(hip_y - 2.0 * s)), max(2, int(round(2.6 * s))))
        pygame.draw.line(screen, _c(acc), (int(cx - sw * 0.85), int(sh_y + 1.5 * s)), (int(cx + ww * 0.8), int(hip_y - 2.0 * s)), 1)
        draw_aa_circle(screen, (246, 246, 246), cx - 1.0 * s, sh_y + th * 0.44, 1.4 * s)

    # Center stole / apron seam + belt
    pygame.draw.line(screen, _c(acc), (int(cx), int(sh_y + 2 * s)), (int(cx), int(hem_y - 2 * s)), max(1, int(round(1.4 * s))))
    pygame.draw.line(screen, ink, (int(cx - ww), int(hip_y - 1.8 * s)), (int(cx + ww), int(hip_y - 1.8 * s)), max(2, int(round(2.4 * s))))
    pygame.draw.rect(screen, _c(acc), (int(cx - 2 * s), int(hip_y - 3.2 * s), max(3, int(round(4 * s))), max(2, int(round(2.6 * s)))), border_radius=1)

    # Shoulders & draped collar / scarf
    for side in (-1, 1):
        draw_aa_circle(screen, ink, cx + side * sw, sh_y + 1.6 * s, 4.2 * s)
        draw_aa_circle(screen, _c(min(240, coat + 16)), cx + side * sw, sh_y + 1.6 * s, 3.0 * s)

    hx = cx + (1.6 * s if stance == "hunched" else 0.0)
    hy = sh_y - hr * 1.02 - (0.6 * s if stance == "hunched" else 2.2 * s) + nod
    pygame.draw.rect(screen, ink, (int(cx - 3 * s), int(sh_y - 4 * s), max(4, int(round(6 * s))), max(4, int(round(5 * s)))))
    draw_aa_ellipse(screen, _c(max(24, coat - 22)), cx, sh_y - 0.5 * s, sw * 0.62, 3.0 * s)
    if key in ("keeper_silent", "devil_beggar", "pale_wanderer"):
        # Layered traveler scarf tail fluttering subtly
        tail_x = cx - sw * 0.45 + sway * 1.4
        draw_aa_poly(screen, ink, [(cx - 3 * s, sh_y), (cx + 1.5 * s, sh_y + 1 * s), (tail_x - 2 * s, sh_y + 12 * s), (tail_x - 5.5 * s, sh_y + 10 * s)])
        draw_aa_poly(screen, _c(min(230, coat + 28)), [(cx - 2 * s, sh_y + 0.5 * s), (cx + 0.5 * s, sh_y + 1.5 * s), (tail_x - 2.4 * s, sh_y + 10.6 * s), (tail_x - 4.6 * s, sh_y + 9.2 * s)])

    # Articulated arms + hands
    l_hand = (cx - sw - 2.4 * s, hip_y - 1.2 * s + breath * 0.6)
    r_hand = (cx + sw + 2.8 * s, hip_y - 2.6 * s - breath * 0.6)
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
                draw_aa_poly(screen, (226, 226, 226), [(hx + side * hr * 0.6, hy - hr * 0.7), (hx + side * hr * 1.45, hy - hr * 1.7), (hx + side * hr * 0.95, hy - hr * 0.35)])
            draw_aa_circle(screen, (248, 248, 248), hx, hy - hr * 1.05, 1.3 * s)
        elif hat == "bishop_hood":
            pygame.draw.line(screen, (248, 248, 248), (int(hx), int(hy - hr * 1.55)), (int(hx), int(hy - hr * 0.98)), 1)
            pygame.draw.line(screen, (248, 248, 248), (int(hx - 2.0 * s), int(hy - hr * 1.28)), (int(hx + 2.0 * s), int(hy - hr * 1.28)), 1)
        elif hat == "oracle_halo":
            draw_aa_ring(screen, (244, 244, 244), hx, hy - hr * 0.2, max(6, int(round(13.5 * s))), 1)
            for ri in range(4):
                a = age * 0.7 + ri * (math.pi * 0.5)
                draw_aa_circle(screen, (254, 254, 254), hx + math.cos(a) * 13.5 * s, hy - hr * 0.2 + math.sin(a) * 13.5 * s, 1.4 * s)
    elif hat == "bowler":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.52, hr * 1.45, hr * 0.32)
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.98, hr * 0.96, hr * 0.62)
        draw_aa_ellipse(screen, (112, 112, 112), hx, hy - hr * 1.0, hr * 0.72, hr * 0.44)
        pygame.draw.line(screen, (236, 236, 236), (int(hx - hr * 0.76), int(hy - hr * 0.65)), (int(hx + hr * 0.76), int(hy - hr * 0.65)), 1)
    elif hat in ("tophat", "tall_hat"):
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.5, hr * 1.5, hr * 0.30)
        rc = pygame.Rect(int(hx - hr * 0.82), int(hy - hr * 2.0), max(6, int(round(hr * 1.64))), max(6, int(round(hr * 1.48))))
        pygame.draw.rect(screen, ink, rc, border_radius=2)
        pygame.draw.rect(screen, (74, 74, 74), rc.inflate(-3, -3), border_radius=1)
        pygame.draw.line(screen, _c(acc), (rc.left + 2, rc.bottom - 3), (rc.right - 2, rc.bottom - 3), 1)
        if hat == "tall_hat":
            # Keyhole emblem on Key Master's tall hat
            draw_aa_circle(screen, (248, 248, 248), hx, hy - hr * 1.25, 1.6 * s)
    elif hat in ("flat_cap", "goggles_cap"):
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.62, hr * 1.25, hr * 0.48)
        draw_aa_ellipse(screen, (96, 96, 96), hx, hy - hr * 0.68, hr * 0.95, hr * 0.32)
        pygame.draw.line(screen, (206, 206, 206), (int(hx + hr * 0.2), int(hy - hr * 0.48)), (int(hx + hr * 1.22), int(hy - hr * 0.42)), max(1, int(round(1.5 * s))))
    elif hat == "coil_helm":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.55, hr * 1.15, hr * 0.58)
        pygame.draw.line(screen, (248, 248, 248), (int(hx), int(hy - hr * 1.0)), (int(hx), int(hy - hr * 1.85)), max(1, int(round(1.8 * s))))
        draw_aa_circle(screen, (254, 254, 254), hx, hy - hr * 1.9, (2.0 + 0.35 * math.sin(age * 8.0)) * s)
    elif hat == "plague_mask":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.55, hr * 1.48, hr * 0.30)
        beak = [(hx - hr * 0.25, hy + hr * 0.04), (hx + hr * 1.08, hy + hr * 0.72), (hx + hr * 0.14, hy + hr * 0.58)]
        draw_aa_poly(screen, (238, 238, 238), beak)
        pygame.draw.aalines(screen, ink, True, beak)
        draw_aa_circle(screen, (36, 36, 36), hx + hr * 0.42, hy + hr * 0.34, 0.9 * s)
    elif hat == "twin_crown":
        draw_aa_poly(screen, (244, 244, 244), [(hx - hr * 0.9, hy - hr * 0.6), (hx - hr * 0.5, hy - hr * 1.5), (hx, hy - hr * 0.8), (hx + hr * 0.5, hy - hr * 1.5), (hx + hr * 0.9, hy - hr * 0.6)])
        draw_aa_circle(screen, (255, 255, 255), hx - hr * 0.5, hy - hr * 1.5, 1.1 * s)
        draw_aa_circle(screen, (255, 255, 255), hx + hr * 0.5, hy - hr * 1.5, 1.1 * s)

    # Face + blink + reactive details
    face = prof["face"]
    blink = math.sin(age * 0.47 + x * 0.1) > 0.985
    er = (0.65 if blink else (1.85 if near_player else 1.65)) * s
    sep = hr * 0.35
    ec = (252, 252, 252) if (face in ("glow", "third_eye") or body < 90) else (16, 16, 16)
    if face == "blindfold":
        pygame.draw.rect(screen, ink, (int(hx - hr * 0.9), int(hy - hr * 0.22), max(6, int(round(hr * 1.8))), max(3, int(round(hr * 0.46)))), border_radius=1)
        pygame.draw.line(screen, (226, 226, 226), (int(hx - hr * 0.72), int(hy)), (int(hx + hr * 0.72), int(hy)), 1)
    elif face == "visor":
        pygame.draw.rect(screen, ink, (int(hx - hr * 0.78), int(hy - hr * 0.22), max(6, int(round(hr * 1.56))), max(3, int(round(hr * 0.44)))), border_radius=1)
        scan_x = hx + math.sin(age * 3.1) * hr * 0.42
        pygame.draw.line(screen, (220, 220, 220), (int(hx - hr * 0.55), int(hy)), (int(hx + hr * 0.55), int(hy)), 1)
        draw_aa_circle(screen, (255, 255, 255), scan_x, hy, 1.3 * s)
    elif face == "x_eyes":
        for side in (-1, 1):
            ex = hx + side * sep
            pygame.draw.line(screen, ink, (int(ex - 1.6 * s), int(hy - 1.6 * s)), (int(ex + 1.6 * s), int(hy + 1.6 * s)), 1)
            pygame.draw.line(screen, ink, (int(ex + 1.6 * s), int(hy - 1.6 * s)), (int(ex - 1.6 * s), int(hy + 1.6 * s)), 1)
    elif face == "goggles":
        for side in (-1, 1):
            draw_aa_circle(screen, (30, 30, 30), hx + side * sep, hy, 2.3 * s)
            draw_aa_ring(screen, (248, 248, 248), hx + side * sep, hy, max(2, int(round(2.5 * s))), 1)
            draw_aa_circle(screen, (254, 254, 254), hx + side * sep - 0.7 * s, hy - 0.7 * s, 0.8 * s)
    else:
        draw_aa_circle(screen, ec, hx - sep, hy, er)
        draw_aa_circle(screen, ec, hx + sep, hy, er)
        if not blink and face in ("eyes", "calm", "monocle"):
            draw_aa_circle(screen, (250, 250, 250), hx - sep - 0.4 * s, hy - 0.4 * s, 0.55 * s)
            draw_aa_circle(screen, (250, 250, 250), hx + sep - 0.4 * s, hy - 0.4 * s, 0.55 * s)
        if face == "third_eye" or emo == "mystic":
            draw_aa_circle(screen, (255, 255, 255), hx, hy - hr * 0.42, (1.35 + 0.25 * math.sin(age * 3.0)) * s)
        if face == "monocle":
            draw_aa_ring(screen, (248, 248, 248), hx + sep, hy, max(2, int(round(2.9 * s))), 1)
            pygame.draw.line(screen, (210, 210, 210), (int(hx + sep + 2.6 * s), int(hy + 1.2 * s)), (int(hx + sep + 3.2 * s), int(hy + 5.6 * s)), 1)

    # Expressive emotion brows / eye glint / arcane aura directly on portrait face
    brow_c = (242, 242, 242) if body < 105 else (22, 22, 22)
    if emo == "angry":
        pygame.draw.line(screen, brow_c, (int(hx - sep - 1.8 * s), int(hy - 3.2 * s)), (int(hx - sep + 1.8 * s), int(hy - 1.8 * s)), max(1, int(round(1.5 * s))))
        pygame.draw.line(screen, brow_c, (int(hx + sep - 1.8 * s), int(hy - 1.8 * s)), (int(hx + sep + 1.8 * s), int(hy - 3.2 * s)), max(1, int(round(1.5 * s))))
    elif emo == "grim":
        pygame.draw.line(screen, brow_c, (int(hx - sep - 1.8 * s), int(hy - 2.3 * s)), (int(hx + sep + 1.8 * s), int(hy - 2.3 * s)), max(1, int(round(1.3 * s))))
    elif emo == "happy":
        pygame.draw.arc(screen, (248, 248, 248), (int(hx - 2.8 * s), int(hy + 1.6 * s), max(4, int(round(5.6 * s))), max(3, int(round(3.2 * s)))), math.pi * 1.08, math.pi * 1.92, 1)
    elif emo == "alert":
        draw_aa_circle(screen, (254, 254, 254), hx - sep, hy - 3.2 * s, 0.9 * s)
        draw_aa_circle(screen, (254, 254, 254), hx + sep, hy - 3.2 * s, 0.9 * s)

    # Signature animated handheld prop
    prop = prof["prop"]
    rx, ry = r_hand
    if prop == "lantern_staff":
        _draw_arm(screen, (rx, y + 17 * s), (rx, sh_y - 12 * s), 2.0 * s, 214)
        swing = math.sin(age * 1.9) * 1.8 * s
        lx, ly = rx + 5.2 * s + swing, sh_y - 5.8 * s
        pygame.draw.line(screen, (216, 216, 216), (int(rx), int(sh_y - 12 * s)), (int(lx), int(ly - 3.5 * s)), 1)
        pygame.draw.rect(screen, ink, (int(lx - 3.2 * s), int(ly - 3.2 * s), max(4, int(round(6.4 * s))), max(5, int(round(7.4 * s)))), border_radius=1)
        draw_aa_circle(screen, (254, 254, 254), lx, ly + 0.5 * s, (1.9 + 0.35 * math.sin(age * 5.2)) * s)
    elif prop == "shadow_blade":
        bob = math.sin(age * 2.4) * 1.2 * s
        draw_aa_poly(screen, ink, [(rx, ry + bob), (rx + 10 * s, ry - 10 * s + bob), (rx + 4.2 * s, ry + 2.2 * s + bob)])
        draw_aa_poly(screen, (224, 224, 224), [(rx + 1 * s, ry + bob), (rx + 8.4 * s, ry - 8.2 * s + bob), (rx + 3.6 * s, ry + 1.2 * s + bob)])
    elif prop == "astrolabe":
        ax, ay = rx + 2.5 * s, ry - 3.2 * s + math.sin(age * 2.1) * 1.2 * s
        draw_aa_ring(screen, (246, 246, 246), ax, ay, max(3, int(round(4.8 * s))), 1)
        draw_aa_circle(screen, (254, 254, 254), ax, ay, (1.7 + 0.3 * math.sin(age * 4.0)) * s)
        draw_aa_circle(screen, (242, 242, 242), ax + math.cos(age * 2.5) * 4.8 * s, ay + math.sin(age * 2.5) * 4.8 * s, 1.0 * s)
    elif prop in ("coin_cup", "coin_bag"):
        draw_aa_circle(screen, ink, rx + 2 * s, ry + 1 * s, 4.3 * s)
        draw_aa_circle(screen, (238, 238, 238), rx + 2 * s, ry + 1 * s, 2.7 * s)
        glint_y = ry - 2.6 * s - ((age * 2.2) % 3.2) * s
        draw_aa_circle(screen, (252, 252, 252), rx + 2.4 * s, glint_y, 1.0 * s)
    elif prop in ("dark_chalice", "blood_vial"):
        draw_aa_poly(screen, ink, [(rx - 2 * s, ry - 4.2 * s), (rx + 5.2 * s, ry - 4.2 * s), (rx + 2 * s, ry + 2.2 * s)])
        draw_aa_circle(screen, (244, 244, 244), rx + 1.6 * s, ry - 3.5 * s, (1.6 + 0.3 * math.sin(age * 4.2)) * s)
    elif prop == "key_ring":
        swing = math.sin(age * 2.0) * 1.4 * s
        draw_aa_ring(screen, (246, 246, 246), rx + 2 * s, ry + 2 * s, max(3, int(round(3.6 * s))), 1)
        for ki in (-1, 0, 1):
            kx = rx + 2 * s + ki * 2.0 * s + swing * (0.4 + 0.2 * abs(ki))
            pygame.draw.line(screen, (246, 246, 246), (int(rx + 2 * s), int(ry + 5.4 * s)), (int(kx), int(ry + 10.6 * s)), 1)
            draw_aa_circle(screen, (248, 248, 248), kx, ry + 10.8 * s, 0.9 * s)
    elif prop == "fuse_bomb":
        draw_aa_circle(screen, ink, rx + 2 * s, ry + 1 * s, 4.9 * s)
        draw_aa_circle(screen, (72, 72, 72), rx + 2 * s, ry + 1 * s, 3.2 * s)
        pygame.draw.aalines(screen, (218, 218, 218), False, [(rx + 2 * s, ry - 2.5 * s), (rx + 3.4 * s, ry - 4.4 * s), (rx + 5.0 * s, ry - 4.6 * s)])
        draw_aa_circle(screen, (254, 254, 254), rx + 5.0 * s, ry - 4.6 * s, (1.4 + 0.55 * math.sin(age * 9.5)) * s)
    elif prop == "spore_jar":
        rc = pygame.Rect(int(rx - 1 * s), int(ry - 4 * s), max(4, int(round(6 * s))), max(6, int(round(8 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, (164, 164, 164), rc, border_radius=1)
        for si in range(2):
            sp = (age * 1.6 + si * 1.4) % 2.8
            draw_aa_circle(screen, (246, 246, 246), rx + (si * 2.5 - 0.5) * s + math.sin(age * 2.5 + si) * 1.2 * s, ry - 5 * s - sp * 3.0 * s, 0.95 * s)
    elif prop == "tesla_cell":
        rc = pygame.Rect(int(rx - 1 * s), int(ry - 4 * s), max(4, int(round(6 * s))), max(6, int(round(8 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, (238, 238, 238), rc, border_radius=1)
        pygame.draw.line(screen, (28, 28, 28), (rc.centerx - 1, rc.top + 2), (rc.centerx + 1, rc.centery), 1)
        pygame.draw.line(screen, (28, 28, 28), (rc.centerx + 1, rc.centery), (rc.centerx - 1, rc.bottom - 2), 1)
    elif prop in ("relic_box", "ledger"):
        rc = pygame.Rect(int(rx - 1 * s), int(ry - 4 * s), max(5, int(round(7 * s))), max(5, int(round(7.5 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=1)
        pygame.draw.rect(screen, (224, 224, 224), rc, border_radius=1)
        pygame.draw.line(screen, ink, (rc.left + 2, rc.centery), (rc.right - 2, rc.centery), 1)
        draw_aa_circle(screen, (252, 252, 252), rc.centerx, rc.centery, 1.1 * s)
    elif prop == "scales":
        tilt = math.sin(age * 1.6) * 1.4 * s
        p1 = (rx - 3.5 * s, ry - 4.0 * s + tilt)
        p2 = (rx + 7.5 * s, ry - 4.0 * s - tilt)
        pygame.draw.line(screen, (240, 240, 240), (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), 1)
        pygame.draw.line(screen, (210, 210, 210), (int(p1[0]), int(p1[1])), (int(p1[0]), int(p1[1] + 4 * s)), 1)
        pygame.draw.line(screen, (210, 210, 210), (int(p2[0]), int(p2[1])), (int(p2[0]), int(p2[1] + 4 * s)), 1)
        draw_aa_circle(screen, (236, 236, 236), p1[0], p1[1] + 4.4 * s, 2.0 * s)
        draw_aa_circle(screen, (236, 236, 236), p2[0], p2[1] + 4.4 * s, 2.0 * s)
    elif prop == "twin_lantern":
        for idx_h, hp in enumerate((l_hand, r_hand)):
            sw_l = math.sin(age * 2.2 + idx_h * math.pi) * 1.0 * s
            draw_aa_circle(screen, ink, hp[0] + sw_l, hp[1] + 2.5 * s, 3.2 * s)
            draw_aa_circle(screen, (252, 252, 252), hp[0] + sw_l, hp[1] + 2.5 * s, 2.2 * s)


def _draw_station_with_keeper(screen, station, x, y, s, age, activated, coat, acc, near_player=False):
    """Draw interactive sanctuary/arcade/monolith station with a crisp noir silhouette and keeper figure."""
    ink = (10, 10, 10)
    pulse = 0.5 + 0.5 * math.sin(age * 2.2)

    if near_player:
        draw_aa_ring(screen, (242, 242, 242), x, y + 17.5 * s, max(12, int(round((24.0 + 1.5 * pulse) * s))), 1)

    if station == "monolith":
        gl = get_glow_surf(max(14, int(round(38 * s))), 242, 76 if activated else 44)
        screen.blit(gl, (int(x - gl.get_width() * 0.5), int(y - 6 * s - gl.get_height() * 0.5)))
        # Stepped plinth
        draw_aa_poly(screen, ink, [(x - 16 * s, y + 19 * s), (x - 14 * s, y + 13 * s), (x + 14 * s, y + 13 * s), (x + 16 * s, y + 19 * s)])
        poly = [
            (x - 13 * s, y + 16 * s),
            (x - 11 * s, y - 16 * s),
            (x, y - 27 * s),
            (x + 11 * s, y - 16 * s),
            (x + 13 * s, y + 16 * s),
        ]
        draw_aa_poly(screen, ink, poly)
        draw_aa_poly(screen, _c(coat), [(x - 10.5 * s, y + 14.5 * s), (x - 8.8 * s, y - 14.5 * s), (x, y - 23.0 * s), (x + 8.8 * s, y - 14.5 * s), (x + 10.5 * s, y + 14.5 * s)])
        # Carved hooded sentinel relief + pulsing rune veins
        draw_aa_circle(screen, _c(acc if activated else 178), x, y - 9 * s, 4.1 * s)
        draw_aa_circle(screen, (252, 252, 252), x - 1.4 * s, y - 9 * s, 1.05 * s)
        draw_aa_circle(screen, (252, 252, 252), x + 1.4 * s, y - 9 * s, 1.05 * s)
        pygame.draw.line(screen, _c(acc if activated else 196), (int(x), int(y - 4 * s)), (int(x), int(y + 11 * s)), max(1, int(round(1.8 * s))))
        pygame.draw.line(screen, _c(acc if activated else 196), (int(x - 4.8 * s), int(y + 2 * s)), (int(x + 4.8 * s), int(y + 2 * s)), max(1, int(round(1.5 * s))))
        if activated or near_player:
            cap_y = y - 31.0 * s + math.sin(age * 2.5) * 1.4 * s
            draw_aa_poly(screen, (248, 248, 248), [(x, cap_y - 3 * s), (x + 2.4 * s, cap_y), (x, cap_y + 3 * s), (x - 2.4 * s, cap_y)])
        return

    # Base architectural cabinet / booth / pedestal
    w = (26 if station in ("confessional", "crane", "terminal") else 22) * s
    h = (32 if station in ("confessional", "slot", "fortune", "crane") else 26) * s
    rc = pygame.Rect(int(x - w * 0.5), int(y + 17 * s - h), max(10, int(round(w))), max(12, int(round(h))))
    pygame.draw.rect(screen, ink, rc.inflate(4, 4), border_radius=4)
    pygame.draw.rect(screen, _c(coat), rc, border_radius=3)
    pygame.draw.line(screen, _c(min(248, coat + 46)), (rc.left + 3, rc.top + 2), (rc.right - 3, rc.top + 2), 1)

    if station == "fortune":
        # Domed pediment + hooded automaton seer behind glass window + levitating cards + glowing orb
        draw_aa_poly(screen, ink, [(rc.left - 2 * s, rc.top + 1), (rc.centerx, rc.top - 7 * s), (rc.right + 2 * s, rc.top + 1)])
        win = pygame.Rect(rc.left + 3, rc.top + 4, max(6, rc.w - 6), max(8, int(rc.h * 0.56)))
        pygame.draw.rect(screen, (18, 18, 18), win, border_radius=2)
        draw_aa_circle(screen, (216, 216, 216), win.centerx, win.top + win.h * 0.34, 3.6 * s)
        draw_aa_poly(screen, (132, 132, 132), [(win.centerx - 5 * s, win.bottom - 1), (win.centerx + 5 * s, win.bottom - 1), (win.centerx + 3.5 * s, win.top + win.h * 0.56), (win.centerx - 3.5 * s, win.top + win.h * 0.56)])
        draw_aa_circle(screen, (254, 254, 254), win.centerx, win.bottom - 3.5 * s, (2.2 + pulse * 1.1) * s)
        for ci in (-1, 1):
            cy_c = win.centery + math.sin(age * 2.4 + ci * 1.5) * 2.0 * s
            pygame.draw.rect(screen, (240, 240, 240), (int(win.centerx + ci * 5.2 * s - 1.5 * s), int(cy_c - 2 * s), max(2, int(round(3 * s))), max(3, int(round(4 * s)))), 1)
    elif station == "confessional":
        # Peaked cathedral roof + hooded priest silhouette behind lattice + swinging censer
        draw_aa_poly(screen, ink, [(rc.left - 3 * s, rc.top + 2), (rc.centerx, rc.top - 10 * s), (rc.right + 3 * s, rc.top + 2)])
        pygame.draw.line(screen, (248, 248, 248), (rc.centerx, int(rc.top - 8 * s)), (rc.centerx, int(rc.top - 1 * s)), max(1, int(round(1.6 * s))))
        pygame.draw.line(screen, (248, 248, 248), (int(rc.centerx - 3 * s), int(rc.top - 5 * s)), (int(rc.centerx + 3 * s), int(rc.top - 5 * s)), 1)
        win = pygame.Rect(rc.centerx - int(5 * s), rc.top + int(5 * s), max(6, int(10 * s)), max(8, int(12 * s)))
        pygame.draw.rect(screen, (16, 16, 16), win, border_radius=2)
        draw_aa_circle(screen, (248, 248, 248), win.centerx - 1.6 * s, win.centery - 1 * s, 1.1 * s)
        draw_aa_circle(screen, (248, 248, 248), win.centerx + 1.6 * s, win.centery - 1 * s, 1.1 * s)
        # Lattice bars
        pygame.draw.line(screen, (88, 88, 88), (win.centerx, win.top + 1), (win.centerx, win.bottom - 1), 1)
        pygame.draw.line(screen, (88, 88, 88), (win.left + 1, win.centery), (win.right - 1, win.centery), 1)
    elif station == "slot":
        win = pygame.Rect(rc.left + 3, rc.top + 6, max(6, rc.w - 6), max(6, int(rc.h * 0.36)))
        pygame.draw.rect(screen, (20, 20, 20), win, border_radius=2)
        for i in range(3):
            rx = win.left + int((i + 0.5) * win.w / 3)
            ry_off = math.sin(age * 4.0 + i * 1.4) * 1.6 * s
            draw_aa_circle(screen, (242, 242, 242), rx, win.centery + ry_off, 1.8 * s)
        # Side lever arm
        pygame.draw.line(screen, (226, 226, 226), (rc.right + 1, rc.centery), (int(rc.right + 5 * s), int(rc.top + 6 * s)), max(1, int(round(1.8 * s))))
        draw_aa_circle(screen, (250, 250, 250), rc.right + 5 * s, rc.top + 5 * s, 2.2 * s)
    elif station == "blood_altar":
        pygame.draw.line(screen, (248, 248, 248), (rc.centerx, rc.top + 4), (rc.centerx, rc.bottom - 6), max(2, int(round(2.4 * s))))
        pygame.draw.line(screen, (248, 248, 248), (int(rc.centerx - 5 * s), rc.top + int(rc.h * 0.4)), (int(rc.centerx + 5 * s), rc.top + int(rc.h * 0.4)), max(2, int(round(2.4 * s))))
        draw_aa_circle(screen, (242, 242, 242), rc.centerx, rc.top - 4 * s, 3.6 * s)
        drop_y = rc.top + ((age * 4.5) % 8.0) * s
        draw_aa_circle(screen, (252, 252, 252), rc.centerx, drop_y, 1.1 * s)
    elif station == "crane":
        win = pygame.Rect(rc.left + 3, rc.top + 4, max(6, rc.w - 6), max(8, int(rc.h * 0.56)))
        pygame.draw.rect(screen, (22, 22, 22), win, border_radius=2)
        cx_c = win.centerx + math.sin(age * 1.4) * 4.2 * s
        pygame.draw.line(screen, (238, 238, 238), (int(cx_c), win.top + 1), (int(cx_c), int(win.top + win.h * 0.50)), 1)
        claw_y = win.top + win.h * 0.54
        pygame.draw.line(screen, (248, 248, 248), (int(cx_c), int(claw_y)), (int(cx_c - 2.6 * s), int(claw_y + 2.8 * s)), 1)
        pygame.draw.line(screen, (248, 248, 248), (int(cx_c), int(claw_y)), (int(cx_c + 2.6 * s), int(claw_y + 2.8 * s)), 1)
        draw_aa_circle(screen, (206, 206, 206), win.centerx - 3 * s, win.bottom - 3 * s, 2.2 * s)
        draw_aa_circle(screen, (232, 232, 232), win.centerx + 3 * s, win.bottom - 3 * s, 2.2 * s)
    elif station == "restock":
        cog_y = rc.top + int(rc.h * 0.42)
        draw_aa_ring(screen, (248, 248, 248), rc.centerx, cog_y, max(4, int(round(5.4 * s))), max(1, int(round(1.6 * s))))
        for gi in range(6):
            ga = age * 1.3 + gi * (math.pi / 3.0)
            draw_aa_circle(screen, (248, 248, 248), rc.centerx + math.cos(ga) * 6.0 * s, cog_y + math.sin(ga) * 6.0 * s, 1.1 * s)
        pygame.draw.rect(screen, (20, 20, 20), (rc.left + 4, rc.bottom - int(7 * s), max(4, rc.w - 8), max(3, int(4 * s))), border_radius=1)
    elif station == "donation":
        pygame.draw.rect(screen, (18, 18, 18), (rc.centerx - int(5 * s), rc.top + int(4 * s), max(6, int(10 * s)), max(2, int(2.6 * s))))
        draw_aa_circle(screen, (246, 246, 246), rc.centerx, rc.centery + 2 * s, (3.4 + 0.35 * pulse) * s)
        draw_aa_circle(screen, (24, 24, 24), rc.centerx, rc.centery + 2 * s, 1.5 * s)
    elif station == "terminal":
        # CRT monitor screen matching draw_computer_screen_fx bounds
        scr = pygame.Rect(int(x - 12 * s), int(y - 16 * s), max(8, int(round(24 * s))), max(6, int(round(13 * s))))
        pygame.draw.rect(screen, ink, scr.inflate(4, 4), border_radius=2)
        pygame.draw.rect(screen, (18, 18, 18), scr, border_radius=1)
        pygame.draw.line(screen, (218, 218, 218), (scr.left + 3, scr.top + 3), (scr.right - 3, scr.top + 3), 1)
        # Console keyboard ledge + blinking status LED
        pygame.draw.line(screen, (200, 200, 200), (rc.left + 4, rc.bottom - int(5 * s)), (rc.right - 4, rc.bottom - int(5 * s)), 1)
        draw_aa_circle(screen, (250, 250, 250) if int(age * 2.5) % 2 == 0 else (120, 120, 120), rc.right - 5, rc.bottom - 3, 1.2 * s)


def draw_humanoid_npc(
    screen,
    key: str,
    x: float,
    y: float,
    scale: float = 1.0,
    age: float = 0.0,
    activated: bool = False,
    near_player: bool = False,
    emotion: str = "neutral",
):
    """Unified high-detail noir renderer for all 21 DARKVAULT NPCs and shopkeeper variants."""
    prof = NPC_VISUAL_PROFILES.get(key, NPC_VISUAL_PROFILES["pale_wanderer"])
    s = float(scale)
    if prof["kind"] == "humanoid":
        _draw_npc_figure(screen, key, x, y, s, age, prof, activated=activated, near_player=near_player, emotion=emotion)
    else:
        _draw_station_with_keeper(screen, prof["station"], x, y, s, age, activated, prof["coat"], prof["acc"], near_player=near_player)


def draw_npc_portrait(
    screen,
    key: str,
    cx: float,
    cy: float,
    scale: float = 1.0,
    age: float = 0.0,
    emotion: str = "neutral",
):
    """Framed expressive monochrome portrait renderer for DialogueScene and Codex cards."""
    s = float(scale)
    emo = str(emotion or "neutral").lower()

    # Expressive monochrome portrait atmosphere backdrop behind figure
    gl_l = 248 if emo in ("mystic", "happy", "alert") else (164 if emo == "grim" else 214)
    gl = get_glow_surf(max(16, int(round(46 * s))), gl_l, 56 if emo != "grim" else 28)
    screen.blit(gl, (int(cx - gl.get_width() * 0.5), int(cy - gl.get_height() * 0.5)))

    if emo == "angry":
        for si in range(6):
            ang = si * (math.pi / 3.0) + 0.25
            r0, r1 = 30.0 * s, 46.0 * s
            pygame.draw.line(screen, (218, 218, 218), (int(cx + math.cos(ang) * r0), int(cy + math.sin(ang) * r0)), (int(cx + math.cos(ang) * r1), int(cy + math.sin(ang) * r1)), 1)
    elif emo == "mystic":
        draw_aa_ring(screen, (212, 212, 212), cx, cy - 6.0 * s, max(12, int(round(36 * s))), 1)
        for ri in range(4):
            a = age * 0.8 + ri * (math.pi * 0.5)
            ox = cx + math.cos(a) * 36 * s
            oy = cy - 6.0 * s + math.sin(a) * 36 * s
            draw_aa_poly(screen, (244, 244, 244), [(ox, oy - 3 * s), (ox + 3 * s, oy), (ox, oy + 3 * s), (ox - 3 * s, oy)])
    elif emo == "happy":
        draw_aa_ring(screen, (238, 238, 238), cx, cy - 4.0 * s, max(12, int(round(34 * s))), 1)
        for ri in range(8):
            a = age * 0.35 + ri * (math.pi * 0.25)
            pygame.draw.line(screen, (176, 176, 176), (int(cx + math.cos(a) * 35 * s), int(cy - 4.0 * s + math.sin(a) * 35 * s)), (int(cx + math.cos(a) * 41 * s), int(cy - 4.0 * s + math.sin(a) * 41 * s)), 1)
    elif emo == "grim":
        for gx in (-28, -14, 14, 28):
            pygame.draw.line(screen, (96, 96, 96), (int(cx + gx * s), int(cy - 42 * s)), (int(cx + gx * s), int(cy + 36 * s)), 1)
    elif emo == "alert":
        d_r = 40.0 * s
        pygame.draw.aalines(screen, (246, 246, 246), True, [(cx, cy - d_r), (cx + d_r, cy), (cx, cy + d_r), (cx - d_r, cy)])

    draw_humanoid_npc(
        screen,
        key,
        cx,
        cy + 18.0 * s,
        scale=2.05 * s,
        age=age,
        activated=True,
        near_player=emo in ("happy", "alert", "mystic"),
        emotion=emo,
    )

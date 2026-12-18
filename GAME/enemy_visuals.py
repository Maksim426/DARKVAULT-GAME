"""
DARKVAULT («Подземелье Тьмы») — процедурные многосоставные НЕ-КРУГОВЫЕ спрайты
для всех 23 врагов: угловатые корпуса, клинья, сегментированные тела, щиты,
клешни, лезвия, раскрывающиеся створки, живые анимации, чёткий телеграф атаки,
реакция на урон и распад на осколки.

СТРОГО БЕЗ КРУГОВ И ОВАЛОВ (только полигоны, клинья, ромбы и сегменты).
"""

import math
import pygame

from settings import clamp, draw_aa_poly, get_glow_surf


def _rot_pts(pts, cx, cy, ang, sx=1.0, sy=1.0):
    ca = math.cos(ang)
    sa = math.sin(ang)
    out = []
    for px, py in pts:
        rx = px * sx
        ry = py * sy
        out.append((cx + rx * ca - ry * sa, cy + rx * sa + ry * ca))
    return out


def _diamond(cx, cy, rx, ry, ang=0.0):
    return _rot_pts([(0, -ry), (rx, 0), (0, ry), (-rx, 0)], cx, cy, ang)


def _smooth_poly(pts, ratio=0.16):
    n = len(pts)
    if n < 3 or n > 14:
        return pts
    r = max(0.05, min(0.24, ratio))
    out = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        out.append((x0 + (x1 - x0) * r, y0 + (y1 - y0) * r))
        out.append((x0 + (x1 - x0) * (1.0 - r), y0 + (y1 - y0) * (1.0 - r)))
    return out


def _poly_ring(screen, color, cx, cy, r_val, sides=6, ang=0.0, width=1):
    pts = [
        (cx + math.cos(ang + i * 2.0 * math.pi / sides) * r_val,
         cy + math.sin(ang + i * 2.0 * math.pi / sides) * r_val)
        for i in range(sides)
    ]
    w_i = max(1, int(width))
    if w_i <= 1:
        pygame.draw.aalines(screen, color, True, pts)
    else:
        pygame.draw.polygon(screen, color, [(int(px), int(py)) for px, py in pts], w_i)
        pygame.draw.aalines(screen, color, True, pts)


def _draw_slit_eye(screen, cx, cy, w, h, col, ang=0.0, ink=(8, 8, 8)):
    outer = _diamond(cx, cy, w + 1.1, h + 1.0, ang)
    inner = _diamond(cx, cy, w, h, ang)
    draw_aa_poly(screen, ink, outer)
    draw_aa_poly(screen, col, inner)


def _inset_poly(pts, factor=0.80):
    n = len(pts)
    if n < 3:
        return pts
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    return [(cx + (px - cx) * factor, cy + (py - cy) * factor - 0.6) for px, py in pts]


def _draw_poly_filled(screen, pts, fill, edge=(10, 10, 10), edge_w=2, highlight=None, smooth=True):
    s_pts = _smooth_poly(pts, 0.16) if (smooth and len(pts) >= 4) else pts
    draw_aa_poly(screen, fill, s_pts)
    # Clean inner tonal bevel plate for crisp depth without noisy cross-hatching
    if len(s_pts) >= 4 and isinstance(fill, (tuple, list)) and len(fill) >= 3:
        lum = int(fill[0])
        if 24 <= lum <= 232:
            bevel_l = min(246, lum + 18)
            inner = _inset_poly(s_pts, 0.72)
            draw_aa_poly(screen, (bevel_l, bevel_l, bevel_l), inner)
    if highlight is not None and len(pts) >= 3:
        hi_pts = s_pts[:4] if (smooth and len(s_pts) >= 4) else pts[:2]
        pygame.draw.aalines(screen, highlight, False, hi_pts)
    if edge is not None and edge_w > 0:
        if edge_w >= 2:
            pygame.draw.polygon(screen, edge, [(int(p[0]), int(p[1])) for p in s_pts], max(1, edge_w - 1))
        pygame.draw.aalines(screen, edge, True, s_pts)


def _draw_limb(screen, x0, y0, xm, ym, x1, y1, col, ink=(10, 10, 10), w=2):
    w_i = max(1, int(round(w)))
    pygame.draw.line(screen, ink, (int(x0), int(y0)), (int(xm), int(ym)), w_i + 2)
    pygame.draw.line(screen, ink, (int(xm), int(ym)), (int(x1), int(y1)), w_i + 2)
    pygame.draw.line(screen, col, (int(x0), int(y0)), (int(xm), int(ym)), w_i)
    pygame.draw.line(screen, col, (int(xm), int(ym)), (int(x1), int(y1)), w_i)
    draw_aa_poly(screen, col, _diamond(xm, ym, max(1.5, w * 0.75), max(1.5, w * 0.75)))


def _draw_shadow_poly(screen, cx, cy, rx, ry, alpha=110):
    w = max(12, int(rx * 2.4))
    h = max(8, int(ry * 2.4))
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    hc, vc = w * 0.5, h * 0.5
    pts = [
        (hc - rx, vc),
        (hc - rx * 0.55, vc - ry * 0.85),
        (hc + rx * 0.55, vc - ry * 0.85),
        (hc + rx, vc),
        (hc + rx * 0.55, vc + ry * 0.85),
        (hc - rx * 0.55, vc + ry * 0.85),
    ]
    pygame.draw.polygon(surf, (4, 4, 4, int(clamp(alpha, 20, 190))), pts)
    screen.blit(surf, (int(cx - hc), int(cy - vc)))


def _draw_telegraph_overlay(screen, enemy_type, cx, cy, r, facing_angle, telegraph, age):
    t = clamp(float(telegraph), 0.0, 1.0)
    if t <= 0.02:
        return
    lum = int(145 + 110 * t)
    col = (lum, lum, lum)
    ca, sa = math.cos(facing_angle), math.sin(facing_angle)

    # Contracting angular lock-on frame around the enemy
    rad = r * (1.72 - 0.52 * t)
    sides = 8 if enemy_type in ("cinder_bomber", "boil", "obsidian_automaton") else 4
    _poly_ring(screen, col, cx, cy, rad, sides=sides, ang=age * 0.45 + (math.pi * 0.25 if sides == 4 else 0.0), width=2 if t > 0.65 else 1)

    # Directional aim-line & chevron for ranged / charger enemies
    if enemy_type in ("pooter", "horf", "bony", "vis", "shadow_weaver", "many_eyed_watcher", "mortar_cultist", "ash_stalker", "leech", "pulse_sentinel"):
        line_len = r * (1.6 + 2.4 * t)
        ex = cx + ca * line_len
        ey = cy + sa * line_len
        segs = 5
        for si in range(segs):
            if si % 2 == 0 or t > 0.72:
                f0 = si / float(segs)
                f1 = (si + 0.65) / float(segs)
                pygame.draw.line(
                    screen,
                    col,
                    (int(cx + ca * line_len * f0), int(cy + sa * line_len * f0)),
                    (int(cx + ca * line_len * f1), int(cy + sa * line_len * f1)),
                    2 if t > 0.72 else 1,
                )
        chev = _rot_pts([(7, 0), (-4, -6), (-1, 0), (-4, 6)], ex, ey, facing_angle)
        draw_aa_poly(screen, col, chev)

    # Expanding blast / slam octagon for bombers, leapers, boil & automaton
    if enemy_type in ("cinder_bomber", "obsidian_automaton", "hopper", "abyss_leaper", "boil"):
        br = r * (1.25 + (1.65 if enemy_type == "cinder_bomber" else 0.95) * t)
        _poly_ring(screen, (248, 248, 248) if t > 0.7 else (176, 176, 176), cx, cy, br, sides=8, ang=math.pi / 8.0, width=2 if t > 0.7 else 1)

    # Summon / arcane cast orbiting diamonds for ranged casters
    if enemy_type in ("shadow_weaver", "many_eyed_watcher", "mortar_cultist", "pulse_sentinel", "boil") and t > 0.25:
        for ci in range(4):
            ca_c = age * (1.8 + t * 2.4) + ci * (math.pi * 0.5)
            cr_c = r * (1.35 - 0.3 * t)
            sx, sy = cx + math.cos(ca_c) * cr_c, cy + math.sin(ca_c) * cr_c
            draw_aa_poly(screen, (248, 248, 248), _diamond(sx, sy, 2.2 + t * 2.0, 2.2 + t * 2.0, ca_c))


def _draw_death_shatter(screen, cx, cy, r, progress, seed_val):
    p = clamp(float(progress), 0.0, 1.0)
    inv = 1.0 - p
    if inv <= 0.02:
        return
    lum_hi = int(252 * inv)
    lum_mid = int(162 * inv)
    if p < 0.35:
        core_r = r * (0.95 - p * 1.4)
        draw_aa_poly(screen, (lum_hi, lum_hi, lum_hi), _diamond(cx, cy, core_r, core_r, p * 2.2))
    _poly_ring(screen, (lum_hi, lum_hi, lum_hi), cx, cy, r * (0.65 + p * 2.35), sides=6, ang=p * 1.5, width=2 if p < 0.45 else 1)
    if p < 0.65:
        _poly_ring(screen, (lum_mid, lum_mid, lum_mid), cx, cy, r * (0.40 + p * 1.75), sides=4, ang=-p * 1.2 + math.pi * 0.25, width=1)
    for i in range(10):
        ang = seed_val + i * (math.pi * 0.2) + math.sin(i * 2.3) * 0.22
        dist = r * (0.18 + p * (1.55 + (i % 3) * 0.48))
        sx = cx + math.cos(ang) * dist
        sy = cy + math.sin(ang) * dist
        sz = max(2.2, r * (0.30 - p * 0.21) * (0.72 + (i % 3) * 0.32))
        shard = _rot_pts([(-sz, -sz * 0.34), (sz * 0.95, 0), (-sz * 0.38, sz * 0.72)], sx, sy, ang + p * 4.2 * (1 if i % 2 else -1))
        col = (lum_hi, lum_hi, lum_hi) if i % 2 == 0 else (lum_mid, lum_mid, lum_mid)
        _draw_poly_filled(screen, shard, col, (8, 8, 8), 1)


_ACTIVE_SHATTERS = []


def spawn_death_shatter(entity_key, x, y, radius, duration=20.0):
    """Queue a non-blocking angular shatter burst when an enemy or boss falls."""
    if len(_ACTIVE_SHATTERS) >= 48:
        _ACTIVE_SHATTERS.pop(0)
    seed = (hash(str(entity_key)) & 255) * 0.07 + (x * 0.013)
    _ACTIVE_SHATTERS.append([float(x), float(y), max(12.0, float(radius)), 0.0, max(10.0, float(duration)), seed])


def draw_death_shatters(screen, dt=1.0):
    """Advance and render all active angular death shatter bursts."""
    if not _ACTIVE_SHATTERS:
        return
    step = clamp(float(dt), 0.0, 3.0)
    alive = []
    for sh in _ACTIVE_SHATTERS:
        sh[3] += step
        prog = sh[3] / sh[4]
        if prog < 1.0:
            _draw_death_shatter(screen, sh[0], sh[1], sh[2], prog, sh[5])
            alive.append(sh)
    _ACTIVE_SHATTERS[:] = alive


# Canonical silhouette & telegraph descriptions synchronized with Codex «Враги (23)»
ENEMY_FORM_META = {
    "fly": {
        "form_ru": "Клин-дротик (4 лезвийных крыла)",
        "form_en": "Dart Wedge (4 razor wings)",
        "tele_ru": "Вибрация крыльев и вспышка ромбовидного жала перед рывком.",
        "tele_en": "Rapid wing snap and diamond stinger flash before darting.",
    },
    "spider": {
        "form_ru": "Угловатый арахнид (8 суставных лап)",
        "form_en": "Angular Arachnid (8 jointed legs)",
        "tele_ru": "Сжатие лап-клинков и сведение жвал перед скачком.",
        "tele_en": "Blade-legs coil inward and pincers lock before pouncing.",
    },
    "pooter": {
        "form_ru": "Бронированный шершень-мех",
        "form_en": "Armored Bellows-Hornet",
        "tele_ru": "Раздутие гранёного газового отсека и пунктир наведения.",
        "tele_en": "Faceted gas-sac inflates with a dotted aim line before firing.",
    },
    "gaper": {
        "form_ru": "Сутулый скелет-оболочка в маске",
        "form_en": "Hunched Masked Husk",
        "tele_ru": "Распахивание шарнирной челюсти и выпад когтистых рук.",
        "tele_en": "Hinged jaw splits open as clawed arms lunge forward.",
    },
    "maggot": {
        "form_ru": "Сегментный таран с лобовым щитом",
        "form_en": "Segmented Plow-Grub (front shield)",
        "tele_ru": "Вспышка шевронного щита-отвала; спереди урон снижен на 45%.",
        "tele_en": "Chevron prow-shield flares; frontal hits deal 45% less damage.",
    },
    "clot": {
        "form_ru": "Треугольная связка осколков",
        "form_en": "Fractured Obsidian Cluster",
        "tele_ru": "Расхождение трёх граней перед залпом; при гибели делится на 2.",
        "tele_en": "Three jagged plates pull apart before firing; splits into 2 on death.",
    },
    "hopper": {
        "form_ru": "Пружинный богомол-каркас",
        "form_en": "Spring-Loaded Mantis Frame",
        "tele_ru": "Сжатие поршневых ног и восьмиугольная метка приземления.",
        "tele_en": "Piston-legs compress with an octagonal landing frame.",
    },
    "horf": {
        "form_ru": "Стационарный челюстной бункер",
        "form_en": "Anchored Jaw-Bunker Turret",
        "tele_ru": "Раскрытие верхних и нижних створок с ярким ромбом-ядром.",
        "tele_en": "Upper and lower iron shutters crank open around a glowing core.",
    },
    "bony": {
        "form_ru": "Суставчатый костяной стрелок",
        "form_en": "Articulated Bone Grenadier",
        "tele_ru": "Замах костяной глефы и линия броска по курсу игрока.",
        "tele_en": "Bone glaive winds back with an aim line toward the player.",
    },
    "vis": {
        "form_ru": "Монолит-торс со створками груди",
        "form_en": "Split-Chest Monolith Torso",
        "tele_ru": "Раздвигание грудных плит и вспышка вертикальной щели луча.",
        "tele_en": "Armored chest shutters slide apart exposing a bright firing slit.",
    },
    "boil": {
        "form_ru": "Базальтовый кратер-лепесток",
        "form_en": "Basalt Crystal Chimney",
        "tele_ru": "Раскрытие трёх каменных створок и подъём ромбов-искр.",
        "tele_en": "Three basalt petals peel outward before erupting embers.",
    },
    "leech": {
        "form_ru": "Пилозубый сегментный клинок",
        "form_en": "Segmented Saw-Jaw Blade",
        "tele_ru": "Раскрытие четырёх зубцов-клешней и линия скоростного рывка.",
        "tele_en": "Four serrated pincers flare open along a charge vector.",
    },
    "shadow_weaver": {
        "form_ru": "Ткач с 4 веретёнами-клинками",
        "form_en": "Loom-Wraith (4 orbiting spindles)",
        "tele_ru": "Натяжение нитей и разворот четырёх веретён в точку залпа.",
        "tele_en": "Silk lines tighten and four spindles lock onto the firing vector.",
    },
    "whispering_phantom": {
        "form_ru": "Призрак-знамя с гранёной маской",
        "form_en": "Torn-Banner Faceted Specter",
        "tele_ru": "Смещение нимба-шеврона и шлейф из рваных лент перед фазовым рывком.",
        "tele_en": "Chevron halo snaps forward ahead of a ribbon-trailing phase lunge.",
    },
    "mimic_double": {
        "form_ru": "Ложный обелиск / Двуклинковый двойник",
        "form_en": "Decoy Prism / Twin-Blade Hunter",
        "tele_ru": "Трещина на пьедестале и мгновенное раскрытие парных катан.",
        "tele_en": "Pedestal prism cracks open to unveil mirrored katana wedges.",
    },
    "many_eyed_watcher": {
        "form_ru": "Призма-серафим со щелевыми гранями",
        "form_en": "Nested Diamond Prism-Watcher",
        "tele_ru": "Ускорение встречных рамок и раскрытие ромбовидных щелей-линз.",
        "tele_en": "Counter-rotating diamond frames speed up as slit-apertures open.",
    },
    "ash_stalker": {
        "form_ru": "Пепельная гончая с пилой на спине",
        "form_en": "Saw-Spine Cinder Hound",
        "tele_ru": "Приседание корпуса и вытянутый шеврон молниеносного броска.",
        "tele_en": "Low crouch and sharp forward chevron before a rapid lunge.",
    },
    "obsidian_automaton": {
        "form_ru": "Голем-бастион с поршневыми руками",
        "form_en": "Fortress Golem (piston gauntlets)",
        "tele_ru": "Подъём парных молотов и расширяющийся восьмиугольник удара.",
        "tele_en": "Twin piston-gauntlets raise above an expanding octagonal slam zone.",
    },
    "thread_serpent": {
        "form_ru": "Оригами-змей из острых звеньев",
        "form_en": "Origami Viper (linked diamond spine)",
        "tele_ru": "Раскрытие стреловидной пасти и волна по спинным иглам.",
        "tele_en": "Arrowhead jaws spread as dorsal needles ripple toward the head.",
    },
    "abyss_leaper": {
        "form_ru": "Крылатая гаргулья-хищник",
        "form_en": "Blade-Winged Gargoyle Predator",
        "tele_ru": "Разворот крыльев-клинков в зените и метка ударного пике.",
        "tele_en": "Razor mantles flare at apex with an octagonal dive marker.",
    },
    "mortar_cultist": {
        "form_ru": "Осадный аколит с мортирой",
        "form_en": "Siege Acolyte with Iron Mortar",
        "tele_ru": "Подъём ствола мортиры и яркая вспышка заряда в дуле.",
        "tele_en": "Mortar barrel elevates with a bright diamond charge flash.",
    },
    "cinder_bomber": {
        "form_ru": "Носитель гранёной пороховой бочки",
        "form_en": "Octagonal Keg Furnace-Carrier",
        "tele_ru": "Мигание искр и нарастающий восьмиугольный контур детонации.",
        "tele_en": "Rapid spark-chevrons inside an expanding blast octagon.",
    },
    "pulse_sentinel": {
        "form_ru": "Парящий пилон со щитовыми плитами",
        "form_en": "Floating Pylon (3 shield plates)",
        "tele_ru": "Раскрытие трёх орбитальных щитов перед импульсной волной.",
        "tele_en": "Three orbiting shield plates flare wide before pulsing.",
    },
}


def draw_angular_enemy(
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
    """Render any of the 23 enemies using strictly non-circular angular geometry."""
    ir = max(10, int(round(r)))
    t_tele = clamp(float(telegraph), 0.0, 1.0)
    if death_progress > 0.0:
        _draw_death_shatter(screen, x, y - air_z, ir, death_progress, (hash(enemy_type) & 255) * 0.05)
        return

    flying = enemy_type in (
        "fly", "pooter", "whispering_phantom", "many_eyed_watcher",
        "obsidian_automaton", "pulse_sentinel",
    )
    hover_y = (-6.0 + math.sin(age * 2.2) * 3.0) if flying else math.sin(age * 2.0) * 1.1
    dy = y + hover_y - air_z

    # Angular floor shadow polygon
    sh_scale = max(0.55, 1.0 - air_z / 130.0)
    _draw_shadow_poly(screen, x, y + ir * 0.74, ir * 0.92 * sh_scale, max(4.0, ir * 0.34 * sh_scale), alpha=96 if flying else 132)

    # Angular slam shockwave polygon (obsidian_automaton / abyss_leaper / hopper)
    if slam_ring > 0.0:
        sr = ir + slam_ring * 2.1
        sl_lum = int(clamp(245 - slam_ring * 3.0, 70, 245))
        _poly_ring(screen, (sl_lum, sl_lum, sl_lum), x, y + ir * 0.2, sr, sides=8, ang=math.pi / 8.0, width=2)

    # Subtle contrast rim glow (ambient light only — not a body shape)
    if flash or t_tele > 0.35:
        gl = get_glow_surf(int(ir * (1.8 + t_tele * 0.5)), 246, 105 if flash else int(42 + 62 * t_tele))
        screen.blit(gl, (int(x - gl.get_width() * 0.5), int(dy - gl.get_height() * 0.5)))

    ink = (9, 9, 9)
    hi = (255, 255, 255) if flash else (238, 238, 238)
    mid = (250, 250, 250) if flash else (158, 158, 158)
    dark = (236, 236, 236) if flash else (72, 72, 72)
    deep = (222, 222, 222) if flash else (30, 30, 30)
    eye_c = (10, 10, 10) if flash else (255, 255, 255)

    # Telegraph underlay before body so lock-on frames read crisply
    _draw_telegraph_overlay(screen, enemy_type, x, dy, ir, facing_angle, t_tele, age)

    ca, sa = math.cos(facing_angle), math.sin(facing_angle)

    if enemy_type == "fly":
        flap = math.sin(age * 9.5) * (0.42 + t_tele * 0.25)
        for side in (-1, 1):
            w1 = _rot_pts([(0, 0), (side * ir * 1.15, -ir * (0.65 + flap)), (side * ir * 0.72, -ir * 0.05)], x, dy, 0.0)
            w2 = _rot_pts([(0, 2), (side * ir * 0.82, ir * (0.35 - flap * 0.6)), (side * ir * 0.35, ir * 0.02)], x, dy, 0.0)
            _draw_poly_filled(screen, w1, hi if side < 0 else (206, 206, 206), ink, 1)
            _draw_poly_filled(screen, w2, dark, ink, 1)
        body = [(x, dy - ir * 0.75), (x + ir * 0.42, dy - ir * 0.12), (x + ir * 0.24, dy + ir * 0.62), (x, dy + ir * 0.92), (x - ir * 0.24, dy + ir * 0.62), (x - ir * 0.42, dy - ir * 0.12)]
        _draw_poly_filled(screen, body, deep if not flash else hi, ink, 2, highlight=hi)
        _draw_slit_eye(screen, x - ir * 0.18, dy - ir * 0.34, ir * 0.14, ir * 0.08, eye_c, -0.35)
        _draw_slit_eye(screen, x + ir * 0.18, dy - ir * 0.34, ir * 0.14, ir * 0.08, eye_c, 0.35)
        if t_tele > 0.25:
            draw_aa_poly(screen, hi, _diamond(x, dy + ir * 0.95, 3 + t_tele * 3, 5 + t_tele * 4))

    elif enemy_type == "spider":
        coil = 1.0 - t_tele * 0.28
        for side in (-1, 1):
            for li in range(4):
                phase = math.sin(age * 6.5 + li * 1.55 + (0.0 if side < 0 else math.pi))
                by = dy + (li - 1.5) * ir * 0.24
                kx = x + side * ir * (0.72 + 0.14 * (1 if li in (1, 2) else 0)) * coil
                ky = by - ir * (0.28 + 0.16 * phase)
                fx_l = x + side * ir * (1.24 - 0.1 * abs(li - 1.5)) * coil
                fy_l = by + ir * (0.36 + 0.18 * phase)
                _draw_limb(screen, x + side * ir * 0.26, by, kx, ky, fx_l, fy_l, mid, ink, 2)
        abd = [(x, dy - ir * 0.92), (x + ir * 0.56, dy - ir * 0.32), (x + ir * 0.36, dy + ir * 0.18), (x - ir * 0.36, dy + ir * 0.18), (x - ir * 0.56, dy - ir * 0.32)]
        _draw_poly_filled(screen, abd, deep if not flash else hi, ink, 2, highlight=mid)
        head = [(x, dy + ir * 0.02), (x + ir * 0.44, dy + ir * 0.32), (x + ir * 0.26, dy + ir * 0.66), (x - ir * 0.26, dy + ir * 0.66), (x - ir * 0.44, dy + ir * 0.32)]
        _draw_poly_filled(screen, head, dark, ink, 2)
        # Fang pincers
        pinch = t_tele * ir * 0.14
        for side in (-1, 1):
            fg = [(x + side * ir * 0.22, dy + ir * 0.62), (x + side * (ir * 0.36 - pinch), dy + ir * 0.96), (x + side * (ir * 0.08 - pinch * 0.5), dy + ir * 0.72)]
            _draw_poly_filled(screen, fg, hi, ink, 1)
        for ex in (-0.18, 0.0, 0.18):
            _draw_slit_eye(screen, x + ex * ir, dy + ir * 0.36, ir * 0.08, ir * 0.07, eye_c)

    elif enemy_type == "pooter":
        puff = 1.0 + 0.28 * t_tele + 0.06 * math.sin(age * 4.5)
        flap = math.sin(age * 8.0) * 0.35
        for side in (-1, 1):
            wg = [(x + side * ir * 0.35, dy - ir * 0.2), (x + side * ir * 1.32, dy - ir * (0.78 + flap)), (x + side * ir * 0.96, dy + ir * 0.04)]
            _draw_poly_filled(screen, wg, hi if side < 0 else mid, ink, 1)
        # Faceted bellows gas-sac
        sac = [
            (x, dy - ir * 0.96 * puff),
            (x + ir * 0.68 * puff, dy - ir * 0.35),
            (x + ir * 0.54 * puff, dy + ir * 0.32),
            (x, dy + ir * 0.52),
            (x - ir * 0.54 * puff, dy + ir * 0.32),
            (x - ir * 0.68 * puff, dy - ir * 0.35),
        ]
        _draw_poly_filled(screen, sac, mid if not flash else hi, ink, 2, highlight=hi)
        # Rib stripes across bellows
        for ry in (-0.38, -0.06, 0.22):
            w_r = ir * (0.56 - abs(ry) * 0.4) * puff
            pygame.draw.line(screen, deep, (int(x - w_r), int(dy + ry * ir)), (int(x + w_r), int(dy + ry * ir)), 2)
        # Aimed twin proboscis barrel
        nozzle = _rot_pts([(ir * 0.15, -ir * 0.20), (ir * (0.95 + t_tele * 0.22), -ir * 0.09), (ir * (0.95 + t_tele * 0.22), ir * 0.09), (ir * 0.15, ir * 0.20)], x, dy + ir * 0.18, facing_angle)
        _draw_poly_filled(screen, nozzle, deep, ink, 2)
        _draw_slit_eye(screen, x - ir * 0.26, dy - ir * 0.24, ir * 0.14, ir * 0.08, eye_c, -0.3)
        _draw_slit_eye(screen, x + ir * 0.26, dy - ir * 0.24, ir * 0.14, ir * 0.08, eye_c, 0.3)

    elif enemy_type == "gaper":
        stride = math.sin(age * 4.5) * ir * 0.24
        jaw_open = t_tele * ir * 0.28 + abs(math.sin(age * 3.0)) * ir * 0.08
        # Legs
        _draw_limb(screen, x - ir * 0.22, dy + ir * 0.36, x - ir * 0.28, dy + ir * 0.68, x - ir * 0.30 + stride, dy + ir * 0.96, dark, ink, 3)
        _draw_limb(screen, x + ir * 0.22, dy + ir * 0.36, x + ir * 0.28, dy + ir * 0.68, x + ir * 0.30 - stride, dy + ir * 0.96, dark, ink, 3)
        # Angular ribcage torso wedge
        torso = [(x - ir * 0.62, dy - ir * 0.08), (x + ir * 0.62, dy - ir * 0.08), (x + ir * 0.36, dy + ir * 0.46), (x - ir * 0.36, dy + ir * 0.46)]
        _draw_poly_filled(screen, torso, dark, ink, 2, highlight=mid)
        for ry in (0.06, 0.22, 0.36):
            pygame.draw.line(screen, hi, (int(x - ir * 0.28), int(dy + ry * ir)), (int(x + ir * 0.28), int(dy + ry * ir)), 1)
        # Outstretched clawed arms
        lunge = t_tele * ir * 0.34
        for side in (-1, 1):
            _draw_limb(screen, x + side * ir * 0.56, dy - ir * 0.02, x + side * ir * 0.88, dy + ir * (0.14 - lunge * 0.02), x + side * (ir * 0.72 + lunge * 0.4), dy + ir * 0.46 + stride * side * 0.4, mid, ink, 2)
        # Hooded skull-mask prism + split jaw
        mask = [(x, dy - ir * 0.98), (x + ir * 0.48, dy - ir * 0.56), (x + ir * 0.38, dy - ir * 0.14), (x - ir * 0.38, dy - ir * 0.14), (x - ir * 0.48, dy - ir * 0.56)]
        _draw_poly_filled(screen, mask, hi if flash else (206, 206, 206), ink, 2, highlight=hi)
        jaw = [(x - ir * 0.28, dy - ir * 0.14 + jaw_open), (x + ir * 0.28, dy - ir * 0.14 + jaw_open), (x, dy + ir * 0.12 + jaw_open)]
        _draw_poly_filled(screen, jaw, deep, ink, 1)
        _draw_slit_eye(screen, x - ir * 0.19, dy - ir * 0.48, ir * 0.13, ir * 0.07, eye_c, 0.25)
        _draw_slit_eye(screen, x + ir * 0.19, dy - ir * 0.48, ir * 0.13, ir * 0.07, eye_c, -0.25)

    elif enemy_type == "maggot":
        # 3 undulating armored trapezoidal body segments + chevron riot-shield prow
        for si in range(3, 0, -1):
            wag = math.sin(age * 4.8 - si * 1.0) * ir * 0.16
            scx = x - ca * (si * ir * 0.44) - sa * wag
            scy = dy - sa * (si * ir * 0.44) + ca * wag
            sw = ir * (0.58 - si * 0.09)
            sl = ir * 0.32
            seg = _rot_pts([(-sl, -sw), (sl, -sw * 0.85), (sl, sw * 0.85), (-sl, sw)], scx, scy, facing_angle)
            _draw_poly_filled(screen, seg, dark if si % 2 else mid, ink, 2)
        # Heavy chevron plow-shield in front (telegraphs frontal armor!)
        sh_pts = _rot_pts([
            (ir * (0.78 + t_tele * 0.18), 0),
            (ir * 0.16, -ir * 0.78),
            (-ir * 0.22, -ir * 0.58),
            (ir * 0.18, 0),
            (-ir * 0.22, ir * 0.58),
            (ir * 0.16, ir * 0.78),
        ], x, dy, facing_angle)
        _draw_poly_filled(screen, sh_pts, hi if (flash or t_tele > 0.4) else (222, 222, 222), ink, 2, highlight=hi)
        _draw_slit_eye(screen, x + ca * ir * 0.22 - sa * ir * 0.22, dy + sa * ir * 0.22 + ca * ir * 0.22, ir * 0.11, ir * 0.06, (16, 16, 16), facing_angle)
        _draw_slit_eye(screen, x + ca * ir * 0.22 + sa * ir * 0.22, dy + sa * ir * 0.22 - ca * ir * 0.22, ir * 0.11, ir * 0.06, (16, 16, 16), facing_angle)

    elif enemy_type == "clot":
        # 3 interlocking fractured obsidian shards pulling apart on telegraph
        sep = ir * (0.14 + 0.34 * t_tele + 0.06 * math.sin(age * 4.0))
        core = _diamond(x, dy, ir * (0.28 + t_tele * 0.16), ir * (0.28 + t_tele * 0.16), age * 0.7)
        _draw_poly_filled(screen, core, hi if (t_tele > 0.35 or flash) else (210, 210, 210), ink, 1)
        for i in range(3):
            a = age * 0.35 + i * (2.0 * math.pi / 3.0)
            px = x + math.cos(a) * sep
            py = dy + math.sin(a) * sep
            pygame.draw.line(screen, mid, (int(x), int(dy)), (int(px), int(py)), 2)
            plate = _rot_pts([
                (ir * 0.68, 0),
                (-ir * 0.18, -ir * 0.54),
                (-ir * 0.44, -ir * 0.12),
                (-ir * 0.24, ir * 0.48),
            ], px, py, a)
            _draw_poly_filled(screen, plate, dark if i == 1 else mid, ink, 2, highlight=hi)

    elif enemy_type == "hopper":
        crouch = t_tele * ir * 0.32
        cy_h = dy + crouch
        # Folded piston-legs (mantis geometry)
        for side in (-1, 1):
            _draw_limb(screen, x + side * ir * 0.24, cy_h + ir * 0.12, x + side * ir * 0.96, cy_h - ir * (0.56 - crouch * 0.015), x + side * ir * 0.66, dy + ir * 0.94, mid, ink, 3)
        # Razor vertical keel torso
        body = [(x, cy_h - ir * 0.88), (x + ir * 0.48, cy_h - ir * 0.18), (x + ir * 0.30, cy_h + ir * 0.44), (x, cy_h + ir * 0.62), (x - ir * 0.30, cy_h + ir * 0.44), (x - ir * 0.48, cy_h - ir * 0.18)]
        _draw_poly_filled(screen, body, mid if not flash else hi, ink, 2, highlight=hi)
        # Triangular predator crest
        crest = [(x, cy_h - ir * 1.18), (x + ir * 0.28, cy_h - ir * 0.66), (x - ir * 0.28, cy_h - ir * 0.66)]
        _draw_poly_filled(screen, crest, deep, ink, 2)
        _draw_slit_eye(screen, x - ir * 0.18, cy_h - ir * 0.34, ir * 0.14, ir * 0.07, eye_c, 0.4)
        _draw_slit_eye(screen, x + ir * 0.18, cy_h - ir * 0.34, ir * 0.14, ir * 0.07, eye_c, -0.4)

    elif enemy_type == "horf":
        # Anchored tripod spikes + hinged octagonal bunker jaws opening on telegraph
        for a in (math.pi * 0.2, math.pi * 0.8, -math.pi * 0.5):
            sp = _rot_pts([(ir * 0.45, -ir * 0.18), (ir * 1.12, 0), (ir * 0.45, ir * 0.18)], x, dy + ir * 0.2, a)
            _draw_poly_filled(screen, sp, deep, ink, 2)
        open_g = ir * (0.14 + 0.48 * t_tele)
        # Glowing interior core revealed as shutters crank open
        core = _diamond(x, dy, ir * (0.36 + t_tele * 0.24), ir * (0.22 + t_tele * 0.26))
        _draw_poly_filled(screen, core, hi if (t_tele > 0.25 or flash) else (190, 190, 190), ink, 1)
        upper = [(x - ir * 0.82, dy - open_g * 0.35), (x - ir * 0.54, dy - ir * 0.78 - open_g * 0.4), (x + ir * 0.54, dy - ir * 0.78 - open_g * 0.4), (x + ir * 0.82, dy - open_g * 0.35), (x + ir * 0.36, dy - open_g * 0.62), (x - ir * 0.36, dy - open_g * 0.62)]
        lower = [(x - ir * 0.82, dy + open_g * 0.35), (x - ir * 0.54, dy + ir * 0.78 + open_g * 0.4), (x + ir * 0.54, dy + ir * 0.78 + open_g * 0.4), (x + ir * 0.82, dy + open_g * 0.35), (x + ir * 0.36, dy + open_g * 0.62), (x - ir * 0.36, dy + open_g * 0.62)]
        _draw_poly_filled(screen, upper, mid, ink, 2, highlight=hi)
        _draw_poly_filled(screen, lower, dark, ink, 2)
        _draw_slit_eye(screen, x - ir * 0.32, dy - ir * 0.44 - open_g * 0.3, ir * 0.12, ir * 0.06, eye_c)
        _draw_slit_eye(screen, x + ir * 0.32, dy - ir * 0.44 - open_g * 0.3, ir * 0.12, ir * 0.06, eye_c)

    elif enemy_type == "bony":
        stride = math.sin(age * 4.2) * ir * 0.22
        _draw_limb(screen, x - ir * 0.2, dy + ir * 0.36, x - ir * 0.24, dy + ir * 0.68, x - ir * 0.26 + stride, dy + ir * 0.96, hi, ink, 2)
        _draw_limb(screen, x + ir * 0.2, dy + ir * 0.36, x + ir * 0.24, dy + ir * 0.68, x + ir * 0.26 - stride, dy + ir * 0.96, hi, ink, 2)
        # Spine + X-ribbed torso
        pygame.draw.line(screen, hi, (int(x), int(dy - ir * 0.2)), (int(x), int(dy + ir * 0.4)), 3)
        for ry in (-0.04, 0.14, 0.30):
            rw = ir * (0.48 - ry * 0.35)
            pygame.draw.line(screen, hi, (int(x - rw), int(dy + ry * ir)), (int(x + rw), int(dy + ry * ir)), 2)
        # Angular pauldrons
        for side in (-1, 1):
            pld = [(x + side * ir * 0.24, dy - ir * 0.18), (x + side * ir * 0.72, dy - ir * 0.06), (x + side * ir * 0.54, dy + ir * 0.18)]
            _draw_poly_filled(screen, pld, mid, ink, 2)
        # Angular skull helm
        skull = [(x, dy - ir * 0.98), (x + ir * 0.44, dy - ir * 0.62), (x + ir * 0.30, dy - ir * 0.18), (x - ir * 0.30, dy - ir * 0.18), (x - ir * 0.44, dy - ir * 0.62)]
        _draw_poly_filled(screen, skull, hi if flash else (232, 232, 232), ink, 2)
        _draw_slit_eye(screen, x - ir * 0.16, dy - ir * 0.54, ir * 0.11, ir * 0.09, ink)
        _draw_slit_eye(screen, x + ir * 0.16, dy - ir * 0.54, ir * 0.11, ir * 0.09, ink)
        # Swinging bone glaive (winds back on telegraph)
        g_ang = facing_angle - t_tele * 0.85
        glaive = _rot_pts([(ir * 0.15, 0), (ir * 1.25, -ir * 0.14), (ir * 1.48, 0), (ir * 1.12, ir * 0.22)], x + ir * 0.35, dy, g_ang)
        _draw_poly_filled(screen, glaive, hi, ink, 2)

    elif enemy_type == "vis":
        # Tall cloaked monolith torso with two armored chest shutters sliding wide open
        slit = ir * (0.08 + 0.42 * t_tele)
        back = [(x - ir * 0.66, dy - ir * 0.84), (x + ir * 0.66, dy - ir * 0.84), (x + ir * 0.78, dy + ir * 0.86), (x, dy + ir * 1.02), (x - ir * 0.78, dy + ir * 0.86)]
        _draw_poly_filled(screen, back, deep, ink, 2)
        # Glowing vertical core beam slit
        core = _diamond(x, dy + ir * 0.04, slit + 2.5, ir * 0.66)
        _draw_poly_filled(screen, core, hi if (t_tele > 0.2 or flash) else (196, 196, 196), ink, 1)
        # Left & right sliding armored chest shutters
        for side in (-1, 1):
            sh = [
                (x + side * slit, dy - ir * 0.72),
                (x + side * (ir * 0.66 + slit * 0.4), dy - ir * 0.56),
                (x + side * (ir * 0.72 + slit * 0.4), dy + ir * 0.68),
                (x + side * slit, dy + ir * 0.76),
            ]
            _draw_poly_filled(screen, sh, mid if side < 0 else (132, 132, 132), ink, 2, highlight=hi)
        # Crown collar chevron
        crown = [(x - ir * 0.54, dy - ir * 0.82), (x, dy - ir * 1.12), (x + ir * 0.54, dy - ir * 0.82), (x, dy - ir * 0.64)]
        _draw_poly_filled(screen, crown, dark, ink, 2)

    elif enemy_type == "boil":
        # Grounded basalt crystal-chimney with 3 splitting stone petals (zero bubble/circle!)
        base = [(x - ir * 0.96, dy + ir * 0.62), (x - ir * 0.62, dy + ir * 0.08), (x + ir * 0.62, dy + ir * 0.08), (x + ir * 0.96, dy + ir * 0.62), (x + ir * 0.56, dy + ir * 0.94), (x - ir * 0.56, dy + ir * 0.94)]
        _draw_poly_filled(screen, base, deep, ink, 2)
        peel = t_tele * 0.58 + 0.08 * math.sin(age * 3.8)
        # Glowing diamond magma-core inside crater
        core = _diamond(x, dy - ir * (0.12 + t_tele * 0.22), ir * (0.34 + t_tele * 0.26), ir * (0.48 + t_tele * 0.28))
        _draw_poly_filled(screen, core, hi if (t_tele > 0.25 or flash) else (208, 208, 208), ink, 1)
        # 3 splitting basalt petals
        for side in (-1, 0, 1):
            ang = side * (0.42 + peel)
            petal = _rot_pts([(-ir * 0.26, ir * 0.42), (-ir * 0.34, -ir * 0.52), (0, -ir * 0.96), (ir * 0.34, -ir * 0.52), (ir * 0.26, ir * 0.42)], x + side * ir * (0.28 + peel * 0.32), dy + ir * 0.16, ang)
            _draw_poly_filled(screen, petal, dark if side != 0 else mid, ink, 2, highlight=hi)
        if t_tele > 0.3:
            for ei in (-1, 0, 1):
                ey = dy - ir * (0.75 + ((age * 2.5 + ei) % 0.8))
                draw_aa_poly(screen, hi, _diamond(x + ei * ir * 0.32, ey, 3.0, 4.5))

    elif enemy_type == "leech":
        for si in range(4, 0, -1):
            wag = math.sin(age * 7.2 - si * 0.95) * ir * 0.24
            sx = x - ca * (si * ir * 0.38) - sa * wag
            sy = dy - sa * (si * ir * 0.38) + ca * wag
            sw = ir * (0.48 - si * 0.08)
            seg = _diamond(sx, sy, ir * 0.34, sw, facing_angle)
            _draw_poly_filled(screen, seg, dark if si % 2 else mid, ink, 2)
        # Serrated buzz-jaw head with 4 pincers
        head = _rot_pts([(ir * 0.64, 0), (ir * 0.08, -ir * 0.54), (-ir * 0.42, -ir * 0.32), (-ir * 0.42, ir * 0.32), (ir * 0.08, ir * 0.54)], x, dy, facing_angle)
        _draw_poly_filled(screen, head, mid, ink, 2, highlight=hi)
        flare = 0.18 + t_tele * 0.44
        for side in (-1, 1):
            p1 = _rot_pts([(ir * 0.38, side * ir * 0.18), (ir * 1.08, side * ir * (0.24 + flare)), (ir * 0.56, side * ir * 0.46)], x, dy, facing_angle)
            _draw_poly_filled(screen, p1, hi, ink, 1)

    elif enemy_type == "shadow_weaver":
        # Horned loom-wraith + 4 orbiting spindle-blades connected by silk lines
        mantle = [(x, dy - ir * 0.92), (x + ir * 0.62, dy - ir * 0.18), (x + ir * 0.82, dy + ir * 0.88), (x, dy + ir * 0.62), (x - ir * 0.82, dy + ir * 0.88), (x - ir * 0.62, dy - ir * 0.18)]
        _draw_poly_filled(screen, mantle, deep, ink, 2, highlight=mid)
        crown = [(x - ir * 0.44, dy - ir * 0.72), (x - ir * 0.58, dy - ir * 1.24), (x, dy - ir * 0.88), (x + ir * 0.58, dy - ir * 1.24), (x + ir * 0.44, dy - ir * 0.72)]
        _draw_poly_filled(screen, crown, mid, ink, 2)
        _draw_slit_eye(screen, x - ir * 0.18, dy - ir * 0.46, ir * 0.14, ir * 0.07, eye_c, 0.3)
        _draw_slit_eye(screen, x + ir * 0.18, dy - ir * 0.46, ir * 0.14, ir * 0.07, eye_c, -0.3)
        for i in range(4):
            a = age * (0.85 + t_tele * 1.6) + i * (math.pi * 0.5)
            orb_r = ir * (1.18 + t_tele * 0.26)
            sx = x + math.cos(a) * orb_r
            sy = dy + math.sin(a) * orb_r
            pygame.draw.line(screen, (112, 112, 112) if t_tele < 0.4 else hi, (int(x), int(dy)), (int(sx), int(sy)), 1)
            sp = _diamond(sx, sy, ir * 0.32, ir * 0.12, facing_angle if t_tele > 0.4 else a)
            _draw_poly_filled(screen, sp, hi, ink, 1)

    elif enemy_type == "whispering_phantom":
        if trail:
            for ti, (tx, ty) in enumerate(trail[-5:]):
                f = (ti + 1) / 6.0
                tw = ir * 0.48 * f
                rib = [(tx, ty - tw), (tx + tw * 0.6, ty), (tx, ty + tw * 1.2), (tx - tw * 0.6, ty)]
                gl_l = int(34 + 62 * f)
                draw_aa_poly(screen, (gl_l, gl_l, gl_l), rib)
        sway = math.sin(age * 3.5) * ir * 0.18
        banner = [(x, dy - ir * 1.02), (x + ir * 0.64, dy - ir * 0.26), (x + ir * 0.48 + sway, dy + ir * 0.96), (x + ir * 0.14, dy + ir * 0.56), (x - ir * 0.12 + sway, dy + ir * 1.06), (x - ir * 0.48, dy + ir * 0.62), (x - ir * 0.64, dy - ir * 0.26)]
        _draw_poly_filled(screen, banner, dark if not flash else hi, ink, 2, highlight=hi)
        mask = _diamond(x, dy - ir * 0.36, ir * 0.36, ir * 0.46)
        _draw_poly_filled(screen, mask, hi, ink, 2)
        _draw_slit_eye(screen, x - ir * 0.13, dy - ir * 0.40, ir * 0.09, ir * 0.05, ink, 0.25)
        _draw_slit_eye(screen, x + ir * 0.13, dy - ir * 0.40, ir * 0.09, ir * 0.05, ink, -0.25)
        halo = [(x - ir * 0.52, dy - ir * 1.12), (x, dy - ir * 1.38 - t_tele * 6), (x + ir * 0.52, dy - ir * 1.12)]
        pygame.draw.lines(screen, hi, False, [(int(p[0]), int(p[1])) for p in halo], 2)

    elif enemy_type == "mimic_double":
        if disguised:
            # Disguised as a sharp relic pedestal prism with subtle breathing crack
            ped = [(x - ir * 0.58, dy + ir * 0.78), (x - ir * 0.46, dy - ir * 0.24), (x + ir * 0.46, dy - ir * 0.24), (x + ir * 0.58, dy + ir * 0.78)]
            _draw_poly_filled(screen, ped, dark, ink, 2, highlight=mid)
            top = [(x - ir * 0.68, dy - ir * 0.24), (x + ir * 0.68, dy - ir * 0.24), (x + ir * 0.54, dy - ir * 0.46), (x - ir * 0.54, dy - ir * 0.46)]
            _draw_poly_filled(screen, top, mid, ink, 2)
            gem = _diamond(x, dy - ir * 0.84 + math.sin(age * 2.4) * 3.0, ir * 0.26, ir * 0.34)
            _draw_poly_filled(screen, gem, hi, ink, 1)
        else:
            # Fractured twin-blade hunter (mirrored angular shoulders + split visor + dual katana wedges)
            stride = math.sin(age * 5.2) * ir * 0.26
            _draw_limb(screen, x - ir * 0.24, dy + ir * 0.34, x - ir * 0.34, dy + ir * 0.68, x - ir * 0.28 + stride, dy + ir * 0.98, deep, ink, 3)
            _draw_limb(screen, x + ir * 0.24, dy + ir * 0.34, x + ir * 0.34, dy + ir * 0.68, x + ir * 0.28 - stride, dy + ir * 0.98, deep, ink, 3)
            coat = [(x - ir * 0.76, dy - ir * 0.22), (x + ir * 0.76, dy - ir * 0.22), (x + ir * 0.52, dy + ir * 0.58), (x, dy + ir * 0.36), (x - ir * 0.52, dy + ir * 0.58)]
            _draw_poly_filled(screen, coat, deep, ink, 2, highlight=hi)
            # Twin angled katana blades
            for side in (-1, 1):
                ba = side * (0.52 - t_tele * 0.38)
                blade = _rot_pts([(0, 0), (side * ir * 1.28, -ir * 0.28), (side * ir * 1.04, ir * 0.06)], x + side * ir * 0.54, dy + ir * 0.04, ba)
                _draw_poly_filled(screen, blade, hi, ink, 2)
            # Split mirrored helm
            for side in (-1, 1):
                half = [(x + side * 2, dy - ir * 0.98), (x + side * ir * 0.48, dy - ir * 0.62), (x + side * ir * 0.34, dy - ir * 0.20), (x + side * 2, dy - ir * 0.26)]
                _draw_poly_filled(screen, half, hi if side < 0 else mid, ink, 2)
            _draw_slit_eye(screen, x - ir * 0.18, dy - ir * 0.56, ir * 0.14, ir * 0.06, eye_c, 0.2)
            _draw_slit_eye(screen, x + ir * 0.18, dy - ir * 0.56, ir * 0.14, ir * 0.06, eye_c, -0.2)

    elif enemy_type == "many_eyed_watcher":
        # Nested counter-rotating angular diamond frames + slit apertures (ZERO round eyes!)
        sp_mult = 1.0 + t_tele * 2.2
        _poly_ring(screen, mid, x, dy, ir * 1.18, sides=6, ang=age * 0.45 * sp_mult, width=2)
        _poly_ring(screen, hi, x, dy, ir * 0.88, sides=4, ang=-age * 0.72 * sp_mult, width=2)
        body = _diamond(x, dy, ir * 0.78, ir * 0.78, math.pi * 0.25)
        _draw_poly_filled(screen, body, deep, ink, 2, highlight=mid)
        # Central & 4 satellite angular slit-apertures
        open_h = ir * (0.14 + t_tele * 0.16)
        _draw_slit_eye(screen, x, dy, ir * 0.36, open_h, hi, 0.0)
        _draw_slit_eye(screen, x, dy, ir * 0.11, open_h * 0.85, ink, 0.0)
        for i in range(4):
            a = i * (math.pi * 0.5) + age * 0.45 * sp_mult
            ex = x + math.cos(a) * ir * 0.54
            ey = dy + math.sin(a) * ir * 0.54
            _draw_slit_eye(screen, ex, ey, ir * 0.15, ir * (0.06 + t_tele * 0.06), eye_c, a)
            ob = _diamond(x + math.cos(a) * ir * 1.18, dy + math.sin(a) * ir * 1.18, ir * 0.14, ir * 0.22, a)
            _draw_poly_filled(screen, ob, hi, ink, 1)

    elif enemy_type == "ash_stalker":
        # Low-slung saw-spine cinder hound
        stride = math.sin(age * 6.4) * ir * 0.32
        crouch = t_tele * ir * 0.18
        for side in (-1, 1):
            _draw_limb(screen, x + side * ir * 0.46, dy + ir * 0.18 + crouch, x + side * ir * 0.62, dy + ir * 0.56, x + side * ir * 0.58 + stride * side, dy + ir * 0.92, dark, ink, 3)
            _draw_limb(screen, x - side * ir * 0.28, dy + ir * 0.22 + crouch, x - side * ir * 0.42, dy + ir * 0.58, x - side * ir * 0.36 - stride * side, dy + ir * 0.92, deep, ink, 2)
        hull = _rot_pts([
            (ir * 1.05, 0),
            (ir * 0.46, -ir * 0.44),
            (-ir * 0.22, -ir * 0.52),
            (-ir * 0.96, -ir * 0.14),
            (-ir * 0.64, ir * 0.36),
            (ir * 0.48, ir * 0.34),
        ], x, dy + crouch, 0.0 if abs(ca) < 0.2 else (0.0 if ca >= 0 else math.pi), 1.0, 1.0)
        _draw_poly_filled(screen, hull, deep, ink, 2, highlight=hi)
        # Saw-blade dorsal spines
        flip = 1.0 if ca >= 0 else -1.0
        for si in range(3):
            sx = x + flip * (ir * (0.28 - si * 0.34))
            fin = [(sx, dy - ir * 0.42 + crouch), (sx - flip * ir * 0.22, dy - ir * 0.84 + crouch), (sx - flip * ir * 0.28, dy - ir * 0.38 + crouch)]
            _draw_poly_filled(screen, fin, hi if si == 0 else mid, ink, 1)
        _draw_slit_eye(screen, x + flip * ir * 0.58, dy - ir * 0.08 + crouch, ir * 0.16, ir * 0.07, eye_c, flip * -0.25)

    elif enemy_type == "obsidian_automaton":
        # Heavy hovering fortress-golem with beveled hex shield-chest & twin piston gauntlets
        chest = [
            (x - ir * 0.52, dy - ir * 0.86),
            (x + ir * 0.52, dy - ir * 0.86),
            (x + ir * 0.84, dy - ir * 0.18),
            (x + ir * 0.56, dy + ir * 0.68),
            (x, dy + ir * 0.92),
            (x - ir * 0.56, dy + ir * 0.68),
            (x - ir * 0.84, dy - ir * 0.18),
        ]
        _draw_poly_filled(screen, chest, dark, ink, 2, highlight=hi)
        inner = [(x - ir * 0.38, dy - ir * 0.52), (x + ir * 0.38, dy - ir * 0.52), (x + ir * 0.52, dy + ir * 0.12), (x, dy + ir * 0.52), (x - ir * 0.52, dy + ir * 0.12)]
        _draw_poly_filled(screen, inner, deep, ink, 1)
        # Visor slit
        pygame.draw.line(screen, hi, (int(x - ir * 0.38), int(dy - ir * 0.34)), (int(x + ir * 0.38), int(dy - ir * 0.34)), 3)
        draw_aa_poly(screen, hi if (t_tele > 0.3 or flash) else mid, _diamond(x, dy + ir * 0.06, ir * 0.20, ir * 0.24))
        # Twin floating piston gauntlets (lift high on telegraph!)
        lift = t_tele * ir * 0.68
        for side in (-1, 1):
            gx = x + side * (ir * 1.12)
            gy = dy + ir * 0.18 - lift + math.sin(age * 3.2 + side) * 3.0
            gaunt = [(gx - ir * 0.26, gy - ir * 0.38), (gx + ir * 0.26, gy - ir * 0.38), (gx + ir * 0.32, gy + ir * 0.32), (gx, gy + ir * 0.48), (gx - ir * 0.32, gy + ir * 0.32)]
            _draw_poly_filled(screen, gaunt, mid, ink, 2, highlight=hi)

    elif enemy_type == "thread_serpent":
        pts_chain = list(trail[-6:]) if trail else [(x - i * ir * 0.42, dy + math.sin(age + i) * 6.0) for i in range(5, 0, -1)]
        for i, (tx, ty) in enumerate(pts_chain):
            f = (i + 1) / float(len(pts_chain) + 1)
            seg = _diamond(tx, ty, ir * 0.46 * f + 3, ir * 0.34 * f + 2, facing_angle + math.sin(age * 2.0 + i) * 0.3)
            _draw_poly_filled(screen, seg, deep if i % 2 else mid, ink, 1)
        # Arrowhead fanged viper skull
        skull = _rot_pts([(ir * 0.98, 0), (ir * 0.12, -ir * 0.62), (-ir * 0.56, -ir * 0.26), (-ir * 0.32, 0), (-ir * 0.56, ir * 0.26), (ir * 0.12, ir * 0.62)], x, dy, facing_angle)
        _draw_poly_filled(screen, skull, hi if flash else (214, 214, 214), ink, 2, highlight=hi)
        _draw_slit_eye(screen, x + ca * ir * 0.22 - sa * ir * 0.22, dy + sa * ir * 0.22 + ca * ir * 0.22, ir * 0.12, ir * 0.06, ink, facing_angle)
        _draw_slit_eye(screen, x + ca * ir * 0.22 + sa * ir * 0.22, dy + sa * ir * 0.22 - ca * ir * 0.22, ir * 0.12, ir * 0.06, ink, facing_angle)

    elif enemy_type == "abyss_leaper":
        # Blade-winged gargoyle predator
        flare = 0.25 + clamp(air_z / 45.0, 0.0, 0.85) + t_tele * 0.45
        for side in (-1, 1):
            wing = [
                (x + side * ir * 0.22, dy - ir * 0.18),
                (x + side * ir * (1.15 + flare * 0.55), dy - ir * (0.72 + flare * 0.35)),
                (x + side * ir * (1.28 + flare * 0.35), dy + ir * 0.18),
                (x + side * ir * 0.62, dy + ir * 0.04),
                (x + side * ir * 0.44, dy + ir * 0.38),
            ]
            _draw_poly_filled(screen, wing, deep, ink, 2, highlight=mid)
        torso = [(x, dy - ir * 0.88), (x + ir * 0.46, dy - ir * 0.22), (x + ir * 0.30, dy + ir * 0.52), (x, dy + ir * 0.78), (x - ir * 0.30, dy + ir * 0.52), (x - ir * 0.46, dy - ir * 0.22)]
        _draw_poly_filled(screen, torso, mid, ink, 2, highlight=hi)
        # Twin scythe talons
        for side in (-1, 1):
            tal = [(x + side * ir * 0.22, dy + ir * 0.52), (x + side * ir * 0.56, dy + ir * 0.96), (x + side * ir * 0.12, dy + ir * 0.82)]
            _draw_poly_filled(screen, tal, hi, ink, 1)
        _draw_slit_eye(screen, x - ir * 0.18, dy - ir * 0.44, ir * 0.13, ir * 0.07, eye_c, 0.38)
        _draw_slit_eye(screen, x + ir * 0.18, dy - ir * 0.44, ir * 0.13, ir * 0.07, eye_c, -0.38)

    elif enemy_type == "mortar_cultist":
        # Heavy iron siege-mortar tube braced behind back
        m_ang = -math.pi * 0.34 - t_tele * 0.18
        tube = _rot_pts([(-ir * 0.22, -ir * 0.22), (ir * 1.18, -ir * 0.26), (ir * 1.18, ir * 0.26), (-ir * 0.22, ir * 0.22)], x + ir * 0.18, dy + ir * 0.06, m_ang)
        _draw_poly_filled(screen, tube, dark, ink, 2, highlight=hi)
        if t_tele > 0.25:
            mx = x + ir * 0.18 + math.cos(m_ang) * ir * 1.26
            my = dy + ir * 0.06 + math.sin(m_ang) * ir * 1.26
            draw_aa_poly(screen, hi, _diamond(mx, my, 4 + t_tele * 6, 4 + t_tele * 6))
        # Tall mitre-cowl robe prism
        robe = [(x - ir * 0.52, dy - ir * 0.16), (x + ir * 0.52, dy - ir * 0.16), (x + ir * 0.72, dy + ir * 0.92), (x - ir * 0.72, dy + ir * 0.92)]
        _draw_poly_filled(screen, robe, deep, ink, 2, highlight=mid)
        stole = [(x - ir * 0.18, dy - ir * 0.16), (x + ir * 0.18, dy - ir * 0.16), (x + ir * 0.12, dy + ir * 0.86), (x - ir * 0.12, dy + ir * 0.86)]
        _draw_poly_filled(screen, stole, hi if flash else (202, 202, 202), ink, 1)
        mitre = [(x, dy - ir * 1.22), (x + ir * 0.44, dy - ir * 0.54), (x + ir * 0.32, dy - ir * 0.14), (x - ir * 0.32, dy - ir * 0.14), (x - ir * 0.44, dy - ir * 0.54)]
        _draw_poly_filled(screen, mitre, mid, ink, 2, highlight=hi)
        _draw_slit_eye(screen, x - ir * 0.14, dy - ir * 0.44, ir * 0.10, ir * 0.05, eye_c)
        _draw_slit_eye(screen, x + ir * 0.14, dy - ir * 0.44, ir * 0.10, ir * 0.05, eye_c)

    elif enemy_type == "cinder_bomber":
        # Hunched carrier with faceted octagonal powder-keg prism (ZERO round bomb!)
        stride = math.sin(age * 6.2) * ir * 0.28
        _draw_limb(screen, x - ir * 0.24, dy + ir * 0.38, x - ir * 0.32, dy + ir * 0.68, x - ir * 0.28 + stride, dy + ir * 0.96, dark, ink, 3)
        _draw_limb(screen, x + ir * 0.24, dy + ir * 0.38, x + ir * 0.32, dy + ir * 0.68, x + ir * 0.28 - stride, dy + ir * 0.96, dark, ink, 3)
        pulse = 1.0 + t_tele * 0.22 * (1.0 if int(age * 10) % 2 == 0 else -0.3)
        keg_r = ir * 0.78 * pulse
        keg = [(x + math.cos(math.pi / 8.0 + i * math.pi / 4.0) * keg_r, dy - ir * 0.12 + math.sin(math.pi / 8.0 + i * math.pi / 4.0) * keg_r) for i in range(8)]
        k_fill = hi if (flash or (t_tele > 0.55 and int(age * 14) % 2 == 0)) else deep
        _draw_poly_filled(screen, keg, k_fill, ink, 2, highlight=hi)
        # Iron cross-straps on keg
        pygame.draw.line(screen, mid, (int(x - keg_r * 0.7), int(dy - ir * 0.12)), (int(x + keg_r * 0.7), int(dy - ir * 0.12)), 2)
        pygame.draw.line(screen, mid, (int(x), int(dy - ir * 0.12 - keg_r * 0.7)), (int(x), int(dy - ir * 0.12 + keg_r * 0.7)), 2)
        # Glowing hazard diamond
        draw_aa_poly(screen, hi, _diamond(x, dy - ir * 0.12, ir * (0.24 + t_tele * 0.12), ir * (0.24 + t_tele * 0.12)))
        # Fuse chimney & flickering diamond spark
        fuse = [(x - ir * 0.16, dy - ir * 0.86), (x + ir * 0.16, dy - ir * 0.86), (x + ir * 0.10, dy - ir * 1.14), (x - ir * 0.10, dy - ir * 1.14)]
        _draw_poly_filled(screen, fuse, mid, ink, 1)
        sp_s = 3.5 + (age * 4 % 3.5) + t_tele * 5.0
        draw_aa_poly(screen, hi, _diamond(x, dy - ir * 1.24, sp_s, sp_s, age * 2.5))

    elif enemy_type == "pulse_sentinel":
        # Floating split diamond pylon + 3 orbiting shield-plates
        gap = ir * (0.08 + t_tele * 0.24)
        top_p = [(x, dy - ir * 0.96 - gap), (x + ir * 0.44, dy - gap), (x, dy - ir * 0.16 - gap), (x - ir * 0.44, dy - gap)]
        bot_p = [(x, dy + ir * 0.96 + gap), (x + ir * 0.44, dy + gap), (x, dy + ir * 0.16 + gap), (x - ir * 0.44, dy + gap)]
        _draw_poly_filled(screen, top_p, hi if flash else (212, 212, 212), ink, 2, highlight=hi)
        _draw_poly_filled(screen, bot_p, mid, ink, 2)
        draw_aa_poly(screen, hi, _diamond(x, dy, ir * (0.20 + t_tele * 0.18), ir * (0.20 + t_tele * 0.18), age * 1.5))
        for i in range(3):
            a = age * (0.9 + t_tele * 1.8) + i * (2.0 * math.pi / 3.0)
            dist = ir * (0.92 + t_tele * 0.42)
            px = x + math.cos(a) * dist
            py = dy + math.sin(a) * dist
            sh = _rot_pts([(-ir * 0.12, -ir * 0.36), (ir * 0.16, -ir * 0.22), (ir * 0.16, ir * 0.22), (-ir * 0.12, ir * 0.36)], px, py, a)
            _draw_poly_filled(screen, sh, dark if not flash else hi, ink, 2, highlight=hi)

    else:
        # Fallback angular octahedron (never a circle)
        pts = [(x + math.cos(i * math.pi / 3.0) * ir * 0.85, dy + math.sin(i * math.pi / 3.0) * ir * 0.85) for i in range(6)]
        _draw_poly_filled(screen, pts, mid, ink, 2, highlight=hi)
        _draw_slit_eye(screen, x - ir * 0.22, dy - ir * 0.12, ir * 0.14, ir * 0.08, eye_c)
        _draw_slit_eye(screen, x + ir * 0.22, dy - ir * 0.12, ir * 0.14, ir * 0.08, eye_c)

    # Hurt fracture cracks & white impact shock diamond overlaid briefly on hit flash
    if flash:
        _poly_ring(screen, (254, 254, 254), x, dy, ir * 1.32, sides=4, ang=math.pi * 0.25, width=2)
        pygame.draw.line(screen, (14, 14, 14), (int(x - ir * 0.46), int(dy - ir * 0.30)), (int(x + ir * 0.08), int(dy + ir * 0.12)), 2)
        pygame.draw.line(screen, (14, 14, 14), (int(x + ir * 0.08), int(dy + ir * 0.12)), (int(x + ir * 0.44), int(dy - ir * 0.20)), 2)

"""
DARKVAULT («Подземелье Тьмы») — процедурные крупные многосоставные НЕ-КРУГОВЫЕ
силуэты для всех 66 боссов: сложная гранёная геометрия, подвижные конечности,
створки, короны, крылья, сегменты, визуальная смена 3 фаз боя и чёткий телеграф
атак.

СТРОГО БЕЗ КРУГОВ И ОВАЛОВ (только полигоны, клинья, ромбы и сегменты).
"""

import math
import pygame

from settings import clamp, draw_aa_poly, get_glow_surf


def _rot(pts, cx, cy, ang, sx=1.0, sy=1.0):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + (px * sx) * ca - (py * sy) * sa, cy + (px * sx) * sa + (py * sy) * ca) for px, py in pts]


def _diamond(cx, cy, rx, ry, ang=0.0):
    return _rot([(0, -ry), (rx, 0), (0, ry), (-rx, 0)], cx, cy, ang)


def _smooth_poly(pts, ratio=0.14):
    n = len(pts)
    if n < 3 or n > 14:
        return pts
    r = max(0.05, min(0.22, ratio))
    out = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        out.append((x0 + (x1 - x0) * r, y0 + (y1 - y0) * r))
        out.append((x0 + (x1 - x0) * (1.0 - r), y0 + (y1 - y0) * (1.0 - r)))
    return out


def _inset(pts, factor=0.78):
    n = len(pts)
    if n < 3:
        return pts
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    return [(cx + (px - cx) * factor, cy + (py - cy) * factor - 0.8) for px, py in pts]


def _poly(screen, pts, fill, edge=(9, 9, 9), edge_w=2, hi_edge=None, smooth=True):
    s_pts = _smooth_poly(pts, 0.15) if (smooth and len(pts) >= 4) else pts
    draw_aa_poly(screen, fill, s_pts)
    if len(s_pts) >= 4 and isinstance(fill, (tuple, list)) and len(fill) >= 3:
        lum = int(fill[0])
        if 22 <= lum <= 232:
            bevel_l = min(248, lum + 17)
            draw_aa_poly(screen, (bevel_l, bevel_l, bevel_l), _inset(s_pts, 0.74))
    if hi_edge is not None and len(pts) >= 3:
        hi_pts = s_pts[:4] if (smooth and len(s_pts) >= 4) else pts[:2]
        pygame.draw.aalines(screen, hi_edge, False, hi_pts)
    if edge is not None and edge_w > 0:
        if edge_w >= 2:
            pygame.draw.polygon(screen, edge, [(int(p[0]), int(p[1])) for p in s_pts], max(1, edge_w - 1))
        pygame.draw.aalines(screen, edge, True, s_pts)


def _poly_ring(screen, col, cx, cy, rad, sides=6, ang=0.0, width=2):
    pts = [
        (cx + math.cos(ang + i * 2.0 * math.pi / sides) * rad,
         cy + math.sin(ang + i * 2.0 * math.pi / sides) * rad)
        for i in range(sides)
    ]
    w_i = max(1, int(width))
    if w_i <= 1:
        pygame.draw.aalines(screen, col, True, pts)
    else:
        pygame.draw.polygon(screen, col, [(int(px), int(py)) for px, py in pts], w_i)
        pygame.draw.aalines(screen, col, True, pts)


def _limb(screen, x0, y0, xm, ym, x1, y1, col, ink=(9, 9, 9), w=3):
    wi = max(2, int(round(w)))
    pygame.draw.line(screen, ink, (int(x0), int(y0)), (int(xm), int(ym)), wi + 2)
    pygame.draw.line(screen, ink, (int(xm), int(ym)), (int(x1), int(y1)), wi + 2)
    pygame.draw.line(screen, col, (int(x0), int(y0)), (int(xm), int(ym)), wi)
    pygame.draw.line(screen, col, (int(xm), int(ym)), (int(x1), int(y1)), wi)
    draw_aa_poly(screen, col, _diamond(xm, ym, wi * 0.85, wi * 0.85))


def _slit(screen, cx, cy, w, h, col, ang=0.0, ink=(8, 8, 8)):
    draw_aa_poly(screen, ink, _diamond(cx, cy, w + 1.4, h + 1.2, ang))
    draw_aa_poly(screen, col, _diamond(cx, cy, w, h, ang))


def _b(chassis, crown="none", jaw="split", append="none", eyes="dual", form_ru="", form_en=""):
    return {
        "chassis": chassis,
        "crown": crown,
        "jaw": jaw,
        "append": append,
        "eyes": eyes,
        "form_ru": form_ru,
        "form_en": form_en,
    }


# Unique modular silhouette recipe for ALL 66 bosses in PLAYABLE_BOSS_KEYS
BOSS_SILHOUETTES = {
    "monstro": _b("behemoth", "crack", "fangs", "pillars", "dual", "Расколотый челюстной колосс-глыба", "Split-jaw angular monolith colossus"),
    "duke": _b("reliquary", "spikes", "shutter", "drones", "tri", "Ребристый улей-клетка с парящими роевиками", "Caged rib-reliquary with orbiting drones"),
    "larry": _b("leviathan", "crest", "mandible", "fins", "dual", "Бронированный многозвенный змей-таран", "Armored multi-segment battering wyrm"),
    "gemini": _b("conjoined", "horn_l", "split", "chain", "dual", "Сдвоенные угловатые стражи на цепи", "Tethered angular twin sentinels"),
    "famine": _b("cavalier", "skull_crown", "grim", "scythe", "hollow", "Костяной всадник на клиновидном скакуне", "Skeletal rider atop a wedge-steed"),
    "steven": _b("conjoined", "prism", "grim", "chain", "asym", "Спаренные призмы-близнецы со швом", "Conjoined angular twin prisms"),
    "dingle": _b("battering_ram", "triple_horn", "visor", "exhaust", "dual", "Трёхрогий клин-таран с соплами рывка", "Triple-horned wedge ram with vents"),
    "dangle": _b("battering_ram", "saw_crest", "fangs", "exhaust", "tri", "Пилогребневый таран с острыми щитками", "Saw-crested ram with side blades"),
    "little_horn": _b("archfiend", "twin_horn", "grin", "orbs", "dual", "Двурогий бес-монолит с гранатами-призмами", "Twin-horned imp monolith with prism bombs"),
    "haunt": _b("sovereign_wraith", "tattered", "maw", "lanterns", "tri", "Призрачный соборный плащ с тремя фонарями", "Cathedral-cloak wraith with orbiting lanterns"),
    "gurglings": _b("battering_ram", "twin_fin", "fangs", "blades", "dual", "Парный зубастый клин-перехватчик", "Twin-finned serrated wedge charger"),
    "turdlings": _b("battering_ram", "spikes", "shutter", "drones", "dual", "Шипастый осадный блок с минами-осколками", "Spiked siege-wedge releasing shard mines"),
    "widow": _b("arachnid_titan", "hourglass", "mandible", "legs8", "quad", "Восьминогий арахнид-костолом с косами", "Eight-legged scythe-limbed arachnid titan"),
    "pin": _b("leviathan", "needle", "mandible", "none", "visor", "Иглоносый подземный червь-бур", "Needle-prowed burrowing drill-wyrm"),
    "blight_ovum": _b("conjoined", "tattered", "grim", "chain", "hollow", "Связанные костяной цепью теневые оболочки", "Shadow husks bound by a bone chain"),
    "rag_man": _b("sovereign_wraith", "mitre", "bandaged", "spindles", "dual", "Перебинтованный жрец с веретёнами", "Bandaged mitre-priest with orbiting spindles"),
    "chub": _b("leviathan", "plow", "fangs", "fins", "dual", "Тяжёлый сегментный отвал-пожиратель", "Heavy segmented plow-jaw leviathan"),
    "gurdy": _b("fortress_altar", "spikes", "maw", "cannons", "tri", "Трёхъярусный алтарь-бастион с орудиями", "Multi-tiered siege altar with side cannons"),
    "gurdy_jr": _b("battering_ram", "crown", "fangs", "blades", "tri", "Рикошетящий восьмигранный таран-резак", "Ricocheting faceted cutter-ram"),
    "mega_maw": _b("archfiend", "iron_gate", "maw", "pillars", "quad", "Огромная челюсть-врата с клыками-клиньями", "Colossal gated-jaw archfiend"),
    "mega_fatty": _b("behemoth", "iron_band", "maw", "gauntlets", "dual", "Тяжелобронный молотобоец-глыба", "Heavy-plated hammer-fisted behemoth"),
    "the_gate": _b("archfiend", "antlers", "shutter", "pillars", "tri", "Рогатые врата склепа с поршневыми створами", "Antlered crypt-gate with piston shutters"),
    "pestilence": _b("cavalier", "plague_beak", "visor", "censer", "dual", "Чумной всадник с гранёным клювом и кадилом", "Plague-beaked rider bearing an angular censer"),
    "peep": _b("behemoth", "crack", "split", "orbs", "asym", "Надзиратель-глыба с двумя парящими призмами", "Monolith warden with twin orbiting prism eyes"),
    "carrion_queen": _b("leviathan", "crown", "mandible", "shield_back", "tri", "Коронованная сороконожка с бронещитом", "Crowned centipede with armored dorsal plates"),
    "wretched": _b("arachnid_titan", "twin_horn", "fangs", "legs8", "six", "Изувеченный арахнид-жнец с 6 щелями-глазами", "Six-slit mangled reaper arachnid"),
    "husk": _b("reliquary", "skull_crown", "shutter", "drones", "hollow", "Полый костяной саркофаг-улей", "Hollow skeletal sarcophagus-hive"),
    "polycephalus": _b("sovereign_wraith", "triple_horn", "split", "pillars", "six", "Трёхглавый буровой обелиск склепа", "Tri-crowned burrowing crypt obelisk"),
    "big_horn": _b("archfiend", "giant_horns", "maw", "gauntlets", "dual", "Исполин с массивными рогами и молотами", "Giant-horned colossus with floating gauntlets"),
    "rag_mega": _b("sovereign_wraith", "halo_chev", "bandaged", "orbs", "tri", "Высший ткач-жрец с тремя сферами-призмами", "High rag-weaver with three prism orbs"),
    "sisters_vis": _b("conjoined", "mitre", "shutter", "chain", "visor", "Парные монолиты-створки с лучевыми щелями", "Paired split-chest beam monoliths"),
    "dark_one": _b("archfiend", "twin_horn", "visor", "wings_bat", "dual", "Крылатый рыцарь тьмы с лезвиями-крыльями", "Blade-winged dark knight archfiend"),
    "adversary": _b("archfiend", "antlers", "fangs", "wings_bat", "tri", "Рогатый каратель с серным визором", "Antlered punisher with radiant visor"),
    "frail": _b("leviathan", "skull_crown", "mandible", "blades", "hollow", "Костяной змей с отрывающимися рёбрами", "Skeletal wyrm with flaring rib-blades"),
    "brownie": _b("behemoth", "saw_crest", "grin", "drones", "dual", "Зазубренный шлаковый колосс с роем", "Jagged slag colossus trailing shards"),
    "stain": _b("sovereign_wraith", "crack", "maw", "tentacles", "quad", "Тёмный капюшон-колодец с острыми щупальцами", "Shadow well-wraith with angular tendrils"),
    "forsaken": _b("sovereign_wraith", "skull_crown", "grim", "wings_bone", "hollow", "Костяной призрак с крыльями из рёбер", "Hollow bone-wraith with rib-wings"),
    "fistula": _b("fractal_core", "spikes", "none", "blades", "tri", "Сцепленный многогранник, распадающийся на клинья", "Interlocking polyhedron splitting into wedges"),
    "blastocyst": _b("fractal_core", "prism", "none", "orbs", "quad", "Двойная кристаллическая капсула-фрактал", "Nested crystalline fractal capsule"),
    "war": _b("cavalier", "iron_gate", "visor", "glaive", "dual", "Осадный всадник войны с тяжёлой глефой", "Siege horseman wielding a heavy glaive"),
    "death": _b("cavalier", "skull_crown", "grim", "scythe", "hollow", "Бледный всадник смерти с огромной косой", "Pale reaper horseman with massive scythe"),
    "mom": _b("fortress_altar", "crown", "shutter", "pillars", "quad", "Монументальная стена-алтарь с падающим молотом", "Monumental throne-wall with crushing stamp"),
    "moms_heart": _b("cathedral_heart", "halo_chev", "shutter", "cannons", "quad", "Подвешенное гранёное сердце-реактор в рёбрах", "Suspended faceted rib-reactor heart"),
    "it_lives": _b("cathedral_heart", "triple_horn", "maw", "tentacles", "six", "Пульсирующий костяной кристалл с щупальцами", "Pulsing bone crystal with angular tendrils"),
    "satan": _b("archfiend", "giant_horns", "fangs", "wings_bat", "tri", "Владыка бездны с шестью лезвийными крыльями", "Abyssal lord with massive jagged wings"),
    "isaac_boss": _b("seraph_titan", "halo_chev", "grim", "wings_ang", "dual", "Отражённый ангел-призма с парными крыльями", "Mirrored prism angel with twin blade-wings"),
    "blue_baby": _b("seraph_titan", "crack", "grim", "wings_ang", "hollow", "Расколотый бледный серафим с веером перьев", "Fractured pale seraph with fan of shards"),
    "the_lamb": _b("archfiend", "antlers", "skull", "scythe", "hollow", "Костяной агнец-монумент с рогами-клинками", "Skeletal horned monument with dual blades"),
    "mega_satan": _b("cathedral_heart", "giant_horns", "maw", "gauntlets", "six", "Чёрный соборный череп с двумя молотами-руками", "Cathedral skull colossus with twin gauntlets"),
    "hush": _b("cathedral_heart", "iron_band", "shutter", "cannons", "dual", "Безмолвная плита-бастион с щелевыми бойницами", "Silent bastion slab with armored gun-slits"),
    "delirium": _b("cathedral_heart", "prism", "split", "spindles", "six", "Сломанная многогранная матрица-хаос", "Glitching fractured polyhedral chaos matrix"),
    "uriel": _b("seraph_titan", "halo_chev", "visor", "wings_ang", "dual", "Архангел-страж со световым ромбом и копьём", "Guardian archangel with radiant lance"),
    "gabriel": _b("seraph_titan", "crown", "visor", "wings_ang", "tri", "Коронованный архангел с 4 лезвийными крыльями", "Crowned archangel with 4 razor wings"),
    "fallen": _b("archfiend", "twin_horn", "grim", "wings_bat", "dual", "Падший клинок-серафим с чёрными крыльями", "Fallen blade-seraph with obsidian wings"),
    "headless_horseman": _b("cavalier", "none", "none", "scythe", "none", "Безголовый всадник с парящей маской-призмой", "Headless rider with orbiting prism-head"),
    "krampus": _b("archfiend", "antlers", "fangs", "wings_bat", "dual", "Рогатый демон перекрёстных серных лучей", "Antlered demon of cross-brimstone beams"),
    "lust": _b("battering_ram", "twin_fin", "grin", "blades", "dual", "Стремительный клин-берсерк с парными серпами", "High-speed berserk wedge with twin sickles"),
    "wrath": _b("sovereign_wraith", "iron_band", "grim", "orbs", "dual", "Осадный подрывник с гранёными бомбами", "Siege sapper bearing faceted powder prisms"),
    "gluttony": _b("fortress_altar", "crack", "maw", "pillars", "dual", "Раскрытый грудной алтарь с лучевой щелью", "Split-torso altar with heavy beam slit"),
    "greed": _b("sovereign_wraith", "crown", "grin", "orbs", "asym", "Коронованный казначей с залпом ромбов-монет", "Crowned treasurer launching diamond coins"),
    "sloth": _b("reliquary", "tattered", "shutter", "drones", "hollow", "Обветшалая клетка-улей с ядовитыми створами", "Decayed cage-hive with venom shutters"),
    "envy": _b("fractal_core", "crack", "grin", "none", "dual", "Трескающийся кристалл-осколок (3 деления)", "Cracking shard-crystal (splits 3 times)"),
    "pride": _b("cathedral_heart", "crown", "visor", "spindles", "quad", "Диагональная корона-призма с 4 лучами", "Diagonal crown-prism firing 4-way beams"),
    "eclipse_warden": _b("cathedral_heart", "halo_chev", "visor", "blades", "visor", "Страж Затмения — гранёное кольцо-монолит", "Eclipse Warden — faceted ring monolith"),
    "void_architect": _b("cathedral_heart", "prism", "shutter", "spindles", "quad", "Архитектор Пустоты — парящий геометр-храм", "Void Architect — floating geometric temple"),
    "pale_seraph": _b("seraph_titan", "crown", "visor", "wings_six", "tri", "Шестикрылый Бледный Серафим с алмазом чела", "Six-winged Pale Seraph with brow diamond"),
}


def get_boss_form_meta(boss_key, lang="ru"):
    cfg = BOSS_SILHOUETTES.get(boss_key, BOSS_SILHOUETTES["monstro"])
    return cfg["form_en"] if lang == "en" else cfg["form_ru"]


def _draw_crown(screen, crown, cx, top_y, r, hi, mid, dark, ink, wp, age):
    if crown == "none":
        return
    lift = wp * r * 0.14
    y = top_y - lift
    if crown == "twin_horn":
        for s in (-1, 1):
            _poly(screen, [(cx + s * r * 0.28, y + r * 0.14), (cx + s * r * 0.82, y - r * 0.44), (cx + s * r * 0.48, y + r * 0.22)], hi, ink, 2)
    elif crown == "giant_horns":
        for s in (-1, 1):
            _poly(screen, [(cx + s * r * 0.30, y + r * 0.22), (cx + s * r * 1.06, y - r * 0.36), (cx + s * r * 0.94, y - r * 0.78), (cx + s * r * 0.56, y - r * 0.12)], hi, ink, 2)
    elif crown == "antlers":
        for s in (-1, 1):
            pts = [(cx + s * r * 0.24, y + r * 0.12), (cx + s * r * 0.64, y - r * 0.48), (cx + s * r * 0.94, y - r * 0.62)]
            pygame.draw.lines(screen, ink, False, [(int(p[0]), int(p[1])) for p in pts], 5)
            pygame.draw.lines(screen, hi, False, [(int(p[0]), int(p[1])) for p in pts], 3)
            pygame.draw.line(screen, hi, (int(cx + s * r * 0.52), int(y - r * 0.32)), (int(cx + s * r * 0.38), int(y - r * 0.66)), 2)
    elif crown in ("crown", "skull_crown"):
        pts = [
            (cx - r * 0.46, y + r * 0.12),
            (cx - r * 0.54, y - r * 0.32),
            (cx - r * 0.20, y - r * 0.08),
            (cx, y - r * 0.44),
            (cx + r * 0.20, y - r * 0.08),
            (cx + r * 0.54, y - r * 0.32),
            (cx + r * 0.46, y + r * 0.12),
        ]
        _poly(screen, pts, hi if crown == "crown" else (228, 228, 228), ink, 2)
    elif crown == "triple_horn":
        for ox, hy in ((-0.42, -0.34), (0.0, -0.52), (0.42, -0.34)):
            _poly(screen, [(cx + (ox - 0.14) * r, y + r * 0.1), (cx + ox * r, y + hy * r), (cx + (ox + 0.14) * r, y + r * 0.1)], hi, ink, 2)
    elif crown == "mitre":
        _poly(screen, [(cx, y - r * 0.62), (cx + r * 0.38, y - r * 0.06), (cx + r * 0.28, y + r * 0.18), (cx - r * 0.28, y + r * 0.18), (cx - r * 0.38, y - r * 0.06)], mid, ink, 2, hi)
    elif crown == "halo_chev":
        pts = [(cx - r * 0.68, y - r * 0.06), (cx, y - r * 0.54 - math.sin(age * 2.5) * 4), (cx + r * 0.68, y - r * 0.06)]
        pygame.draw.lines(screen, hi, False, [(int(p[0]), int(p[1])) for p in pts], 3)
        draw_aa_poly(screen, hi, _diamond(cx, y - r * 0.28, r * 0.14, r * 0.18))
    elif crown == "prism":
        draw_aa_poly(screen, hi, _diamond(cx, y - r * 0.28 + math.sin(age * 3.0) * 3, r * 0.22, r * 0.34))
        _poly_ring(screen, mid, cx, y - r * 0.28, r * 0.36, sides=4, ang=age * 0.8, width=1)
    elif crown in ("spikes", "saw_crest"):
        for i in range(-2, 3):
            sx = cx + i * r * 0.20
            sh = r * (0.38 if i == 0 else (0.28 if abs(i) == 1 else 0.18))
            _poly(screen, [(sx - r * 0.09, y + r * 0.10), (sx, y - sh), (sx + r * 0.09, y + r * 0.10)], mid, ink, 1)
    elif crown == "iron_gate":
        _poly(screen, [(cx - r * 0.52, y + r * 0.10), (cx - r * 0.52, y - r * 0.30), (cx + r * 0.52, y - r * 0.30), (cx + r * 0.52, y + r * 0.10)], dark, ink, 2, hi)
        for bx in (-0.32, -0.10, 0.10, 0.32):
            pygame.draw.line(screen, hi, (int(cx + bx * r), int(y - r * 0.30)), (int(cx + bx * r), int(y + r * 0.10)), 2)
    elif crown == "iron_band":
        _poly(screen, [(cx - r * 0.58, y - r * 0.04), (cx + r * 0.58, y - r * 0.04), (cx + r * 0.52, y + r * 0.14), (cx - r * 0.52, y + r * 0.14)], hi, ink, 2)
    elif crown == "plague_beak":
        _poly(screen, [(cx - r * 0.28, y + r * 0.18), (cx, y - r * 0.32), (cx + r * 0.28, y + r * 0.18)], hi, ink, 2)
    elif crown == "twin_fin":
        for s in (-1, 1):
            _poly(screen, [(cx + s * r * 0.16, y + r * 0.10), (cx + s * r * 0.58, y - r * 0.34), (cx + s * r * 0.42, y + r * 0.16)], mid, ink, 2)
    elif crown == "hourglass":
        _poly(screen, [(cx - r * 0.20, y - r * 0.26), (cx + r * 0.20, y - r * 0.26), (cx, y - r * 0.04), (cx + r * 0.20, y + r * 0.18), (cx - r * 0.20, y + r * 0.18), (cx, y - r * 0.04)], hi, ink, 1)


def _draw_eyes(screen, eyes, cx, cy, r, eye_c, ink, look_x, look_y, wp):
    if eyes == "none":
        return
    ox = clamp(look_x, -1.0, 1.0) * r * 0.10
    oy = clamp(look_y, -1.0, 1.0) * r * 0.06
    h_mult = 1.0 + wp * 0.45
    if eyes == "dual":
        _slit(screen, cx - r * 0.26 + ox, cy + oy, r * 0.16, r * 0.08 * h_mult, eye_c, 0.22, ink)
        _slit(screen, cx + r * 0.26 + ox, cy + oy, r * 0.16, r * 0.08 * h_mult, eye_c, -0.22, ink)
    elif eyes == "hollow":
        _slit(screen, cx - r * 0.24 + ox, cy + oy, r * 0.16, r * 0.12, ink, 0.15, eye_c)
        _slit(screen, cx + r * 0.24 + ox, cy + oy, r * 0.16, r * 0.12, ink, -0.15, eye_c)
        if wp > 0.25:
            draw_aa_poly(screen, eye_c, _diamond(cx - r * 0.24 + ox, cy + oy, 2.8, 4.0))
            draw_aa_poly(screen, eye_c, _diamond(cx + r * 0.24 + ox, cy + oy, 2.8, 4.0))
    elif eyes == "tri":
        _slit(screen, cx - r * 0.28 + ox, cy + oy, r * 0.14, r * 0.07 * h_mult, eye_c, 0.24, ink)
        _slit(screen, cx + r * 0.28 + ox, cy + oy, r * 0.14, r * 0.07 * h_mult, eye_c, -0.24, ink)
        _slit(screen, cx + ox, cy - r * 0.19 + oy, r * 0.12, r * 0.09 * h_mult, eye_c, 0.0, ink)
    elif eyes == "quad":
        for ex, ey in ((-0.32, -0.05), (-0.12, 0.04), (0.12, 0.04), (0.32, -0.05)):
            _slit(screen, cx + ex * r + ox, cy + ey * r + oy, r * 0.10, r * 0.06 * h_mult, eye_c, 0.0, ink)
    elif eyes == "six":
        for ex, ey in ((-0.36, -0.10), (-0.18, -0.02), (0.0, -0.14), (0.18, -0.02), (0.36, -0.10), (0.0, 0.06)):
            _slit(screen, cx + ex * r + ox, cy + ey * r + oy, r * 0.09, r * 0.055 * h_mult, eye_c, 0.0, ink)
    elif eyes == "visor":
        vw = r * (0.48 + wp * 0.12)
        _poly(screen, [(cx - vw, cy + oy), (cx, cy - r * 0.08 * h_mult + oy), (cx + vw, cy + oy), (cx, cy + r * 0.08 * h_mult + oy)], eye_c, ink, 1)
    elif eyes == "asym":
        _slit(screen, cx - r * 0.24 + ox, cy - r * 0.04 + oy, r * 0.18, r * 0.11 * h_mult, eye_c, -0.18, ink)
        _slit(screen, cx + r * 0.26 + ox, cy + r * 0.04 + oy, r * 0.11, r * 0.06 * h_mult, eye_c, 0.26, ink)


def _draw_wings(screen, kind, cx, cy, r, hi, mid, dark, ink, age, wp, phase):
    flap = math.sin(age * 3.8) * 0.16 + wp * 0.28
    pairs = 3 if kind == "wings_six" else (2 if (phase >= 3 and kind == "wings_ang") else 1)
    for pi in range(pairs):
        y_off = (pi - (pairs - 1) * 0.5) * r * 0.34
        span = r * (1.72 - pi * 0.18 + flap * 0.45)
        for s in (-1, 1):
            if kind == "wings_bat":
                pts = [
                    (cx + s * r * 0.45, cy + y_off - r * 0.18),
                    (cx + s * span, cy + y_off - r * (0.86 + flap)),
                    (cx + s * (span * 0.96), cy + y_off + r * 0.22),
                    (cx + s * (span * 0.62), cy + y_off - r * 0.02),
                    (cx + s * (span * 0.46), cy + y_off + r * 0.36),
                ]
                _poly(screen, pts, dark, ink, 2, hi)
            elif kind == "wings_bone":
                for fi in range(3):
                    a = s * (0.35 + fi * 0.34 - flap * 0.4)
                    bone = _rot([(0, 0), (s * r * (1.28 - fi * 0.18), -r * 0.18), (s * r * (1.02 - fi * 0.18), r * 0.04)], cx + s * r * 0.42, cy + y_off, a)
                    _poly(screen, bone, hi if fi == 0 else mid, ink, 2)
            else:
                # Geometric feathered blade-wings (seraph / archangel)
                pts = [
                    (cx + s * r * 0.42, cy + y_off - r * 0.14),
                    (cx + s * span, cy + y_off - r * (0.74 + flap)),
                    (cx + s * (span * 0.88), cy + y_off - r * 0.18),
                    (cx + s * (span * 0.98), cy + y_off + r * 0.14),
                    (cx + s * (span * 0.56), cy + y_off + r * 0.28),
                ]
                _poly(screen, pts, hi if pi == 0 else mid, ink, 2, (254, 254, 254))


def _draw_appendages(screen, append, cx, cy, r, hi, mid, dark, deep, ink, age, wp, phase):
    if append in ("wings_bat", "wings_ang", "wings_six", "wings_bone"):
        _draw_wings(screen, append, cx, cy, r, hi, mid, dark, ink, age, wp, phase)
    elif append == "gauntlets":
        lift = wp * r * 0.65
        for s in (-1, 1):
            gx = cx + s * r * (1.26 + wp * 0.12)
            gy = cy + r * 0.18 - lift + math.sin(age * 2.8 + s) * 5.0
            g = [(gx - r * 0.30, gy - r * 0.40), (gx + r * 0.30, gy - r * 0.40), (gx + r * 0.38, gy + r * 0.28), (gx, gy + r * 0.52), (gx - r * 0.38, gy + r * 0.28)]
            _poly(screen, g, mid, ink, 2, hi)
            pygame.draw.line(screen, hi, (int(gx - r * 0.22), int(gy + r * 0.16)), (int(gx + r * 0.22), int(gy + r * 0.16)), 2)
    elif append in ("orbs", "lanterns", "drones", "spindles"):
        cnt = 3 + (1 if phase >= 3 else 0)
        for i in range(cnt):
            a = age * (0.85 + wp * 1.6 + phase * 0.2) + i * (2.0 * math.pi / cnt)
            dist = r * (1.28 + wp * 0.22)
            ox, oy = cx + math.cos(a) * dist, cy + math.sin(a) * dist
            if append == "spindles":
                pygame.draw.line(screen, (112, 112, 112) if wp < 0.3 else hi, (int(cx), int(cy)), (int(ox), int(oy)), 1)
                _poly(screen, _diamond(ox, oy, r * 0.28, r * 0.11, a), hi, ink, 1)
            elif append == "lanterns":
                _poly(screen, [(ox - 6, oy - 9), (ox + 6, oy - 9), (ox + 8, oy + 7), (ox, oy + 12), (ox - 8, oy + 7)], deep, ink, 2, hi)
                draw_aa_poly(screen, hi, _diamond(ox, oy, 4, 5))
            else:
                _poly(screen, _diamond(ox, oy, r * 0.19, r * 0.19, a * 1.5), hi if i % 2 == 0 else mid, ink, 2)
    elif append == "pillars":
        for s in (-1, 1):
            px = cx + s * r * (1.06 + wp * 0.14)
            py = cy + math.sin(age * 2.2 + s) * 3.0
            _poly(screen, [(px - r * 0.16, py - r * 0.62), (px + r * 0.16, py - r * 0.62), (px + r * 0.20, py + r * 0.62), (px - r * 0.20, py + r * 0.62)], dark, ink, 2, hi)
    elif append == "cannons":
        for s in (-1, 1):
            for oy in (-0.28, 0.28):
                bar = [(cx + s * r * 0.70, cy + oy * r - r * 0.13), (cx + s * r * (1.24 + wp * 0.18), cy + oy * r - r * 0.09), (cx + s * r * (1.24 + wp * 0.18), cy + oy * r + r * 0.09), (cx + s * r * 0.70, cy + oy * r + r * 0.13)]
                _poly(screen, bar, dark, ink, 2, hi)
    elif append == "blades":
        for i in range(4):
            a = age * (1.2 + wp * 1.8) + i * (math.pi * 0.5)
            bl = _rot([(r * 0.72, -r * 0.12), (r * (1.36 + wp * 0.22), 0), (r * 0.72, r * 0.18)], cx, cy, a)
            _poly(screen, bl, hi, ink, 2)
    elif append == "tentacles":
        for i in range(6):
            a = i * (math.pi / 3.0) + math.sin(age * 2.4 + i) * 0.25
            mx = cx + math.cos(a) * r * 0.96
            my = cy + math.sin(a) * r * 0.96
            tx = cx + math.cos(a + math.sin(age * 3.6 + i) * 0.45) * r * (1.42 + wp * 0.22)
            ty = cy + math.sin(a + math.sin(age * 3.6 + i) * 0.45) * r * (1.42 + wp * 0.22)
            _limb(screen, cx + math.cos(a) * r * 0.52, cy + math.sin(a) * r * 0.52, mx, my, tx, ty, mid, ink, 3)
    elif append == "scythe":
        sa = -0.45 - wp * 0.75 + math.sin(age * 2.2) * 0.12
        shaft_end = (cx + math.cos(sa) * r * 1.55, cy + math.sin(sa) * r * 1.55)
        pygame.draw.line(screen, ink, (int(cx + r * 0.15), int(cy + r * 0.45)), (int(shaft_end[0]), int(shaft_end[1])), 6)
        pygame.draw.line(screen, mid, (int(cx + r * 0.15), int(cy + r * 0.45)), (int(shaft_end[0]), int(shaft_end[1])), 3)
        blade = _rot([(0, 0), (r * 0.24, -r * 0.72), (-r * 0.42, -r * 0.92), (-r * 0.14, -r * 0.34)], shaft_end[0], shaft_end[1], sa)
        _poly(screen, blade, hi, ink, 2)
    elif append == "glaive":
        ga = -0.32 - wp * 0.72
        tip = (cx + math.cos(ga) * r * 1.65, cy + math.sin(ga) * r * 1.65)
        pygame.draw.line(screen, ink, (int(cx - r * 0.2), int(cy + r * 0.3)), (int(tip[0]), int(tip[1])), 6)
        pygame.draw.line(screen, hi, (int(cx - r * 0.2), int(cy + r * 0.3)), (int(tip[0]), int(tip[1])), 3)
        _poly(screen, _diamond(tip[0], tip[1], r * 0.42, r * 0.14, ga), hi, ink, 2)
    elif append == "censer":
        ang = math.sin(age * 3.1) * 0.55
        cx_c = cx + r * 0.95 + math.sin(ang) * r * 0.35
        cy_c = cy + r * 0.25 + math.cos(ang) * r * 0.22
        pygame.draw.line(screen, mid, (int(cx + r * 0.45), int(cy - r * 0.15)), (int(cx_c), int(cy_c)), 2)
        _poly(screen, _diamond(cx_c, cy_c, r * 0.24, r * 0.30), hi, ink, 2)
    elif append == "exhaust":
        for s in (-1, 1):
            ex = [(cx + s * r * 0.62, cy + r * 0.12), (cx + s * r * 1.12, cy + r * 0.42), (cx + s * r * 0.86, cy + r * 0.64), (cx + s * r * 0.48, cy + r * 0.36)]
            _poly(screen, ex, deep, ink, 2, mid)


def draw_angular_boss(
    screen,
    boss_key,
    x,
    y,
    r,
    *,
    age=0.0,
    flash=False,
    phase=1,
    air_z=0.0,
    target_x=None,
    target_y=None,
    airborne=False,
    telegraph_r=0.0,
    segments=None,
    style="jumper",
    lum=182,
    expression="idle",
    scale_x=1.0,
    scale_y=1.0,
    look_x=0.0,
    look_y=1.0,
    windup_progress=0.0,
    telegraph_lines=None,
):
    """Render any of the 66 bosses as a large, multi-part, non-circular noir construct."""
    r = max(14, int(round(r)))
    wp = clamp(float(windup_progress), 0.0, 1.0)
    ph = max(1, min(3, int(phase)))
    recipe = BOSS_SILHOUETTES.get(boss_key, BOSS_SILHOUETTES["monstro"])
    chassis = recipe["chassis"]

    # 1) Ground landing telegraph reticle (octagonal + crosshair — NO circles!)
    if telegraph_r > 0.0 and target_x is not None and target_y is not None:
        tr = float(telegraph_r)
        pulse = 0.5 + 0.5 * math.sin(age * 10.0)
        t_lum = int(170 + 84 * pulse)
        _poly_ring(screen, (t_lum, t_lum, t_lum), target_x, target_y, tr, sides=8, ang=math.pi / 8.0, width=2)
        _poly_ring(screen, (124, 124, 124), target_x, target_y, tr * (0.45 + 0.35 * (1.0 - pulse)), sides=4, ang=age * 0.9, width=1)
        pygame.draw.line(screen, (t_lum, t_lum, t_lum), (int(target_x - tr * 0.55), int(target_y)), (int(target_x + tr * 0.55), int(target_y)), 1)
        pygame.draw.line(screen, (t_lum, t_lum, t_lum), (int(target_x), int(target_y - tr * 0.55)), (int(target_x), int(target_y + tr * 0.55)), 1)

    # 2) Beam telegraph lanes
    if telegraph_lines:
        for line in telegraph_lines:
            try:
                x0, y0, x1, y1 = line[:4]
                prog = float(line[4]) if len(line) > 4 else wp
            except Exception:
                continue
            l_col = (252, 252, 252) if prog > 0.65 else (178, 178, 178)
            w_ln = 3 if prog > 0.72 else 1
            pygame.draw.line(screen, l_col, (int(x0), int(y0)), (int(x1), int(y1)), w_ln)
            ang = math.atan2(y1 - y0, x1 - x0)
            draw_aa_poly(screen, l_col, _rot([(8, 0), (-5, -6), (-2, 0), (-5, 6)], x1, y1, ang))

    base_l = int(clamp(lum, 96, 232))
    ink = (8, 8, 8)
    hi = (255, 255, 255) if flash else (min(252, base_l + 58), min(252, base_l + 58), min(252, base_l + 58))
    mid = (250, 250, 250) if flash else (base_l, base_l, base_l)
    dark = (236, 236, 236) if flash else (max(36, int(base_l * 0.54)), max(36, int(base_l * 0.54)), max(36, int(base_l * 0.54)))
    deep = (220, 220, 220) if flash else (max(18, int(base_l * 0.25)), max(18, int(base_l * 0.25)), max(18, int(base_l * 0.25)))
    eye_c = (10, 10, 10) if flash else (255, 255, 255)

    breath = math.sin(age * (2.6 + ph * 0.55)) * 2.4
    dy = y - air_z + breath
    rx = r * float(scale_x)
    ry = r * float(scale_y)

    # Subtle ambient radial backlight for figure-ground separation
    gl_a = 132 if flash else (52 + ph * 16 + int(wp * 54))
    gl = get_glow_surf(int(r * (2.05 + wp * 0.45)), 246, min(172, gl_a))
    screen.blit(gl, (int(x - gl.get_width() * 0.5), int(dy - gl.get_height() * 0.5)))

    # Phase 2 & 3 geometric aura rings behind the boss
    if ph >= 2:
        _poly_ring(screen, (158, 158, 158) if ph == 2 else hi, x, dy, r * (1.34 + 0.08 * math.sin(age * 3.0)), sides=6, ang=age * 0.35, width=1 if ph == 2 else 2)
    if ph >= 3:
        _poly_ring(screen, (198, 198, 198), x, dy, r * 1.56, sides=8, ang=-age * 0.52, width=1)

    # Windup attack telegraph lock-on diamond & converging spokes
    if wp > 0.04:
        tr_w = r * (1.88 - 0.62 * wp)
        t_col = (252, 252, 252) if wp > 0.58 else (196, 196, 196)
        _poly_ring(screen, t_col, x, dy, tr_w, sides=4, ang=age * 0.7 + math.pi * 0.25, width=2 if wp > 0.55 else 1)
        if wp > 0.35:
            for si in range(4):
                sa_w = age * 0.7 + si * (math.pi * 0.5)
                pygame.draw.line(
                    screen,
                    t_col,
                    (int(x + math.cos(sa_w) * (tr_w + 8)), int(dy + math.sin(sa_w) * (tr_w + 8))),
                    (int(x + math.cos(sa_w) * (r * 1.04)), int(dy + math.sin(sa_w) * (r * 1.04))),
                    1,
                )

    # Multi-segment worm trail drawn behind head for leviathan chassis
    if chassis == "leviathan":
        segs = list(segments) if segments else [(x - i * r * 0.56, dy + math.sin(age * 2.8 - i * 0.7) * r * 0.26) for i in range(4, 0, -1)]
        for si, seg in enumerate(reversed(segs)):
            sx, sy = (seg[0], seg[1]) if isinstance(seg, (tuple, list)) else (getattr(seg, "x", x), getattr(seg, "y", dy))
            f = 0.62 + 0.34 * ((si + 1) / float(max(1, len(segs))))
            sr_w = r * 0.66 * f
            plate = [(sx - sr_w, sy), (sx - sr_w * 0.55, sy - sr_w * 0.78), (sx + sr_w * 0.55, sy - sr_w * 0.78), (sx + sr_w, sy), (sx + sr_w * 0.55, sy + sr_w * 0.78), (sx - sr_w * 0.55, sy + sr_w * 0.78)]
            _poly(screen, plate, dark if si % 2 else mid, ink, 2, hi)
            if recipe["append"] in ("fins", "shield_back", "blades"):
                _poly(screen, [(sx, sy - sr_w * 0.75), (sx - sr_w * 0.18, sy - sr_w * 1.22), (sx + sr_w * 0.18, sy - sr_w * 0.75)], hi, ink, 1)

    # Draw behind-body appendages (wings, tentacles, pillars, cannons, blades, etc.)
    _draw_appendages(screen, recipe["append"], x, dy, r, hi, mid, dark, deep, ink, age, wp, ph)

    # 3) Main multi-part angular chassis
    jaw_gap = r * (0.06 + wp * 0.34 + (0.08 if ph >= 2 else 0.0))
    eye_y = dy - ry * 0.22
    crown_y = dy - ry * 0.88

    if chassis == "behemoth":
        # Massive split-jaw monolith slab colossus
        upper = [
            (x - rx * 0.92, dy + jaw_gap * 0.1),
            (x - rx * 0.78, dy - ry * 0.72),
            (x - rx * 0.26, dy - ry * 0.96),
            (x + rx * 0.26, dy - ry * 0.96),
            (x + rx * 0.78, dy - ry * 0.72),
            (x + rx * 0.92, dy + jaw_gap * 0.1),
            (x + rx * 0.45, dy - jaw_gap * 0.22),
            (x - rx * 0.45, dy - jaw_gap * 0.22),
        ]
        lower = [
            (x - rx * 0.84, dy + jaw_gap * 0.55),
            (x + rx * 0.84, dy + jaw_gap * 0.55),
            (x + rx * 0.66, dy + ry * 0.86 + jaw_gap * 0.25),
            (x, dy + ry * 0.98 + jaw_gap * 0.25),
            (x - rx * 0.66, dy + ry * 0.86 + jaw_gap * 0.25),
        ]
        # Dark interior mouth cavity + glowing core diamond on windup
        cav = [(x - rx * 0.68, dy - jaw_gap * 0.1), (x + rx * 0.68, dy - jaw_gap * 0.1), (x + rx * 0.58, dy + jaw_gap * 0.75 + ry * 0.2), (x - rx * 0.58, dy + jaw_gap * 0.75 + ry * 0.2)]
        _poly(screen, cav, (10, 10, 10), ink, 1)
        if wp > 0.15:
            draw_aa_poly(screen, hi, _diamond(x, dy + jaw_gap * 0.28, rx * (0.24 + wp * 0.22), ry * (0.14 + wp * 0.18)))
        _poly(screen, lower, dark, ink, 2)
        _poly(screen, upper, mid, ink, 2, hi)
        # Jagged angular teeth wedges
        for ti in (-0.42, -0.14, 0.14, 0.42):
            tx = x + ti * rx
            _poly(screen, [(tx - rx * 0.08, dy - jaw_gap * 0.12), (tx, dy + ry * 0.16 + jaw_gap * 0.12), (tx + rx * 0.08, dy - jaw_gap * 0.12)], hi, ink, 1)

    elif chassis == "reliquary":
        # Caged gothic rib-hive with sliding blast shutter
        hull = [(x, dy - ry * 1.02), (x + rx * 0.82, dy - ry * 0.52), (x + rx * 0.92, dy + ry * 0.36), (x + rx * 0.46, dy + ry * 0.92), (x - rx * 0.46, dy + ry * 0.92), (x - rx * 0.92, dy + ry * 0.36), (x - rx * 0.82, dy - ry * 0.52)]
        _poly(screen, hull, dark, ink, 2, hi)
        core = _diamond(x, dy + ry * 0.08, rx * (0.34 + wp * 0.22), ry * (0.44 + wp * 0.18))
        _poly(screen, core, hi if (wp > 0.3 or ph >= 3) else deep, ink, 1)
        for ry_i in (-0.24, 0.04, 0.32, 0.58):
            open_x = rx * (0.12 + wp * 0.34)
            pygame.draw.line(screen, mid, (int(x - rx * 0.72), int(dy + ry_i * ry)), (int(x - open_x), int(dy + ry_i * ry)), 4)
            pygame.draw.line(screen, mid, (int(x + open_x), int(dy + ry_i * ry)), (int(x + rx * 0.72), int(dy + ry_i * ry)), 4)
        eye_y = dy - ry * 0.46

    elif chassis == "leviathan":
        # Armored angular serpent head with hinged mandibles
        head = [(x, dy - ry * 0.94), (x + rx * 0.82, dy - ry * 0.36), (x + rx * 0.68, dy + ry * 0.58), (x, dy + ry * 0.88), (x - rx * 0.68, dy + ry * 0.58), (x - rx * 0.82, dy - ry * 0.36)]
        _poly(screen, head, mid, ink, 2, hi)
        flare = wp * 0.42
        for s in (-1, 1):
            mand = [(x + s * rx * 0.42, dy + ry * 0.52), (x + s * rx * (0.88 + flare), dy + ry * 1.12), (x + s * rx * 0.18, dy + ry * 0.88)]
            _poly(screen, mand, hi, ink, 2)
        crown_y = dy - ry * 0.84

    elif chassis == "conjoined":
        # Dual tethered angular bodies linked by an energy/bone chain
        sway = math.sin(age * 3.0) * r * 0.12
        ax, ay = x - rx * 0.34, dy - sway * 0.4
        bx, by = x + rx * 0.54, dy + ry * 0.18 + sway
        # Chain links
        for ci in range(4):
            f = ci / 3.0
            lx, ly = ax + (bx - ax) * f, ay + (by - ay) * f
            draw_aa_poly(screen, hi, _diamond(lx, ly, 4.5, 4.5))
        # Main sentinel hexagon
        main_p = [(ax, ay - ry * 0.86), (ax + rx * 0.58, ay - ry * 0.38), (ax + rx * 0.54, ay + ry * 0.52), (ax, ay + ry * 0.86), (ax - rx * 0.54, ay + ry * 0.52), (ax - rx * 0.58, ay - ry * 0.38)]
        _poly(screen, main_p, mid, ink, 2, hi)
        # Twin smaller diamond body
        sub_p = [(bx, by - ry * 0.54), (bx + rx * 0.38, by - ry * 0.14), (bx + rx * 0.30, by + ry * 0.44), (bx, by + ry * 0.60), (bx - rx * 0.30, by + ry * 0.44), (bx - rx * 0.38, by - ry * 0.14)]
        _poly(screen, sub_p, dark, ink, 2, hi)
        _slit(screen, bx - rx * 0.12, by - ry * 0.08, rx * 0.09, ry * 0.05, eye_c)
        _slit(screen, bx + rx * 0.12, by - ry * 0.08, rx * 0.09, ry * 0.05, eye_c)
        x_eye_shift = -rx * 0.34
        _draw_eyes(screen, recipe["eyes"], x + x_eye_shift, ay - ry * 0.16, r * 0.72, eye_c, ink, look_x, look_y, wp)
        _draw_crown(screen, recipe["crown"], ax, ay - ry * 0.78, r * 0.75, hi, mid, dark, ink, wp, age)
        return

    elif chassis == "cavalier":
        # Skeletal angular wedge-steed + armored rider torso on top
        gal = math.sin(age * 6.5) * r * 0.22
        # Steed legs
        _limb(screen, x - rx * 0.56, dy + ry * 0.32, x - rx * 0.74, dy + ry * 0.66, x - rx * 0.86 + gal, dy + ry * 1.02, mid, ink, 3)
        _limb(screen, x + rx * 0.56, dy + ry * 0.32, x + rx * 0.74, dy + ry * 0.66, x + rx * 0.86 - gal, dy + ry * 1.02, mid, ink, 3)
        # Steed wedge hull
        steed = [(x - rx * 0.98, dy + ry * 0.04), (x - rx * 0.42, dy - ry * 0.12), (x + rx * 0.58, dy - ry * 0.06), (x + rx * 1.12, dy - ry * 0.38), (x + rx * 0.96, dy + ry * 0.18), (x + rx * 0.46, dy + ry * 0.48), (x - rx * 0.66, dy + ry * 0.46)]
        _poly(screen, steed, dark, ink, 2, hi)
        # Armored rider torso + helm
        rider = [(x - rx * 0.46, dy - ry * 0.08), (x - rx * 0.36, dy - ry * 0.62), (x + rx * 0.36, dy - ry * 0.62), (x + rx * 0.46, dy - ry * 0.08)]
        _poly(screen, rider, mid, ink, 2, hi)
        if recipe["crown"] != "none":
            helm = [(x, dy - ry * 1.14), (x + rx * 0.34, dy - ry * 0.84), (x + rx * 0.24, dy - ry * 0.56), (x - rx * 0.24, dy - ry * 0.56), (x - rx * 0.34, dy - ry * 0.84)]
            _poly(screen, helm, hi if flash else (222, 222, 222), ink, 2)
        else:
            # Headless horseman floating prism head beside shoulder
            hx = x + rx * 0.78
            hy = dy - ry * 0.84 + math.sin(age * 3.5) * 5.0
            _poly(screen, _diamond(hx, hy, rx * 0.26, ry * 0.32), hi, ink, 2)
            _slit(screen, hx - 5, hy, 4, 3, ink)
            _slit(screen, hx + 5, hy, 4, 3, ink)
        eye_y = dy - ry * 0.82
        crown_y = dy - ry * 1.10

    elif chassis == "battering_ram":
        # Heavy wedge-plow juggernaut with beveled armor cheekplates
        prow = [
            (x, dy + ry * (1.04 + wp * 0.18)),
            (x + rx * 0.96, dy + ry * 0.16),
            (x + rx * 0.78, dy - ry * 0.76),
            (x, dy - ry * 0.98),
            (x - rx * 0.78, dy - ry * 0.76),
            (x - rx * 0.96, dy + ry * 0.16),
        ]
        _poly(screen, prow, mid, ink, 2, hi)
        # Inner chevron armor ribs
        for s in (-1, 1):
            cheek = [(x + s * rx * 0.16, dy - ry * 0.54), (x + s * rx * 0.82, dy - ry * 0.04), (x + s * rx * 0.46, dy + ry * 0.56)]
            _poly(screen, cheek, dark, ink, 2)
        pygame.draw.line(screen, hi, (int(x), int(dy - ry * 0.88)), (int(x), int(dy + ry * 0.92)), 2)

    elif chassis == "arachnid_titan":
        # 8 huge two-segment scythe legs + sharp octagonal carapace
        for s in (-1, 1):
            for li in range(4):
                p_ang = math.sin(age * 5.2 + li * 1.45 + (0 if s < 0 else math.pi))
                by = dy + (li - 1.5) * ry * 0.26
                kx = x + s * rx * (1.08 + (0.16 if li in (1, 2) else 0.0))
                ky = by - ry * (0.48 + 0.18 * p_ang + wp * 0.22)
                fx_l = x + s * rx * (1.62 - 0.10 * abs(li - 1.5))
                fy_l = by + ry * (0.56 + 0.20 * p_ang)
                _limb(screen, x + s * rx * 0.44, by, kx, ky, fx_l, fy_l, mid if li % 2 == 0 else dark, ink, 4)
        carapace = [(x, dy - ry * 0.98), (x + rx * 0.78, dy - ry * 0.44), (x + rx * 0.66, dy + ry * 0.42), (x, dy + ry * 0.76), (x - rx * 0.66, dy + ry * 0.42), (x - rx * 0.78, dy - ry * 0.44)]
        _poly(screen, carapace, deep, ink, 2, hi)
        _poly(screen, _diamond(x, dy - ry * 0.14, rx * 0.32, ry * 0.46), dark, ink, 1, hi)
        for s in (-1, 1):
            _poly(screen, [(x + s * rx * 0.28, dy + ry * 0.58), (x + s * rx * (0.52 - wp * 0.18), dy + ry * 1.08), (x + s * rx * 0.10, dy + ry * 0.78)], hi, ink, 2)
        eye_y = dy + ry * 0.24

    elif chassis == "archfiend":
        # Towering armored horned monolith-lord
        torso = [(x - rx * 0.88, dy - ry * 0.42), (x - rx * 0.46, dy - ry * 0.92), (x + rx * 0.46, dy - ry * 0.92), (x + rx * 0.88, dy - ry * 0.42), (x + rx * 0.62, dy + ry * 0.68), (x, dy + ry * 1.02), (x - rx * 0.62, dy + ry * 0.68)]
        _poly(screen, torso, deep, ink, 2, hi)
        plate = [(x - rx * 0.56, dy - ry * 0.36), (x + rx * 0.56, dy - ry * 0.36), (x + rx * 0.36, dy + ry * 0.54), (x, dy + ry * 0.78), (x - rx * 0.36, dy + ry * 0.54)]
        _poly(screen, plate, mid, ink, 2, hi)
        draw_aa_poly(screen, hi if (wp > 0.25 or ph >= 2) else dark, _diamond(x, dy + ry * 0.18, rx * (0.20 + wp * 0.14), ry * (0.28 + wp * 0.14)))
        eye_y = dy - ry * 0.52

    elif chassis == "sovereign_wraith":
        # Draped cathedral-cloak phantom with sharp faceted mask
        sway = math.sin(age * 2.8) * rx * 0.14
        cloak = [(x, dy - ry * 0.96), (x + rx * 0.76, dy - ry * 0.28), (x + rx * 0.92 + sway, dy + ry * 0.94), (x + rx * 0.36, dy + ry * 0.64), (x + sway * 0.5, dy + ry * 1.06), (x - rx * 0.36, dy + ry * 0.64), (x - rx * 0.92 + sway, dy + ry * 0.94), (x - rx * 0.76, dy - ry * 0.28)]
        _poly(screen, cloak, deep, ink, 2, mid)
        stole = [(x - rx * 0.26, dy - ry * 0.26), (x + rx * 0.26, dy - ry * 0.26), (x + rx * 0.16, dy + ry * 0.78), (x - rx * 0.16, dy + ry * 0.78)]
        _poly(screen, stole, mid, ink, 1)
        mask = [(x, dy - ry * 0.94), (x + rx * 0.48, dy - ry * 0.48), (x + rx * 0.36, dy + ry * 0.04), (x, dy + ry * 0.22), (x - rx * 0.36, dy + ry * 0.04), (x - rx * 0.48, dy - ry * 0.48)]
        _poly(screen, mask, hi if flash else (220, 220, 220), ink, 2)
        eye_y = dy - ry * 0.44

    elif chassis == "fortress_altar":
        # Broad multi-tiered siege turret with hinged blast shutters
        base = [(x - rx * 1.08, dy + ry * 0.72), (x - rx * 0.94, dy - ry * 0.16), (x + rx * 0.94, dy - ry * 0.16), (x + rx * 1.08, dy + ry * 0.72), (x + rx * 0.76, dy + ry * 0.96), (x - rx * 0.76, dy + ry * 0.96)]
        _poly(screen, base, dark, ink, 2, hi)
        tier = [(x - rx * 0.78, dy - ry * 0.16), (x - rx * 0.58, dy - ry * 0.88), (x + rx * 0.58, dy - ry * 0.88), (x + rx * 0.78, dy - ry * 0.16)]
        _poly(screen, tier, mid, ink, 2, hi)
        slit_w = rx * (0.14 + wp * 0.34)
        _poly(screen, _diamond(x, dy + ry * 0.34, slit_w, ry * 0.38), hi if (wp > 0.25 or flash) else deep, ink, 2)
        eye_y = dy - ry * 0.48

    elif chassis == "cathedral_heart":
        # Suspended faceted octagon-prism reactor with sliding rib-plates
        oct_pts = [(x + math.cos(math.pi / 8.0 + i * math.pi / 4.0) * rx * 0.94, dy + math.sin(math.pi / 8.0 + i * math.pi / 4.0) * ry * 0.94) for i in range(8)]
        _poly(screen, oct_pts, deep, ink, 2, hi)
        _poly_ring(screen, mid, x, dy, r * 0.72, sides=6, ang=age * (0.4 + ph * 0.25), width=2)
        sep = rx * (0.12 + wp * 0.32 + (ph - 1) * 0.08)
        _poly(screen, _diamond(x, dy, rx * (0.34 + wp * 0.22), ry * (0.46 + wp * 0.22)), hi, ink, 2)
        for s in (-1, 1):
            sh = [(x + s * sep, dy - ry * 0.56), (x + s * (rx * 0.78 + sep * 0.25), dy - ry * 0.22), (x + s * (rx * 0.78 + sep * 0.25), dy + ry * 0.22), (x + s * sep, dy + ry * 0.56)]
            _poly(screen, sh, mid if s < 0 else dark, ink, 2, hi)
        eye_y = dy - ry * 0.36

    elif chassis == "seraph_titan":
        # Tall geometric archangel monolith with brow diamond and cross-blade core
        robe = [(x - rx * 0.56, dy - ry * 0.24), (x + rx * 0.56, dy - ry * 0.24), (x + rx * 0.74, dy + ry * 0.98), (x, dy + ry * 0.78), (x - rx * 0.74, dy + ry * 0.98)]
        _poly(screen, robe, mid, ink, 2, hi)
        cross_v = [(x - rx * 0.14, dy - ry * 0.26), (x + rx * 0.14, dy - ry * 0.26), (x + rx * 0.10, dy + ry * 0.72), (x - rx * 0.10, dy + ry * 0.72)]
        _poly(screen, cross_v, hi, ink, 1)
        helm = [(x, dy - ry * 1.06), (x + rx * 0.44, dy - ry * 0.62), (x + rx * 0.32, dy - ry * 0.16), (x - rx * 0.32, dy - ry * 0.16), (x - rx * 0.44, dy - ry * 0.62)]
        _poly(screen, helm, hi if flash else (240, 240, 240), ink, 2)
        draw_aa_poly(screen, (255, 255, 255), _diamond(x, dy - ry * 0.80, rx * 0.12, ry * 0.16))
        eye_y = dy - ry * 0.52
        crown_y = dy - ry * 1.02

    else:  # fractal_core
        # Interlocking polygonal plates linked by fracture struts (visibly splits by phase!)
        sep = r * (0.16 + wp * 0.26 + (ph - 1) * 0.14)
        _poly(screen, _diamond(x, dy, r * 0.34, r * 0.34, age), hi, ink, 2)
        for i in range(4):
            a = age * (0.45 + ph * 0.2) + i * (math.pi * 0.5)
            px, py = x + math.cos(a) * sep, dy + math.sin(a) * sep
            pygame.draw.line(screen, hi, (int(x), int(dy)), (int(px), int(py)), 2)
            chunk = _rot([(r * 0.68, 0), (0, -r * 0.44), (-r * 0.36, 0), (0, r * 0.44)], px, py, a)
            _poly(screen, chunk, mid if i % 2 == 0 else dark, ink, 2, hi)
        eye_y = dy

    _draw_eyes(screen, recipe["eyes"], x, eye_y, r, eye_c, ink, look_x, look_y, wp)
    _draw_crown(screen, recipe["crown"], x, crown_y, r, hi, mid, dark, ink, wp, age)

    # Phase 3 & hit-flash fracture crack lines across the hull
    if flash or ph >= 3:
        c_col = (12, 12, 12) if flash else (246, 246, 246)
        if flash:
            _poly_ring(screen, (254, 254, 254), x, dy, r * 1.38, sides=8, ang=math.pi / 8.0, width=2)
        pygame.draw.line(screen, c_col, (int(x - rx * 0.46), int(dy - ry * 0.32)), (int(x - rx * 0.04), int(dy + ry * 0.06)), 2)
        pygame.draw.line(screen, c_col, (int(x - rx * 0.04), int(dy + ry * 0.06)), (int(x + rx * 0.44), int(dy - ry * 0.16)), 1)
        pygame.draw.line(screen, c_col, (int(x - rx * 0.04), int(dy + ry * 0.06)), (int(x + rx * 0.18), int(dy + ry * 0.48)), 1)

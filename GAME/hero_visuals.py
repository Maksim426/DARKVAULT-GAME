"""
DARKVAULT («Подземелье Тьмы») — процедурные человекоподобные спрайты,
архетипы, уникальное оружие и механики атак для всех 22 героев.

Анатомические пропорции (без «головастиков»):
  - голова/шлем/капюшон/маска (компактный радиус ~8.2–9.2 * s)
  - шея / воротник / шарф / горжет
  - торс с архетипом брони/плаща/рясы/жилета, поясом и складками
  - плечи / наплечники
  - двусоставные руки (плечо + предплечье + кисть) с плавной анимацией
  - ноги с сапогами (или многослойный подол/шлейф для парящих героев)
  - уникальное оружие в ведущей руке + предмет во второй руке
  - состояния анимации: idle, move, attack, dash, hurt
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
    gray,
)

# ---------------------------------------------------------------------------
# 22 уникальных оружия и боевых профиля героев
# ---------------------------------------------------------------------------
HERO_WEAPON_PROFILES = {
    "isaac": {
        "name_ru": "Пепельный Арбалет",
        "name_en": "Ash Repeater",
        "style": "bolt",
        "speed_mult": 1.06,
        "range_mult": 1.02,
        "dmg_mult": 1.0,
        "radius_bonus": 0.0,
        "spread_mult": 0.9,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.012,
        "pierce_every": 4,
        "flags": (),
        "desc_ru": "Скорострельные болты; каждый 4-й пробивает врагов (+45% урона).",
        "desc_en": "Rapid crossbow bolts; every 4th bolt pierces foes (+45% DMG).",
    },
    "magdalene": {
        "name_ru": "Кадило Обета",
        "name_en": "Vow Censer",
        "style": "pulse_wave",
        "speed_mult": 0.92,
        "range_mult": 0.98,
        "dmg_mult": 1.05,
        "radius_bonus": 2.4,
        "spread_mult": 1.0,
        "extra_count": 0,
        "wave_amp": 0.35,
        "wave_freq": 0.22,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("holy",),
        "desc_ru": "Широкие светлые импульсные волны с увеличенным хитбоксом.",
        "desc_en": "Wide radiant pulse waves with an enlarged impact hitbox.",
    },
    "cain": {
        "name_ru": "Парные Кинжалы",
        "name_en": "Twin Dirks",
        "style": "dagger",
        "speed_mult": 1.22,
        "range_mult": 0.96,
        "dmg_mult": 0.96,
        "radius_bonus": -0.8,
        "spread_mult": 0.85,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.015,
        "pierce_every": 0,
        "flags": ("bouncing",),
        "desc_ru": "Быстрые метательные клинки с рикошетом и высоким шансом крита.",
        "desc_en": "Fast ricocheting throwing dirks with high critical chance.",
    },
    "lazarus": {
        "name_ru": "Костяное Копьё-Крюк",
        "name_en": "Ossuary Pike",
        "style": "lance",
        "speed_mult": 1.08,
        "range_mult": 1.06,
        "dmg_mult": 1.04,
        "radius_bonus": 0.4,
        "spread_mult": 0.85,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.02,
        "pierce_every": 3,
        "flags": (),
        "desc_ru": "Ускоряющиеся пронзающие иглы-копья; каждое 3-е пробивает строй.",
        "desc_en": "Accelerating piercing pikes; every 3rd skewers multiple targets.",
    },
    "samson": {
        "name_ru": "Клеймор Ярости",
        "name_en": "Wrath Claymore",
        "style": "crescent_blade",
        "speed_mult": 0.96,
        "range_mult": 0.90,
        "dmg_mult": 1.12,
        "radius_bonus": 3.0,
        "spread_mult": 1.1,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": -0.008,
        "pierce_every": 2,
        "flags": (),
        "desc_ru": "Тяжёлые дуговые клинки, рассекающие врагов в широком секторе.",
        "desc_en": "Heavy crescent blade waves that cleave across a wide arc.",
    },
    "eve": {
        "name_ru": "Воронья Коса",
        "name_en": "Raven Scythe",
        "style": "scythe",
        "speed_mult": 1.0,
        "range_mult": 1.05,
        "dmg_mult": 1.02,
        "radius_bonus": 1.8,
        "spread_mult": 1.0,
        "extra_count": 0,
        "wave_amp": 0.65,
        "wave_freq": 0.20,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("boomerang",),
        "desc_ru": "Вращающиеся серпы-бумеранги, возвращающиеся по дуге к героине.",
        "desc_en": "Spinning boomerang scythes curving back through enemies.",
    },
    "judas": {
        "name_ru": "Стилет Тени",
        "name_en": "Umbral Stiletto",
        "style": "stiletto",
        "speed_mult": 1.24,
        "range_mult": 1.08,
        "dmg_mult": 1.10,
        "radius_bonus": -0.5,
        "spread_mult": 0.72,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.025,
        "pierce_every": 2,
        "flags": (),
        "desc_ru": "Снайперские теневые стилеты с резким ускорением и уроном.",
        "desc_en": "Razor-fast umbral stilettos with sharp mid-flight acceleration.",
    },
    "bethany": {
        "name_ru": "Посох Искр",
        "name_en": "Spark Staff",
        "style": "spark_orb",
        "speed_mult": 0.98,
        "range_mult": 1.04,
        "dmg_mult": 0.98,
        "radius_bonus": 1.0,
        "spread_mult": 0.95,
        "extra_count": 0,
        "wave_amp": 0.85,
        "wave_freq": 0.28,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("spectral",),
        "desc_ru": "Спектральные сферы искр, идущие волной сквозь препятствия.",
        "desc_en": "Spectral spark orbs weaving through rock and cover.",
    },
    "apollyon": {
        "name_ru": "Пушка Бездны",
        "name_en": "Void Cannon",
        "style": "void_vortex",
        "speed_mult": 0.88,
        "range_mult": 1.08,
        "dmg_mult": 1.08,
        "radius_bonus": 2.6,
        "spread_mult": 0.9,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.008,
        "pierce_every": 0,
        "flags": ("piercing", "vortex"),
        "desc_ru": "Пробивные гравитационные вихри, стягивающие цели к центру.",
        "desc_en": "Piercing gravity-well vortexes that pull foes inward.",
    },
    "keeper": {
        "name_ru": "Мушкетон Скупца",
        "name_en": "Gilded Blunderbuss",
        "style": "coin_shot",
        "speed_mult": 1.04,
        "range_mult": 0.88,
        "dmg_mult": 0.92,
        "radius_bonus": -0.2,
        "spread_mult": 1.35,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": -0.012,
        "pierce_every": 0,
        "flags": (),
        "desc_ru": "Широкий монетный веер картечи с высокой плотностью залпа.",
        "desc_en": "Wide blunderbuss scatter of jagged stamped coins.",
    },
    "nocturne": {
        "name_ru": "Катана Полумесяца",
        "name_en": "Crescent Katana",
        "style": "katana_arc",
        "speed_mult": 1.18,
        "range_mult": 1.02,
        "dmg_mult": 1.02,
        "radius_bonus": 1.6,
        "spread_mult": 0.85,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.018,
        "pierce_every": 0,
        "flags": ("bouncing", "spectral"),
        "desc_ru": "Тонкие спектральные разрезы, отскакивающие от стен комнаты.",
        "desc_en": "Spectral crescent slashes that ricochet off chamber walls.",
    },
    "alchemist": {
        "name_ru": "Колба-Мортира",
        "name_en": "Venom Mortar",
        "style": "venom_flask",
        "speed_mult": 0.94,
        "range_mult": 1.0,
        "dmg_mult": 1.0,
        "radius_bonus": 1.5,
        "spread_mult": 1.05,
        "extra_count": 0,
        "wave_amp": 0.4,
        "wave_freq": 0.16,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("poison", "splitting"),
        "desc_ru": "Ядовитые склянки, расщепляющиеся на едкие брызги при ударе.",
        "desc_en": "Venom flasks that shatter into corrosive splash bursts.",
    },
    "lilith": {
        "name_ru": "Сфера Эха",
        "name_en": "Echo Conduit",
        "style": "echo_bolt",
        "speed_mult": 1.04,
        "range_mult": 1.06,
        "dmg_mult": 1.0,
        "radius_bonus": 0.6,
        "spread_mult": 0.9,
        "extra_count": 0,
        "wave_amp": 0.55,
        "wave_freq": 0.26,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("homing",),
        "desc_ru": "Резонансные самонаводящиеся заряды, выпускаемые через спутника.",
        "desc_en": "Homing echo bolts channeled through the shadow familiar.",
    },
    "forgotten": {
        "name_ru": "Костяная Алебарда",
        "name_en": "Bone Halberd",
        "style": "bone_cleaver",
        "speed_mult": 1.02,
        "range_mult": 0.86,
        "dmg_mult": 1.15,
        "radius_bonus": 2.4,
        "spread_mult": 1.0,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": -0.01,
        "pierce_every": 2,
        "flags": ("bone",),
        "desc_ru": "Вращающиеся костяные лезвия с повышенным уроном и пробоем.",
        "desc_en": "Spinning bone cleavers with heavy impact and cleave.",
    },
    "eden": {
        "name_ru": "Призма Судьбы",
        "name_en": "Fate Prism",
        "style": "prism_ray",
        "speed_mult": 1.12,
        "range_mult": 1.06,
        "dmg_mult": 1.03,
        "radius_bonus": 0.8,
        "spread_mult": 0.95,
        "extra_count": 0,
        "wave_amp": 0.72,
        "wave_freq": 0.30,
        "accel": 0.01,
        "pierce_every": 3,
        "flags": (),
        "desc_ru": "Гранёные призматические лучи со смещённой волновой траекторией.",
        "desc_en": "Faceted prismatic shards traveling along harmonic arcs.",
    },
    "chrono": {
        "name_ru": "Хроно-Револьвер",
        "name_en": "Chrono Pistol",
        "style": "chrono_needle",
        "speed_mult": 1.28,
        "range_mult": 1.12,
        "dmg_mult": 1.0,
        "radius_bonus": -0.6,
        "spread_mult": 0.65,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.03,
        "pierce_every": 3,
        "flags": (),
        "desc_ru": "Сверхбыстрые стрелки-иглы, разгоняющиеся в полёте.",
        "desc_en": "Ultra-fast clockwork needles that accelerate sharply in flight.",
    },
    "warden": {
        "name_ru": "Ударный Молот",
        "name_en": "Shock Warhammer",
        "style": "shock_wave",
        "speed_mult": 0.92,
        "range_mult": 0.94,
        "dmg_mult": 1.14,
        "radius_bonus": 3.2,
        "spread_mult": 1.0,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": -0.006,
        "pierce_every": 0,
        "flags": ("shockwave",),
        "desc_ru": "Сейсмические импульсы-волны с ударным кольцом при попадании.",
        "desc_en": "Seismic shockwaves triggering impact rings on contact.",
    },
    "azazel": {
        "name_ru": "Серная Глефа",
        "name_en": "Brimstone Glaive",
        "style": "brimstone_lance",
        "speed_mult": 1.16,
        "range_mult": 0.92,
        "dmg_mult": 1.12,
        "radius_bonus": 2.2,
        "spread_mult": 0.8,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.022,
        "pierce_every": 0,
        "flags": ("brimstone", "piercing"),
        "desc_ru": "Пронзающие серные копья-разряды с высоким уроном.",
        "desc_en": "Piercing brimstone glaive-bolts with devastating force.",
    },
    "veil": {
        "name_ru": "Фантомная Рапира",
        "name_en": "Phantom Rapier",
        "style": "rapier",
        "speed_mult": 1.26,
        "range_mult": 1.08,
        "dmg_mult": 1.06,
        "radius_bonus": -0.4,
        "spread_mult": 0.6,
        "extra_count": 0,
        "wave_amp": 0.0,
        "wave_freq": 0.0,
        "accel": 0.02,
        "pierce_every": 2,
        "flags": ("spectral",),
        "desc_ru": "Длинные теневые выпады-иглы, особенно смертоносные из засады.",
        "desc_en": "Precision spectral lunge-needles amplified by stealth ambush.",
    },
    "seraph": {
        "name_ru": "Копьё Рассвета",
        "name_en": "Dawn Spear",
        "style": "radiant_spear",
        "speed_mult": 1.10,
        "range_mult": 1.12,
        "dmg_mult": 1.04,
        "radius_bonus": 1.0,
        "spread_mult": 0.85,
        "extra_count": 0,
        "wave_amp": 0.25,
        "wave_freq": 0.18,
        "accel": 0.01,
        "pierce_every": 3,
        "flags": ("holy", "homing"),
        "desc_ru": "Светлые самонаводящиеся копья с небесным ореолом.",
        "desc_en": "Homing radiant spears wreathed in pale cathedral light.",
    },
    "maelstrom": {
        "name_ru": "Грозовой Трезубец",
        "name_en": "Storm Trident",
        "style": "arc_trident",
        "speed_mult": 1.06,
        "range_mult": 1.06,
        "dmg_mult": 1.02,
        "radius_bonus": 1.4,
        "spread_mult": 1.0,
        "extra_count": 0,
        "wave_amp": 0.55,
        "wave_freq": 0.34,
        "accel": 0.0,
        "pierce_every": 0,
        "flags": ("chain_arc",),
        "desc_ru": "Цепные молниевые разряды, перескакивающие между врагами.",
        "desc_en": "Chain-lightning discharges arcing between nearby enemies.",
    },
    "lost": {
        "name_ru": "Фонарь Душ",
        "name_en": "Soul Lantern",
        "style": "soul_pulse",
        "speed_mult": 1.14,
        "range_mult": 1.16,
        "dmg_mult": 1.05,
        "radius_bonus": 0.8,
        "spread_mult": 0.9,
        "extra_count": 0,
        "wave_amp": 0.78,
        "wave_freq": 0.24,
        "accel": 0.012,
        "pierce_every": 0,
        "flags": ("spectral",),
        "desc_ru": "Двойные призрачные импульсы, пролетающие сквозь стены.",
        "desc_en": "Twin spectral soul pulses passing cleanly through cover.",
    },
}


def get_hero_weapon_profile(hero_id: str) -> dict:
    return HERO_WEAPON_PROFILES.get(hero_id, HERO_WEAPON_PROFILES["isaac"])


# ---------------------------------------------------------------------------
# 22 уникальных силуэта/архетипа героев
# ---------------------------------------------------------------------------
HERO_SILHOUETTES = {
    "isaac":     dict(arch="trenchcoat", sw=12.5, ww=8.2, th=18.0, hr=8.6, collar="scarf",      head="ash_hood",         face="determined",   cape="split",       off="lantern",  wpn="crossbow"),
    "magdalene": dict(arch="vestment",   sw=11.2, ww=7.5, th=18.5, hr=8.2, collar="stole",      head="sister_veil",      face="calm",         cape="full",        off="buckler",  wpn="censer"),
    "cain":      dict(arch="rogue",      sw=11.8, ww=7.4, th=17.2, hr=8.2, collar="bandana",    head="tricorn",          face="eyepatch",     cape="scarf_tail",  off="dagger",   wpn="dagger"),
    "lazarus":   dict(arch="trenchcoat", sw=12.0, ww=8.0, th=18.2, hr=8.4, collar="bandages",   head="plague_wrap",      face="bandaged",     cape="tattered",    off="none",     wpn="pike"),
    "samson":    dict(arch="plate",      sw=14.6, ww=9.8, th=18.5, hr=8.6, collar="fur",        head="horned_band",      face="scarred",      cape="mantle",      off="none",     wpn="claymore"),
    "eve":       dict(arch="robe",       sw=10.8, ww=6.8, th=18.6, hr=8.0, collar="feather",    head="crow_hat",         face="veil_eyes",    cape="tattered",    off="none",     wpn="scythe"),
    "judas":     dict(arch="robe",       sw=11.4, ww=7.6, th=18.4, hr=8.2, collar="high_lapel", head="shadow_miter",     face="luminous_slit",cape="full",        off="tome",     wpn="stiletto"),
    "bethany":   dict(arch="vestment",   sw=11.2, ww=7.2, th=18.2, hr=8.2, collar="stole",      head="astro_hood",       face="calm",         cape="full",        off="tome",     wpn="staff"),
    "apollyon":  dict(arch="plate",      sw=14.4, ww=9.4, th=18.8, hr=8.4, collar="gorget",     head="monolith_helm",    face="visor_vert",   cape="tattered",    off="none",     wpn="cannon"),
    "keeper":    dict(arch="trenchcoat", sw=12.8, ww=9.2, th=17.8, hr=8.6, collar="high_lapel", head="brass_bowler",     face="x_mask",       cape="split",       off="pouch",    wpn="blunderbuss"),
    "nocturne":  dict(arch="rogue",      sw=11.6, ww=7.0, th=17.8, hr=8.0, collar="scarf",      head="crescent_cowl",    face="luminous_slit",cape="scarf_tail",  off="none",     wpn="katana"),
    "alchemist": dict(arch="alchemist",  sw=12.6, ww=8.6, th=18.0, hr=8.4, collar="high_lapel", head="plague_goggles",   face="respirator",   cape="split",       off="flask",    wpn="mortar_flask"),
    "lilith":    dict(arch="robe",       sw=11.2, ww=7.2, th=18.4, hr=8.2, collar="high_lapel", head="horned_blindfold", face="blindfold",    cape="wings_dark",  off="none",     wpn="echo_orb"),
    "forgotten": dict(arch="skeleton",   sw=12.8, ww=7.0, th=18.4, hr=8.4, collar="gorget",     head="skull_helm",       face="skull_jaw",    cape="tattered",    off="none",     wpn="halberd"),
    "eden":      dict(arch="vestment",   sw=11.8, ww=7.8, th=18.4, hr=8.2, collar="ruff",       head="oracle_crown",     face="third_eye",    cape="mantle",      off="none",     wpn="prism_rod"),
    "chrono":    dict(arch="trenchcoat", sw=12.2, ww=8.0, th=18.4, hr=8.2, collar="high_lapel", head="chrono_tophat",    face="monocle",      cape="split",       off="pocket",   wpn="pistol"),
    "warden":    dict(arch="plate",      sw=15.0, ww=10.2,th=19.0, hr=8.6, collar="gorget",     head="knight_greathelm", face="visor",        cape="mantle",      off="tower",    wpn="warhammer"),
    "azazel":    dict(arch="rogue",      sw=12.8, ww=8.2, th=18.0, hr=8.2, collar="fur",        head="demon_cowl",       face="luminous_slit",cape="wings_dark",  off="none",     wpn="glaive"),
    "veil":      dict(arch="duelist",    sw=11.2, ww=6.8, th=18.4, hr=8.0, collar="high_lapel", head="opera_mask",       face="cracked_mask", cape="mantle",      off="none",     wpn="rapier"),
    "seraph":    dict(arch="vestment",   sw=12.4, ww=7.8, th=18.8, hr=8.2, collar="gorget",     head="seraph_halo_helm", face="visor",        cape="wings_light", off="buckler",  wpn="spear"),
    "maelstrom": dict(arch="plate",      sw=13.2, ww=8.4, th=18.4, hr=8.2, collar="cowl",       head="storm_cowl",       face="luminous_slit",cape="split",       off="none",     wpn="trident"),
    "lost":      dict(arch="shroud",     sw=11.4, ww=6.8, th=18.6, hr=8.2, collar="cowl",       head="tattered_shroud",  face="hollow_glow",  cape="spectral",    off="none",     wpn="soul_lantern"),
}


def _c(lum: float) -> tuple[int, int, int]:
    v = max(0, min(255, int(round(lum))))
    return (v, v, v)


def _draw_limb_seg(screen, p1, p2, width, fill_lum, outline_lum=12, hi_lum=None):
    w_out = max(3, int(round(width + 2.6)))
    w_in = max(2, int(round(width)))
    pygame.draw.line(screen, _c(outline_lum), (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), w_out)
    pygame.draw.line(screen, _c(fill_lum), (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), w_in)
    if hi_lum is not None and width >= 3.0:
        pygame.draw.line(screen, _c(hi_lum), (int(p1[0] - 0.8), int(p1[1] - 0.6)), (int(p2[0] - 0.8), int(p2[1] - 0.6)), 1)


def _draw_weapon(screen, wpn, hx, hy, fx, fy, s, acc_lum, atk_p, swing_dir=1.0, phase=0.0):
    """Draw the hero's signature handheld weapon aimed toward (fx, fy) with attack swing/thrust."""
    ang = math.atan2(fy, fx)
    # Apply subtle swing arc for melee-style weapons or forward thrust for ranged/polearms
    melee_arc = wpn in ("claymore", "scythe", "katana", "halberd", "warhammer", "glaive", "dagger")
    if melee_arc and atk_p > 0.01:
        ang += math.sin(atk_p * math.pi) * 0.95 * swing_dir
    thrust = (math.sin(atk_p * math.pi) * 6.5 * s) if not melee_arc else (math.sin(atk_p * math.pi) * 3.0 * s)
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy, ux
    bx = hx + ux * thrust
    by = hy + uy * thrust
    ink = (10, 10, 10)
    steel = _c(min(248, max(195, acc_lum + 30)))
    dark = (52, 52, 52)
    bright = (252, 252, 252)

    if wpn == "crossbow":
        tip = (bx + ux * 12 * s, by + uy * 12 * s)
        _draw_limb_seg(screen, (bx - ux * 3 * s, by - uy * 3 * s), tip, 2.8 * s, 92, 10)
        bow_c = (bx + ux * 8.5 * s, by + uy * 8.5 * s)
        b1 = (bow_c[0] + px * 7.5 * s - ux * 2.5 * s, bow_c[1] + py * 7.5 * s - uy * 2.5 * s)
        b2 = (bow_c[0] - px * 7.5 * s - ux * 2.5 * s, bow_c[1] - py * 7.5 * s - uy * 2.5 * s)
        _draw_limb_seg(screen, b1, b2, 2.2 * s, 215, 10)
        pygame.draw.line(screen, (240, 240, 240), (int(b1[0]), int(b1[1])), (int(bx + ux * 2 * s), int(by + uy * 2 * s)), 1)
        pygame.draw.line(screen, (240, 240, 240), (int(b2[0]), int(b2[1])), (int(bx + ux * 2 * s), int(by + uy * 2 * s)), 1)
        if atk_p > 0.35:
            draw_aa_circle(screen, bright, tip[0], tip[1], 3.2 * s * atk_p)

    elif wpn == "censer":
        top = (bx + ux * 11 * s, by + uy * 11 * s)
        _draw_limb_seg(screen, (bx, by), top, 2.0 * s, 195, 10)
        sw = math.sin(phase * 2.6) * 2.4 * s
        cx, cy = top[0] + sw * 0.5, top[1] + 5.0 * s
        pygame.draw.line(screen, (210, 210, 210), (int(top[0]), int(top[1])), (int(cx), int(cy)), 1)
        draw_aa_circle(screen, ink, cx, cy, 4.6 * s)
        draw_aa_circle(screen, bright, cx, cy, 3.1 * s)

    elif wpn == "dagger":
        p_tip = (bx + ux * 12 * s, by + uy * 12 * s)
        p_g1 = (bx + ux * 2 * s + px * 3.5 * s, by + uy * 2 * s + py * 3.5 * s)
        p_g2 = (bx + ux * 2 * s - px * 3.5 * s, by + uy * 2 * s - py * 3.5 * s)
        draw_aa_poly(screen, ink, [p_g1, p_tip, p_g2])
        draw_aa_poly(screen, bright, [(bx + ux * 3 * s + px * 1.8 * s, by + uy * 3 * s + py * 1.8 * s), p_tip, (bx + ux * 3 * s - px * 1.8 * s, by + uy * 3 * s - py * 1.8 * s)])

    elif wpn == "stiletto":
        p_tip = (bx + ux * 15 * s, by + uy * 15 * s)
        _draw_limb_seg(screen, (bx, by), p_tip, 1.8 * s, 244, 10)
        _draw_limb_seg(screen, (bx + px * 3.5 * s, by + py * 3.5 * s), (bx - px * 3.5 * s, by - py * 3.5 * s), 1.8 * s, 120, 10)

    elif wpn == "rapier":
        p_tip = (bx + ux * 20 * s, by + uy * 20 * s)
        _draw_limb_seg(screen, (bx, by), p_tip, 1.6 * s, 250, 10)
        draw_aa_circle(screen, ink, bx + ux * 2 * s, by + uy * 2 * s, 3.8 * s)
        draw_aa_circle(screen, (195, 195, 195), bx + ux * 2 * s, by + uy * 2 * s, 2.3 * s)

    elif wpn == "claymore":
        tip = (bx + ux * 21 * s, by + uy * 21 * s)
        base = (bx + ux * 3 * s, by + uy * 3 * s)
        poly_out = [
            (base[0] + px * 3.6 * s, base[1] + py * 3.6 * s),
            (tip[0] - ux * 4 * s + px * 2.8 * s, tip[1] - uy * 4 * s + py * 2.8 * s),
            tip,
            (tip[0] - ux * 4 * s - px * 2.8 * s, tip[1] - uy * 4 * s - py * 2.8 * s),
            (base[0] - px * 3.6 * s, base[1] - py * 3.6 * s),
        ]
        draw_aa_poly(screen, ink, poly_out)
        _draw_limb_seg(screen, base, (tip[0] - ux * 1.5 * s, tip[1] - uy * 1.5 * s), 3.2 * s, 224, 12, 254)
        _draw_limb_seg(screen, (base[0] + px * 5.8 * s, base[1] + py * 5.8 * s), (base[0] - px * 5.8 * s, base[1] - py * 5.8 * s), 2.4 * s, 90, 10)

    elif wpn == "katana":
        pts = [
            (bx, by),
            (bx + ux * 10 * s + px * 1.4 * s, by + uy * 10 * s + py * 1.4 * s),
            (bx + ux * 20 * s + px * 4.2 * s, by + uy * 20 * s + py * 4.2 * s),
        ]
        pygame.draw.lines(screen, ink, False, [(int(a), int(b)) for a, b in pts], max(4, int(round(4.0 * s))))
        pygame.draw.lines(screen, bright, False, [(int(a), int(b)) for a, b in pts], max(2, int(round(2.0 * s))))
        _draw_limb_seg(screen, (bx + px * 3.4 * s, by + py * 3.4 * s), (bx - px * 3.4 * s, by - py * 3.4 * s), 2.0 * s, 140, 10)

    elif wpn == "scythe":
        shaft_end = (bx + ux * 18 * s, by + uy * 18 * s)
        _draw_limb_seg(screen, (bx - ux * 6 * s, by - uy * 6 * s), shaft_end, 2.2 * s, 98, 10)
        blade = [
            shaft_end,
            (shaft_end[0] + px * 10 * s - ux * 2 * s, shaft_end[1] + py * 10 * s - uy * 2 * s),
            (shaft_end[0] + px * 14 * s - ux * 10 * s, shaft_end[1] + py * 14 * s - uy * 10 * s),
            (shaft_end[0] + px * 7 * s - ux * 5 * s, shaft_end[1] + py * 7 * s - uy * 5 * s),
        ]
        draw_aa_poly(screen, ink, blade)
        draw_aa_poly(screen, steel, [
            shaft_end,
            (shaft_end[0] + px * 9 * s - ux * 2.5 * s, shaft_end[1] + py * 9 * s - uy * 2.5 * s),
            (shaft_end[0] + px * 12.2 * s - ux * 8.5 * s, shaft_end[1] + py * 12.2 * s - uy * 8.5 * s),
            (shaft_end[0] + px * 6.5 * s - ux * 4.5 * s, shaft_end[1] + py * 6.5 * s - uy * 4.5 * s),
        ])

    elif wpn in ("pike", "spear", "glaive"):
        length = 21 * s if wpn == "spear" else 19 * s
        shaft_end = (bx + ux * length, by + uy * length)
        _draw_limb_seg(screen, (bx - ux * 6 * s, by - uy * 6 * s), shaft_end, 2.2 * s, 165 if wpn == "spear" else 88, 10)
        tip = (shaft_end[0] + ux * 7 * s, shaft_end[1] + uy * 7 * s)
        w_b = 4.2 * s if wpn == "glaive" else 3.2 * s
        head = [
            (shaft_end[0] + px * w_b, shaft_end[1] + py * w_b),
            tip,
            (shaft_end[0] - px * w_b, shaft_end[1] - py * w_b),
        ]
        draw_aa_poly(screen, ink, head)
        draw_aa_poly(screen, bright if wpn == "spear" else steel, [
            (shaft_end[0] + px * (w_b * 0.6), shaft_end[1] + py * (w_b * 0.6)),
            tip,
            (shaft_end[0] - px * (w_b * 0.6), shaft_end[1] - py * (w_b * 0.6)),
        ])
        if wpn == "pike":
            # Hook barb
            hook = (shaft_end[0] + px * 6 * s - ux * 4 * s, shaft_end[1] + py * 6 * s - uy * 4 * s)
            _draw_limb_seg(screen, shaft_end, hook, 1.8 * s, 232, 10)

    elif wpn == "halberd":
        shaft_end = (bx + ux * 18 * s, by + uy * 18 * s)
        _draw_limb_seg(screen, (bx - ux * 6 * s, by - uy * 6 * s), shaft_end, 2.6 * s, 224, 10)
        axe = [
            (shaft_end[0] - ux * 3 * s, shaft_end[1] - uy * 3 * s),
            (shaft_end[0] + px * 9 * s + ux * 2 * s, shaft_end[1] + py * 9 * s + uy * 2 * s),
            (shaft_end[0] + px * 8 * s - ux * 7 * s, shaft_end[1] + py * 8 * s - uy * 7 * s),
        ]
        draw_aa_poly(screen, ink, axe)
        draw_aa_poly(screen, bright, [
            (shaft_end[0] - ux * 2.5 * s, shaft_end[1] - uy * 2.5 * s),
            (shaft_end[0] + px * 7.2 * s + ux * 1.2 * s, shaft_end[1] + py * 7.2 * s + uy * 1.2 * s),
            (shaft_end[0] + px * 6.5 * s - ux * 5.5 * s, shaft_end[1] + py * 6.5 * s - uy * 5.5 * s),
        ])
        draw_aa_circle(screen, bright, shaft_end[0] + ux * 2 * s, shaft_end[1] + uy * 2 * s, 2.6 * s)

    elif wpn == "warhammer":
        shaft_end = (bx + ux * 16 * s, by + uy * 16 * s)
        _draw_limb_seg(screen, (bx - ux * 5 * s, by - uy * 5 * s), shaft_end, 2.8 * s, 110, 10)
        h_poly = [
            (shaft_end[0] + px * 7.5 * s + ux * 3.8 * s, shaft_end[1] + py * 7.5 * s + uy * 3.8 * s),
            (shaft_end[0] - px * 7.5 * s + ux * 3.8 * s, shaft_end[1] - py * 7.5 * s + uy * 3.8 * s),
            (shaft_end[0] - px * 7.5 * s - ux * 3.8 * s, shaft_end[1] - py * 7.5 * s - uy * 3.8 * s),
            (shaft_end[0] + px * 7.5 * s - ux * 3.8 * s, shaft_end[1] + py * 7.5 * s - uy * 3.8 * s),
        ]
        draw_aa_poly(screen, ink, h_poly)
        _draw_limb_seg(
            screen,
            (shaft_end[0] + px * 6.2 * s, shaft_end[1] + py * 6.2 * s),
            (shaft_end[0] - px * 6.2 * s, shaft_end[1] - py * 6.2 * s),
            5.2 * s,
            198,
            12,
            246,
        )

    elif wpn == "trident":
        shaft_end = (bx + ux * 16 * s, by + uy * 16 * s)
        _draw_limb_seg(screen, (bx - ux * 5 * s, by - uy * 5 * s), shaft_end, 2.2 * s, 130, 10)
        for off in (-4.5, 0.0, 4.5):
            base = (shaft_end[0] + px * off * s, shaft_end[1] + py * off * s)
            tip = (base[0] + ux * (7.2 if off == 0 else 5.8) * s, base[1] + uy * (7.2 if off == 0 else 5.8) * s)
            _draw_limb_seg(screen, base, tip, 1.6 * s, 246, 10)
        _draw_limb_seg(screen, (shaft_end[0] - px * 4.5 * s, shaft_end[1] - py * 4.5 * s), (shaft_end[0] + px * 4.5 * s, shaft_end[1] + py * 4.5 * s), 1.8 * s, 210, 10)

    elif wpn in ("staff", "prism_rod"):
        top = (bx + ux * 17 * s, by + uy * 17 * s)
        _draw_limb_seg(screen, (bx - ux * 6 * s, by - uy * 6 * s), top, 2.2 * s, 128, 10)
        if wpn == "prism_rod":
            d_pts = [
                (top[0] + ux * 5 * s, top[1] + uy * 5 * s),
                (top[0] + px * 4 * s, top[1] + py * 4 * s),
                (top[0] - ux * 4 * s, top[1] - uy * 4 * s),
                (top[0] - px * 4 * s, top[1] - py * 4 * s),
            ]
            draw_aa_poly(screen, ink, d_pts)
            draw_aa_circle(screen, bright, top[0], top[1], 2.5 * s)
        else:
            draw_aa_ring(screen, bright, top[0], top[1], max(3, int(round(4.6 * s))), 1)
            draw_aa_circle(screen, bright, top[0], top[1], (2.2 + 0.6 * math.sin(phase * 3.0)) * s)

    elif wpn in ("cannon", "blunderbuss", "pistol"):
        length = 15 * s if wpn == "cannon" else (14 * s if wpn == "blunderbuss" else 11 * s)
        bw = 5.4 * s if wpn == "cannon" else (3.8 * s if wpn == "blunderbuss" else 2.6 * s)
        tip = (bx + ux * length, by + uy * length)
        _draw_limb_seg(screen, (bx - ux * 2 * s, by - uy * 2 * s), tip, bw, 76 if wpn == "cannon" else 148, 10, 226)
        if wpn == "blunderbuss":
            flare = [
                (tip[0] - ux * 3 * s + px * 2.2 * s, tip[1] - uy * 3 * s + py * 2.2 * s),
                (tip[0] + ux * 1.5 * s + px * 4.5 * s, tip[1] + uy * 1.5 * s + py * 4.5 * s),
                (tip[0] + ux * 1.5 * s - px * 4.5 * s, tip[1] + uy * 1.5 * s - py * 4.5 * s),
                (tip[0] - ux * 3 * s - px * 2.2 * s, tip[1] - uy * 3 * s - py * 2.2 * s),
            ]
            draw_aa_poly(screen, ink, flare)
            draw_aa_circle(screen, (236, 236, 236), tip[0], tip[1], 2.2 * s)
        if wpn == "cannon":
            draw_aa_circle(screen, bright, tip[0], tip[1], 2.6 * s)
        if atk_p > 0.35:
            draw_aa_circle(screen, bright, tip[0] + ux * 2 * s, tip[1] + uy * 2 * s, (4.2 * atk_p) * s)

    elif wpn in ("mortar_flask", "echo_orb", "soul_lantern"):
        cx, cy = bx + ux * 6.5 * s, by + uy * 6.5 * s
        draw_aa_circle(screen, ink, cx, cy, 4.8 * s)
        fill = (210, 210, 210) if wpn == "mortar_flask" else ((90, 90, 90) if wpn == "echo_orb" else bright)
        draw_aa_circle(screen, fill, cx, cy, 3.3 * s)
        if wpn == "echo_orb":
            draw_aa_ring(screen, bright, cx, cy, max(4, int(round(5.6 * s))), 1)
        elif wpn == "soul_lantern":
            draw_aa_ring(screen, (220, 220, 220), cx, cy, max(4, int(round(5.8 * s))), 1)
            pygame.draw.line(screen, dark, (int(bx), int(by)), (int(cx), int(cy - 4 * s)), 1)


def _draw_offhand(screen, off, lx, ly, s, acc_lum, phase=0.0):
    if off == "none":
        return
    ink = (10, 10, 10)
    if off == "buckler":
        draw_aa_circle(screen, ink, lx - 2 * s, ly, 6.2 * s)
        draw_aa_circle(screen, (218, 218, 218), lx - 2 * s, ly, 4.6 * s)
        draw_aa_circle(screen, (42, 42, 42), lx - 2 * s, ly, 1.8 * s)
    elif off == "tower":
        rc = pygame.Rect(int(lx - 6.5 * s), int(ly - 8.5 * s), max(6, int(round(9.5 * s))), max(10, int(round(17.5 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(3, 3), border_radius=3)
        pygame.draw.rect(screen, (182, 182, 182), rc, border_radius=2)
        pygame.draw.line(screen, (246, 246, 246), (rc.centerx, rc.top + 2), (rc.centerx, rc.bottom - 2), 1)
    elif off == "lantern":
        rc = pygame.Rect(int(lx - 3.2 * s), int(ly + 1 * s), max(4, int(round(6.4 * s))), max(5, int(round(7.8 * s))))
        pygame.draw.rect(screen, ink, rc, border_radius=2)
        draw_aa_circle(screen, (252, 252, 252), rc.centerx, rc.centery, (2.0 + 0.3 * math.sin(phase * 3.5)) * s)
    elif off == "tome":
        rc = pygame.Rect(int(lx - 4.5 * s), int(ly - 4 * s), max(5, int(round(7.5 * s))), max(6, int(round(9.0 * s))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=1)
        pygame.draw.rect(screen, _c(min(238, acc_lum + 16)), rc, border_radius=1)
        pygame.draw.line(screen, (28, 28, 28), (rc.left + 2, rc.centery), (rc.right - 2, rc.centery), 1)
    elif off == "dagger":
        draw_aa_poly(screen, ink, [(lx, ly - 2 * s), (lx - 9 * s, ly + 4 * s), (lx - 1 * s, ly + 3 * s)])
        draw_aa_poly(screen, (240, 240, 240), [(lx - 1 * s, ly - 1 * s), (lx - 7.5 * s, ly + 3.2 * s), (lx - 1 * s, ly + 2 * s)])
    elif off == "flask":
        draw_aa_circle(screen, ink, lx - 1 * s, ly + 2 * s, 3.8 * s)
        draw_aa_circle(screen, (216, 216, 216), lx - 1 * s, ly + 2 * s, 2.4 * s)
    elif off == "pouch":
        draw_aa_circle(screen, ink, lx - 1 * s, ly + 2.5 * s, 4.2 * s)
        draw_aa_circle(screen, (158, 158, 158), lx - 1 * s, ly + 2.5 * s, 2.8 * s)
    elif off == "pocket":
        draw_aa_ring(screen, (242, 242, 242), lx - 2 * s, ly + 2 * s, max(3, int(round(3.6 * s))), 1)


def _draw_headgear(screen, head, hx, hy, hr, s, cloak_lum, acc_lum, phase=0.0):
    ink = (10, 10, 10)
    dark_c = _c(max(22, cloak_lum - 18))
    mid_c = _c(cloak_lum)
    hi_c = _c(min(248, max(acc_lum, cloak_lum + 38)))
    bright = (248, 248, 248)

    if head in ("ash_hood", "astro_hood", "tattered_shroud", "storm_cowl"):
        pts = [
            (hx - hr * 1.28, hy + hr * 0.55),
            (hx - hr * 1.18, hy - hr * 0.72),
            (hx, hy - hr * 1.48),
            (hx + hr * 1.18, hy - hr * 0.72),
            (hx + hr * 1.28, hy + hr * 0.55),
            (hx + hr * 0.88, hy + hr * 0.15),
            (hx + hr * 0.78, hy - hr * 0.68),
            (hx, hy - hr * 1.05),
            (hx - hr * 0.78, hy - hr * 0.68),
            (hx - hr * 0.88, hy + hr * 0.15),
        ]
        draw_aa_poly(screen, ink, pts)
        inner = [
            (hx - hr * 1.08, hy + hr * 0.35),
            (hx - hr * 0.98, hy - hr * 0.68),
            (hx, hy - hr * 1.28),
            (hx + hr * 0.98, hy - hr * 0.68),
            (hx + hr * 1.08, hy + hr * 0.35),
            (hx + hr * 0.84, hy - hr * 0.52),
            (hx, hy - hr * 0.98),
            (hx - hr * 0.84, hy - hr * 0.52),
        ]
        draw_aa_poly(screen, mid_c if head != "tattered_shroud" else (218, 218, 218), inner)
        if head == "astro_hood":
            draw_aa_ellipse(screen, bright, hx, hy - hr * 1.62, hr * 0.95, hr * 0.28)
            draw_aa_ellipse(screen, ink, hx, hy - hr * 1.62, hr * 0.55, hr * 0.14)
        elif head == "storm_cowl":
            for side in (-1, 1):
                pygame.draw.line(screen, bright, (int(hx + side * hr * 0.8), int(hy - hr * 0.7)), (int(hx + side * hr * 1.35), int(hy - hr * 1.45)), max(1, int(round(1.6 * s))))

    elif head == "sister_veil":
        w = math.sin(phase * 1.4) * 1.8 * s
        for side in (-1, 1):
            draw_aa_poly(screen, ink, [(hx + side * hr * 0.7, hy - hr * 0.95), (hx + side * hr * 1.55 + w * side, hy + hr * 1.5), (hx + side * hr * 0.85, hy + hr * 1.1)])
            draw_aa_poly(screen, (232, 232, 232), [(hx + side * hr * 0.75, hy - hr * 0.85), (hx + side * hr * 1.38 + w * side, hy + hr * 1.3), (hx + side * hr * 0.88, hy + hr * 0.95)])
        draw_aa_poly(screen, (242, 242, 242), [(hx - hr * 1.0, hy - hr * 0.55), (hx, hy - hr * 1.32), (hx + hr * 1.0, hy - hr * 0.55)])

    elif head == "tricorn":
        brim = [(hx - hr * 1.65, hy - hr * 0.35), (hx - hr * 0.65, hy - hr * 1.45), (hx + hr * 0.75, hy - hr * 1.32), (hx + hr * 1.65, hy - hr * 0.30), (hx, hy - hr * 0.52)]
        draw_aa_poly(screen, ink, brim)
        draw_aa_poly(screen, (72, 72, 72), [(hx - hr * 1.25, hy - hr * 0.45), (hx - hr * 0.48, hy - hr * 1.20), (hx + hr * 0.56, hy - hr * 1.10), (hx + hr * 1.25, hy - hr * 0.42)])

    elif head == "crow_hat":
        brim = [(hx - hr * 1.75, hy - hr * 0.40), (hx + hr * 1.75, hy - hr * 0.40), (hx + hr * 0.95, hy - hr * 0.82), (hx - hr * 0.95, hy - hr * 0.82)]
        draw_aa_poly(screen, ink, brim)
        draw_aa_poly(screen, ink, [(hx - hr * 0.82, hy - hr * 0.68), (hx - hr * 0.15, hy - hr * 2.05), (hx + hr * 0.82, hy - hr * 0.68)])
        pygame.draw.line(screen, bright, (int(hx + hr * 0.4), int(hy - hr * 0.8)), (int(hx + hr * 1.45), int(hy - hr * 1.75)), max(1, int(round(1.6 * s))))

    elif head == "shadow_miter":
        draw_aa_poly(screen, ink, [(hx - hr * 0.95, hy - hr * 0.45), (hx - hr * 0.65, hy - hr * 1.75), (hx, hy - hr * 2.05), (hx + hr * 0.65, hy - hr * 1.75), (hx + hr * 0.95, hy - hr * 0.45)])
        draw_aa_poly(screen, (94, 94, 94), [(hx - hr * 0.72, hy - hr * 0.58), (hx, hy - hr * 1.76), (hx + hr * 0.72, hy - hr * 0.58)])

    elif head == "brass_bowler":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.55, hr * 1.45, hr * 0.34)
        draw_aa_ellipse(screen, ink, hx, hy - hr * 1.02, hr * 0.98, hr * 0.66)
        draw_aa_ellipse(screen, (116, 116, 116), hx, hy - hr * 1.04, hr * 0.76, hr * 0.48)

    elif head == "chrono_tophat":
        draw_aa_ellipse(screen, ink, hx, hy - hr * 0.52, hr * 1.55, hr * 0.30)
        rc = pygame.Rect(int(hx - hr * 0.86), int(hy - hr * 1.95), max(6, int(round(hr * 1.72))), max(6, int(round(hr * 1.42))))
        pygame.draw.rect(screen, ink, rc, border_radius=2)
        pygame.draw.rect(screen, (72, 72, 72), rc.inflate(-3, -3), border_radius=1)
        pygame.draw.line(screen, bright, (rc.left + 2, rc.bottom - 3), (rc.right - 2, rc.bottom - 3), max(1, int(round(1.5 * s))))

    elif head in ("knight_greathelm", "monolith_helm"):
        rc = pygame.Rect(int(hx - hr * 1.08), int(hy - hr * 1.18), max(8, int(round(hr * 2.16))), max(8, int(round(hr * 2.18))))
        pygame.draw.rect(screen, ink, rc.inflate(2, 2), border_radius=4)
        pygame.draw.rect(screen, (168, 168, 168) if head == "knight_greathelm" else (74, 74, 74), rc, border_radius=3)
        pygame.draw.line(screen, (238, 238, 238), (rc.left + 3, rc.top + 2), (rc.right - 3, rc.top + 2), 1)
        if head == "knight_greathelm":
            # Crest plume
            draw_aa_poly(screen, bright, [(hx - hr * 0.25, rc.top), (hx, rc.top - hr * 0.75), (hx + hr * 0.35, rc.top)])
        else:
            draw_aa_poly(screen, ink, [(hx - hr * 0.65, rc.top), (hx, rc.top - hr * 0.95), (hx + hr * 0.65, rc.top)])

    elif head in ("demon_cowl", "horned_blindfold"):
        for side in (-1, 1):
            draw_aa_poly(screen, ink, [(hx + side * hr * 0.48, hy - hr * 0.55), (hx + side * hr * 1.48, hy - hr * 1.65), (hx + side * hr * 0.96, hy - hr * 0.20)])
            draw_aa_poly(screen, hi_c, [(hx + side * hr * 0.56, hy - hr * 0.58), (hx + side * hr * 1.28, hy - hr * 1.42), (hx + side * hr * 0.88, hy - hr * 0.28)])

    elif head == "horned_band":
        pygame.draw.rect(screen, bright, (int(hx - hr * 1.05), int(hy - hr * 0.72), max(6, int(round(hr * 2.1))), max(2, int(round(3.2 * s)))), border_radius=1)
        for side in (-1, 1):
            draw_aa_poly(screen, ink, [(hx + side * hr * 0.75, hy - hr * 0.65), (hx + side * hr * 1.32, hy - hr * 1.32), (hx + side * hr * 0.98, hy - hr * 0.42)])

    elif head == "crescent_cowl":
        draw_aa_poly(screen, ink, [(hx - hr * 1.15, hy - hr * 0.35), (hx, hy - hr * 1.75), (hx + hr * 1.15, hy - hr * 0.35)])
        draw_aa_poly(screen, bright, [(hx - hr * 0.72, hy - hr * 0.72), (hx, hy - hr * 1.72), (hx + hr * 0.72, hy - hr * 0.72), (hx, hy - hr * 1.06)])

    elif head == "oracle_crown":
        draw_aa_poly(screen, bright, [
            (hx - hr * 0.96, hy - hr * 0.65),
            (hx - hr * 0.62, hy - hr * 1.58),
            (hx - hr * 0.18, hy - hr * 0.92),
            (hx, hy - hr * 1.72),
            (hx + hr * 0.18, hy - hr * 0.92),
            (hx + hr * 0.62, hy - hr * 1.58),
            (hx + hr * 0.96, hy - hr * 0.65),
        ])

    elif head == "seraph_halo_helm":
        draw_aa_ellipse(screen, bright, hx, hy - hr * 1.58, hr * 1.28, hr * 0.34)
        draw_aa_ellipse(screen, ink, hx, hy - hr * 1.58, hr * 0.80, hr * 0.16)
        for side in (-1, 1):
            draw_aa_poly(screen, bright, [(hx + side * hr * 0.88, hy - hr * 0.25), (hx + side * hr * 1.52, hy - hr * 1.05), (hx + side * hr * 1.02, hy + hr * 0.18)])

    elif head == "plague_wrap":
        for row in (-0.55, -0.15, 0.30):
            pygame.draw.line(screen, dark_c, (int(hx - hr * 0.88), int(hy + hr * row)), (int(hx + hr * 0.88), int(hy + hr * (row - 0.12))), 1)
        draw_aa_ellipse(screen, bright, hx, hy - hr * 1.48, hr * 0.92, hr * 0.26)
        draw_aa_ellipse(screen, ink, hx, hy - hr * 1.48, hr * 0.52, hr * 0.12)

    elif head == "plague_goggles":
        draw_aa_poly(screen, ink, [(hx - hr * 1.15, hy - hr * 0.45), (hx, hy - hr * 1.32), (hx + hr * 1.15, hy - hr * 0.45)])
        draw_aa_poly(screen, (76, 76, 76), [(hx - hr * 0.95, hy - hr * 0.52), (hx, hy - hr * 1.12), (hx + hr * 0.95, hy - hr * 0.52)])

    elif head == "opera_mask":
        # Flowing veil ribbons from temple
        for side in (-1, 1):
            draw_aa_poly(screen, (52, 52, 52), [(hx + side * hr * 0.85, hy - hr * 0.65), (hx + side * hr * 1.45, hy + hr * 0.95), (hx + side * hr * 0.95, hy + hr * 0.65)])


def _draw_face(screen, face, hx, hy, hr, fx, fy, s, body_lum, dash_active=False):
    ex = fx * 1.9 * s
    ey = hy + fy * 1.6 * s
    eye_c = (252, 252, 252) if body_lum < 120 or dash_active else (14, 14, 14)
    sep = hr * 0.36
    er = max(1.4, hr * 0.18)

    if face == "visor":
        pygame.draw.rect(screen, (14, 14, 14), (int(hx - hr * 0.82 + ex * 0.35), int(ey - hr * 0.22), max(6, int(round(hr * 1.64))), max(3, int(round(hr * 0.44)))), border_radius=1)
        pygame.draw.line(screen, (250, 250, 250), (int(hx - hr * 0.56 + ex * 0.35), int(ey)), (int(hx + hr * 0.56 + ex * 0.35), int(ey)), max(1, int(round(1.6 * s))))
    elif face == "visor_vert":
        pygame.draw.rect(screen, (14, 14, 14), (int(hx - hr * 0.22 + ex * 0.35), int(hy - hr * 0.68), max(3, int(round(hr * 0.44))), max(6, int(round(hr * 1.36)))), border_radius=1)
        pygame.draw.line(screen, (250, 250, 250), (int(hx + ex * 0.35), int(hy - hr * 0.48)), (int(hx + ex * 0.35), int(hy + hr * 0.48)), max(1, int(round(1.5 * s))))
    elif face == "blindfold":
        pygame.draw.rect(screen, (14, 14, 14), (int(hx - hr * 0.95 + ex * 0.3), int(ey - hr * 0.26), max(8, int(round(hr * 1.9))), max(4, int(round(hr * 0.52)))), border_radius=2)
    elif face == "x_mask":
        for side in (-1, 1):
            cx = hx + side * sep + ex
            d = hr * 0.19
            pygame.draw.line(screen, (16, 16, 16), (int(cx - d), int(ey - d)), (int(cx + d), int(ey + d)), max(1, int(round(1.6 * s))))
            pygame.draw.line(screen, (16, 16, 16), (int(cx + d), int(ey - d)), (int(cx - d), int(ey + d)), max(1, int(round(1.6 * s))))
    elif face == "eyepatch":
        draw_aa_circle(screen, eye_c, hx - sep + ex, ey, er)
        pygame.draw.line(screen, (12, 12, 12), (int(hx + 0.5 * s), int(ey - hr * 0.28)), (int(hx + hr * 0.82), int(ey + hr * 0.24)), max(2, int(round(2.6 * s))))
    elif face == "respirator":
        draw_aa_ring(screen, (246, 246, 246), hx - sep + ex, ey - 0.5 * s, max(2, int(round(hr * 0.28))), 1)
        draw_aa_ring(screen, (246, 246, 246), hx + sep + ex, ey - 0.5 * s, max(2, int(round(hr * 0.28))), 1)
        draw_aa_circle(screen, (24, 24, 24), hx + ex, ey + hr * 0.38, hr * 0.28)
        draw_aa_circle(screen, (195, 195, 195), hx + ex, ey + hr * 0.38, hr * 0.12)
    elif face == "monocle":
        draw_aa_circle(screen, eye_c, hx - sep + ex, ey, er)
        draw_aa_circle(screen, eye_c, hx + sep + ex, ey, er)
        draw_aa_ring(screen, (248, 248, 248), hx + sep + ex, ey, max(3, int(round(hr * 0.34))), 1)
    elif face == "skull_jaw":
        draw_aa_circle(screen, (14, 14, 14), hx - sep + ex, ey, er * 1.15)
        draw_aa_circle(screen, (14, 14, 14), hx + sep + ex, ey, er * 1.15)
        for tx in (-2.4, 0.0, 2.4):
            pygame.draw.line(screen, (18, 18, 18), (int(hx + tx * s + ex * 0.5), int(hy + hr * 0.38)), (int(hx + tx * s + ex * 0.5), int(hy + hr * 0.72)), 1)
    elif face in ("luminous_slit", "hollow_glow"):
        draw_aa_circle(screen, (254, 254, 254), hx - sep + ex, ey, er * 1.05)
        draw_aa_circle(screen, (254, 254, 254), hx + sep + ex, ey, er * 1.05)
    elif face == "third_eye":
        draw_aa_circle(screen, eye_c, hx - sep + ex, ey, er)
        draw_aa_circle(screen, eye_c, hx + sep + ex, ey, er)
        draw_aa_circle(screen, (252, 252, 252), hx + ex * 0.6, ey - hr * 0.42, er * 0.85)
    elif face == "cracked_mask":
        draw_aa_circle(screen, (14, 14, 14), hx - sep + ex, ey, er * 1.05)
        draw_aa_circle(screen, (14, 14, 14), hx + sep + ex, ey, er * 1.05)
        pygame.draw.line(screen, (22, 22, 22), (int(hx + sep * 0.5), int(hy - hr * 0.7)), (int(hx + sep * 0.2), int(hy + hr * 0.6)), 1)
    else:
        draw_aa_circle(screen, eye_c, hx - sep + ex, ey, er)
        draw_aa_circle(screen, eye_c, hx + sep + ex, ey, er)
        if face == "scarred":
            pygame.draw.line(screen, (24, 24, 24), (int(hx - sep - 1.5 * s), int(ey - 2.6 * s)), (int(hx - sep + 1.5 * s), int(ey + 3.0 * s)), 1)
        elif face == "determined":
            bc = (232, 232, 232) if body_lum < 120 else (48, 48, 48)
            pygame.draw.line(screen, bc, (int(hx - sep - 2.2 * s + ex), int(ey - 2.8 * s)), (int(hx - sep + 1.8 * s + ex), int(ey - 2.0 * s)), 1)
            pygame.draw.line(screen, bc, (int(hx + sep - 1.8 * s + ex), int(ey - 2.0 * s)), (int(hx + sep + 2.2 * s + ex), int(ey - 2.8 * s)), 1)


def draw_humanoid_hero(
    screen,
    hero_id: str,
    x: float,
    y: float,
    body_lum: int,
    cloak_lum: int,
    acc_lum: int,
    *,
    scale: float = 1.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    fx: float = 0.0,
    fy: float = 1.0,
    walk_phase: float = 0.0,
    idle_phase: float = 0.0,
    anim_state: str = "idle",
    attack_progress: float = 0.0,
    swing_dir: float = 1.0,
    dash_active: bool = False,
    hurt_active: bool = False,
    has_flight: bool = False,
    cloak_nodes=None,
    air_z: float = 0.0,
    show_weapon: bool = True,
):
    """Render any of the 22 heroes as a distinct, proportioned monochrome noir humanoid."""
    cfg = HERO_SILHOUETTES.get(hero_id, HERO_SILHOUETTES["isaac"])
    s = float(scale)
    sx_m = float(scale_x)
    sy_m = float(scale_y)
    ink = (10, 10, 10)

    moving = anim_state == "move"
    atk_p = max(0.0, min(1.0, float(attack_progress)))
    breath = math.sin(idle_phase * 1.45) * 1.15 * s
    hover = (-4.5 + math.sin(walk_phase + idle_phase * 1.3) * 2.4) * s if has_flight else breath * 0.45

    stride = math.sin(walk_phase * 2.2) if moving else 0.0
    bob = abs(math.cos(walk_phase * 2.2)) * 2.0 * s if moving else 0.0
    lean_x = fx * (4.2 * s if dash_active else (1.8 * s if moving else 0.0))
    if hurt_active:
        lean_x -= fx * 3.5 * s
    recoil = atk_p * 1.9 * s

    # Vertical anchor: feet at y + 18*s, hips at y + 6*s, shoulders at y - 10*s, head at y - 19*s
    hip_y = y + 5.0 * s + hover - bob - air_z
    th = cfg["th"] * s * sy_m
    sh_y = hip_y - th
    sw = cfg["sw"] * s * sx_m
    ww = cfg["ww"] * s * sx_m
    cx = x + lean_x - fx * recoil * 0.45

    # Subtle contrast rim glow behind silhouette so dark heroes stay crisp on dark stone
    if body_lum < 95 or cloak_lum < 65:
        rim_gl = get_glow_surf(max(12, int(round(26 * s))), 190, 26)
        screen.blit(rim_gl, (int(cx - rim_gl.get_width() * 0.5), int(sh_y + th * 0.45 - rim_gl.get_height() * 0.5)))

    # Dash speed streaks
    if dash_active:
        for k in (-1, 0, 1):
            oy = sh_y + (k + 1) * th * 0.45
            pygame.draw.line(
                screen,
                (236, 236, 236),
                (int(cx - fx * 18 * s), int(oy - fy * 14 * s)),
                (int(cx - fx * 6 * s), int(oy - fy * 4 * s)),
                max(1, int(round(1.6 * s))),
            )

    # 1. Dynamic trailing cloak ribbon (if physics nodes provided)
    if cloak_nodes and len(cloak_nodes) >= 2:
        left_pts, right_pts = [], []
        for idx, (nx, ny) in enumerate(cloak_nodes):
            hw = max(2.2, (sw * 0.82 - idx * 1.2 * s))
            left_pts.append((nx - hw, ny + hover + 2 * s - air_z))
            right_pts.append((nx + hw, ny + hover + 2 * s - air_z))
        ribbon = left_pts + list(reversed(right_pts))
        if len(ribbon) >= 4:
            draw_aa_poly(screen, ink, ribbon)
            c_in = _c(max(20, cloak_lum - 20))
            in_l = [(px + 1.8 * s, py) for px, py in left_pts[:-1]]
            in_r = [(px - 1.8 * s, py) for px, py in right_pts[:-1]]
            if len(in_l) >= 2:
                draw_aa_poly(screen, c_in, in_l + list(reversed(in_r)))

    # 2. Back cape / wings
    cape = cfg["cape"]
    flutter = math.sin(idle_phase * 1.9 + walk_phase * 1.4) * 2.2 * s
    if cape in ("wings_dark", "wings_light") or has_flight and hero_id not in ("lost",):
        flap = math.sin(walk_phase * 1.8 + idle_phase * 1.6) * 3.4 * s
        w_fill = (240, 240, 240) if (cape == "wings_light" or hero_id == "seraph") else (48, 48, 48)
        for side in (-1, 1):
            w_out = [(cx, sh_y + 3 * s), (cx + side * 26 * s, sh_y - 10 * s - flap), (cx + side * 21 * s, hip_y + 5 * s), (cx + side * 9 * s, hip_y + 1 * s)]
            w_in = [(cx, sh_y + 4 * s), (cx + side * 21.5 * s, sh_y - 7.5 * s - flap), (cx + side * 17.5 * s, hip_y + 2.5 * s), (cx + side * 8 * s, hip_y)]
            draw_aa_poly(screen, ink, w_out)
            draw_aa_poly(screen, w_fill, w_in)
    elif cape in ("full", "tattered", "mantle"):
        hem_y = hip_y + (13.0 * s if cape != "mantle" else 4.5 * s)
        hw_b = sw * (1.26 if cape == "full" else 1.18)
        poly = [
            (cx - sw * 0.92, sh_y + 1 * s),
            (cx + sw * 0.92, sh_y + 1 * s),
            (cx + hw_b + flutter * 0.4, hem_y),
            (cx, hem_y + (2.5 * s if cape == "full" else -2.0 * s)),
            (cx - hw_b - flutter * 0.4, hem_y),
        ]
        draw_aa_poly(screen, ink, poly)
        draw_aa_poly(screen, _c(max(18, cloak_lum - 18)), [
            (cx - sw * 0.78, sh_y + 2 * s),
            (cx + sw * 0.78, sh_y + 2 * s),
            (cx + hw_b * 0.86 + flutter * 0.3, hem_y - 1.5 * s),
            (cx - hw_b * 0.86 - flutter * 0.3, hem_y - 1.5 * s),
        ])
    elif cape == "spectral":
        tail = [(cx - sw * 0.9, sh_y + 4 * s), (cx + sw * 0.9, sh_y + 4 * s), (cx + sw * 0.4 + flutter, hip_y + 15 * s), (cx, hip_y + 19 * s), (cx - sw * 0.4 + flutter, hip_y + 14 * s)]
        draw_aa_poly(screen, ink, tail)
        draw_aa_poly(screen, (206, 206, 206), [(cx - sw * 0.72, sh_y + 5 * s), (cx + sw * 0.72, sh_y + 5 * s), (cx + flutter * 0.8, hip_y + 16.5 * s)])

    # 3. Articulated legs + boots (or draped robe hem)
    arch = cfg["arch"]
    if not has_flight and arch != "shroud":
        leg_sep = max(3.6 * s, ww * 0.46)
        l_foot = (cx - leg_sep - stride * 2.2 * s, hip_y + 12.2 * s + stride * 3.6 * s)
        r_foot = (cx + leg_sep + stride * 2.2 * s, hip_y + 12.2 * s - stride * 3.6 * s)
        l_hip = (cx - leg_sep * 0.85, hip_y - 1.0 * s)
        r_hip = (cx + leg_sep * 0.85, hip_y - 1.0 * s)
        leg_lum = max(24, cloak_lum - 24) if arch != "skeleton" else 224
        _draw_limb_seg(screen, l_hip, l_foot, 3.6 * s if arch != "skeleton" else 2.4 * s, leg_lum, 10)
        _draw_limb_seg(screen, r_hip, r_foot, 3.6 * s if arch != "skeleton" else 2.4 * s, leg_lum, 10)
        # Boots
        for foot in (l_foot, r_foot):
            draw_aa_ellipse(screen, ink, foot[0] + fx * 0.8 * s, foot[1] + 1.0 * s, 4.1 * s, 2.7 * s)
            draw_aa_ellipse(screen, _c(min(185, leg_lum + 42)), foot[0] + fx * 0.8 * s, foot[1] + 0.5 * s, 2.5 * s, 1.5 * s)

    # 4. Lower coat tails / robe skirt
    if arch in ("robe", "vestment"):
        skirt = [
            (cx - ww * 1.02, hip_y - 2 * s),
            (cx + ww * 1.02, hip_y - 2 * s),
            (cx + ww * 1.48 + flutter * 0.3, hip_y + 11.5 * s),
            (cx - ww * 1.48 - flutter * 0.3, hip_y + 11.5 * s),
        ]
        draw_aa_poly(screen, ink, skirt)
        draw_aa_poly(screen, _c(cloak_lum), [
            (cx - ww * 0.86, hip_y - 1 * s),
            (cx + ww * 0.86, hip_y - 1 * s),
            (cx + ww * 1.30 + flutter * 0.25, hip_y + 10.2 * s),
            (cx - ww * 1.30 - flutter * 0.25, hip_y + 10.2 * s),
        ])
        # Vertical fold + center trim
        pygame.draw.line(screen, _c(min(248, acc_lum + 22)), (int(cx), int(hip_y)), (int(cx), int(hip_y + 10 * s)), max(1, int(round(1.6 * s))))
    elif arch in ("trenchcoat", "alchemist", "duelist"):
        for side in (-1, 1):
            tail = [
                (cx + side * 1.5 * s, hip_y - 1 * s),
                (cx + side * ww * 1.06, hip_y - 1 * s),
                (cx + side * (ww * 1.32 + stride * 1.4 * s * side), hip_y + 9.2 * s),
                (cx + side * 2.2 * s, hip_y + 8.5 * s),
            ]
            draw_aa_poly(screen, ink, tail)
            draw_aa_poly(screen, _c(max(22, cloak_lum - 6)), [
                (cx + side * 2.1 * s, hip_y),
                (cx + side * ww * 0.92, hip_y),
                (cx + side * (ww * 1.15 + stride * 1.2 * s * side), hip_y + 8.0 * s),
                (cx + side * 2.6 * s, hip_y + 7.4 * s),
            ])

    # 5. Torso (anatomical trapezoid with dark rim, key-light, belt, and class texture)
    torso_out = [
        (cx - sw - 1.5 * s, sh_y - 0.8 * s),
        (cx + sw + 1.5 * s, sh_y - 0.8 * s),
        (cx + ww + 1.5 * s, hip_y + 1.2 * s),
        (cx - ww - 1.5 * s, hip_y + 1.2 * s),
    ]
    torso_in = [
        (cx - sw, sh_y),
        (cx + sw, sh_y),
        (cx + ww, hip_y),
        (cx - ww, hip_y),
    ]
    draw_aa_poly(screen, ink, torso_out)
    draw_aa_poly(screen, _c(cloak_lum if arch != "skeleton" else 34), torso_in)
    # Key-light highlight across chest/shoulders
    t_hi = _c(min(250, cloak_lum + 42))
    t_sh = _c(max(16, cloak_lum - 26))
    pygame.draw.line(screen, t_hi, (int(cx - sw * 0.82), int(sh_y + 1.5 * s)), (int(cx + sw * 0.62), int(sh_y + 1.5 * s)), max(1, int(round(1.6 * s))))

    if arch == "plate":
        # Beveled breastplate seam + rivets
        pygame.draw.line(screen, t_hi, (int(cx), int(sh_y + 2 * s)), (int(cx), int(hip_y - 3 * s)), max(1, int(round(1.4 * s))))
        pygame.draw.line(screen, t_sh, (int(cx - sw * 0.72), int(sh_y + th * 0.48)), (int(cx + sw * 0.72), int(sh_y + th * 0.48)), max(1, int(round(1.5 * s))))
    elif arch == "skeleton":
        # Exposed pale ribcage bars
        for r_i in range(3):
            ry = sh_y + (4.2 + r_i * 3.8) * s
            rw = (sw * (0.76 - r_i * 0.08))
            pygame.draw.line(screen, (238, 238, 238), (int(cx - rw), int(ry)), (int(cx + rw), int(ry)), max(1, int(round(2.0 * s))))
        pygame.draw.line(screen, (246, 246, 246), (int(cx), int(sh_y + 2 * s)), (int(cx), int(hip_y - 1 * s)), max(1, int(round(2.0 * s))))
    elif arch in ("trenchcoat", "alchemist", "duelist"):
        # Diagonal coat lapels / bandolier strap
        pygame.draw.line(screen, _c(min(244, acc_lum + 18)), (int(cx - sw * 0.65), int(sh_y + 1 * s)), (int(cx + ww * 0.75), int(hip_y - 2 * s)), max(1, int(round(1.8 * s))))
        if arch == "trenchcoat":
            for b_i in (0.34, 0.62):
                draw_aa_circle(screen, (232, 232, 232), cx - 2.2 * s, sh_y + th * b_i, 1.1 * s)
                draw_aa_circle(screen, (232, 232, 232), cx + 2.2 * s, sh_y + th * b_i, 1.1 * s)
    elif arch == "vestment":
        # Chest cross / radiant emblem
        pygame.draw.line(screen, (248, 248, 248), (int(cx), int(sh_y + 3 * s)), (int(cx), int(hip_y - 3 * s)), max(1, int(round(1.8 * s))))
        pygame.draw.line(screen, (248, 248, 248), (int(cx - 4 * s), int(sh_y + th * 0.4)), (int(cx + 4 * s), int(sh_y + th * 0.4)), max(1, int(round(1.6 * s))))
    elif arch == "rogue":
        # Crossed harness straps
        pygame.draw.line(screen, t_hi, (int(cx - sw * 0.68), int(sh_y + 1 * s)), (int(cx + ww * 0.68), int(hip_y - 2 * s)), 1)
        pygame.draw.line(screen, t_hi, (int(cx + sw * 0.68), int(sh_y + 1 * s)), (int(cx - ww * 0.68), int(hip_y - 2 * s)), 1)

    # Belt & buckle
    if arch != "shroud":
        pygame.draw.line(screen, ink, (int(cx - ww * 1.02), int(hip_y - 2.2 * s)), (int(cx + ww * 1.02), int(hip_y - 2.2 * s)), max(2, int(round(2.8 * s))))
        pygame.draw.rect(screen, _c(min(248, acc_lum + 34)), (int(cx - 2.2 * s), int(hip_y - 3.6 * s), max(3, int(round(4.4 * s))), max(2, int(round(2.8 * s)))), border_radius=1)

    # 6. Shoulders / pauldrons
    p_r = (4.6 if arch == "plate" else 3.4) * s
    for side in (-1, 1):
        draw_aa_circle(screen, ink, cx + side * sw, sh_y + 1.8 * s, p_r + 1.2 * s)
        draw_aa_circle(screen, _c(min(242, cloak_lum + (26 if arch == "plate" else 10))), cx + side * sw, sh_y + 1.8 * s, p_r)
        if arch == "plate":
            draw_aa_circle(screen, (246, 246, 246), cx + side * (sw - 0.8 * s), sh_y + 0.8 * s, p_r * 0.36)

    # 7. Neck & collar (clearly separates head from torso!)
    hr = cfg["hr"] * s * (0.65 + 0.35 * sx_m)
    head_cx = cx - fx * recoil * 0.55
    head_cy = sh_y - hr * 1.08 - 1.6 * s - fy * recoil * 0.35
    pygame.draw.rect(screen, ink, (int(cx - 3.2 * s), int(sh_y - 4.2 * s), max(4, int(round(6.4 * s))), max(4, int(round(5.4 * s)))))
    pygame.draw.rect(screen, _c(max(24, body_lum - 28)), (int(cx - 2.2 * s), int(sh_y - 3.6 * s), max(2, int(round(4.4 * s))), max(3, int(round(4.4 * s)))))

    collar = cfg["collar"]
    if collar == "scarf":
        draw_aa_poly(screen, ink, [(cx - sw * 0.65, sh_y - 2.4 * s), (cx + sw * 0.65, sh_y - 2.4 * s), (cx + sw * 0.45, sh_y + 3.2 * s), (cx - sw * 0.45, sh_y + 3.2 * s)])
        draw_aa_poly(screen, (154, 154, 154), [(cx - sw * 0.54, sh_y - 1.6 * s), (cx + sw * 0.54, sh_y - 1.6 * s), (cx + sw * 0.36, sh_y + 2.2 * s), (cx - sw * 0.36, sh_y + 2.2 * s)])
        draw_aa_poly(screen, (164, 164, 164), [(cx - sw * 0.36, sh_y + 1.4 * s), (cx - sw * 0.92 - flutter, sh_y + 10.5 * s), (cx - sw * 0.25, sh_y + 9.2 * s)])
    elif collar == "high_lapel":
        draw_aa_poly(screen, ink, [(cx - sw * 0.58, sh_y - 4.6 * s), (cx - 2.2 * s, sh_y + 2.5 * s), (cx + 2.2 * s, sh_y + 2.5 * s), (cx + sw * 0.58, sh_y - 4.6 * s), (cx + sw * 0.42, sh_y - 0.5 * s), (cx - sw * 0.42, sh_y - 0.5 * s)])
    elif collar == "gorget":
        draw_aa_ellipse(screen, ink, cx, sh_y - 0.5 * s, sw * 0.62, 3.6 * s)
        draw_aa_ellipse(screen, (206, 206, 206), cx, sh_y - 0.8 * s, sw * 0.48, 2.3 * s)
    elif collar == "fur":
        for fi in (-0.55, -0.2, 0.2, 0.55):
            draw_aa_circle(screen, ink, cx + sw * fi, sh_y - 0.5 * s, 3.6 * s)
            draw_aa_circle(screen, (176, 176, 176), cx + sw * fi, sh_y - 0.7 * s, 2.4 * s)
    elif collar == "ruff":
        draw_aa_ellipse(screen, (240, 240, 240), cx, sh_y - 0.8 * s, sw * 0.66, 2.8 * s)

    # 8. Articulated two-segment arms + hands + off-hand + main-hand weapon
    arm_swing = stride * 4.5 * s if moving else math.sin(idle_phase * 1.4) * 1.1 * s
    if dash_active:
        arm_swing = -4.0 * s
    elif hurt_active:
        arm_swing = -2.5 * s

    l_sh = (cx - sw, sh_y + 2.2 * s)
    r_sh = (cx + sw, sh_y + 2.2 * s)
    # Off-hand (left)
    l_elb = (l_sh[0] - 2.6 * s, l_sh[1] + 5.8 * s - arm_swing * 0.4)
    l_hand = (l_elb[0] + (1.2 * s if not hurt_active else 3.2 * s), l_elb[1] + 5.6 * s - arm_swing * 0.6)
    # Main weapon hand (right — rotates/extends slightly toward aim direction)
    aim_reach = 5.5 * s if atk_p > 0.01 else 2.2 * s
    r_elb = (r_sh[0] + 2.2 * s + fx * aim_reach * 0.35, r_sh[1] + 5.4 * s + arm_swing * 0.35 + fy * aim_reach * 0.25)
    r_hand = (r_elb[0] + fx * aim_reach * 0.9, r_elb[1] + 5.0 * s + arm_swing * 0.4 + fy * aim_reach * 0.75)

    sleeve_lum = max(24, cloak_lum - 8) if arch != "skeleton" else 224
    aw = 3.1 * s if arch != "skeleton" else 2.0 * s
    _draw_limb_seg(screen, l_sh, l_elb, aw, sleeve_lum, 10)
    _draw_limb_seg(screen, l_elb, l_hand, aw * 0.88, sleeve_lum, 10)
    _draw_limb_seg(screen, r_sh, r_elb, aw, sleeve_lum, 10)
    _draw_limb_seg(screen, r_elb, r_hand, aw * 0.88, sleeve_lum, 10)

    # Hands / gauntlets
    glove_lum = body_lum if arch != "plate" else 198
    for hp in (l_hand, r_hand):
        draw_aa_circle(screen, ink, hp[0], hp[1], 3.1 * s)
        draw_aa_circle(screen, _c(glove_lum), hp[0], hp[1], 2.0 * s)

    _draw_offhand(screen, cfg["off"], l_hand[0], l_hand[1], s, acc_lum, idle_phase)

    # 9. Head (proportioned humanoid disc) + face/mask + headgear
    if cfg["head"] not in ("knight_greathelm", "monolith_helm"):
        head_spr = get_disc_sprite(max(5, int(round(hr))), body_lum, outline_lum=12, hi_lum=252)
        screen.blit(head_spr, (int(round(head_cx - head_spr.get_width() * 0.5)), int(round(head_cy - head_spr.get_height() * 0.5))))

    _draw_headgear(screen, cfg["head"], head_cx, head_cy, hr, s, cloak_lum, acc_lum, idle_phase)
    _draw_face(screen, cfg["face"], head_cx, head_cy, hr, fx, fy, s, body_lum, dash_active=dash_active)

    # 10. Signature handheld weapon (drawn over foreground for crisp readability)
    if show_weapon:
        _draw_weapon(screen, cfg["wpn"], r_hand[0], r_hand[1], fx, fy, s, acc_lum, atk_p, swing_dir=swing_dir, phase=idle_phase)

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
    if melee_arc and atk_p > 0.18:
        trail_ang = ang - swing_dir * 0.65 * atk_p
        arc_r = 16.5 * s
        p_t0 = (bx + math.cos(trail_ang) * arc_r, by + math.sin(trail_ang) * arc_r)
        p_t1 = (bx + math.cos((trail_ang + ang) * 0.5) * (arc_r + 2.5 * s), by + math.sin((trail_ang + ang) * 0.5) * (arc_r + 2.5 * s))
        p_t2 = (bx + ux * arc_r, by + uy * arc_r)
        pygame.draw.aalines(screen, (238, 238, 238), False, [p_t0, p_t1, p_t2])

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


def _draw_face(screen, face, hx, hy, hr, fx, fy, s, body_lum, dash_active=False, idle_phase=0.0, hurt_active=False):
    ex = fx * 1.9 * s
    ey = hy + fy * 1.6 * s
    eye_c = (252, 252, 252) if body_lum < 120 or dash_active else (14, 14, 14)
    sep = hr * 0.36
    blink = (not dash_active) and (not hurt_active) and (math.sin(idle_phase * 0.43 + hx * 0.03) > 0.986)
    er = max(0.8, hr * (0.09 if blink else 0.19))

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
        draw_aa_circle(screen, (14, 14, 14), hx - sep + ex, ey, max(1.5, hr * 0.20))
        draw_aa_circle(screen, (14, 14, 14), hx + sep + ex, ey, max(1.5, hr * 0.20))
        for tx in (-2.4, 0.0, 2.4):
            pygame.draw.line(screen, (18, 18, 18), (int(hx + tx * s + ex * 0.5), int(hy + hr * 0.38)), (int(hx + tx * s + ex * 0.5), int(hy + hr * 0.72)), 1)
    elif face in ("luminous_slit", "hollow_glow"):
        draw_aa_circle(screen, (254, 254, 254), hx - sep + ex, ey, er * 1.05)
        draw_aa_circle(screen, (254, 254, 254), hx + sep + ex, ey, er * 1.05)
    elif face == "third_eye":
        draw_aa_circle(screen, eye_c, hx - sep + ex, ey, er)
        draw_aa_circle(screen, eye_c, hx + sep + ex, ey, er)
        draw_aa_circle(screen, (252, 252, 252), hx + ex * 0.6, ey - hr * 0.42, max(1.1, hr * 0.16))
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


WEAPON_BARREL_LENGTHS = {
    "crossbow": 14.5,
    "censer": 13.0,
    "dagger": 12.5,
    "stiletto": 14.0,
    "rapier": 19.0,
    "claymore": 18.0,
    "katana": 17.5,
    "scythe": 18.5,
    "spear": 22.0,
    "glaive": 20.0,
    "pike": 20.0,
    "halberd": 20.5,
    "warhammer": 16.0,
    "trident": 19.5,
    "prism_rod": 16.0,
    "staff": 16.0,
    "cannon": 17.0,
    "blunderbuss": 16.0,
    "revolver": 14.0,
    "rifle": 18.5,
    "carbine": 17.5,
    "pistol": 13.5,
    "mortar_flask": 12.0,
    "echo_orb": 12.0,
    "soul_lantern": 12.5,
}

_STYLE_TO_AMMO = {
    "bolt":            dict(ammo_type="pierce_bolt",    is_auto=True,  recoil_kick=1.15, bloom_per_shot=0.042, ejects_casing=True,  armor_pierce=0.25, knockback_mult=1.05),
    "lance":           dict(ammo_type="pierce_bolt",    is_auto=False, recoil_kick=1.40, bloom_per_shot=0.030, ejects_casing=False, armor_pierce=0.35, knockback_mult=1.25),
    "stiletto":        dict(ammo_type="auto_fmj",       is_auto=True,  recoil_kick=0.95, bloom_per_shot=0.048, ejects_casing=True,  armor_pierce=0.20, knockback_mult=0.88),
    "chrono_needle":   dict(ammo_type="auto_fmj",       is_auto=True,  recoil_kick=0.85, bloom_per_shot=0.045, ejects_casing=True,  armor_pierce=0.30, knockback_mult=0.85),
    "rapier":          dict(ammo_type="pierce_bolt",    is_auto=False, recoil_kick=1.10, bloom_per_shot=0.025, ejects_casing=False, armor_pierce=0.40, knockback_mult=1.00),
    "radiant_spear":   dict(ammo_type="pierce_bolt",    is_auto=False, recoil_kick=1.35, bloom_per_shot=0.024, ejects_casing=False, armor_pierce=0.35, knockback_mult=1.18),
    "dagger":          dict(ammo_type="scatter_pellet", is_auto=True,  recoil_kick=0.90, bloom_per_shot=0.040, ejects_casing=False, armor_pierce=0.15, knockback_mult=0.90),
    "crescent_blade":  dict(ammo_type="blade_wave",     is_auto=False, recoil_kick=1.60, bloom_per_shot=0.020, ejects_casing=False, armor_pierce=0.28, knockback_mult=1.45),
    "katana_arc":      dict(ammo_type="blade_wave",     is_auto=True,  recoil_kick=1.05, bloom_per_shot=0.032, ejects_casing=False, armor_pierce=0.30, knockback_mult=1.12),
    "scythe":          dict(ammo_type="blade_wave",     is_auto=False, recoil_kick=1.55, bloom_per_shot=0.022, ejects_casing=False, armor_pierce=0.25, knockback_mult=1.35),
    "pulse_wave":      dict(ammo_type="plasma_orb",     is_auto=False, recoil_kick=1.20, bloom_per_shot=0.026, ejects_casing=False, armor_pierce=0.10, knockback_mult=1.30),
    "shock_wave":      dict(ammo_type="heavy_slug",     is_auto=False, recoil_kick=2.10, bloom_per_shot=0.055, ejects_casing=True,  armor_pierce=0.22, knockback_mult=1.75),
    "soul_pulse":      dict(ammo_type="plasma_orb",     is_auto=False, recoil_kick=1.00, bloom_per_shot=0.024, ejects_casing=False, armor_pierce=0.20, knockback_mult=1.10),
    "prism_ray":       dict(ammo_type="arc_cell",       is_auto=True,  recoil_kick=0.92, bloom_per_shot=0.036, ejects_casing=False, armor_pierce=0.28, knockback_mult=0.95),
    "coin_shot":       dict(ammo_type="coin_disc",      is_auto=True,  recoil_kick=1.30, bloom_per_shot=0.058, ejects_casing=True,  armor_pierce=0.18, knockback_mult=1.15),
    "venom_flask":     dict(ammo_type="venom_vial",     is_auto=False, recoil_kick=1.25, bloom_per_shot=0.035, ejects_casing=False, armor_pierce=0.15, knockback_mult=1.05),
    "spark_orb":       dict(ammo_type="arc_cell",       is_auto=True,  recoil_kick=1.00, bloom_per_shot=0.044, ejects_casing=False, armor_pierce=0.22, knockback_mult=0.95),
    "echo_bolt":       dict(ammo_type="seeker_shard",   is_auto=True,  recoil_kick=0.95, bloom_per_shot=0.038, ejects_casing=True,  armor_pierce=0.20, knockback_mult=1.00),
    "bone_cleaver":    dict(ammo_type="heavy_slug",     is_auto=False, recoil_kick=1.75, bloom_per_shot=0.030, ejects_casing=False, armor_pierce=0.30, knockback_mult=1.50),
    "arc_trident":     dict(ammo_type="arc_cell",       is_auto=False, recoil_kick=1.45, bloom_per_shot=0.028, ejects_casing=False, armor_pierce=0.26, knockback_mult=1.25),
    "brimstone_lance": dict(ammo_type="heavy_slug",     is_auto=False, recoil_kick=1.95, bloom_per_shot=0.025, ejects_casing=False, armor_pierce=0.45, knockback_mult=1.45),
    "void_vortex":     dict(ammo_type="plasma_orb",     is_auto=False, recoil_kick=1.20, bloom_per_shot=0.022, ejects_casing=False, armor_pierce=0.25, knockback_mult=0.90),
}


def get_hero_ammo_profile(hero_id: str) -> dict:
    """Return realistic ammo class, recoil, bloom, casing ejection, and armor-pierce parameters."""
    wp = get_hero_weapon_profile(hero_id)
    style = str(wp.get("style", "default"))
    base = _STYLE_TO_AMMO.get(style)
    if base is not None:
        return dict(base)
    return dict(ammo_type="auto_fmj", is_auto=True, recoil_kick=1.05, bloom_per_shot=0.042, ejects_casing=True, armor_pierce=0.15, knockback_mult=1.0)


def _smooth_contour(pts, ratio: float = 0.22, closed: bool = True, iterations: int = 1):
    """Apply gentle Chaikin corner-cutting to remove jagged polygon edges while preserving silhouette."""
    cur = list(pts)
    if len(cur) < 3:
        return cur
    r = max(0.05, min(0.35, float(ratio)))
    for _ in range(max(1, int(iterations))):
        nxt = []
        n = len(cur)
        limit = n if closed else n - 1
        if not closed:
            nxt.append(cur[0])
        for i in range(limit):
            p0 = cur[i]
            p1 = cur[(i + 1) % n]
            qx = p0[0] + (p1[0] - p0[0]) * r
            qy = p0[1] + (p1[1] - p0[1]) * r
            rx = p0[0] + (p1[0] - p0[0]) * (1.0 - r)
            ry = p0[1] + (p1[1] - p0[1]) * (1.0 - r)
            nxt.append((qx, qy))
            nxt.append((rx, ry))
        if not closed:
            nxt.append(cur[-1])
        cur = nxt
    return cur


def _draw_smooth_cloak(screen, cx, sh_y, hip_y, sw, s, cloak_lum, acc_lum, cape, fx, fy, flutter, dash_active, cloak_nodes, hover, air_z):
    """Render a full, volumetric, softly curved cloak anchored cleanly at the hero's shoulders."""
    ink = (10, 10, 10)
    outer_col = _c(max(18, cloak_lum - 16))
    inner_col = _c(max(12, cloak_lum - 34))
    fold_col = _c(min(242, cloak_lum + 18))

    # Dynamic wind/velocity drift from physics nodes when moving or dashing
    drift_x = -fx * (10.5 * s if dash_active else 3.2 * s)
    drift_y = -fy * (4.0 * s if dash_active else 1.2 * s)
    if cloak_nodes and len(cloak_nodes) >= 3:
        tail_x, tail_y = cloak_nodes[-1]
        dx_n = max(-22.0 * s, min(22.0 * s, (tail_x - cx) * 0.72))
        dy_n = max(-8.0 * s, min(14.0 * s, (tail_y - (hip_y + 6.0 * s)) * 0.35))
        drift_x = drift_x * 0.35 + dx_n * 0.65
        drift_y = drift_y * 0.35 + dy_n * 0.65

    if cape == "mantle":
        hem_y = hip_y + 7.5 * s + max(0.0, drift_y * 0.4)
        top_w = sw * 1.14
        bot_w = sw * 1.38
        raw_outer = [
            (cx - top_w, sh_y - 0.6 * s),
            (cx, sh_y - 2.2 * s),
            (cx + top_w, sh_y - 0.6 * s),
            (cx + bot_w + drift_x * 0.65 + flutter * 0.45, hem_y - 0.8 * s),
            (cx + bot_w * 0.48 + drift_x * 0.72, hem_y + 2.4 * s),
            (cx + drift_x * 0.75, hem_y + 0.6 * s),
            (cx - bot_w * 0.48 + drift_x * 0.72, hem_y + 2.4 * s),
            (cx - bot_w + drift_x * 0.65 - flutter * 0.45, hem_y - 0.8 * s),
        ]
    elif cape == "spectral":
        hem_y = hip_y + 18.5 * s + max(-2.0 * s, drift_y * 0.65)
        top_w = sw * 1.08
        bot_w = sw * 1.24
        raw_outer = [
            (cx - top_w, sh_y + 1.0 * s),
            (cx + top_w, sh_y + 1.0 * s),
            (cx + bot_w + drift_x * 0.55, hip_y + 8.0 * s),
            (cx + sw * 0.62 + drift_x * 0.95 + flutter * 0.8, hem_y - 2.0 * s),
            (cx + drift_x * 1.05 + flutter * 0.5, hem_y + 3.2 * s),
            (cx - sw * 0.62 + drift_x * 0.95 - flutter * 0.6, hem_y - 2.5 * s),
            (cx - bot_w + drift_x * 0.55, hip_y + 8.0 * s),
        ]
        outer_col = (196, 196, 196)
        inner_col = (156, 156, 156)
        fold_col = (242, 242, 242)
    else:
        # Full & tattered hero cloaks: lush, continuous drape past knees with scalloped hem
        is_tat = cape == "tattered"
        hem_y = hip_y + (15.5 * s if not is_tat else 16.5 * s) + max(-2.0 * s, drift_y * 0.55)
        top_w = sw * 1.12
        mid_w = sw * 1.32
        bot_w = sw * (1.56 if not is_tat else 1.48)
        mid_y = (sh_y + hem_y) * 0.52
        notch = -2.2 * s if is_tat else 2.2 * s
        raw_outer = [
            (cx - top_w, sh_y - 0.5 * s),
            (cx, sh_y - 2.0 * s),
            (cx + top_w, sh_y - 0.5 * s),
            (cx + mid_w + drift_x * 0.45 + flutter * 0.25, mid_y),
            (cx + bot_w + drift_x * 0.95 + flutter * 0.65, hem_y - 1.2 * s),
            (cx + bot_w * 0.52 + drift_x * 0.98 + flutter * 0.25, hem_y + 3.0 * s),
            (cx + drift_x * 1.00, hem_y + notch),
            (cx - bot_w * 0.52 + drift_x * 0.98 - flutter * 0.25, hem_y + 3.0 * s),
            (cx - bot_w + drift_x * 0.95 - flutter * 0.65, hem_y - 1.2 * s),
            (cx - mid_w + drift_x * 0.45 - flutter * 0.25, mid_y),
        ]

    smooth_out = _smooth_contour(raw_outer, ratio=0.22, closed=True, iterations=1)
    # Soft outer ink rim
    draw_aa_poly(screen, ink, smooth_out)

    # Inset main cloak fabric toward centroid for crisp, uniform contour thickness
    mx = sum(p[0] for p in raw_outer) / len(raw_outer)
    my = sum(p[1] for p in raw_outer) / len(raw_outer)
    inset_f = 0.87
    raw_in = [(mx + (px - mx) * inset_f, my + (py - my) * inset_f) for px, py in raw_outer]
    smooth_in = _smooth_contour(raw_in, ratio=0.22, closed=True, iterations=1)
    draw_aa_poly(screen, outer_col, smooth_in)

    # Shaded inner lining near bottom hem for volumetric depth
    lining = [
        (cx - sw * 0.72 + drift_x * 0.45, hip_y + 2.0 * s),
        (cx + sw * 0.72 + drift_x * 0.45, hip_y + 2.0 * s),
        (cx + sw * 0.96 + drift_x * 0.88, hem_y - 1.4 * s),
        (cx + drift_x * 0.92, hem_y + 0.8 * s),
        (cx - sw * 0.96 + drift_x * 0.88, hem_y - 1.4 * s),
    ]
    draw_aa_poly(screen, inner_col, _smooth_contour(lining, ratio=0.22, closed=True, iterations=1))

    # Subtle vertical drapery fold highlights (no harsh cross-lines!)
    for side in (-0.52, 0.52):
        f_top = (cx + sw * side * 0.95, sh_y + 3.5 * s)
        f_mid = (cx + sw * side * 1.18 + drift_x * 0.45, (sh_y + hem_y) * 0.54)
        f_bot = (cx + sw * side * 1.32 + drift_x * 0.84 + flutter * 0.25 * (1 if side > 0 else -1), hem_y - 2.2 * s)
        fold_pts = _smooth_contour([f_top, f_mid, f_bot], ratio=0.25, closed=False, iterations=1)
        if len(fold_pts) >= 2:
            pygame.draw.aalines(screen, fold_col, False, fold_pts)

    # Smooth anti-aliased outer outline
    if len(smooth_out) >= 3:
        pygame.draw.aalines(screen, ink, True, smooth_out)


def get_hero_muzzle_pos(
    hero_id: str,
    x: float,
    y: float,
    fx: float,
    fy: float,
    *,
    scale: float = 1.0,
    attack_progress: float = 0.0,
    air_z: float = 0.0,
    walk_phase: float = 0.0,
    idle_phase: float = 0.0,
    moving: bool = False,
    dash_active: bool = False,
) -> tuple[float, float]:
    """Return exact world (mx, my) coordinates of the hero's weapon muzzle / strike tip."""
    cfg = HERO_SILHOUETTES.get(hero_id, HERO_SILHOUETTES["isaac"])
    s = float(scale)
    d = math.hypot(fx, fy)
    if d > 1e-5:
        ux, uy = fx / d, fy / d
    else:
        ux, uy = 0.0, 1.0
    atk_p = max(0.0, min(1.0, float(attack_progress)))
    stride = math.sin(walk_phase * 2.2) if moving else 0.0
    bob = abs(math.cos(walk_phase * 2.2)) * 2.0 * s if moving else 0.0
    lean_x = ux * (4.2 * s if dash_active else (1.8 * s if moving else 0.0))
    recoil = atk_p * 1.6 * s
    hip_y = y + 5.0 * s - bob - air_z
    th = cfg["th"] * s
    sh_y = hip_y - th
    sw = cfg["sw"] * s
    cx = x + lean_x - ux * recoil * 0.45

    arm_swing = stride * 3.8 * s if moving else math.sin(idle_phase * 1.4) * 0.9 * s
    if dash_active:
        arm_swing = -3.2 * s
    r_sh = (cx + sw * (0.95 if ux >= -0.25 else -0.45), sh_y + 2.2 * s)
    aim_reach = 5.5 * s if atk_p > 0.01 else 2.6 * s
    r_elb = (r_sh[0] + 1.8 * s + ux * aim_reach * 0.42, r_sh[1] + 4.8 * s + arm_swing * 0.25 + uy * aim_reach * 0.32)
    r_hand = (r_elb[0] + ux * aim_reach * 0.95, r_elb[1] + 4.0 * s + arm_swing * 0.25 + uy * aim_reach * 0.82)

    wpn = cfg.get("wpn", "crossbow")
    barrel_len = WEAPON_BARREL_LENGTHS.get(wpn, 15.0) * s
    melee_arc = wpn in ("claymore", "scythe", "katana", "halberd", "warhammer", "glaive", "dagger")
    thrust = (math.sin(atk_p * math.pi) * (3.0 if melee_arc else 5.5)) * s
    mx = r_hand[0] + ux * (barrel_len + thrust)
    my = r_hand[1] + uy * (barrel_len + thrust)
    return (mx, my)


def _draw_hero_back_acc(screen, hero_id, cx, sh_y, hip_y, head_cx, head_cy, sw, s, acc_lum, phase, flutter):
    """Animated background silhouettes & halos behind hero torso/head for instant visual identity."""
    ink = (10, 10, 10)
    bright = (248, 248, 248)
    dim_g = _c(max(95, acc_lum - 35))

    if hero_id == "chrono":
        rad = max(7, int(round(17.5 * s)))
        draw_aa_ring(screen, (226, 226, 226), head_cx, head_cy - 1.5 * s, rad, 1)
        draw_aa_ring(screen, (110, 110, 110), head_cx, head_cy - 1.5 * s, max(5, int(round(rad * 0.72))), 1)
        for ti in range(6):
            ang = phase * 0.55 + ti * (math.pi / 3.0)
            tx = head_cx + math.cos(ang) * rad
            ty = head_cy - 1.5 * s + math.sin(ang) * rad
            draw_aa_circle(screen, bright if ti % 2 == 0 else dim_g, tx, ty, (1.8 if ti % 2 == 0 else 1.3) * s)
    elif hero_id == "eden":
        ang = phase * 0.42
        rad = 16.5 * s
        pts = [(head_cx + math.cos(ang + i * math.pi * 0.5) * rad, head_cy - 2.5 * s + math.sin(ang + i * math.pi * 0.5) * rad) for i in range(4)]
        pygame.draw.aalines(screen, (238, 238, 238), True, pts)
        for px, py in pts:
            draw_aa_circle(screen, bright, px, py, 1.5 * s)
    elif hero_id == "apollyon":
        for sd in (-1, 1):
            ang = phase * 0.95 + (0.0 if sd > 0 else math.pi)
            ox = cx + math.cos(ang) * (sw + 7.5 * s)
            oy = sh_y + 2.0 * s + math.sin(ang * 1.4) * 4.5 * s
            draw_aa_poly(screen, ink, [(ox, oy - 6.5 * s), (ox + 3.6 * s, oy), (ox, oy + 6.5 * s), (ox - 3.6 * s, oy)])
            draw_aa_poly(screen, (220, 220, 220), [(ox, oy - 4.0 * s), (ox + 2.0 * s, oy), (ox, oy + 4.0 * s)])
    elif hero_id == "maelstrom":
        for sd in (-1, 1):
            tx = cx + sd * (sw + 5.2 * s)
            ty = sh_y - 11.5 * s + sd * flutter * 0.25
            _draw_limb_seg(screen, (cx + sd * sw * 0.85, sh_y + 1 * s), (tx, ty), 2.0 * s, 210, 10)
            draw_aa_circle(screen, bright, tx, ty, 2.3 * s)
        # Crackling arc bridge across coils
        mid_y = head_cy - 12.5 * s + math.sin(phase * 4.2) * 1.8 * s
        pygame.draw.aalines(screen, bright, False, [
            (cx - sw - 5.0 * s, sh_y - 11.5 * s),
            (head_cx - 4.0 * s, mid_y - 2.0 * s),
            (head_cx + 4.0 * s, mid_y + 1.5 * s),
            (cx + sw + 5.0 * s, sh_y - 11.5 * s),
        ])
    elif hero_id == "nocturne":
        # Long trailing twin-tip ninja scarf drifting behind neck
        w1 = flutter * 1.25
        scarf = _smooth_contour([
            (cx - sw * 0.35, sh_y + 0.5 * s),
            (cx - sw * 1.75 - abs(w1) * 0.5, sh_y + 7.0 * s + w1),
            (cx - sw * 1.35, sh_y + 12.0 * s + w1 * 0.7),
            (cx - sw * 0.15, sh_y + 4.5 * s),
        ], ratio=0.22, closed=True)
        draw_aa_poly(screen, ink, scarf)
        draw_aa_poly(screen, (148, 148, 148), _smooth_contour([
            (cx - sw * 0.42, sh_y + 1.2 * s),
            (cx - sw * 1.52 - abs(w1) * 0.4, sh_y + 6.8 * s + w1),
            (cx - sw * 1.20, sh_y + 10.6 * s + w1 * 0.65),
            (cx - sw * 0.22, sh_y + 3.8 * s),
        ], ratio=0.22, closed=True))
    elif hero_id == "samson":
        # Trailing crimson-toned monochrome headband ribbons
        w1 = flutter * 0.9
        pygame.draw.polygon(screen, (238, 238, 238), [
            (int(head_cx - 7 * s), int(head_cy - 4 * s)),
            (int(head_cx - 18 * s), int(head_cy - 1 * s + w1)),
            (int(head_cx - 15 * s), int(head_cy + 2.5 * s + w1)),
        ])


def _draw_hero_foreground_kit(screen, hero_id, cx, sh_y, hip_y, head_cx, head_cy, l_hand, r_hand, sw, s, acc_lum, phase, flutter):
    """Per-hero iconic ornamental details & animated companions overlaid cleanly in foreground."""
    ink = (10, 10, 10)
    bright = (250, 250, 250)
    if hero_id == "eve":
        # Perched crow companion on left shoulder with tiny blinking eye
        px, py = cx - sw * 0.92, sh_y - 1.5 * s
        draw_aa_ellipse(screen, ink, px, py, 3.8 * s, 2.7 * s)
        draw_aa_circle(screen, ink, px - 1.2 * s, py - 2.6 * s, 2.2 * s)
        draw_aa_poly(screen, (195, 195, 195), [(px - 2.8 * s, py - 2.8 * s), (px - 5.4 * s, py - 2.0 * s), (px - 2.8 * s, py - 1.5 * s)])
        draw_aa_circle(screen, bright, px - 1.6 * s, py - 2.8 * s, 0.85 * s)
    elif hero_id == "bethany":
        # Orbiting glowing spark wisps
        for sd in (-1, 1):
            ang = phase * 1.5 + (0.0 if sd > 0 else math.pi)
            sx = cx + math.cos(ang) * (sw + 6.5 * s)
            sy = head_cy - 2.0 * s + math.sin(ang * 2.0) * 3.5 * s
            draw_aa_circle(screen, (18, 18, 18), sx, sy, 3.0 * s)
            draw_aa_circle(screen, bright, sx, sy, 1.9 * s)
    elif hero_id == "judas":
        # Floating open grimoire hovering near left shoulder/hand
        bx = l_hand[0] - 4.5 * s
        by = l_hand[1] - 7.0 * s + flutter * 0.45
        draw_aa_poly(screen, ink, [(bx - 5.5 * s, by - 4.0 * s), (bx + 5.5 * s, by - 4.0 * s), (bx + 4.8 * s, by + 4.2 * s), (bx - 4.8 * s, by + 4.2 * s)])
        pygame.draw.rect(screen, (236, 236, 236), (int(bx - 4 * s), int(by - 2.8 * s), max(4, int(round(8 * s))), max(4, int(round(5.6 * s)))), border_radius=1)
        pygame.draw.line(screen, ink, (int(bx), int(by - 3 * s)), (int(bx), int(by + 3 * s)), 1)
    elif hero_id == "alchemist":
        # 3 chest bandolier glowing vials with animated bob
        for idx, vx in enumerate((-3.8, 0.0, 3.8)):
            bob_v = math.sin(phase * 3.2 + idx * 1.2) * 0.6 * s
            vy = sh_y + (5.2 + idx * 1.6) * s + bob_v
            draw_aa_circle(screen, ink, cx + vx * s, vy, 2.2 * s)
            draw_aa_circle(screen, bright, cx + vx * s, vy, 1.35 * s)
    elif hero_id == "veil":
        # Floating beveled mirror shard beside offhand
        mx = l_hand[0] - 5.2 * s
        my = l_hand[1] - 6.0 * s + flutter * 0.6
        shard = [(mx, my - 5.2 * s), (mx + 3.4 * s, my), (mx, my + 5.2 * s), (mx - 3.4 * s, my)]
        draw_aa_poly(screen, ink, shard)
        draw_aa_poly(screen, bright, [(mx, my - 3.5 * s), (mx + 2.0 * s, my), (mx, my + 3.5 * s), (mx - 2.0 * s, my)])
    elif hero_id == "apollyon":
        # Glowing crack across monolith helm face
        pygame.draw.aalines(screen, bright, False, [
            (head_cx - 1.2 * s, head_cy - 6.8 * s),
            (head_cx + 1.5 * s, head_cy - 1.8 * s),
            (head_cx - 0.8 * s, head_cy + 2.8 * s),
        ])
    elif hero_id == "lost":
        # Broken hovering spectral chain links
        for sd in (-1, 1):
            lx = cx + sd * (sw + 5.5 * s)
            ly = hip_y + 2.0 * s + sd * flutter * 0.6
            draw_aa_ring(screen, (238, 238, 238), lx, ly, max(2, int(round(2.8 * s))), 1)
            draw_aa_ring(screen, (196, 196, 196), lx + sd * 2.2 * s, ly + 4.2 * s, max(2, int(round(2.4 * s))), 1)
    elif hero_id == "chrono":
        # Brass pocket watch chain arcing across coat + tiny watch face
        pygame.draw.aalines(screen, (242, 242, 242), False, [
            (cx - sw * 0.45, sh_y + 6.5 * s),
            (cx, sh_y + 10.5 * s),
            (cx + sw * 0.45, hip_y - 3.0 * s),
        ])
    elif hero_id == "lazarus":
        # Glowing ash-brand on forehead + trailing linen wrist wrap
        draw_aa_circle(screen, bright, head_cx, head_cy - 5.2 * s, 1.6 * s)
        draw_aa_poly(screen, (226, 226, 226), [(l_hand[0], l_hand[1]), (l_hand[0] - 5 * s, l_hand[1] + 6 * s + flutter * 0.4), (l_hand[0] - 1.5 * s, l_hand[1] + 7 * s)])
    elif hero_id == "samson":
        # Spiked iron shoulder crests
        for sd in (-1, 1):
            sx = cx + sd * sw
            draw_aa_poly(screen, ink, [(sx - sd * 1 * s, sh_y - 1 * s), (sx + sd * 6.5 * s, sh_y - 5.5 * s), (sx + sd * 4 * s, sh_y + 2.5 * s)])
            draw_aa_poly(screen, (218, 218, 218), [(sx, sh_y - 0.5 * s), (sx + sd * 4.8 * s, sh_y - 4.0 * s), (sx + sd * 3 * s, sh_y + 1.5 * s)])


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
    casting = anim_state == "cast"
    atk_p = max(0.0, min(1.0, float(attack_progress)))
    breath = math.sin(idle_phase * 1.45) * 1.15 * s
    hover = (-4.5 + math.sin(walk_phase + idle_phase * 1.3) * 2.4) * s if has_flight else breath * 0.45

    if hurt_active:
        body_lum = 252
        cloak_lum = 246
        acc_lum = 254

    stride = math.sin(walk_phase * 2.2) if moving else 0.0
    bob = abs(math.cos(walk_phase * 2.2)) * 2.2 * s if moving else (math.sin(idle_phase * 2.6) * 0.8 * s if casting else 0.0)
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
    hr = cfg["hr"] * s * (0.65 + 0.35 * sx_m)
    head_cx = cx - fx * recoil * 0.55
    head_cy = sh_y - hr * 1.08 - 1.6 * s - fy * recoil * 0.35

    # Subtle contrast rim glow behind silhouette so dark heroes stay crisp on dark stone
    if body_lum < 95 or cloak_lum < 65:
        rim_gl = get_glow_surf(max(12, int(round(26 * s))), 190, 26)
        screen.blit(rim_gl, (int(cx - rim_gl.get_width() * 0.5), int(sh_y + th * 0.45 - rim_gl.get_height() * 0.5)))

    # Dash speed streaks + faint afterimage silhouette
    if dash_active:
        gh_cx = cx - fx * 9.5 * s
        gh_cy = sh_y + th * 0.42 - fy * 7.5 * s
        draw_aa_ellipse(screen, (72, 72, 72), gh_cx, gh_cy, sw * 0.85, th * 0.62)
        for k in (-1, 0, 1):
            oy = sh_y + (k + 1) * th * 0.45
            pygame.draw.line(
                screen,
                (236, 236, 236),
                (int(cx - fx * 18 * s), int(oy - fy * 14 * s)),
                (int(cx - fx * 6 * s), int(oy - fy * 4 * s)),
                max(1, int(round(1.6 * s))),
            )

    # 1. Back wings, flowing cloaks, and back halos/companions (Z-order: behind legs/torso)
    cape = cfg["cape"]
    flutter = math.sin(idle_phase * 1.9 + walk_phase * 1.4) * 2.2 * s
    aiming_up = fy < -0.28

    _draw_hero_back_acc(screen, hero_id, cx, sh_y, hip_y, head_cx, head_cy, sw, s, acc_lum, idle_phase, flutter)

    if cape in ("wings_dark", "wings_light") or (has_flight and hero_id not in ("lost",)):
        flap = math.sin(walk_phase * 1.8 + idle_phase * 1.6) * 3.4 * s
        w_fill = (240, 240, 240) if (cape == "wings_light" or hero_id == "seraph") else (48, 48, 48)
        rib_col = (186, 186, 186) if (cape == "wings_light" or hero_id == "seraph") else (112, 112, 112)
        for side in (-1, 1):
            w_out = _smooth_contour([
                (cx, sh_y + 3 * s),
                (cx + side * 26 * s, sh_y - 10 * s - flap),
                (cx + side * 23 * s, hip_y + 1 * s),
                (cx + side * 16 * s, hip_y + 6 * s),
                (cx + side * 8 * s, hip_y + 1 * s),
            ], ratio=0.20, closed=True)
            w_in = _smooth_contour([
                (cx, sh_y + 4 * s),
                (cx + side * 21.5 * s, sh_y - 7.5 * s - flap),
                (cx + side * 18.8 * s, hip_y + 0.5 * s),
                (cx + side * 13.5 * s, hip_y + 3.5 * s),
                (cx + side * 7.5 * s, hip_y),
            ], ratio=0.20, closed=True)
            draw_aa_poly(screen, ink, w_out)
            draw_aa_poly(screen, w_fill, w_in)
            pygame.draw.line(screen, rib_col, (int(cx + side * 4 * s), int(sh_y + 4 * s)), (int(cx + side * 19 * s), int(sh_y - 5 * s - flap * 0.8)), 1)
            pygame.draw.line(screen, rib_col, (int(cx + side * 5 * s), int(sh_y + 6 * s)), (int(cx + side * 17 * s), int(hip_y)), 1)
            pygame.draw.aalines(screen, ink, True, w_out)
    elif cape in ("full", "tattered", "mantle", "spectral"):
        _draw_smooth_cloak(
            screen, cx, sh_y, hip_y, sw, s, cloak_lum, acc_lum,
            cape, fx, fy, flutter, dash_active, cloak_nodes, hover, air_z,
        )
    elif cloak_nodes and len(cloak_nodes) >= 3:
        _draw_smooth_cloak(
            screen, cx, sh_y, hip_y, sw, s, cloak_lum, acc_lum,
            "mantle", fx, fy, flutter, dash_active, cloak_nodes, hover, air_z,
        )

    # Pre-compute articulated arm & weapon anchors so back/front Z-order passes match get_hero_muzzle_pos
    arm_swing = stride * 3.8 * s if moving else math.sin(idle_phase * 1.4) * 0.9 * s
    if dash_active:
        arm_swing = -3.2 * s
    elif hurt_active:
        arm_swing = -2.2 * s
    l_sh = (cx - sw * 0.96, sh_y + 2.2 * s)
    r_sh = (cx + sw * (0.95 if fx >= -0.25 else -0.45), sh_y + 2.2 * s)
    if casting:
        cast_wave = 0.5 + 0.5 * math.sin(idle_phase * 6.0)
        l_elb = (l_sh[0] - 4.2 * s, l_sh[1] - 1.4 * s)
        l_hand = (l_elb[0] - 2.6 * s, l_elb[1] - (7.6 + cast_wave * 2.2) * s)
        aim_reach = 4.6 * s
    else:
        l_elb = (l_sh[0] - 2.4 * s, l_sh[1] + 5.6 * s - arm_swing * 0.35)
        l_hand = (l_elb[0] + (1.0 * s if not hurt_active else 2.8 * s), l_elb[1] + 5.2 * s - arm_swing * 0.5)
        aim_reach = 5.5 * s if atk_p > 0.01 else 2.6 * s
    r_elb = (r_sh[0] + 1.8 * s + fx * aim_reach * 0.42, r_sh[1] + 4.8 * s + arm_swing * 0.25 + fy * aim_reach * 0.32 - (2.4 * s if casting else 0.0))
    r_hand = (r_elb[0] + fx * aim_reach * 0.95, r_elb[1] + 4.0 * s + arm_swing * 0.25 + fy * aim_reach * 0.82 - (3.8 * s if casting else 0.0))

    arch = cfg["arch"]
    sleeve_lum = max(24, cloak_lum - 8) if arch != "skeleton" else 224
    aw = 3.1 * s if arch != "skeleton" else 2.0 * s
    glove_lum = body_lum if arch != "plate" else 198

    # When aiming upward, draw weapon arm & weapon cleanly BEHIND torso/head so lines never cross face
    if aiming_up:
        if show_weapon:
            _draw_weapon(screen, cfg["wpn"], r_hand[0], r_hand[1], fx, fy, s, acc_lum, atk_p, swing_dir=swing_dir, phase=idle_phase)
        _draw_limb_seg(screen, r_sh, r_elb, aw, sleeve_lum, 10)
        _draw_limb_seg(screen, r_elb, r_hand, aw * 0.88, sleeve_lum, 10)
        draw_aa_circle(screen, ink, r_hand[0], r_hand[1], 3.0 * s)
        draw_aa_circle(screen, _c(glove_lum), r_hand[0], r_hand[1], 1.9 * s)

    # 3. Articulated 2-segment legs (hip -> knee -> foot) + sculpted boots
    if not has_flight and arch != "shroud":
        leg_sep = max(3.6 * s, ww * 0.46)
        l_lift = max(0.0, -stride) * 2.2 * s
        r_lift = max(0.0, stride) * 2.2 * s
        l_foot = (cx - leg_sep - stride * 2.2 * s, hip_y + 12.2 * s + stride * 3.4 * s - l_lift)
        r_foot = (cx + leg_sep + stride * 2.2 * s, hip_y + 12.2 * s - stride * 3.4 * s - r_lift)
        l_hip = (cx - leg_sep * 0.85, hip_y - 1.0 * s)
        r_hip = (cx + leg_sep * 0.85, hip_y - 1.0 * s)
        l_knee = ((l_hip[0] + l_foot[0]) * 0.5 + fx * 1.4 * s - stride * 0.8 * s, (l_hip[1] + l_foot[1]) * 0.5 - l_lift * 0.5)
        r_knee = ((r_hip[0] + r_foot[0]) * 0.5 + fx * 1.4 * s + stride * 0.8 * s, (r_hip[1] + r_foot[1]) * 0.5 - r_lift * 0.5)
        leg_lum = max(24, cloak_lum - 24) if arch != "skeleton" else 224
        lw = 3.6 * s if arch != "skeleton" else 2.4 * s
        _draw_limb_seg(screen, l_hip, l_knee, lw, leg_lum, 10)
        _draw_limb_seg(screen, l_knee, l_foot, lw * 0.92, leg_lum, 10)
        _draw_limb_seg(screen, r_hip, r_knee, lw, leg_lum, 10)
        _draw_limb_seg(screen, r_knee, r_foot, lw * 0.92, leg_lum, 10)
        # Boots + ankle cuff
        for foot in (l_foot, r_foot):
            draw_aa_ellipse(screen, ink, foot[0] + fx * 0.8 * s, foot[1] + 1.0 * s, 4.2 * s, 2.7 * s)
            draw_aa_ellipse(screen, _c(min(185, leg_lum + 42)), foot[0] + fx * 0.8 * s, foot[1] + 0.5 * s, 2.6 * s, 1.5 * s)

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
        for r_i in range(4):
            ry = sh_y + (3.6 + r_i * 3.1) * s
            rw = (sw * (0.78 - r_i * 0.08))
            pygame.draw.line(screen, (238, 238, 238), (int(cx - rw), int(ry)), (int(cx + rw), int(ry)), max(1, int(round(1.8 * s))))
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

    # 8. Off-hand arm & item (cleanly behind head/weapon, anchored at left shoulder)
    _draw_limb_seg(screen, l_sh, l_elb, aw, sleeve_lum, 10)
    _draw_limb_seg(screen, l_elb, l_hand, aw * 0.88, sleeve_lum, 10)
    draw_aa_circle(screen, ink, l_hand[0], l_hand[1], 3.0 * s)
    draw_aa_circle(screen, _c(glove_lum), l_hand[0], l_hand[1], 1.9 * s)
    _draw_offhand(screen, cfg["off"], l_hand[0], l_hand[1], s, acc_lum, idle_phase)
    if casting:
        # Monochrome diamond arcane sigil around raised off-hand
        c_rad = max(5, int(round(8.2 * s)))
        draw_aa_ring(screen, (252, 252, 252), l_hand[0], l_hand[1] - 2.0 * s, c_rad, 1)
        ca, sa = math.cos(idle_phase * 2.2), math.sin(idle_phase * 2.2)
        sig_d = [(l_hand[0] + ca * 6.5 * s, l_hand[1] - 2.0 * s + sa * 6.5 * s),
                 (l_hand[0] - sa * 4.2 * s, l_hand[1] - 2.0 * s + ca * 4.2 * s),
                 (l_hand[0] - ca * 6.5 * s, l_hand[1] - 2.0 * s - sa * 6.5 * s),
                 (l_hand[0] + sa * 4.2 * s, l_hand[1] - 2.0 * s - ca * 4.2 * s)]
        pygame.draw.aalines(screen, (244, 244, 244), True, sig_d)
        draw_aa_circle(screen, (255, 255, 255), l_hand[0], l_hand[1] - 2.0 * s, 2.2 * s)

    # 9. Head (proportioned humanoid disc) + headgear + face/mask
    if cfg["head"] not in ("knight_greathelm", "monolith_helm"):
        head_spr = get_disc_sprite(max(5, int(round(hr))), body_lum, outline_lum=12, hi_lum=252)
        screen.blit(head_spr, (int(round(head_cx - head_spr.get_width() * 0.5)), int(round(head_cy - head_spr.get_height() * 0.5))))

    _draw_headgear(screen, cfg["head"], head_cx, head_cy, hr, s, cloak_lum, acc_lum, idle_phase)
    _draw_face(screen, cfg["face"], head_cx, head_cy, hr, fx, fy, s, body_lum, dash_active=dash_active, idle_phase=idle_phase, hurt_active=hurt_active)

    # Signature foreground per-hero ornamental accents & orbiting companions
    _draw_hero_foreground_kit(screen, hero_id, cx, sh_y, hip_y, head_cx, head_cy, l_hand, r_hand, sw, s, acc_lum, idle_phase, flutter)

    # 10. Foreground weapon arm + signature handheld weapon (when not aiming behind head)
    if not aiming_up:
        _draw_limb_seg(screen, r_sh, r_elb, aw, sleeve_lum, 10)
        _draw_limb_seg(screen, r_elb, r_hand, aw * 0.88, sleeve_lum, 10)
        draw_aa_circle(screen, ink, r_hand[0], r_hand[1], 3.0 * s)
        draw_aa_circle(screen, _c(glove_lum), r_hand[0], r_hand[1], 1.9 * s)
        if show_weapon:
            _draw_weapon(screen, cfg["wpn"], r_hand[0], r_hand[1], fx, fy, s, acc_lum, atk_p, swing_dir=swing_dir, phase=idle_phase)

    # Subtle muzzle-tip bloom strictly on the active barrel tip during shot discharge
    if show_weapon and atk_p > 0.58:
        b_len = WEAPON_BARREL_LENGTHS.get(cfg.get("wpn", "crossbow"), 15.0) * s
        d_f = math.hypot(fx, fy) or 1.0
        mux = r_hand[0] + (fx / d_f) * (b_len + 2.5 * s)
        muy = r_hand[1] + (fy / d_f) * (b_len + 2.5 * s)
        mf_r = max(4, int(round((4.0 + 5.5 * (atk_p - 0.55)) * s)))
        mf_g = get_glow_surf(mf_r * 2, 255, int(135 * atk_p))
        screen.blit(mf_g, (int(mux - mf_g.get_width() * 0.5), int(muy - mf_g.get_height() * 0.5)))

    if hurt_active:
        gl_h = get_glow_surf(max(12, int(round(30 * s))), 255, 118)
        screen.blit(gl_h, (int(cx - gl_h.get_width() * 0.5), int(sh_y + th * 0.35 - gl_h.get_height() * 0.5)))

from collections import deque
import math
import random
import pygame
from bullet import EnemyProjectile
from enemy import BlueFly, REGULAR_ENEMY_TYPES, create_enemy
from items import ItemPedestal, Pickup, get_random_item, tr_item_name
from npc_visuals import draw_humanoid_npc
from sound import play_sound
from settings import (
    DOOR_THICKNESS,
    DOOR_WIDTH,
    GAME_SETTINGS,
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    ROOM_COLOR_SCHEMES,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    _finalize_alpha_surf,
    _finalize_surf,
    _prune_cache,
    clamp,
    register_render_cache,
    draw_aa_circle,
    draw_aa_ellipse,
    draw_aa_poly,
    draw_aa_ring,
    draw_dynamic_shadow,
    get_disc_sprite,
    get_effects_config,
    get_floor_theme,
    get_glow_surf,
    get_particle_surf,
    get_shadow_surf,
    get_stone_grain_overlay,
    gray,
    render_4x_smooth,
)

BEGGAR_TYPES = [
    "coin_beggar",
    "devil_beggar",
    "key_master",
    "bomb_bum",
    "rotten_beggar",
    "battery_bum",
    "relic_beggar",
    "blood_bank_keeper",
]

MYSTICAL_NPC_TYPES = ["pale_wanderer", "silent_shadow", "ancient_oracle"]

SHOPKEEPER_VARIANTS = ["keeper_classic", "keeper_greedy", "keeper_silent", "keeper_twin"]

MACHINE_TYPES = [
    "slot_machine",
    "blood_donation",
    "fortune_teller",
    "restock_machine",
    "crane_game",
    "donation_box",
    "confessional",
    "computer_terminal",
]

FLOOR_NPC_ROTATION = {
    1: ["pale_wanderer", "coin_beggar", "key_master", "bomb_bum", "silent_shadow", "battery_bum"],
    2: ["silent_shadow", "battery_bum", "rotten_beggar", "blood_bank_keeper", "coin_beggar", "ancient_oracle"],
    3: ["ancient_oracle", "devil_beggar", "relic_beggar", "key_master", "blood_bank_keeper", "bomb_bum"],
    4: ["relic_beggar", "devil_beggar", "rotten_beggar", "silent_shadow", "ancient_oracle", "battery_bum"],
    5: ["ancient_oracle", "blood_bank_keeper", "relic_beggar", "pale_wanderer", "devil_beggar", "bomb_bum"],
}

LORE_INSCRIPTIONS = [
    (
        "МОНОЛИТ ПЕРВОГО ПЕПЛА",
        "Свет уходит туда, где камень помнит имена павших.",
        "MONOLITH OF FIRST ASH",
        "Light lingers wherever ancient stone remembers fallen names.",
    ),
    (
        "СТЕЛА ТИШИНЫ",
        "Не всякая тень враг; иные просто ищут забытый фонарь.",
        "STELE OF SILENCE",
        "Not every shadow is a foe; some merely seek a lost lantern.",
    ),
    (
        "СКРИЖАЛЬ ЗАТМЕНИЯ",
        "На пятом ярусе спит безликий Зодчий пепельных колонн.",
        "TABLET OF ECLIPSE",
        "On the fifth floor slumbers the faceless Architect of Ashen Pillars.",
    ),
    (
        "ЗНАК ОРАКУЛА",
        "Кто сохранит пламя среди руин, увидит врата бесконечной бездны.",
        "SIGN OF THE ORACLE",
        "Whoever guards their flame among ruins shall behold the Abyssal Gate.",
    ),
    (
        "ПАМЯТЬ ЛАБИРИНТА",
        "Монолиты питают фитиль странника и хранят эхо древних.",
        "MEMORY OF THE LABYRINTH",
        "Monoliths feed the wanderer's wick and preserve echoes of old.",
    ),
]

COMBAT_ROOM_THEMES = {
    "swarm_nest": {"min_floor": 1, "enemies": ("fly", "pooter"), "obstacles": ("rock", "poop", "urn")},
    "arachnid_den": {"min_floor": 1, "enemies": ("spider", "shadow_weaver"), "obstacles": ("rock", "urn", "pillar")},
    "husk_crypt": {"min_floor": 1, "enemies": ("gaper", "maggot"), "obstacles": ("rock", "pillar", "poop")},
    "mire_pit": {"min_floor": 1, "enemies": ("clot", "boil"), "obstacles": ("pit", "rock", "poop")},
    "ossuary": {"min_floor": 1, "enemies": ("bony", "horf"), "obstacles": ("pillar", "urn", "spike")},
    "leech_run": {"min_floor": 2, "enemies": ("leech", "hopper"), "obstacles": ("pit", "spike", "rock")},
    "wraith_nave": {"min_floor": 2, "enemies": ("whispering_phantom", "ash_stalker"), "obstacles": ("pillar", "brazier")},
    "vis_shrine": {"min_floor": 3, "enemies": ("vis", "bony"), "obstacles": ("pillar", "brazier", "spike")},
    "oculus_vault": {"min_floor": 3, "enemies": ("many_eyed_watcher", "obsidian_automaton"), "obstacles": ("pillar", "pit", "brazier")},
    "serpent_mimic": {"min_floor": 2, "enemies": ("thread_serpent", "mimic_double"), "obstacles": ("rock", "urn", "brazier")},
}


def pick_combat_theme_enemies(floor_level, rng, max_types=2):
    fl = max(1, int(floor_level))
    eligible = [
        (k, cfg) for k, cfg in COMBAT_ROOM_THEMES.items()
        if cfg["min_floor"] <= fl
    ]
    if not eligible:
        eligible = list(COMBAT_ROOM_THEMES.items())
    theme_key, cfg = rng.choice(eligible)
    pool = list(cfg["enemies"])
    if fl == 1 and theme_key == "arachnid_den":
        pool = ["spider"] if rng.random() < 0.65 else ["spider", "fly"]
    if len(pool) > max_types:
        pool = rng.sample(pool, max_types)
    if len(pool) == 2 and rng.random() < 0.28:
        pool = [rng.choice(pool)]
    return theme_key, pool


LAYOUT_TEMPLATES = {
    "empty": [],
    "pillars_4": [
        (340, 230, "pillar"),
        (940, 230, "pillar"),
        (340, 490, "pillar"),
        (940, 490, "pillar"),
    ],
    "colonnade_6": [
        (330, 225, "pillar"),
        (640, 225, "pillar"),
        (950, 225, "pillar"),
        (330, 495, "pillar"),
        (640, 495, "pillar"),
        (950, 495, "pillar"),
        (485, 360, "brazier"),
        (795, 360, "brazier"),
    ],
    "cross_rocks": [
        (460, 255, "rock"),
        (820, 255, "rock"),
        (460, 465, "rock"),
        (820, 465, "rock"),
        (270, 360, "urn"),
        (1010, 360, "urn"),
    ],
    "twin_pits": [
        (360, 240, "pit"),
        (360, 480, "pit"),
        (920, 240, "pit"),
        (920, 480, "pit"),
        (500, 360, "pillar"),
        (780, 360, "pillar"),
    ],
    "fortress": [
        (300, 210, "rock"),
        (354, 210, "rock"),
        (300, 264, "pillar"),
        (980, 210, "rock"),
        (926, 210, "rock"),
        (980, 264, "pillar"),
        (300, 510, "rock"),
        (354, 510, "rock"),
        (300, 456, "pillar"),
        (980, 510, "rock"),
        (926, 510, "rock"),
        (980, 456, "pillar"),
    ],
    "narrow_bridge": [
        (410, 170, "pit"),
        (410, 224, "pit"),
        (410, 278, "pit"),
        (410, 442, "pit"),
        (410, 496, "pit"),
        (410, 550, "pit"),
        (870, 170, "pit"),
        (870, 224, "pit"),
        (870, 278, "pit"),
        (870, 442, "pit"),
        (870, 496, "pit"),
        (870, 550, "pit"),
        (640, 220, "brazier"),
        (640, 500, "brazier"),
    ],
    "catwalk_chasm": [
        (290, 250, "pit"),
        (344, 250, "pit"),
        (290, 470, "pit"),
        (344, 470, "pit"),
        (936, 250, "pit"),
        (990, 250, "pit"),
        (936, 470, "pit"),
        (990, 470, "pit"),
        (510, 220, "pillar"),
        (770, 220, "pillar"),
        (510, 500, "pillar"),
        (770, 500, "pillar"),
    ],
    "stone_labyrinth": [
        (310, 215, "rock"),
        (364, 215, "rock"),
        (418, 215, "pillar"),
        (970, 505, "rock"),
        (916, 505, "rock"),
        (862, 505, "pillar"),
        (970, 215, "rock"),
        (970, 269, "rock"),
        (310, 505, "rock"),
        (310, 451, "rock"),
        (640, 230, "spike"),
        (640, 490, "spike"),
    ],
    "crossroads": [
        (470, 255, "pillar"),
        (470, 309, "rock"),
        (810, 255, "pillar"),
        (810, 309, "rock"),
        (470, 465, "pillar"),
        (470, 411, "rock"),
        (810, 465, "pillar"),
        (810, 411, "rock"),
        (250, 210, "urn"),
        (1030, 510, "urn"),
    ],
    "broken_sanctum": [
        (360, 220, "pillar"),
        (920, 220, "pillar"),
        (360, 500, "pillar"),
        (920, 500, "pillar"),
        (440, 360, "brazier"),
        (840, 360, "brazier"),
        (240, 250, "rock"),
        (1040, 470, "rock"),
    ],
    "diagonal": [
        (320, 220, "rock"),
        (420, 280, "spike"),
        (860, 440, "spike"),
        (960, 500, "rock"),
        (960, 220, "urn"),
        (320, 500, "urn"),
        (540, 470, "pillar"),
        (740, 250, "pillar"),
    ],
    "center_ring": [
        (480, 235, "pillar"),
        (800, 235, "pillar"),
        (480, 485, "pillar"),
        (800, 485, "pillar"),
        (640, 205, "spike"),
        (640, 515, "spike"),
    ],
    "arena_columns": [
        (290, 220, "pillar"),
        (290, 500, "pillar"),
        (500, 360, "pit"),
        (780, 360, "pit"),
        (990, 220, "pillar"),
        (990, 500, "pillar"),
    ],
    "corridor_pits": [
        (430, 230, "pit"),
        (430, 490, "pit"),
        (850, 230, "pit"),
        (850, 490, "pit"),
        (640, 230, "rock"),
        (640, 490, "rock"),
    ],
    "brazier_court": [
        (340, 240, "brazier"),
        (940, 240, "brazier"),
        (340, 480, "brazier"),
        (940, 480, "brazier"),
        (480, 360, "rock"),
        (800, 360, "rock"),
    ],
    "bastion": [
        (370, 230, "rock"),
        (424, 230, "pillar"),
        (856, 230, "pillar"),
        (910, 230, "rock"),
        (370, 490, "rock"),
        (424, 490, "pillar"),
        (856, 490, "pillar"),
        (910, 490, "rock"),
    ],
    "chambers": [
        (340, 360, "pillar"),
        (398, 360, "spike"),
        (882, 360, "spike"),
        (940, 360, "pillar"),
        (640, 215, "poop"),
        (640, 505, "poop"),
    ],
    "diamond_keep": [
        (640, 215, "pillar"),
        (640, 505, "pillar"),
        (450, 360, "pillar"),
        (830, 360, "pillar"),
        (300, 220, "urn"),
        (980, 220, "urn"),
        (300, 500, "urn"),
        (980, 500, "urn"),
    ],
    "spiral": [
        (340, 220, "pillar"),
        (540, 220, "spike"),
        (940, 260, "rock"),
        (940, 500, "pillar"),
        (740, 500, "spike"),
        (340, 460, "rock"),
    ],
    "cross_vault": [
        (460, 235, "pillar"),
        (820, 235, "pillar"),
        (460, 485, "pillar"),
        (820, 485, "pillar"),
        (310, 360, "brazier"),
        (970, 360, "brazier"),
        (640, 220, "urn"),
        (640, 500, "urn"),
    ],
    "cloister_ring": [
        (350, 210, "pillar"),
        (520, 210, "rock"),
        (760, 210, "rock"),
        (930, 210, "pillar"),
        (350, 510, "pillar"),
        (520, 510, "rock"),
        (760, 510, "rock"),
        (930, 510, "pillar"),
        (350, 360, "brazier"),
        (930, 360, "brazier"),
    ],
    "twin_alcoves": [
        (295, 225, "pillar"),
        (295, 495, "pillar"),
        (385, 225, "urn"),
        (385, 495, "urn"),
        (985, 225, "pillar"),
        (985, 495, "pillar"),
        (895, 225, "urn"),
        (895, 495, "urn"),
        (535, 300, "pit"),
        (745, 420, "pit"),
    ],
    "sanctum_aisle": [
        (330, 250, "pillar"),
        (490, 250, "brazier"),
        (790, 250, "brazier"),
        (950, 250, "pillar"),
        (330, 470, "pillar"),
        (490, 470, "brazier"),
        (790, 470, "brazier"),
        (950, 470, "pillar"),
        (640, 195, "rock"),
        (640, 525, "rock"),
    ],
    "catacomb_pillars": [
        (290, 200, "pillar"),
        (515, 200, "pillar"),
        (765, 200, "pillar"),
        (990, 200, "pillar"),
        (290, 520, "pillar"),
        (515, 520, "pillar"),
        (765, 520, "pillar"),
        (990, 520, "pillar"),
        (402, 360, "pit"),
        (878, 360, "pit"),
    ],
    "twin_bridges": [
        (460, 210, "pit"),
        (460, 270, "pit"),
        (460, 450, "pit"),
        (460, 510, "pit"),
        (820, 210, "pit"),
        (820, 270, "pit"),
        (820, 450, "pit"),
        (820, 510, "pit"),
        (640, 225, "brazier"),
        (640, 495, "brazier"),
    ],
    "sunken_vault": [
        (420, 250, "pit"),
        (860, 250, "pit"),
        (420, 470, "pit"),
        (860, 470, "pit"),
        (560, 300, "pillar"),
        (720, 300, "pillar"),
        (560, 420, "pillar"),
        (720, 420, "pillar"),
        (300, 360, "urn"),
        (980, 360, "urn"),
    ],
    "obsidian_cross": [
        (640, 240, "rock"),
        (640, 480, "rock"),
        (500, 360, "rock"),
        (780, 360, "rock"),
        (320, 215, "pillar"),
        (960, 215, "pillar"),
        (320, 505, "pillar"),
        (960, 505, "pillar"),
        (460, 215, "spike"),
        (820, 505, "spike"),
    ],
    "mirror_gallery": [
        (350, 235, "pillar"),
        (350, 485, "pillar"),
        (520, 285, "brazier"),
        (520, 435, "brazier"),
        (760, 285, "brazier"),
        (760, 435, "brazier"),
        (930, 235, "pillar"),
        (930, 485, "pillar"),
        (640, 200, "urn"),
        (640, 520, "urn"),
    ],
    "bunker_alcoves": [
        (320, 255, "rock"),
        (376, 255, "rock"),
        (320, 465, "rock"),
        (376, 465, "rock"),
        (904, 255, "rock"),
        (960, 255, "rock"),
        (904, 465, "rock"),
        (960, 465, "rock"),
        (565, 360, "pillar"),
        (715, 360, "pillar"),
    ],
    "spike_gauntlet": [
        (400, 230, "spike"),
        (400, 490, "spike"),
        (560, 290, "spike"),
        (560, 430, "spike"),
        (720, 290, "spike"),
        (720, 430, "spike"),
        (880, 230, "spike"),
        (880, 490, "spike"),
        (300, 360, "brazier"),
        (980, 360, "brazier"),
    ],
    "rift_chamber": [
        (580, 210, "pit"),
        (700, 210, "pit"),
        (580, 510, "pit"),
        (700, 510, "pit"),
        (390, 300, "pillar"),
        (390, 420, "pillar"),
        (890, 300, "pillar"),
        (890, 420, "pillar"),
        (480, 360, "urn"),
        (800, 360, "urn"),
    ],
    "cathedral_nave": [
        (340, 210, "pillar"),
        (500, 210, "pillar"),
        (780, 210, "pillar"),
        (940, 210, "pillar"),
        (340, 510, "pillar"),
        (500, 510, "pillar"),
        (780, 510, "pillar"),
        (940, 510, "pillar"),
        (420, 285, "brazier"),
        (860, 285, "brazier"),
        (420, 435, "brazier"),
        (860, 435, "brazier"),
    ],
    "hourglass_choke": [
        (470, 200, "rock"),
        (526, 252, "pillar"),
        (810, 200, "rock"),
        (754, 252, "pillar"),
        (470, 520, "rock"),
        (526, 468, "pillar"),
        (810, 520, "rock"),
        (754, 468, "pillar"),
        (310, 240, "urn"),
        (970, 480, "urn"),
    ],
    "forge_ring": [
        (450, 245, "brazier"),
        (830, 245, "brazier"),
        (450, 475, "brazier"),
        (830, 475, "brazier"),
        (640, 215, "spike"),
        (640, 505, "spike"),
        (350, 360, "rock"),
        (930, 360, "rock"),
        (540, 360, "pit"),
        (740, 360, "pit"),
    ],
    "breached_hall": [
        (390, 240, "broken_wall"),
        (438, 240, "broken_wall"),
        (842, 240, "broken_wall"),
        (890, 240, "broken_wall"),
        (390, 480, "broken_wall"),
        (438, 480, "broken_wall"),
        (842, 480, "broken_wall"),
        (890, 480, "broken_wall"),
        (580, 360, "crate"),
        (700, 360, "crate"),
    ],
    "shattered_bastion": [
        (460, 290, "broken_wall"),
        (460, 430, "broken_wall"),
        (820, 290, "broken_wall"),
        (820, 430, "broken_wall"),
        (640, 215, "pillar"),
        (640, 505, "pillar"),
        (310, 225, "crate"),
        (970, 495, "crate"),
        (310, 495, "brazier"),
        (970, 225, "brazier"),
    ],
    "collapsed_crypt": [
        (360, 360, "broken_wall"),
        (408, 360, "rock"),
        (872, 360, "rock"),
        (920, 360, "broken_wall"),
        (540, 225, "pit"),
        (740, 225, "pit"),
        (540, 495, "pit"),
        (740, 495, "pit"),
        (640, 265, "crate"),
        (640, 455, "crate"),
    ],
    "broken_nave": [
        (350, 225, "pillar"),
        (520, 225, "broken_wall"),
        (760, 225, "broken_wall"),
        (930, 225, "pillar"),
        (350, 495, "pillar"),
        (520, 495, "broken_wall"),
        (760, 495, "broken_wall"),
        (930, 495, "pillar"),
        (640, 360, "brazier"),
    ],
    "ruined_bridge": [
        (470, 200, "pit"),
        (470, 255, "pit"),
        (470, 465, "pit"),
        (470, 520, "pit"),
        (810, 200, "pit"),
        (810, 255, "pit"),
        (810, 465, "pit"),
        (810, 520, "pit"),
        (560, 310, "broken_wall"),
        (720, 410, "broken_wall"),
        (320, 360, "crate"),
        (960, 360, "crate"),
    ],
    "alcove_breach": [
        (330, 240, "broken_wall"),
        (330, 288, "crate"),
        (330, 432, "crate"),
        (330, 480, "broken_wall"),
        (950, 240, "broken_wall"),
        (950, 288, "crate"),
        (950, 432, "crate"),
        (950, 480, "broken_wall"),
        (640, 220, "spike"),
        (640, 500, "spike"),
    ],
}

_OBSTACLE_SPRITE_CACHE = register_render_cache({})
_SHOPKEEPER_CACHE = register_render_cache({})
_MACHINE_CACHE = register_render_cache({})
_BEGGAR_CACHE = register_render_cache({})
_MONOLITH_BODY_CACHE = register_render_cache({})
_DOOR_CACHE = register_render_cache({})
_DICE_CACHE = register_render_cache({})
_SACRIFICE_CACHE = register_render_cache({})
_FLAME_CACHE = register_render_cache({})
_PORTAL_CACHE = register_render_cache({})
_NPC_SCALED_CACHE = register_render_cache({})


def _get_flame_sprite(kind, step):
    key = (kind, int(step))
    cached = _FLAME_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_FLAME_CACHE, 64)
    flick = int(step) / 5.0
    if kind == "brazier":
        r1 = 6.0 + flick * 2.0
        r2 = 3.5 + flick * 1.2
        sz = 24
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        cx = cy = sz // 2
        draw_aa_circle(surf, (220, 220, 220, 255), cx, cy, r1)
        draw_aa_circle(surf, (250, 250, 250, 255), cx, cy - 2, r2)
    else:
        r1 = 5.0 + flick * 1.6
        r2 = 2.5 + flick * 1.0
        sz = 20
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        cx = cy = sz // 2
        draw_aa_circle(surf, (215, 215, 215, 255), cx, cy, r1)
        draw_aa_circle(surf, (250, 250, 250, 255), cx, cy - 1, r2)
    surf = _finalize_alpha_surf(surf)
    _FLAME_CACHE[key] = surf
    return surf


def _get_beggar_sprite(key, s=1.0):
    s_q = max(5, int(round(s * 10)))
    ckey = (key, s_q)
    cached = _BEGGAR_CACHE.get(ckey)
    if cached is not None:
        return cached
    _prune_cache(_BEGGAR_CACHE, 64)
    sc = s_q / 10.0
    pal = {
        "coin_beggar": (212, 138, 86, 240),
        "devil_beggar": (92, 42, 22, 232),
        "key_master": (182, 118, 68, 244),
        "bomb_bum": (166, 102, 58, 238),
        "rotten_beggar": (146, 88, 52, 210),
        "battery_bum": (196, 128, 76, 250),
        "relic_beggar": (232, 168, 108, 254),
        "blood_bank_keeper": (150, 72, 40, 236),
    }.get(key, (192, 124, 74, 236))
    skin_l, robe_mid, robe_dark, trim_l = pal
    robe_hi = min(246, robe_mid + 44)
    w = max(32, int(round(46 * sc)))
    h = max(40, int(round(56 * sc)))

    def _draw_hi(hi, hw, hh):
        cx = hw // 2
        cy = int(hh * 0.57)
        u = 4.0 * sc

        # Seated boots / tattered knees peeking beneath the cloak
        draw_aa_ellipse(hi, (16, 16, 16, 255), cx - 7.5 * u, cy + 16.0 * u, 5.2 * u, 3.4 * u)
        draw_aa_ellipse(hi, (16, 16, 16, 255), cx + 7.5 * u, cy + 16.0 * u, 5.2 * u, 3.4 * u)
        draw_aa_ellipse(hi, (78, 78, 78, 255), cx - 7.8 * u, cy + 15.2 * u, 3.2 * u, 1.8 * u)
        draw_aa_ellipse(hi, (78, 78, 78, 255), cx + 7.2 * u, cy + 15.2 * u, 3.2 * u, 1.8 * u)

        # Draped hunched cloak silhouette (ink outline + layered folds)
        outer = [
            (cx - 16.5 * u, cy + 15.0 * u),
            (cx - 15.0 * u, cy + 3.5 * u),
            (cx - 12.2 * u, cy - 5.5 * u),
            (cx - 6.2 * u, cy - 9.0 * u),
            (cx + 6.2 * u, cy - 9.0 * u),
            (cx + 12.2 * u, cy - 5.5 * u),
            (cx + 15.0 * u, cy + 3.5 * u),
            (cx + 16.5 * u, cy + 15.0 * u),
            (cx + 7.0 * u, cy + 16.8 * u),
            (cx, cy + 15.2 * u),
            (cx - 7.0 * u, cy + 16.8 * u),
        ]
        draw_aa_poly(hi, (12, 12, 12, 255), outer)
        inner = [
            (cx - 14.2 * u, cy + 13.6 * u),
            (cx - 12.6 * u, cy + 3.0 * u),
            (cx - 10.0 * u, cy - 4.4 * u),
            (cx, cy - 7.2 * u),
            (cx + 10.0 * u, cy - 4.4 * u),
            (cx + 12.6 * u, cy + 3.0 * u),
            (cx + 14.2 * u, cy + 13.6 * u),
            (cx + 5.6 * u, cy + 15.0 * u),
            (cx, cy + 13.8 * u),
            (cx - 5.6 * u, cy + 15.0 * u),
        ]
        draw_aa_poly(hi, (robe_mid, robe_mid, robe_mid, 255), inner)

        # Layered shoulder shawl / scarf mantle with vertical drapery pleats
        shawl = [
            (cx - 13.4 * u, cy + 0.5 * u),
            (cx - 10.6 * u, cy - 6.2 * u),
            (cx, cy - 8.6 * u),
            (cx + 10.6 * u, cy - 6.2 * u),
            (cx + 13.4 * u, cy + 0.5 * u),
            (cx + 6.0 * u, cy + 3.2 * u),
            (cx, cy + 1.6 * u),
            (cx - 6.0 * u, cy + 3.2 * u),
        ]
        draw_aa_poly(hi, (robe_hi, robe_hi, robe_hi, 255), shawl)
        lw_p = max(2, int(round(1.4 * u)))
        pygame.draw.line(hi, (robe_dark, robe_dark, robe_dark, 255), (int(cx - 6.4 * u), int(cy + 2.5 * u)), (int(cx - 8.8 * u), int(cy + 14.0 * u)), lw_p)
        pygame.draw.line(hi, (robe_dark, robe_dark, robe_dark, 255), (int(cx + 6.4 * u), int(cy + 2.5 * u)), (int(cx + 8.8 * u), int(cy + 14.0 * u)), lw_p)
        pygame.draw.line(hi, (robe_dark, robe_dark, robe_dark, 255), (int(cx - 10.5 * u), int(cy + 5.8 * u)), (int(cx + 10.5 * u), int(cy + 5.8 * u)), max(3, int(round(2.0 * u))))
        # Stitched patch on cloak
        pygame.draw.rect(hi, (robe_dark, robe_dark, robe_dark, 220), (int(cx - 11.2 * u), int(cy + 7.5 * u), int(4.8 * u), int(4.2 * u)), border_radius=max(1, int(u)))

        # Pointed cowl / hood framing sculpted face recess
        hood_out = [
            (cx - 12.6 * u, cy - 5.2 * u),
            (cx - 11.4 * u, cy - 15.8 * u),
            (cx - 4.2 * u, cy - 22.8 * u),
            (cx + 1.2 * u, cy - 23.6 * u),
            (cx + 7.6 * u, cy - 19.6 * u),
            (cx + 11.6 * u, cy - 13.0 * u),
            (cx + 12.6 * u, cy - 5.2 * u),
            (cx, cy - 2.6 * u),
        ]
        draw_aa_poly(hi, (12, 12, 12, 255), hood_out)
        hood_in = [
            (cx - 10.8 * u, cy - 6.0 * u),
            (cx - 9.6 * u, cy - 14.8 * u),
            (cx - 3.2 * u, cy - 20.6 * u),
            (cx + 1.4 * u, cy - 21.4 * u),
            (cx + 6.4 * u, cy - 17.8 * u),
            (cx + 9.8 * u, cy - 12.2 * u),
            (cx + 10.8 * u, cy - 6.0 * u),
            (cx, cy - 4.0 * u),
        ]
        draw_aa_poly(hi, (robe_hi, robe_hi, robe_hi, 255), hood_in)

        # Face oval tucked beneath deep brow shadow
        draw_aa_ellipse(hi, (18, 18, 18, 255), cx, cy - 11.0 * u, 8.2 * u, 7.6 * u)
        if key != "devil_beggar":
            draw_aa_ellipse(hi, (skin_l, skin_l, skin_l, 255), cx, cy - 10.2 * u, 6.8 * u, 6.2 * u)
            draw_aa_ellipse(hi, (min(252, skin_l + 28), min(252, skin_l + 28), min(252, skin_l + 28), 165), cx - 1.8 * u, cy - 12.0 * u, 3.0 * u, 2.2 * u)
            # Hood brow shadow over upper face
            draw_aa_poly(hi, (24, 24, 24, 185), [(cx - 7.0 * u, cy - 13.2 * u), (cx, cy - 17.2 * u), (cx + 7.0 * u, cy - 13.2 * u), (cx, cy - 12.0 * u)])
        eye_col = (250, 250, 250, 255) if key == "devil_beggar" else (18, 18, 18, 255)
        draw_aa_circle(hi, eye_col, cx - 2.9 * u, cy - 10.4 * u, 1.55 * u)
        draw_aa_circle(hi, eye_col, cx + 2.9 * u, cy - 10.4 * u, 1.55 * u)
        if key != "devil_beggar":
            draw_aa_circle(hi, (250, 250, 250, 220), cx - 3.3 * u, cy - 10.9 * u, 0.55 * u)
            draw_aa_circle(hi, (250, 250, 250, 220), cx + 2.5 * u, cy - 10.9 * u, 0.55 * u)
            # Subtle beard / scarf mouth expression
            pygame.draw.line(hi, (42, 42, 42, 220), (int(cx - 2.2 * u), int(cy - 6.8 * u)), (int(cx + 2.2 * u), int(cy - 6.8 * u)), max(1, int(round(1.0 * u))))

        # Sleeved hands outstretched holding each beggar's signature prop
        for side in (-1, 1):
            draw_aa_circle(hi, (14, 14, 14, 255), cx + side * 9.2 * u, cy + 7.6 * u, 3.4 * u)
            draw_aa_circle(hi, (skin_l, skin_l, skin_l, 255), cx + side * 9.2 * u, cy + 7.6 * u, 2.3 * u)

        # Unique headgear & handheld props per beggar class
        if key == "coin_beggar":
            # Outstretched tin bowl brimming with silver coins
            draw_aa_ellipse(hi, (16, 16, 16, 255), cx, cy + 9.2 * u, 7.6 * u, 3.8 * u)
            draw_aa_ellipse(hi, (198, 198, 198, 255), cx, cy + 8.6 * u, 6.2 * u, 2.7 * u)
            for ox, oy in ((-2.4, 7.6), (0.2, 7.1), (2.6, 7.8)):
                draw_aa_circle(hi, (252, 252, 252, 255), cx + ox * u, cy + oy * u, 1.5 * u)
        elif key == "devil_beggar":
            # Curved obsidian horns + floating dark ritual chalice
            for side in (-1, 1):
                draw_aa_poly(hi, (12, 12, 12, 255), [(cx + side * 6 * u, cy - 18 * u), (cx + side * 14 * u, cy - 27 * u), (cx + side * 10 * u, cy - 14 * u)])
                draw_aa_poly(hi, (216, 216, 216, 255), [(cx + side * 7 * u, cy - 18 * u), (cx + side * 12.5 * u, cy - 24.5 * u), (cx + side * 9.2 * u, cy - 15 * u)])
            draw_aa_poly(hi, (238, 238, 238, 255), [(cx - 4.4 * u, cy + 6.2 * u), (cx + 4.4 * u, cy + 6.2 * u), (cx + 1.4 * u, cy + 11.2 * u), (cx - 1.4 * u, cy + 11.2 * u)])
            pygame.draw.line(hi, (238, 238, 238, 255), (int(cx - 3.6 * u), int(cy + 12.2 * u)), (int(cx + 3.6 * u), int(cy + 12.2 * u)), max(2, int(1.3 * u)))
        elif key == "key_master":
            # Brass monocle + giant ornate skeleton key across hands
            draw_aa_ring(hi, (248, 248, 248, 255), cx + 2.9 * u, cy - 10.4 * u, 2.5 * u, max(1, int(0.8 * u)))
            pygame.draw.line(hi, (14, 14, 14, 255), (int(cx - 8 * u), int(cy + 8 * u)), (int(cx + 9 * u), int(cy + 8 * u)), max(4, int(3.0 * u)))
            pygame.draw.line(hi, (244, 244, 244, 255), (int(cx - 8 * u), int(cy + 8 * u)), (int(cx + 9 * u), int(cy + 8 * u)), max(2, int(1.6 * u)))
            draw_aa_ring(hi, (244, 244, 244, 255), cx - 8.2 * u, cy + 8.0 * u, 3.4 * u, max(1, int(1.1 * u)))
            pygame.draw.line(hi, (244, 244, 244, 255), (int(cx + 5.5 * u), int(cy + 8 * u)), (int(cx + 5.5 * u), int(cy + 11.5 * u)), max(1, int(1.1 * u)))
            pygame.draw.line(hi, (244, 244, 244, 255), (int(cx + 8.2 * u), int(cy + 8 * u)), (int(cx + 8.2 * u), int(cy + 11.0 * u)), max(1, int(1.1 * u)))
        elif key == "bomb_bum":
            # Miner goggles on hood + round lit bomb
            for gx in (-3.2, 3.2):
                draw_aa_circle(hi, (28, 28, 28, 255), cx + gx * u, cy - 15.8 * u, 2.7 * u)
                draw_aa_circle(hi, (236, 236, 236, 255), cx + gx * u, cy - 15.8 * u, 1.8 * u)
            draw_aa_circle(hi, (14, 14, 14, 255), cx, cy + 8.6 * u, 5.2 * u)
            draw_aa_circle(hi, (56, 56, 56, 255), cx, cy + 8.6 * u, 4.1 * u)
            draw_aa_circle(hi, (220, 220, 220, 220), cx - 1.4 * u, cy + 7.2 * u, 1.3 * u)
            draw_aa_circle(hi, (255, 255, 255, 255), cx + 2.4 * u, cy + 2.6 * u, 1.8 * u)
        elif key == "battery_bum":
            # Tesla shoulder rods + glowing power cell
            for side in (-1, 1):
                pygame.draw.line(hi, (226, 226, 226, 255), (int(cx + side * 11 * u), int(cy - 6 * u)), (int(cx + side * 14 * u), int(cy - 18 * u)), max(2, int(1.2 * u)))
                draw_aa_circle(hi, (252, 252, 252, 255), cx + side * 14 * u, cy - 18.5 * u, 1.8 * u)
            pygame.draw.rect(hi, (16, 16, 16, 255), (int(cx - 4.4 * u), int(cy + 4.4 * u), int(8.8 * u), int(7.6 * u)), border_radius=max(1, int(u)))
            pygame.draw.rect(hi, (248, 248, 248, 255), (int(cx - 3.0 * u), int(cy + 5.6 * u), int(6.0 * u), int(5.2 * u)), border_radius=max(1, int(0.8 * u)))
        elif key == "relic_beggar":
            # Floating pilgrim halo + crystal reliquary box
            draw_aa_ellipse(hi, (250, 250, 250, 245), cx, cy - 24.0 * u, 9.2 * u, 2.8 * u)
            draw_aa_ellipse(hi, (18, 18, 18, 245), cx, cy - 24.0 * u, 5.2 * u, 1.3 * u)
            draw_aa_poly(hi, (252, 252, 252, 255), [(cx, cy + 3.2 * u), (cx + 4.8 * u, cy + 8.0 * u), (cx, cy + 12.6 * u), (cx - 4.8 * u, cy + 8.0 * u)])
        elif key == "blood_bank_keeper":
            # Stitched apothecary mask cross + glass vial
            pygame.draw.line(hi, (trim_l, trim_l, trim_l, 255), (int(cx - 2.6 * u), int(cy - 16.5 * u)), (int(cx + 2.6 * u), int(cy - 16.5 * u)), max(2, int(1.2 * u)))
            pygame.draw.line(hi, (trim_l, trim_l, trim_l, 255), (int(cx), int(cy - 19.0 * u)), (int(cx), int(cy - 14.0 * u)), max(2, int(1.2 * u)))
            draw_aa_circle(hi, (22, 22, 22, 255), cx, cy + 8.8 * u, 4.4 * u)
            draw_aa_circle(hi, (228, 228, 228, 255), cx, cy + 9.4 * u, 3.0 * u)
        else:
            # rotten_beggar: bandage wrap + buzzing pale flies
            pygame.draw.line(hi, (224, 224, 224, 230), (int(cx - 6 * u), int(cy - 13 * u)), (int(cx + 6 * u), int(cy - 11 * u)), max(2, int(1.4 * u)))
            for fx, fy in ((-12.5, -18), (13.0, -14), (-10.0, -4)):
                draw_aa_circle(hi, (238, 238, 238, 255), cx + fx * u, cy + fy * u, 1.4 * u)

    surf = render_4x_smooth(w, h, _draw_hi, blur_radius=0.25)
    _BEGGAR_CACHE[ckey] = surf
    return surf


def _get_monolith_body(s=1.0, activated=False):
    s_q = max(5, int(round(s * 10)))
    ckey = (s_q, bool(activated))
    cached = _MONOLITH_BODY_CACHE.get(ckey)
    if cached is not None:
        return cached
    _prune_cache(_MONOLITH_BODY_CACHE, 32)
    sc = s_q / 10.0
    w = max(28, int(round(42 * sc)))
    h = max(36, int(round(54 * sc)))
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w * 0.5
    cy = h * 0.58
    poly_pts = [
        (cx - 16 * sc, cy + 18 * sc),
        (cx + 16 * sc, cy + 18 * sc),
        (cx + 12 * sc, cy - 16 * sc),
        (cx, cy - 26 * sc),
        (cx - 12 * sc, cy - 16 * sc),
    ]
    draw_aa_poly(surf, (14, 14, 14, 255), poly_pts)
    draw_aa_poly(
        surf,
        (72, 72, 72, 255),
        [
            (cx - 12 * sc, cy + 15 * sc),
            (cx + 12 * sc, cy + 15 * sc),
            (cx + 9 * sc, cy - 13 * sc),
            (cx, cy - 21 * sc),
            (cx - 9 * sc, cy - 13 * sc),
        ],
    )
    glyph_lum = 248 if activated else 196
    lw = max(2, int(round(2 * sc)))
    pygame.draw.line(surf, (glyph_lum, glyph_lum, glyph_lum, 255), (int(cx), int(cy - 14 * sc)), (int(cx), int(cy + 10 * sc)), lw)
    pygame.draw.line(surf, (glyph_lum, glyph_lum, glyph_lum, 255), (int(cx - 6 * sc), int(cy - 3 * sc)), (int(cx + 6 * sc), int(cy - 3 * sc)), lw)
    surf = _finalize_alpha_surf(surf)
    res = (surf, cy)
    _MONOLITH_BODY_CACHE[ckey] = res
    return res


def _get_portal_sprite(step):
    cached = _PORTAL_CACHE.get(step)
    if cached is not None:
        return cached
    _prune_cache(_PORTAL_CACHE, 16)
    pulse = step / 5.0
    gl = get_glow_surf(int(36 + 6 * pulse), 248, 90)
    w = max(64, gl.get_width())
    h = max(64, gl.get_height())
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx, cy = w // 2, h // 2
    surf.blit(gl, (cx - gl.get_width() // 2, cy - gl.get_height() // 2))
    draw_aa_circle(surf, (242, 242, 242, 255), cx, cy, 22)
    draw_aa_circle(surf, (28, 28, 28, 255), cx, cy, 15)
    draw_aa_circle(surf, (250, 250, 250, 255), cx, cy, 8 + int(pulse * 3))
    surf = _finalize_alpha_surf(surf)
    _PORTAL_CACHE[step] = surf
    return surf


def _draw_obstacle_hi(hi, hw, hh, kind, lum_base, lum_hi):
    cx = hw // 2
    cy = hh // 2
    if kind == "pit":
        # Stepped abyssal chasm with crumbling masonry teeth and depth gradient
        pygame.draw.rect(hi, (54, 54, 54, 236), (4, 4, hw - 8, hh - 8), border_radius=26)
        pygame.draw.rect(hi, (28, 28, 28, 248), (12, 12, hw - 24, hh - 24), border_radius=22)
        pygame.draw.rect(hi, (12, 12, 12, 255), (20, 20, hw - 40, hh - 40), border_radius=18)
        pygame.draw.rect(hi, (3, 3, 3, 255), (28, 28, hw - 56, hh - 56), border_radius=14)
        # Crumbling brick edge blocks around rim
        for bx in range(28, hw - 36, 26):
            pygame.draw.rect(hi, (74, 74, 74, 220), (bx, 8, 20, 11), border_radius=3)
            pygame.draw.line(hi, (118, 118, 118, 200), (bx + 2, 10), (bx + 18, 10), 2)
            pygame.draw.rect(hi, (34, 34, 34, 220), (bx + 2, hh - 19, 18, 10), border_radius=3)
        for by in range(30, hh - 36, 26):
            pygame.draw.rect(hi, (58, 58, 58, 210), (8, by, 10, 19), border_radius=3)
            pygame.draw.rect(hi, (44, 44, 44, 210), (hw - 18, by, 10, 19), border_radius=3)
        pygame.draw.rect(hi, (88, 88, 88, 215), (9, 9, hw - 18, hh - 18), 4, border_radius=24)
    elif kind == "spike":
        # Riveted heavy iron grate with drainage slats and 4-faceted brushed-steel pyramid spikes
        pygame.draw.rect(hi, (16, 16, 16, 252), (10, 10, hw - 20, hh - 20), border_radius=16)
        pygame.draw.rect(hi, (38, 38, 38, 248), (15, 15, hw - 30, hh - 30), border_radius=13)
        for gy in range(28, hh - 26, 18):
            pygame.draw.line(hi, (12, 12, 12, 230), (22, gy), (hw - 22, gy), 5)
            pygame.draw.line(hi, (76, 76, 76, 175), (22, gy + 4), (hw - 22, gy + 4), 2)
        pygame.draw.rect(hi, (104, 104, 104, 235), (12, 12, hw - 24, hh - 24), 4, border_radius=16)
        for rx, ry in ((22, 22), (hw - 22, 22), (22, hh - 22), (hw - 22, hh - 22)):
            draw_aa_circle(hi, (12, 12, 12, 255), rx, ry, 6)
            draw_aa_circle(hi, (158, 158, 158, 240), rx - 1, ry - 1, 3)
        for sx in (cx - 36, cx + 36):
            for sy in (cy - 34, cy + 38):
                draw_aa_ellipse(hi, (6, 6, 6, 210), sx, sy + 18, 22, 9)
                draw_aa_poly(hi, (12, 12, 12, 255), [(sx - 23, sy + 21), (sx + 23, sy + 21), (sx, sy - 30)])
                # Right shaded facet + left specular brushed steel facet
                draw_aa_poly(hi, (132, 132, 132, 255), [(sx, sy + 16), (sx + 16, sy + 15), (sx, sy - 23)])
                draw_aa_poly(hi, (226, 226, 226, 255), [(sx - 16, sy + 15), (sx, sy + 16), (sx, sy - 23)])
                pygame.draw.line(hi, (254, 254, 254, 240), (sx, sy - 22), (sx - 2, sy + 14), 3)
    elif kind == "pillar":
        # Fluted carved gothic stone column with stepped plinth, iron band, and weathered capital
        pygame.draw.rect(hi, (12, 12, 12, 255), (12, hh - 40, hw - 24, 30), border_radius=10)
        pygame.draw.rect(hi, (max(32, lum_base - 14), max(32, lum_base - 14), max(32, lum_base - 14), 255), (18, hh - 34, hw - 36, 18), border_radius=7)
        pygame.draw.rect(hi, (12, 12, 12, 255), (18, 16, hw - 36, hh - 38), border_radius=16)
        shaft_l = max(30, lum_base - 12)
        pygame.draw.rect(hi, (shaft_l, shaft_l, shaft_l, 255), (24, 30, hw - 48, hh - 56), border_radius=10)
        # Carved vertical flutes with shadow + specular ridge
        for fx in range(-38, 42, 16):
            pygame.draw.line(hi, (max(14, shaft_l - 34), max(14, shaft_l - 34), max(14, shaft_l - 34), 220), (cx + fx, 56), (cx + fx, hh - 32), 5)
            pygame.draw.line(hi, (min(242, shaft_l + 32), min(242, shaft_l + 32), min(242, shaft_l + 32), 185), (cx + fx + 4, 56), (cx + fx + 4, hh - 32), 2)
        # Iron reinforcement collar with rivets
        pygame.draw.rect(hi, (22, 22, 22, 245), (22, cy + 16, hw - 44, 16), border_radius=3)
        pygame.draw.line(hi, (min(238, lum_hi + 22), min(238, lum_hi + 22), min(238, lum_hi + 22), 210), (24, cy + 18), (hw - 24, cy + 18), 2)
        for rx in (cx - 32, cx, cx + 32):
            draw_aa_circle(hi, (min(248, lum_hi + 36), min(248, lum_hi + 36), min(248, lum_hi + 36), 240), rx, cy + 24, 3)
        # Stepped carved capital crown
        pygame.draw.rect(hi, (12, 12, 12, 255), (12, 10, hw - 24, 54), border_radius=13)
        pygame.draw.rect(hi, (lum_base, lum_base, lum_base, 255), (17, 14, hw - 34, 44), border_radius=10)
        pygame.draw.rect(hi, (lum_hi, lum_hi, lum_hi, 245), (23, 18, hw - 46, 32), border_radius=7)
        pygame.draw.rect(hi, (min(255, lum_hi + 34), min(255, lum_hi + 34), min(255, lum_hi + 34), 225), (27, 20, hw - 54, 8), border_radius=4)
        # Chiseled surface crack & pale micro-edge
        pygame.draw.lines(hi, (20, 20, 20, 215), False, [(cx - 24, 24), (cx - 6, 36), (cx + 14, 48)], 3)
        pygame.draw.lines(hi, (min(255, lum_hi + 38), min(255, lum_hi + 38), min(255, lum_hi + 38), 160), False, [(cx - 23, 22), (cx - 5, 34), (cx + 15, 46)], 2)
    elif kind == "brazier":
        # Forged wrought-iron tripod bowl with riveted band, side lugs, and glowing ash-coals
        for lx, ly in ((-44, 48), (44, 48), (0, 56)):
            draw_aa_poly(hi, (14, 14, 14, 255), [(cx + lx - 10, cy + 16), (cx + lx + 10, cy + 16), (cx + lx + (4 if lx < 0 else -4), cy + ly)])
        draw_aa_circle(hi, (12, 12, 12, 255), cx, cy + 6, 66)
        draw_aa_circle(hi, (74, 74, 74, 255), cx, cy + 4, 56)
        draw_aa_ring(hi, (132, 132, 132, 230), cx, cy + 4, 54, 4)
        draw_aa_circle(hi, (18, 18, 18, 255), cx, cy + 1, 44)
        # Faceted glowing coal bed
        for ex, ey, er, el in ((-16, 4, 14, 122), (14, 6, 13, 138), (0, -8, 15, 168), (-6, 12, 11, 148), (6, 0, 12, 218)):
            draw_aa_circle(hi, (el, el, el, 235), cx + ex, cy + ey, er)
        draw_aa_circle(hi, (244, 244, 244, 210), cx, cy - 1, 16)
        # Riveted iron cross-strap & ring handles
        pygame.draw.rect(hi, (24, 24, 24, 245), (cx - 60, cy + 4, 120, 14), border_radius=5)
        pygame.draw.line(hi, (156, 156, 156, 235), (cx - 56, cy + 6), (cx + 56, cy + 6), 2)
        for rx in (-46, -24, 0, 24, 46):
            draw_aa_circle(hi, (188, 188, 188, 240), cx + rx, cy + 11, 3)
    elif kind == "urn":
        # Classical amphora vase with handles, pedestal foot, fluted ribbing, ornamental band, and specular rim
        draw_aa_ring(hi, (12, 12, 12, 255), cx - 36, cy - 8, 22, 10)
        draw_aa_ring(hi, (max(48, lum_base + 12), max(48, lum_base + 12), max(48, lum_base + 12), 255), cx - 36, cy - 8, 18, 5)
        draw_aa_ring(hi, (12, 12, 12, 255), cx + 36, cy - 8, 22, 10)
        draw_aa_ring(hi, (max(48, lum_base + 12), max(48, lum_base + 12), max(48, lum_base + 12), 255), cx + 36, cy - 8, 18, 5)
        draw_aa_ellipse(hi, (12, 12, 12, 255), cx, cy + 62, 30, 12)
        draw_aa_ellipse(hi, (max(44, lum_base), max(44, lum_base), max(44, lum_base), 255), cx, cy + 60, 24, 8)
        draw_aa_ellipse(hi, (12, 12, 12, 255), cx, cy + 12, 46, 52)
        body_lum = min(230, lum_base + 22)
        draw_aa_ellipse(hi, (body_lum, body_lum, body_lum, 255), cx, cy + 10, 40, 46)
        dark_lum = max(28, body_lum - 36)
        draw_aa_ellipse(hi, (dark_lum, dark_lum, dark_lum, 140), cx + 10, cy + 20, 28, 34)
        # Fine vertical ceramic fluting
        for fx in (-22, -11, 0, 11, 22):
            pygame.draw.line(hi, (max(20, body_lum - 28), max(20, body_lum - 28), max(20, body_lum - 28), 115), (cx + fx, cy + 22), (cx + int(fx * 0.7), cy + 50), 2)
        band_lum = min(244, lum_hi + 16)
        pygame.draw.rect(hi, (26, 26, 26, 215), (cx - 38, cy + 4, 76, 14), border_radius=4)
        pygame.draw.line(hi, (band_lum, band_lum, band_lum, 235), (cx - 36, cy + 6), (cx + 36, cy + 6), 2)
        pygame.draw.line(hi, (band_lum, band_lum, band_lum, 235), (cx - 36, cy + 16), (cx + 36, cy + 16), 2)
        for dx in range(-28, 29, 14):
            draw_aa_poly(hi, (band_lum, band_lum, band_lum, 220), [(cx + dx, cy + 7), (cx + dx + 5, cy + 11), (cx + dx, cy + 15), (cx + dx - 5, cy + 11)])
        gl_lum = min(252, lum_hi + 42)
        draw_aa_ellipse(hi, (gl_lum, gl_lum, gl_lum, 225), cx - 14, cy - 8, 12, 18)
        draw_aa_ellipse(hi, (252, 252, 252, 190), cx - 17, cy - 16, 5, 8)
        pygame.draw.lines(hi, (20, 20, 20, 205), False, [(cx + 14, cy - 14), (cx + 8, cy - 2), (cx + 18, cy + 22), (cx + 12, cy + 34)], 3)
        pygame.draw.rect(hi, (12, 12, 12, 255), (cx - 20, cy - 42, 40, 14), border_radius=4)
        pygame.draw.rect(hi, (body_lum, body_lum, body_lum, 255), (cx - 15, cy - 40, 30, 10), border_radius=3)
        draw_aa_ellipse(hi, (12, 12, 12, 255), cx, cy - 44, 30, 12)
        draw_aa_ellipse(hi, (band_lum, band_lum, band_lum, 255), cx, cy - 45, 25, 9)
        draw_aa_ellipse(hi, (8, 8, 8, 255), cx, cy - 45, 16, 5)
    elif kind == "poop":
        draw_aa_ellipse(hi, (16, 16, 16, 255), cx, cy + 28, 68, 44)
        draw_aa_ellipse(hi, (max(36, lum_base - 14), max(36, lum_base - 14), max(36, lum_base - 14), 255), cx, cy + 25, 61, 37)
        draw_aa_ellipse(hi, (lum_base, lum_base, lum_base, 255), cx - 4, cy + 20, 52, 28)
        draw_aa_ellipse(hi, (16, 16, 16, 180), cx, cy + 2, 48, 28)
        draw_aa_ellipse(hi, (lum_hi, lum_hi, lum_hi, 255), cx - 2, cy - 4, 44, 26)
        hi_l = min(255, lum_hi + 28)
        draw_aa_circle(hi, (hi_l, hi_l, hi_l, 255), cx - 8, cy - 27, 23)
        draw_aa_ellipse(hi, (min(255, hi_l + 24), min(255, hi_l + 24), min(255, hi_l + 24), 210), cx - 15, cy - 33, 8, 6)
        # Organic stipple dots
        for sx, sy, sl in ((-28, 24, 44), (24, 28, 38), (16, -2, 62), (-18, 2, 210)):
            draw_aa_circle(hi, (sl, sl, sl, 175), cx + sx, cy + sy, 4)
    elif kind == "barrier":
        # Reinforced weathered-timber & iron-banded noir barricade with wood grain & pikes
        pygame.draw.rect(hi, (12, 12, 12, 255), (12, 18, hw - 24, hh - 30), border_radius=14)
        plank_l = max(46, lum_base - 6)
        pygame.draw.rect(hi, (plank_l, plank_l, plank_l, 255), (18, 24, hw - 36, hh - 42), border_radius=10)
        # Vertical weathered wood plank seams & grain lines
        for px in range(38, hw - 28, 24):
            pygame.draw.line(hi, (18, 18, 18, 220), (px, 26), (px, hh - 20), 3)
            pygame.draw.line(hi, (min(220, plank_l + 24), min(220, plank_l + 24), min(220, plank_l + 24), 140), (px + 4, 28), (px + 4, hh - 22), 2)
            pygame.draw.line(hi, (max(18, plank_l - 18), max(18, plank_l - 18), max(18, plank_l - 18), 110), (px - 8, 34), (px - 6, hh - 30), 2)
        band_l = min(240, lum_hi + 34)
        pygame.draw.rect(hi, (24, 24, 24, 248), (18, cy - 17, hw - 36, 34), border_radius=4)
        pygame.draw.line(hi, (band_l, band_l, band_l, 240), (22, cy - 13), (hw - 22, cy - 13), 4)
        pygame.draw.line(hi, (band_l, band_l, band_l, 240), (22, cy + 13), (hw - 22, cy + 13), 4)
        for rx in (cx - 48, cx - 16, cx + 16, cx + 48):
            draw_aa_circle(hi, (12, 12, 12, 255), rx, cy, 7)
            draw_aa_circle(hi, (band_l, band_l, band_l, 255), rx - 1, cy - 1, 4)
        for sx in (cx - 46, cx, cx + 46):
            draw_aa_poly(hi, (12, 12, 12, 255), [(sx - 12, 27), (sx + 12, 27), (sx, 5)])
            draw_aa_poly(hi, (band_l, band_l, band_l, 255), [(sx - 7, 25), (sx + 1, 25), (sx, 10)])
            draw_aa_poly(hi, (max(70, band_l - 72), max(70, band_l - 72), max(70, band_l - 72), 255), [(sx + 1, 25), (sx + 7, 25), (sx, 10)])
    elif kind == "turret":
        # Heavy carved octagonal basalt turret base with etched targeting rings & corner bolts
        pts = [(cx - 56, cy + 54), (cx - 72, cy), (cx - 50, cy - 56), (cx + 50, cy - 56), (cx + 72, cy), (cx + 56, cy + 54)]
        draw_aa_poly(hi, (12, 12, 12, 255), pts)
        pts_in = [(cx + (px - cx) * 0.86, cy + (py - cy) * 0.86) for px, py in pts]
        draw_aa_poly(hi, (max(48, lum_base), max(48, lum_base), max(48, lum_base), 255), pts_in)
        pts_top = [(cx + (px - cx) * 0.76, cy + (py - cy) * 0.76 - 2) for px, py in pts]
        draw_aa_poly(hi, (min(210, lum_base + 22), min(210, lum_base + 22), min(210, lum_base + 22), 180), pts_top)
        for px, py in pts_in:
            bx = cx + (px - cx) * 0.78
            by = cy + (py - cy) * 0.78
            draw_aa_circle(hi, (20, 20, 20, 255), bx, by, 5)
            draw_aa_circle(hi, (186, 186, 186, 230), bx - 1, by - 1, 2)
        draw_aa_circle(hi, (16, 16, 16, 255), cx, cy, 43)
        draw_aa_circle(hi, (min(226, lum_hi + 22), min(226, lum_hi + 22), min(226, lum_hi + 22), 255), cx, cy, 35)
        draw_aa_ring(hi, (44, 44, 44, 220), cx, cy, 29, 3)
        draw_aa_circle(hi, (22, 22, 22, 255), cx, cy, 22)
    elif kind == "broken_wall":
        # Breached stone wall cover segment with jagged top course, mortar lines, and rubble chips
        wall_pts = [
            (cx - 76, cy + 62),
            (cx - 76, cy - 46),
            (cx - 38, cy - 64),
            (cx - 10, cy - 38),
            (cx + 18, cy - 58),
            (cx + 52, cy - 42),
            (cx + 76, cy - 52),
            (cx + 76, cy + 62),
        ]
        draw_aa_poly(hi, (12, 12, 12, 255), wall_pts)
        inner_pts = [(cx + (px - cx) * 0.89, cy + (py - cy) * 0.89) for px, py in wall_pts]
        draw_aa_poly(hi, (max(44, lum_base - 6), max(44, lum_base - 6), max(44, lum_base - 6), 255), inner_pts)
        top_cap = [(cx - 66, cy - 40), (cx - 34, cy - 54), (cx - 8, cy - 30), (cx + 18, cy - 48), (cx + 48, cy - 34), (cx + 66, cy - 42), (cx + 66, cy - 12), (cx - 66, cy - 12)]
        draw_aa_poly(hi, (min(232, lum_hi + 6), min(232, lum_hi + 6), min(232, lum_hi + 6), 235), top_cap)
        for ry in (cy - 10, cy + 20, cy + 44):
            pygame.draw.line(hi, (22, 22, 22, 220), (cx - 66, ry), (cx + 66, ry), 4)
        for vx, vy0, vy1 in ((cx - 24, cy - 40, cy - 10), (cx + 26, cy - 38, cy - 10), (cx, cy - 10, cy + 20), (cx - 34, cy + 20, cy + 44), (cx + 30, cy + 20, cy + 44)):
            pygame.draw.line(hi, (22, 22, 22, 200), (vx, vy0), (vx, vy1), 4)
        # Loose fallen stone chips at base
        for rx, ry, rw, rh in ((-56, 60, 14, 7), (48, 62, 12, 6), (2, 64, 16, 6)):
            draw_aa_ellipse(hi, (16, 16, 16, 235), cx + rx, cy + ry, rw, rh)
            draw_aa_ellipse(hi, (lum_base, lum_base, lum_base, 240), cx + rx - 1, cy + ry - 1, rw - 4, rh - 2)
    elif kind == "crate":
        # Reinforced noir wooden supply crate with diagonal cross-brace and iron corner rivets
        box = pygame.Rect(cx - 64, cy - 60, 128, 120)
        pygame.draw.rect(hi, (12, 12, 12, 255), box.inflate(10, 10), border_radius=8)
        wood_l = max(56, min(144, lum_base + 14))
        plank_l = max(36, wood_l - 22)
        hi_l = min(226, wood_l + 36)
        pygame.draw.rect(hi, (wood_l, wood_l, wood_l, 255), box, border_radius=6)
        for py in (cy - 30, cy, cy + 30):
            pygame.draw.line(hi, (plank_l, plank_l, plank_l, 230), (box.left + 12, py), (box.right - 12, py), 4)
        # Diagonal brace
        pygame.draw.line(hi, (18, 18, 18, 220), (box.left + 14, box.bottom - 14), (box.right - 14, box.top + 14), 16)
        pygame.draw.line(hi, (hi_l, hi_l, hi_l, 230), (box.left + 16, box.bottom - 16), (box.right - 16, box.top + 16), 9)
        pygame.draw.rect(hi, (hi_l, hi_l, hi_l, 240), box, 10, border_radius=6)
        pygame.draw.rect(hi, (16, 16, 16, 245), box, 3, border_radius=6)
        for rx, ry in ((box.left + 10, box.top + 10), (box.right - 10, box.top + 10), (box.left + 10, box.bottom - 10), (box.right - 10, box.bottom - 10)):
            draw_aa_circle(hi, (18, 18, 18, 255), rx, ry, 5)
            draw_aa_circle(hi, (220, 220, 220, 240), rx - 1, ry - 1, 2)
    else:
        # Multi-faceted craggy granite boulder with shadow planes, quartz speckles, forked cracks, & rubble chips
        pts = [
            (cx - 68, cy + 40),
            (cx - 76, cy - 16),
            (cx - 36, cy - 68),
            (cx + 44, cy - 64),
            (cx + 76, cy - 12),
            (cx + 64, cy + 48),
            (cx - 12, cy + 68),
        ]
        # Small loose rubble pebbles around base
        draw_aa_ellipse(hi, (14, 14, 14, 230), cx - 64, cy + 54, 12, 7)
        draw_aa_ellipse(hi, (max(40, lum_base - 12), max(40, lum_base - 12), max(40, lum_base - 12), 235), cx - 65, cy + 53, 8, 4)
        draw_aa_ellipse(hi, (14, 14, 14, 230), cx + 62, cy + 56, 10, 6)
        draw_aa_ellipse(hi, (max(40, lum_base - 18), max(40, lum_base - 18), max(40, lum_base - 18), 235), cx + 61, cy + 55, 6, 4)
        draw_aa_poly(hi, (12, 12, 12, 255), pts)
        pts_in = [(cx + (px - cx) * 0.87, cy + (py - cy) * 0.87) for px, py in pts]
        draw_aa_poly(hi, (lum_base, lum_base, lum_base, 255), pts_in)
        # Deep lower-right shadow plane
        sh_l = max(22, lum_base - 34)
        shade_poly = [(cx + 4, cy - 6), (cx + 64, cy - 10), (cx + 54, cy + 40), (cx - 10, cy + 58), (cx - 36, cy + 32)]
        draw_aa_poly(hi, (sh_l, sh_l, sh_l, 225), shade_poly)
        # Mid-left chiseled bevel plane
        mid_l = max(36, lum_base - 14)
        draw_aa_poly(hi, (mid_l, mid_l, mid_l, 210), [(cx - 64, cy - 12), (cx - 58, cy + 32), (cx - 14, cy + 54), (cx - 4, cy + 6)])
        # Top-left bright granite crown facet
        facet = [(cx - 56, cy - 12), (cx - 28, cy - 54), (cx + 34, cy - 50), (cx + 48, cy - 18), (cx + 4, cy - 6)]
        draw_aa_poly(hi, (lum_hi, lum_hi, lum_hi, 255), facet)
        rim_l = min(255, lum_hi + 32)
        pygame.draw.lines(hi, (rim_l, rim_l, rim_l, 225), False, [(cx - 48, cy - 16), (cx - 24, cy - 48), (cx + 28, cy - 46)], 4)
        # Forked geological fracture lines with subtle specular edge
        pygame.draw.lines(hi, (20, 20, 20, 220), False, [(cx - 4, cy - 14), (cx + 12, cy + 4), (cx + 38, cy + 24)], 4)
        pygame.draw.line(hi, (20, 20, 20, 200), (cx + 12, cy + 4), (cx - 8, cy + 28), 3)
        pygame.draw.lines(hi, (rim_l, rim_l, rim_l, 145), False, [(cx - 2, cy - 16), (cx + 14, cy + 2), (cx + 39, cy + 21)], 2)
        # Mineral quartz speckles
        for qx, qy, qr, ql in ((-30, -28, 3, rim_l), (10, -34, 2, rim_l), (-38, 16, 3, max(20, sh_l - 8)), (26, 34, 3, min(220, lum_base + 18)), (-14, 40, 2, rim_l)):
            draw_aa_circle(hi, (ql, ql, ql, 185), cx + qx, cy + qy, qr)
        if kind == "tinted_rock":
            pygame.draw.line(hi, (18, 18, 18, 240), (cx - 21, cy - 19), (cx + 21, cy + 23), 11)
            pygame.draw.line(hi, (18, 18, 18, 240), (cx + 21, cy - 19), (cx - 21, cy + 23), 11)
            pygame.draw.line(hi, (248, 248, 248, 252), (cx - 20, cy - 20), (cx + 20, cy + 20), 7)
            pygame.draw.line(hi, (248, 248, 248, 252), (cx + 20, cy - 20), (cx - 20, cy + 20), 7)


def _get_obstacle_sprite(kind, lum_base, lum_hi, size=48):
    key = (kind, int(lum_base), int(lum_hi), int(size))
    cached = _OBSTACLE_SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    surf = render_4x_smooth(
        size,
        size,
        lambda hi, hw, hh: _draw_obstacle_hi(hi, hw, hh, kind, lum_base, lum_hi),
        blur_radius=0.35,
    )
    _OBSTACLE_SPRITE_CACHE[key] = surf
    return surf


def _draw_shopkeeper_hi(hi, hw, hh, variant):
    cx = hw // 2
    cy = int(hh * 0.58)
    robe_lum = 52 if variant == "keeper_silent" else (78 if variant == "keeper_greedy" else 64)
    coat_hi = min(220, robe_lum + 38)

    # Polished leather boots
    draw_aa_ellipse(hi, (14, 14, 14, 255), cx - 26, cy + 72, 18, 11)
    draw_aa_ellipse(hi, (14, 14, 14, 255), cx + 26, cy + 72, 18, 11)
    draw_aa_ellipse(hi, (110, 110, 110, 255), cx - 28, cy + 70, 9, 5)
    draw_aa_ellipse(hi, (110, 110, 110, 255), cx + 24, cy + 70, 9, 5)

    # Tailored Victorian greatcoat with rounded shoulders & flared hem
    coat_out = [
        (cx - 72, cy + 68),
        (cx - 66, cy + 16),
        (cx - 62, cy - 10),
        (cx - 42, cy - 24),
        (cx + 42, cy - 24),
        (cx + 62, cy - 10),
        (cx + 66, cy + 16),
        (cx + 72, cy + 68),
        (cx + 22, cy + 72),
        (cx, cy + 64),
        (cx - 22, cy + 72),
    ]
    draw_aa_poly(hi, (12, 12, 12, 255), coat_out)
    coat_in = [
        (cx - 62, cy + 60),
        (cx - 57, cy + 14),
        (cx - 52, cy - 6),
        (cx - 34, cy - 17),
        (cx + 34, cy - 17),
        (cx + 52, cy - 6),
        (cx + 57, cy + 14),
        (cx + 62, cy + 60),
        (cx + 20, cy + 64),
        (cx, cy + 56),
        (cx - 20, cy + 64),
    ]
    draw_aa_poly(hi, (robe_lum, robe_lum, robe_lum, 255), coat_in)

    # Shoulder cape highlights & notched coat lapels
    draw_aa_poly(hi, (coat_hi, coat_hi, coat_hi, 235), [(cx - 54, cy - 4), (cx - 32, cy - 18), (cx - 12, cy + 28), (cx - 36, cy + 14)])
    draw_aa_poly(hi, (coat_hi, coat_hi, coat_hi, 235), [(cx + 54, cy - 4), (cx + 32, cy - 18), (cx + 12, cy + 28), (cx + 36, cy + 14)])

    # Crisp waistcoat, starched shirt V-front, bow-tie & brass buttons
    draw_aa_poly(hi, (218, 218, 218, 245), [(cx - 24, cy - 16), (cx, cy + 44), (cx + 24, cy - 16)])
    draw_aa_poly(hi, (24, 24, 24, 255), [(cx - 14, cy - 10), (cx, cy - 4), (cx - 14, cy + 2)])
    draw_aa_poly(hi, (24, 24, 24, 255), [(cx + 14, cy - 10), (cx, cy - 4), (cx + 14, cy + 2)])
    draw_aa_circle(hi, (236, 236, 236, 255), cx, cy - 4, 4)
    for by in (10, 26, 42):
        draw_aa_circle(hi, (20, 20, 20, 255), cx, cy + by, 4.5)
        draw_aa_circle(hi, (236, 236, 236, 210), cx - 1, cy + by - 1, 1.5)
    # Waist belt & silver pocket-watch chain
    pygame.draw.rect(hi, (20, 20, 20, 255), (cx - 52, cy + 36, 104, 12), border_radius=4)
    pygame.draw.rect(hi, (226, 226, 226, 255), (cx - 10, cy + 34, 20, 16), border_radius=3)
    pygame.draw.rect(hi, (28, 28, 28, 255), (cx - 5, cy + 38, 10, 8), border_radius=2)
    pygame.draw.line(hi, (224, 224, 224, 220), (cx + 12, cy + 40), (cx + 36, cy + 50), 3)

    # Gloved hands folded / resting at coat sides
    for side in (-1, 1):
        draw_aa_ellipse(hi, (14, 14, 14, 255), cx + side * 48, cy + 32, 14, 11)
        draw_aa_ellipse(hi, (216, 216, 216, 255), cx + side * 48, cy + 31, 10, 7.5)

    if variant == "keeper_twin":
        for off_x, r_h in ((-28, 33), (28, 30)):
            draw_aa_ellipse(hi, (14, 14, 14, 255), cx + off_x, cy - 46, r_h + 6, r_h + 9)
            draw_aa_ellipse(hi, (192, 192, 192, 255), cx + off_x, cy - 46, r_h, r_h + 3)
            draw_aa_ellipse(hi, (236, 236, 236, 195), cx + off_x - 8, cy - 56, r_h * 0.45, r_h * 0.35)
            # Bowler hats on twins
            pygame.draw.rect(hi, (16, 16, 16, 255), (cx + off_x - 28, cy - 78, 56, 9), border_radius=4)
            draw_aa_ellipse(hi, (26, 26, 26, 255), cx + off_x, cy - 82, 20, 14)
            draw_aa_circle(hi, (18, 18, 18, 255), cx + off_x - 10, cy - 46, 5.5)
            draw_aa_circle(hi, (18, 18, 18, 255), cx + off_x + 10, cy - 46, 5.5)
            draw_aa_ellipse(hi, (16, 16, 16, 255), cx + off_x, cy - 28, 11, 4.5)
        return

    # Sculpted jawline & oval head (no flat circle)
    head_lum = 204 if variant != "keeper_silent" else 178
    draw_aa_ellipse(hi, (12, 12, 12, 255), cx, cy - 50, 44, 49)
    draw_aa_ellipse(hi, (head_lum, head_lum, head_lum, 255), cx, cy - 50, 38, 43)
    draw_aa_ellipse(hi, (242, 242, 242, 185), cx - 11, cy - 62, 14, 12)
    # Shadowed cheekbones
    draw_aa_ellipse(hi, (120, 120, 120, 110), cx - 22, cy - 38, 9, 6)
    draw_aa_ellipse(hi, (120, 120, 120, 110), cx + 22, cy - 38, 9, 6)

    if variant == "keeper_classic":
        # Tall silk top hat + silver band
        pygame.draw.rect(hi, (14, 14, 14, 255), (cx - 54, cy - 92, 108, 14), border_radius=6)
        pygame.draw.rect(hi, (28, 28, 28, 255), (cx - 34, cy - 140, 68, 52), border_radius=6)
        pygame.draw.rect(hi, (228, 228, 228, 255), (cx - 34, cy - 102, 68, 10), border_radius=2)
        pygame.draw.line(hi, (112, 112, 112, 190), (cx - 24, cy - 134), (cx - 24, cy - 104), 5)
        draw_aa_circle(hi, (16, 16, 16, 255), cx - 14, cy - 50, 7.5)
        draw_aa_circle(hi, (16, 16, 16, 255), cx + 14, cy - 50, 7.5)
        draw_aa_circle(hi, (248, 248, 248, 230), cx - 16, cy - 52, 2.2)
        draw_aa_ring(hi, (248, 248, 248, 255), cx + 14, cy - 50, 12, 3)
        pygame.draw.line(hi, (220, 220, 220, 220), (cx + 25, cy - 44), (cx + 34, cy - 16), 3)
        # Handlebar noir mustache
        draw_aa_poly(hi, (26, 26, 26, 255), [(cx - 24, cy - 30), (cx, cy - 35), (cx + 24, cy - 30), (cx + 12, cy - 23), (cx, cy - 28), (cx - 12, cy - 23)])
    elif variant == "keeper_greedy":
        # Jeweled merchant crown + bulging coin sacks
        draw_aa_poly(
            hi,
            (14, 14, 14, 255),
            [(cx - 40, cy - 82), (cx - 32, cy - 126), (cx - 10, cy - 98), (cx, cy - 134), (cx + 10, cy - 98), (cx + 32, cy - 126), (cx + 40, cy - 82)],
        )
        draw_aa_poly(
            hi,
            (240, 240, 240, 255),
            [(cx - 34, cy - 84), (cx - 26, cy - 118), (cx - 8, cy - 94), (cx, cy - 124), (cx + 8, cy - 94), (cx + 26, cy - 118), (cx + 34, cy - 84)],
        )
        for jx in (cx - 20, cx, cx + 20):
            draw_aa_circle(hi, (28, 28, 28, 255), jx, cy - 92, 4.5)
        pygame.draw.rect(hi, (14, 14, 14, 255), (cx - 21, cy - 60, 10, 20), border_radius=3)
        pygame.draw.rect(hi, (14, 14, 14, 255), (cx + 11, cy - 60, 10, 20), border_radius=3)
        draw_aa_ellipse(hi, (22, 22, 22, 255), cx, cy - 26, 20, 8)
        pygame.draw.line(hi, (242, 242, 242, 255), (cx - 13, cy - 26), (cx + 13, cy - 26), 4)
        for sx in (-60, 60):
            draw_aa_circle(hi, (16, 16, 16, 255), cx + sx, cy + 48, 20)
            draw_aa_circle(hi, (206, 206, 206, 255), cx + sx, cy + 48, 15)
            pygame.draw.line(hi, (36, 36, 36, 255), (cx + sx - 7, cy + 36), (cx + sx + 7, cy + 36), 4)
    else:
        # keeper_silent: pointed apothecary cowl, bandage blindfold, stitched grin
        draw_aa_poly(
            hi,
            (18, 18, 18, 255),
            [(cx - 52, cy - 26), (cx - 42, cy - 96), (cx, cy - 122), (cx + 42, cy - 96), (cx + 52, cy - 26)],
        )
        draw_aa_poly(
            hi,
            (46, 46, 46, 255),
            [(cx - 44, cy - 30), (cx - 35, cy - 90), (cx, cy - 112), (cx + 35, cy - 90), (cx + 44, cy - 30)],
        )
        pygame.draw.rect(hi, (240, 240, 240, 255), (cx - 34, cy - 60, 68, 16), border_radius=4)
        pygame.draw.line(hi, (16, 16, 16, 255), (cx - 16, cy - 26), (cx + 16, cy - 26), 4)
        for sx in (-10, 0, 10):
            pygame.draw.line(hi, (16, 16, 16, 255), (cx + sx, cy - 32), (cx + sx, cy - 20), 3)


def _get_shopkeeper_sprite(variant):
    cached = _SHOPKEEPER_CACHE.get(variant)
    if cached is not None:
        return cached
    surf = render_4x_smooth(
        56,
        64,
        lambda hi, hw, hh: _draw_shopkeeper_hi(hi, hw, hh, variant),
        blur_radius=0.30,
    )
    _SHOPKEEPER_CACHE[variant] = surf
    return surf


def _draw_machine_hi(hi, hw, hh, kind):
    cx = hw // 2
    cy = hh // 2
    # Outer chassis silhouette & base plinth
    pygame.draw.rect(hi, (10, 10, 10, 255), (14, 10, hw - 28, hh - 16), border_radius=24)
    pygame.draw.rect(hi, (36, 36, 36, 255), (20, hh - 26, hw - 40, 14), border_radius=6)

    if kind == "slot_machine":
        pygame.draw.rect(hi, (172, 172, 172, 255), (20, 16, hw - 40, hh - 30), border_radius=18)
        pygame.draw.rect(hi, (212, 212, 212, 255), (24, 18, hw - 48, hh - 40), border_radius=15)
        # Bevel trim + corner rivets
        pygame.draw.rect(hi, (246, 246, 246, 200), (26, 20, hw - 52, 10), border_radius=5)
        for rx_c, ry_c in ((30, 28), (hw - 30, 28), (30, hh - 30), (hw - 30, hh - 30)):
            draw_aa_circle(hi, (48, 48, 48, 255), rx_c, ry_c, 3)
        # Header marquee
        pygame.draw.rect(hi, (28, 28, 28, 255), (30, 26, hw - 60, 24), border_radius=8)
        pygame.draw.rect(hi, (240, 240, 240, 235), (34, 30, hw - 68, 16), border_radius=6)
        for mx in (cx - 28, cx, cx + 28):
            draw_aa_circle(hi, (24, 24, 24, 255), mx, 38, 4)
        # Recessed reel window + 3 drums
        pygame.draw.rect(hi, (18, 18, 18, 255), (32, 54, hw - 64, 58), border_radius=10)
        for idx, rx in enumerate((cx - 32, cx, cx + 32)):
            pygame.draw.rect(hi, (242, 242, 242, 255), (rx - 13, 60, 26, 46), border_radius=4)
            pygame.draw.line(hi, (186, 186, 186, 220), (rx - 12, 70), (rx + 12, 70), 2)
            pygame.draw.line(hi, (186, 186, 186, 220), (rx - 12, 96), (rx + 12, 96), 2)
            if idx == 1:
                draw_aa_poly(hi, (20, 20, 20, 255), [(rx - 6, 75), (rx + 7, 75), (rx - 2, 92)])
            else:
                draw_aa_circle(hi, (22, 22, 22, 255), rx, 83, 7)
                draw_aa_circle(hi, (242, 242, 242, 255), rx - 2, 81, 2)
        # Lower coin tray & buttons
        pygame.draw.rect(hi, (56, 56, 56, 255), (34, 120, hw - 68, 16), border_radius=5)
        for bx in (cx - 24, cx, cx + 24):
            draw_aa_circle(hi, (236, 236, 236, 255), bx, 128, 5)
        pygame.draw.rect(hi, (22, 22, 22, 255), (cx - 30, hh - 48, 60, 20), border_radius=6)
        pygame.draw.rect(hi, (96, 96, 96, 255), (cx - 24, hh - 42, 48, 8), border_radius=3)
        # Mechanical arm + ball knob
        pygame.draw.rect(hi, (72, 72, 72, 255), (hw - 20, 82, 10, 22), border_radius=4)
        pygame.draw.line(hi, (14, 14, 14, 255), (hw - 14, 88), (hw - 4, 44), 10)
        pygame.draw.line(hi, (236, 236, 236, 255), (hw - 14, 88), (hw - 4, 44), 6)
        draw_aa_circle(hi, (16, 16, 16, 255), hw - 4, 40, 14)
        draw_aa_circle(hi, (246, 246, 246, 255), hw - 4, 40, 10)
        draw_aa_circle(hi, (255, 255, 255, 230), hw - 7, 37, 3)

    elif kind == "blood_donation":
        pygame.draw.rect(hi, (118, 118, 118, 255), (22, 18, hw - 44, hh - 32), border_radius=18)
        pygame.draw.rect(hi, (152, 152, 152, 255), (26, 22, hw - 52, hh - 40), border_radius=14)
        pygame.draw.line(hi, (216, 216, 216, 175), (30, 24), (hw - 30, 24), 4)
        # Glass fluid cylinder + graduation marks
        pygame.draw.rect(hi, (16, 16, 16, 255), (36, 32, hw - 72, 62), border_radius=12)
        pygame.draw.rect(hi, (228, 228, 228, 255), (42, 54, hw - 84, 34), border_radius=8)
        pygame.draw.rect(hi, (250, 250, 250, 200), (44, 54, hw - 88, 6), border_radius=3)
        for gy in (42, 56, 70, 82):
            pygame.draw.line(hi, (150, 150, 150, 220), (42, gy), (52, gy), 3)
        pygame.draw.line(hi, (250, 250, 250, 170), (hw - 48, 38), (hw - 48, 86), 4)
        # Medical cross badge + screws
        draw_aa_circle(hi, (22, 22, 22, 255), cx, cy + 32, 22)
        draw_aa_circle(hi, (244, 244, 244, 255), cx, cy + 32, 18)
        pygame.draw.line(hi, (16, 16, 16, 255), (cx - 9, cy + 32), (cx + 9, cy + 32), 6)
        pygame.draw.line(hi, (16, 16, 16, 255), (cx, cy + 23), (cx, cy + 41), 6)
        # Intake braided tube & nozzle
        pygame.draw.line(hi, (16, 16, 16, 255), (12, 66), (40, 66), 10)
        pygame.draw.line(hi, (236, 236, 236, 255), (14, 66), (38, 66), 5)
        draw_aa_circle(hi, (214, 214, 214, 255), 14, 66, 6)

    elif kind == "fortune_teller":
        # Ornate carved wooden cabinet pedestal
        pygame.draw.rect(hi, (68, 68, 68, 255), (26, hh - 74, hw - 52, 52), border_radius=12)
        pygame.draw.rect(hi, (112, 112, 112, 255), (30, hh - 70, hw - 60, 44), 3, border_radius=10)
        pygame.draw.rect(hi, (186, 186, 186, 255), (36, hh - 64, hw - 72, 14), border_radius=5)
        pygame.draw.rect(hi, (18, 18, 18, 255), (cx - 22, hh - 42, 44, 14), border_radius=4)
        pygame.draw.rect(hi, (226, 226, 226, 255), (cx - 14, hh - 38, 28, 6), border_radius=2)
        # Clawed orb cradle
        draw_aa_poly(hi, (164, 164, 164, 255), [(cx - 38, cy + 22), (cx - 22, cy + 8), (cx + 22, cy + 8), (cx + 38, cy + 22)])
        # Crystal ball + mystical eye/aura
        draw_aa_ring(hi, (236, 236, 236, 190), cx, cy - 20, 56, 4)
        draw_aa_circle(hi, (14, 14, 14, 255), cx, cy - 20, 50)
        draw_aa_circle(hi, (196, 196, 196, 255), cx, cy - 20, 44)
        draw_aa_circle(hi, (232, 232, 232, 240), cx - 6, cy - 24, 32)
        draw_aa_ellipse(hi, (36, 36, 36, 210), cx, cy - 18, 18, 9)
        draw_aa_circle(hi, (248, 248, 248, 255), cx, cy - 18, 6)
        draw_aa_circle(hi, (254, 254, 254, 245), cx - 16, cy - 36, 10)

    elif kind == "restock_machine":
        pygame.draw.rect(hi, (156, 156, 156, 255), (22, 18, hw - 44, hh - 32), border_radius=16)
        pygame.draw.rect(hi, (206, 206, 206, 255), (28, 22, hw - 56, 10), border_radius=4)
        for rx_c, ry_c in ((32, 28), (hw - 32, 28), (32, hh - 28), (hw - 32, hh - 28)):
            draw_aa_circle(hi, (32, 32, 32, 255), rx_c, ry_c, 4)
        pygame.draw.rect(hi, (28, 28, 28, 255), (36, 36, hw - 72, hh - 64), border_radius=12)
        draw_aa_ring(hi, (96, 96, 96, 255), cx, cy - 2, 34, 3)
        draw_aa_ring(hi, (244, 244, 244, 255), cx, cy - 2, 26, 7)
        draw_aa_circle(hi, (210, 210, 210, 255), cx, cy - 2, 8)
        draw_aa_poly(hi, (250, 250, 250, 255), [(cx + 14, cy - 36), (cx + 38, cy - 24), (cx + 22, cy - 8)])
        draw_aa_poly(hi, (250, 250, 250, 255), [(cx - 14, cy + 32), (cx - 38, cy + 20), (cx - 22, cy + 4)])

    elif kind == "crane_game":
        pygame.draw.rect(hi, (156, 156, 156, 255), (20, 16, hw - 40, hh - 28), border_radius=16)
        pygame.draw.rect(hi, (220, 220, 220, 255), (28, 20, hw - 56, 14), border_radius=5)
        # Glass cabinet interior
        pygame.draw.rect(hi, (18, 18, 18, 255), (30, 36, hw - 60, 76), border_radius=8)
        pygame.draw.rect(hi, (96, 96, 96, 180), (30, 36, hw - 60, 76), 3, border_radius=8)
        # Diagonal glass sheen
        pygame.draw.line(hi, (230, 230, 230, 90), (40, 44), (66, 96), 6)
        # Winch & 3-prong claw + orbs
        pygame.draw.rect(hi, (176, 176, 176, 255), (cx - 12, 36, 24, 10), border_radius=3)
        pygame.draw.line(hi, (232, 232, 232, 255), (cx, 44), (cx, 66), 4)
        pygame.draw.line(hi, (232, 232, 232, 255), (cx, 64), (cx - 18, 82), 4)
        pygame.draw.line(hi, (232, 232, 232, 255), (cx, 64), (cx + 18, 82), 4)
        draw_aa_circle(hi, (246, 246, 246, 255), cx, 92, 12)
        draw_aa_circle(hi, (186, 186, 186, 255), cx - 24, 96, 9)
        draw_aa_circle(hi, (160, 160, 160, 255), cx + 26, 98, 8)
        # Control panel + joystick + chute
        pygame.draw.rect(hi, (48, 48, 48, 255), (32, 118, hw - 64, 24), border_radius=6)
        pygame.draw.line(hi, (232, 232, 232, 255), (cx - 24, 128), (cx - 24, 114), 4)
        draw_aa_circle(hi, (248, 248, 248, 255), cx - 24, 112, 6)
        draw_aa_circle(hi, (220, 220, 220, 255), cx + 20, 126, 6)
        pygame.draw.rect(hi, (20, 20, 20, 255), (cx - 20, 148, 40, 22), border_radius=5)

    elif kind == "donation_box":
        pygame.draw.rect(hi, (132, 132, 132, 255), (22, 32, hw - 44, hh - 46), border_radius=14)
        pygame.draw.rect(hi, (206, 206, 206, 255), (26, 34, hw - 52, 26), border_radius=10)
        pygame.draw.line(hi, (246, 246, 246, 210), (32, 38), (hw - 32, 38), 4)
        # Beveled coin slot
        pygame.draw.rect(hi, (62, 62, 62, 255), (cx - 28, 42, 56, 14), border_radius=4)
        pygame.draw.rect(hi, (10, 10, 10, 255), (cx - 22, 46, 44, 7), border_radius=2)
        # Iron corner bands & embossed seal
        pygame.draw.rect(hi, (68, 68, 68, 255), (26, 64, 10, hh - 82), border_radius=3)
        pygame.draw.rect(hi, (68, 68, 68, 255), (hw - 36, 64, 10, hh - 82), border_radius=3)
        draw_aa_circle(hi, (24, 24, 24, 255), cx, cy + 20, 20)
        draw_aa_circle(hi, (242, 242, 242, 255), cx, cy + 20, 16)
        pygame.draw.line(hi, (20, 20, 20, 255), (cx, cy + 11), (cx, cy + 29), 5)
        draw_aa_circle(hi, (20, 20, 20, 255), cx, cy + 16, 4)

    elif kind == "computer_terminal":
        # Monochrome CRT workstation + twin tape deck + keyboard console
        pygame.draw.rect(hi, (68, 68, 68, 255), (18, hh - 76, hw - 36, 60), border_radius=12)
        pygame.draw.rect(hi, (132, 132, 132, 255), (18, hh - 76, hw - 36, 14), border_radius=6)
        pygame.draw.line(hi, (224, 224, 224, 190), (24, hh - 73), (hw - 24, hh - 73), 3)
        # Tape drive bay & reels
        pygame.draw.rect(hi, (22, 22, 22, 255), (30, hh - 40, hw - 60, 18), border_radius=5)
        draw_aa_ring(hi, (200, 200, 200, 255), 52, hh - 31, 6, 2)
        draw_aa_ring(hi, (200, 200, 200, 255), 82, hh - 31, 6, 2)
        pygame.draw.rect(hi, (236, 236, 236, 255), (hw - 56, hh - 35, 16, 8), border_radius=2)
        # Keyboard deck
        pygame.draw.rect(hi, (28, 28, 28, 255), (34, hh - 62, hw - 68, 16), border_radius=4)
        for kx in range(42, hw - 44, 12):
            pygame.draw.rect(hi, (192, 192, 192, 240), (kx, hh - 58, 7, 4), border_radius=1)
        # CRT Monitor chassis
        pygame.draw.rect(hi, (152, 152, 152, 255), (24, 14, hw - 48, 108), border_radius=16)
        pygame.draw.rect(hi, (224, 224, 224, 220), (30, 18, hw - 60, 8), border_radius=4)
        pygame.draw.rect(hi, (16, 16, 16, 255), (36, 28, hw - 72, 76), border_radius=10)
        pygame.draw.rect(hi, (78, 78, 78, 220), (36, 28, hw - 72, 76), 3, border_radius=10)
        # Subtle glass scanlines & phosphor sheen
        for sy in range(36, 98, 10):
            pygame.draw.line(hi, (42, 42, 42, 180), (42, sy), (hw - 42, sy), 2)
        pygame.draw.line(hi, (236, 236, 236, 90), (44, 34), (62, 56), 4)
        draw_aa_circle(hi, (246, 246, 246, 255), hw - 42, 112, 4)

    else:
        # Confessional gothic booth
        pygame.draw.rect(hi, (56, 56, 56, 255), (22, 14, hw - 44, hh - 24), border_radius=16)
        pygame.draw.rect(hi, (124, 124, 124, 255), (28, 20, hw - 56, hh - 36), 5, border_radius=12)
        pygame.draw.rect(hi, (176, 176, 176, 255), (26, 20, hw - 52, 10), border_radius=4)
        # Carved grille lattice window
        pygame.draw.rect(hi, (18, 18, 18, 255), (cx - 26, 38, 52, 42), border_radius=8)
        for gx in range(cx - 16, cx + 18, 10):
            pygame.draw.line(hi, (164, 164, 164, 210), (gx, 42), (gx, 76), 2)
        for gy in (48, 59, 70):
            pygame.draw.line(hi, (164, 164, 164, 210), (cx - 22, gy), (cx + 22, gy), 2)
        # Bright cross emblem & curtain drape
        pygame.draw.line(hi, (246, 246, 246, 255), (cx, 44), (cx, 74), 5)
        pygame.draw.line(hi, (246, 246, 246, 255), (cx - 12, 55), (cx + 12, 55), 5)
        pygame.draw.rect(hi, (18, 18, 18, 255), (cx - 22, 92, 44, 52), border_radius=6)
        pygame.draw.line(hi, (88, 88, 88, 200), (cx - 8, 96), (cx - 8, 140), 3)
        pygame.draw.line(hi, (88, 88, 88, 200), (cx + 8, 96), (cx + 8, 140), 3)


def _get_machine_sprite(kind):
    cached = _MACHINE_CACHE.get(kind)
    if cached is not None:
        return cached
    surf = render_4x_smooth(
        48,
        52,
        lambda hi, hw, hh: _draw_machine_hi(hi, hw, hh, kind),
        blur_radius=0.32,
    )
    _MACHINE_CACHE[kind] = surf
    return surf


class Obstacle:
    def __init__(self, x, y, kind="rock", size=48):
        self.kind = kind
        self.size = int(size)
        self.rect = pygame.Rect(int(x - size // 2), int(y - size // 2), int(size), int(size))
        self.alive = True
        if kind == "turret":
            self.hp = 8
        elif kind == "broken_wall":
            self.hp = 6
        elif kind == "barrier":
            self.hp = 5
        elif kind in ("poop", "urn", "crate"):
            self.hp = 3
        else:
            self.hp = 1
        self.max_hp = int(self.hp)
        self.fire_cd = random.uniform(70.0, 120.0) if kind == "turret" else 0.0
        self.aim_angle = 0.0
        self.fire_flash = 0.0
        self.blocks_movement = kind in ("rock", "tinted_rock", "pillar", "brazier", "urn", "poop", "pit", "barrier", "turret", "broken_wall", "crate")
        self.blocks_shots = kind in ("rock", "tinted_rock", "pillar", "urn", "poop", "barrier", "turret", "broken_wall", "crate")
        self.destructible = kind in ("rock", "tinted_rock", "urn", "poop", "barrier", "turret", "broken_wall", "crate")
        self.casts_shadow = kind in ("rock", "tinted_rock", "pillar", "brazier", "urn", "poop", "barrier", "turret", "broken_wall", "crate")
        self.age = (int(x) * 0.13 + int(y) * 0.07) % 6.28

    def damage(self, amount=1):
        if self.kind in ("poop", "urn", "barrier", "turret", "broken_wall", "crate"):
            self.hp -= amount
            if self.hp <= 0:
                self.alive = False
                return True
        return False

    def explode(self):
        if self.destructible:
            self.alive = False
            return True
        return False

    def draw(self, screen, theme, time_acc=0.0, light_sources=None):
        if not self.alive:
            return
        if self.casts_shadow:
            if self.kind == "pillar":
                sw, sh_h, sy_off = int(self.size * 0.94), 20, -4
            elif self.kind == "urn":
                sw, sh_h, sy_off = int(self.size * 0.64), 14, -3
            elif self.kind == "poop":
                sw, sh_h, sy_off = int(self.size * 0.78), 16, -4
            elif self.kind == "brazier":
                sw, sh_h, sy_off = int(self.size * 0.76), 16, -4
            else:
                sw, sh_h, sy_off = int(self.size * 0.82), 16, -5
            draw_dynamic_shadow(
                screen,
                self.rect.centerx,
                self.rect.bottom + sy_off,
                sw,
                sh_h,
                light_sources=light_sources,
                air_z=0.0,
                alpha=128,
            )
        lum_base = gray(theme.get("poop" if self.kind == "poop" else "rock", (82, 82, 82)))[0]
        lum_hi = gray(theme.get("rock_hi", (126, 126, 126)))[0]
        if self.kind == "tinted_rock":
            lum_base = min(220, lum_base + 24)
            lum_hi = min(245, lum_hi + 28)
        spr = _get_obstacle_sprite(self.kind, lum_base, lum_hi, self.size)
        screen.blit(spr, self.rect.topleft)
        if self.kind == "brazier":
            flick = 0.5 + 0.5 * math.sin(time_acc * 0.24 + self.age)
            step = int(clamp(round(flick * 5.0), 0, 5))
            fl_spr = _get_flame_sprite("brazier", step)
            screen.blit(fl_spr, (self.rect.centerx - fl_spr.get_width() // 2, self.rect.centery - 2 - fl_spr.get_height() // 2))
        elif self.kind == "turret":
            cx, cy = self.rect.center
            bx = cx + math.cos(self.aim_angle) * (self.size * 0.44)
            by = cy + math.sin(self.aim_angle) * (self.size * 0.44)
            pygame.draw.line(screen, (14, 14, 14), (cx, cy), (int(bx), int(by)), 8)
            pygame.draw.line(screen, (218, 218, 218), (cx, cy), (int(bx), int(by)), 4)
            eye_lum = 252 if self.fire_flash > 0 else int(175 + 55 * (0.5 + 0.5 * math.sin(time_acc * 0.16 + self.age)))
            draw_aa_circle(screen, (eye_lum, eye_lum, eye_lum), cx, cy, 5.0)
        if self.kind in ("barrier", "turret", "broken_wall", "crate", "urn") and self.hp < self.max_hp:
            cx_o, cy_o = self.rect.center
            dmg_ratio = 1.0 - max(0.0, self.hp / max(1, self.max_hp))
            # Crisp dynamic fracture lines on chipped destructible cover
            pygame.draw.line(screen, (14, 14, 14), (cx_o - 9, cy_o - 8), (cx_o + 2, cy_o + 3), 2)
            if dmg_ratio >= 0.45:
                pygame.draw.line(screen, (14, 14, 14), (cx_o + 2, cy_o + 3), (cx_o + 10, cy_o - 4), 2)
                pygame.draw.line(screen, (14, 14, 14), (cx_o + 2, cy_o + 3), (cx_o - 4, cy_o + 11), 2)
            bw = max(24, self.size - 8)
            bx = self.rect.centerx - bw // 2
            by = self.rect.top - 7
            pygame.draw.rect(screen, (16, 16, 16), (bx - 1, by - 1, bw + 2, 5))
            fw = max(1, int(bw * max(0.0, self.hp / max(1, self.max_hp))))
            pygame.draw.rect(screen, (228, 228, 228), (bx, by, fw, 3))


class Chest:
    """Интерактивный сундук (обычный, запертый под ключ или проклятый/рисковый)."""

    def __init__(self, x, y, kind="normal"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind if kind in ("normal", "locked", "cursed") else "normal"
        self.opened = False
        self.alive = True
        self.radius = 20.0
        self.age = (int(x) * 0.11 + int(y) * 0.05) % 6.28

    def interact(self, player, room):
        if self.opened or player is None:
            return (False, "")
        if self.kind == "locked":
            if player.keys <= 0 and not getattr(player, "free_locks", False):
                play_sound("hit")
                return (False, "need_key")
            if not getattr(player, "free_locks", False):
                player.keys -= 1
            self.opened = True
            play_sound("chest_open")
            if random.random() < 0.36:
                room.pedestals.append(ItemPedestal(self.x, self.y - 4, get_random_item()))
            else:
                for ox, pk in ((-20, "nickel"), (0, "soul_heart"), (20, random.choice(["bomb", "key", "battery"]))):
                    room.pickups.append(Pickup(self.x + ox, self.y + 18, pk))
            return (True, "locked")
        if self.kind == "cursed":
            if not player.take_damage(1, ignore_invuln=True):
                return (False, "")
            self.opened = True
            play_sound("chest_open")
            if random.random() < 0.45:
                room.pedestals.append(ItemPedestal(self.x, self.y - 4, get_random_item()))
            else:
                room.pickups.append(Pickup(self.x - 16, self.y + 18, "black_heart"))
                room.pickups.append(Pickup(self.x + 16, self.y + 18, "nickel"))
            return (True, "cursed")
        self.opened = True
        play_sound("chest_open")
        for i in range(random.randint(2, 3)):
            ox = (i - 1) * 18
            pk = random.choice(["coin", "coin", "half_heart", "key", "bomb"])
            room.pickups.append(Pickup(self.x + ox, self.y + 18, pk))
        return (True, "normal")

    def draw(self, screen, time_acc=0.0):
        x, y = int(self.x), int(self.y)
        sh = get_shadow_surf(42, 15, 110)
        screen.blit(sh, (x - sh.get_width() // 2, y + 8))
        base_l = 148 if self.kind == "locked" else (62 if self.kind == "cursed" else 108)
        trim_l = 248 if self.kind == "locked" else (210 if self.kind == "cursed" else 198)
        body = pygame.Rect(x - 18, y - 6, 36, 20)
        pygame.draw.rect(screen, (10, 10, 10), body.inflate(4, 4), border_radius=4)
        pygame.draw.rect(screen, (base_l, base_l, base_l), body, border_radius=3)
        pygame.draw.rect(screen, (trim_l, trim_l, trim_l), body, 2, border_radius=3)
        if not self.opened:
            lid = pygame.Rect(x - 19, y - 16, 38, 12)
            pygame.draw.rect(screen, (10, 10, 10), lid.inflate(4, 4), border_radius=4)
            pygame.draw.rect(screen, (min(230, base_l + 26), min(230, base_l + 26), min(230, base_l + 26)), lid, border_radius=3)
            pygame.draw.rect(screen, (trim_l, trim_l, trim_l), lid, 2, border_radius=3)
            # Lock clasp
            pygame.draw.rect(screen, (12, 12, 12), (x - 4, y - 8, 8, 9), border_radius=2)
            pygame.draw.rect(screen, (trim_l, trim_l, trim_l), (x - 3, y - 7, 6, 7), border_radius=1)
            if self.kind == "cursed":
                # Subtle corner spikes for risky chest readability
                for sx in (-16, 16):
                    draw_aa_poly(screen, (236, 236, 236), [(x + sx - 3, y - 16), (x + sx + 3, y - 16), (x + sx, y - 22)])
            glow_a = int(30 + 18 * math.sin(time_acc * 0.14 + self.age))
            gl = get_glow_surf(26, trim_l, glow_a)
            screen.blit(gl, (x - gl.get_width() // 2, y - 6 - gl.get_height() // 2))
        else:
            pygame.draw.rect(screen, (18, 18, 18), (x - 15, y - 4, 30, 8))
            lid_open = pygame.Rect(x - 18, y - 20, 36, 9)
            pygame.draw.rect(screen, (max(30, base_l - 24), max(30, base_l - 24), max(30, base_l - 24)), lid_open, border_radius=2)
            pygame.draw.rect(screen, (trim_l, trim_l, trim_l), lid_open, 1, border_radius=2)


class Remains:
    """Останки павших (скелеты/доспехи/обломки) — атмосфера и одноразовый обыск на [E]."""

    def __init__(self, x, y, variant="skeleton"):
        self.x = float(x)
        self.y = float(y)
        self.variant = variant
        self.looted = False
        self.alive = True
        self.radius = 18.0

    def interact(self, player, room):
        if self.looted or player is None:
            return (False, "")
        self.looted = True
        play_sound("enemy_bone")
        roll = random.random()
        if roll < 0.34:
            room.pickups.append(Pickup(self.x, self.y + 10, random.choice(["coin", "coin", "nickel"])))
            return (True, "coins")
        if roll < 0.58:
            room.pickups.append(Pickup(self.x, self.y + 10, random.choice(["key", "bomb"])))
            return (True, "supply")
        if roll < 0.80:
            room.pickups.append(Pickup(self.x, self.y + 10, "half_heart"))
            return (True, "heart")
        player.room_dmg_bonus = float(getattr(player, "room_dmg_bonus", 0.0)) + 0.65
        return (True, "whisper")

    def draw(self, screen):
        x, y = int(self.x), int(self.y)
        lum = 112 if self.looted else 208
        rib_l = 86 if self.looted else 172
        sh = get_shadow_surf(34, 12, 74)
        screen.blit(sh, (x - sh.get_width() // 2, y + 4))
        # Scattered cloak scrap + ribs + faceted skull silhouette
        draw_aa_poly(screen, (26, 26, 26), [(x - 16, y + 6), (x - 8, y - 6), (x + 14, y - 2), (x + 16, y + 9)])
        for rx in (-6, -1, 4):
            pygame.draw.line(screen, (rib_l, rib_l, rib_l), (x + rx, y - 2), (x + rx + 3, y + 6), 2)
        draw_aa_poly(screen, (14, 14, 14), [(x - 14, y - 3), (x - 9, y - 10), (x - 2, y - 8), (x - 3, y), (x - 11, y + 1)])
        draw_aa_poly(screen, (lum, lum, lum), [(x - 12, y - 3), (x - 8, y - 8), (x - 4, y - 7), (x - 5, y - 1), (x - 10, y)])
        if not self.looted:
            # Subtle glint on searchable remains
            pygame.draw.line(screen, (250, 250, 250), (x + 8, y - 5), (x + 12, y - 5), 1)
            pygame.draw.line(screen, (250, 250, 250), (x + 10, y - 7), (x + 10, y - 3), 1)


class RestBench:
    """Каменная лавка / точка отдыха: лечение после боя или рискованный прилив сил в бою."""

    def __init__(self, x, y, variant="stone"):
        self.x = float(x)
        self.y = float(y)
        self.variant = variant
        self.used = False
        self.alive = True
        self.radius = 24.0
        self.age = (int(x) * 0.07) % 6.28

    def interact(self, player, room):
        if self.used or player is None:
            return (False, "")
        self.used = True
        play_sound("bench_rest")
        player.recoil_bloom = 0.0
        in_combat = bool(room is not None and any(getattr(e, "alive", False) for e in getattr(room, "enemies", ())))
        if in_combat:
            player.room_dmg_bonus = float(getattr(player, "room_dmg_bonus", 0.0)) + 1.25
            player.invuln_timer = max(float(getattr(player, "invuln_timer", 0.0)), 45.0)
            return (True, "combat_surge")
        if player.max_hp > 0 and player.hp < player.max_hp:
            player.hp = min(player.max_hp, player.hp + 2)
            return (True, "heal")
        player.soul_hp += 1
        return (True, "soul")

    def draw(self, screen, time_acc=0.0):
        x, y = int(self.x), int(self.y)
        sh = get_shadow_surf(58, 16, 108)
        screen.blit(sh, (x - sh.get_width() // 2, y + 9))
        # Carved stone bench legs & top slab
        for lx in (-20, 14):
            pygame.draw.rect(screen, (14, 14, 14), (x + lx - 1, y - 2, 10, 14), border_radius=2)
            pygame.draw.rect(screen, (92, 92, 92), (x + lx, y - 1, 8, 12), border_radius=1)
        slab = pygame.Rect(x - 27, y - 9, 54, 10)
        pygame.draw.rect(screen, (12, 12, 12), slab.inflate(4, 4), border_radius=3)
        pygame.draw.rect(screen, (132, 132, 132), slab, border_radius=2)
        pygame.draw.line(screen, (218, 218, 218), (slab.left + 2, slab.top + 1), (slab.right - 2, slab.top + 1), 2)
        # Small resting lantern post on the side
        px, py = x + 24, y - 22
        pygame.draw.line(screen, (24, 24, 24), (px, y - 6), (px, py), 3)
        if not self.used:
            flick = int(38 + 20 * math.sin(time_acc * 0.18 + self.age))
            gl = get_glow_surf(30, 246, flick)
            screen.blit(gl, (px - gl.get_width() // 2, py - gl.get_height() // 2))
            draw_aa_circle(screen, (252, 252, 252), px, py, 3.2)
        else:
            draw_aa_circle(screen, (88, 88, 88), px, py, 2.5)


NPC_KEYS = [
    "pale_wanderer",
    "silent_shadow",
    "ancient_oracle",
    "lore_monolith",
    "coin_beggar",
    "devil_beggar",
    "key_master",
    "bomb_bum",
    "rotten_beggar",
    "battery_bum",
    "relic_beggar",
    "blood_bank_keeper",
    "shopkeeper",
    "slot_machine",
    "blood_donation",
    "fortune_teller",
    "restock_machine",
    "crane_game",
    "donation_box",
    "confessional",
    "computer_terminal",
]


def draw_computer_screen_fx(screen, x, y, scale=1.0, age=0.0, playing=True, track_idx=0):
    s = float(scale)
    sx0 = int(round(x - 12 * s))
    sy0 = int(round(y - 16 * s))
    sw = max(8, int(round(24 * s)))
    sh = max(6, int(round(13 * s)))
    if playing:
        gl = get_glow_surf(max(12, int(round(34 * s))), 242, 62)
        screen.blit(gl, (int(round(x - gl.get_width() * 0.5)), int(round(y - 10 * s - gl.get_height() * 0.5))))
        bars = 5
        bw = max(2, int(round(3 * s)))
        gap = max(3, int(round(4.6 * s)))
        bx_start = int(round(x - ((bars - 1) * gap) * 0.5))
        base_y = sy0 + sh - 1
        for bi in range(bars):
            phase = age * (1.8 + 0.35 * (track_idx % 3)) + bi * 1.15 + track_idx * 0.9
            val = 0.28 + 0.72 * (0.5 + 0.5 * math.sin(phase))
            bh = max(2, int(round((sh - 2) * val)))
            bx = bx_start + bi * gap - bw // 2
            lum = 212 + (bi % 2) * 34
            pygame.draw.rect(screen, (lum, lum, lum), (bx, base_y - bh, bw, bh), border_radius=1)
    else:
        if int(age * 1.8) % 2 == 0:
            pygame.draw.rect(screen, (148, 148, 148), (sx0 + 3, sy0 + 4, max(3, int(4 * s)), max(2, int(2 * s))))


def draw_npc_visual(screen, key, x, y, scale=1.0, age=0.0, activated=False, near_player=False):
    s = float(scale)
    draw_humanoid_npc(screen, key, x, y, scale=s, age=age, activated=activated, near_player=near_player)
    if key == "computer_terminal" and activated:
        draw_computer_screen_fx(screen, x, y, scale=s, age=age, playing=True, track_idx=0)


class LoreMonolith:
    def __init__(self, x, y, title=None, text=None, title_en=None, text_en=None):
        self.x = float(x)
        self.y = float(y)
        self.radius = 24.0
        self.alive = True
        self.activated = False
        self.age = random.uniform(0.0, 6.28)
        chosen = random.choice(LORE_INSCRIPTIONS)
        self.title = title or chosen[0]
        self.text = text or chosen[1]
        self.title_en = title_en or chosen[2]
        self.text_en = text_en or chosen[3]

    def update(self, dt=1.0):
        self.age += 0.065 * dt

    def interact(self, player):
        if not self.alive:
            return None
        first = not self.activated
        self.activated = True
        player.lantern_fuel = min(1.35, getattr(player, "lantern_fuel", 1.0) + (0.50 if first else 0.12))
        if first:
            if hasattr(player, "add_charge"):
                player.add_charge(1)
            else:
                player.active_charge = min(player.max_charge, player.active_charge + 1)
            if GAME_SETTINGS.get("language", "ru") == "en":
                return (self.title_en, self.text_en)
            return (self.title, self.text)
        return None

    def get_light_source(self):
        if not self.alive:
            return None
        rad = 120 if self.activated else 96
        return (self.x, self.y - 8, rad, 175 if self.activated else 135)

    def draw(self, screen):
        if not self.alive:
            return
        sh = get_shadow_surf(48, 18, 134)
        screen.blit(sh, (int(round(self.x - sh.get_width() * 0.5)), int(round(self.y + 18 - sh.get_height() * 0.5))))
        # Etched floor altar ring + floating orbital rune shards
        ring_lum = 210 if self.activated else 118
        draw_aa_ring(screen, (ring_lum, ring_lum, ring_lum), int(round(self.x)), int(round(self.y + 14)), 24, 1)
        draw_npc_visual(screen, "lore_monolith", self.x, self.y, scale=1.0, age=self.age, activated=self.activated)
        shard_cnt = 4 if self.activated else 2
        for si in range(shard_cnt):
            ang = self.age * (0.95 if self.activated else 0.55) + si * (2.0 * math.pi / shard_cnt)
            sx = self.x + math.cos(ang) * 20.0
            sy = (self.y - 10.0) + math.sin(ang) * 8.0 + math.sin(self.age * 1.8 + si) * 2.5
            s_lum = 248 if self.activated else 188
            draw_aa_poly(screen, (s_lum, s_lum, s_lum), [(sx, sy - 3.5), (sx + 2.6, sy), (sx, sy + 3.5), (sx - 2.6, sy)])


class MysticalNPC:
    def __init__(self, x, y, kind="pale_wanderer"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.radius = 22.0
        self.alive = True
        self.used = False
        self.talked = False
        self.age = random.uniform(0.0, 6.28)
        self.cooldown = 0.0

    def update(self, dt=1.0):
        self.age += 0.075 * dt
        if self.cooldown > 0:
            self.cooldown = max(0.0, self.cooldown - dt)

    def get_light_source(self):
        if not self.alive:
            return None
        return (self.x, self.y - 8, 108, 150)

    def get_greeting(self):
        en = GAME_SETTINGS.get("language", "ru") == "en"
        if self.kind == "pale_wanderer":
            if en:
                return ("PALE WANDERER", "«Few still carry a lantern this deep. Speak again to take my flame.»")
            return ("БЛЕДНЫЙ СТРАННИК", "«Немногие доходят сюда со светом. Поговори ещё раз — поделюсь пламенем.»")
        if self.kind == "silent_shadow":
            if en:
                return ("SILENT SHADOW", "«Two coins or a drop of warmth... Touch again to strike our pact.»")
            return ("МОЛЧАЛИВАЯ ТЕНЬ", "«Две монеты или капля тепла... Подойди снова, чтобы заключить сделку.»")
        if en:
            return ("ANCIENT ORACLE", "«The stone remembers every step. Speak again and I will unveil the floor.»")
        return ("ДРЕВНИЙ ОРАКУЛ", "«Камень помнит каждый шаг. Поговори снова — открою тайные пути.»")

    def interact(self, player, room):
        if not self.alive or self.used or self.cooldown > 0:
            return None
        if not self.talked:
            self.talked = True
            self.cooldown = 28.0
            return self.get_greeting()
        self.cooldown = 36.0
        en = GAME_SETTINGS.get("language", "ru") == "en"
        if self.kind == "pale_wanderer":
            self.used = True
            player.lantern_fuel = min(1.4, getattr(player, "lantern_fuel", 1.0) + 0.6)
            room.pickups.append(Pickup(self.x, self.y + 34, "soul_heart"))
            if en:
                return ("PALE WANDERER", "May his lantern brighten your path. (+Soul Heart & Fuel)")
            return ("БЛЕДНЫЙ СТРАННИК", "Пусть его фонарь осветит вам шаг. (+Душа и Пламя)")
        if self.kind == "silent_shadow":
            if player.coins < 2 and player.hp <= 2:
                return (
                    ("SILENT SHADOW", "«You have nothing left to offer...»")
                    if en
                    else ("МОЛЧАЛИВАЯ ТЕНЬ", "«Тебе нечего предложить в обмен...»")
                )
            if player.coins >= 2:
                player.coins -= 2
            else:
                player.take_damage(1, ignore_invuln=True)
            self.used = True
            player.damage += 0.85
            player.black_hp += 2
            if en:
                return ("SILENT SHADOW", "Silence tempered your edge. (+0.85 DMG & Black Heart)")
            return ("МОЛЧАЛИВАЯ ТЕНЬ", "Тишина укрепила клинок. (+0.85 Урон и Чёрное сердце)")
        self.used = True
        player.compass_reveal = True
        it = get_random_item(player.collected_ids, "passive")
        room.pedestals.append(ItemPedestal(self.x, self.y + 42, it))
        if en:
            return ("ANCIENT ORACLE", "Hidden paths stand revealed before your sight.")
        return ("ДРЕВНИЙ ОРАКУЛ", "Тайные пути открыты взору.")

    def explode(self, room):
        if not self.alive:
            return
        self.alive = False
        room.pickups.append(Pickup(self.x, self.y, "soul_heart" if self.kind != "silent_shadow" else "black_heart"))

    def draw(self, screen):
        if not self.alive:
            return
        sh = get_shadow_surf(38, 14, 114)
        screen.blit(sh, (int(round(self.x - sh.get_width() * 0.5)), int(round(self.y + 16 - sh.get_height() * 0.5))))
        draw_npc_visual(screen, self.kind, self.x, self.y, scale=1.0, age=self.age, activated=self.used)
        # Subtle floating dialogue indicator above NPC until gift is claimed
        if not self.used:
            by = int(self.y - 31 + math.sin(self.age * 2.2) * 2.0)
            bx = int(self.x)
            pygame.draw.rect(screen, (18, 18, 18), (bx - 10, by - 7, 20, 12), border_radius=4)
            pygame.draw.rect(screen, (236, 236, 236) if self.talked else (178, 178, 178), (bx - 10, by - 7, 20, 12), 1, border_radius=4)
            pygame.draw.polygon(screen, (18, 18, 18), [(bx - 2, by + 5), (bx + 2, by + 5), (bx, by + 8)])
            if self.talked:
                draw_aa_circle(screen, (250, 250, 250), bx, by - 1, 2.0)
            else:
                for dx in (-4, 0, 4):
                    draw_aa_circle(screen, (224, 224, 224), bx + dx, by - 1, 1.1)


class Beggar:
    def __init__(self, x, y, kind="coin_beggar"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.radius = 20.0
        self.alive = True
        self.uses = 0
        self.max_uses = random.randint(3, 6)
        self.age = random.uniform(0.0, 6.28)
        self.paid_out = False

    def update(self, dt=1.0):
        self.age += 0.08 * dt

    def interact(self, player, room):
        if not self.alive or self.paid_out:
            return None
        if self.kind in ("coin_beggar", "rotten_beggar"):
            if player.coins < 1:
                return None
            player.coins -= 1
        elif self.kind == "key_master":
            if player.keys < 1:
                return None
            player.keys -= 1
        elif self.kind == "bomb_bum":
            if player.bombs < 1:
                return None
            player.bombs -= 1
        elif self.kind in ("devil_beggar", "blood_bank_keeper"):
            if player.hp + player.soul_hp + player.black_hp <= 1:
                return None
            player.take_damage(1, ignore_invuln=True)
        elif self.kind == "battery_bum":
            if player.coins < 2:
                return None
            player.coins -= 2
            if hasattr(player, "recharge_active"):
                player.recharge_active(True)
            else:
                player.active_charge = player.max_charge
        elif self.kind == "relic_beggar":
            if player.coins < 2:
                return None
            player.coins -= 2
        else:
            if player.coins < 1:
                return None
            player.coins -= 1

        self.uses += 1
        payout_chance = 0.36 if self.kind == "relic_beggar" else 0.28
        if self.uses >= self.max_uses or random.random() < payout_chance:
            self.paid_out = True
            self.alive = False
            itype = "active" if self.kind == "battery_bum" and random.random() < 0.5 else "passive"
            it = get_random_item(player.collected_ids, itype)
            room.pedestals.append(ItemPedestal(self.x, self.y, it))
            return tr_item_name(it)

        if self.kind == "rotten_beggar":
            for i in range(2):
                if len(player.allies) < 12:
                    player.allies.append(BlueFly(self.x + (i - 0.5) * 18, self.y + 20, player.get_effective_damage() * 1.4))
            if random.random() < 0.45:
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 26, "heart"))
            return "blue_flies"
        if self.kind == "blood_bank_keeper":
            for _ in range(random.randint(1, 2)):
                room.pickups.append(Pickup(self.x + random.uniform(-22, 22), self.y + 26, "coin"))
            return "coin"
        drop = random.choice(["heart", "soul_heart", "bomb", "key", "coin"])
        room.pickups.append(Pickup(self.x + random.uniform(-24, 24), self.y + 26, drop))
        return drop

    def explode(self, room):
        if not self.alive:
            return
        self.alive = False
        for _ in range(2):
            room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 18, random.choice(["coin", "soul_heart", "key"])))

    def draw(self, screen):
        if not self.alive:
            return
        sh = get_shadow_surf(36, 14, 110)
        screen.blit(sh, (int(self.x - sh.get_width() // 2), int(self.y + 14)))
        draw_npc_visual(screen, self.kind, self.x, self.y, scale=1.0, age=self.age)


class Shopkeeper:
    def __init__(self, x, y, variant="keeper_classic"):
        self.x = float(x)
        self.y = float(y)
        self.variant = variant
        self.alive = True
        self.age = 0.0

    def update(self, dt=1.0):
        self.age += 0.065 * dt

    def explode(self, room):
        if not self.alive:
            return
        self.alive = False
        if random.random() < 0.55:
            for _ in range(2):
                room.pickups.append(Pickup(self.x + random.uniform(-22, 22), self.y + 14, random.choice(["coin", "nickel"])))
        else:
            room.enemies.append(create_enemy("spider", self.x - 16, self.y + 10, room.floor_level, room.floor_modifier))
            room.enemies.append(create_enemy("spider", self.x + 16, self.y + 10, room.floor_level, room.floor_modifier))

    def draw(self, screen):
        if not self.alive:
            return
        sh = get_shadow_surf(44, 16, 122)
        screen.blit(sh, (int(self.x - sh.get_width() // 2), int(self.y + 16)))
        draw_npc_visual(screen, self.variant, self.x, self.y, scale=1.0, age=self.age)


class Machine:
    def __init__(self, x, y, kind="slot_machine", track_idx=None, playing=None):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.radius = 22.0
        self.alive = True
        self.uses = 0
        self.cooldown = 0.0
        self.age = random.uniform(0.0, 6.28)
        self.track_idx = int(track_idx) % 8 if track_idx is not None else random.randint(0, 7)
        self.playing = bool(playing) if playing is not None else (kind == "computer_terminal")

    def update(self, dt=1.0):
        self.age += 0.08 * dt
        if self.cooldown > 0:
            self.cooldown = max(0.0, self.cooldown - dt)

    def cycle_track(self):
        if self.kind != "computer_terminal" or not self.alive:
            return False
        if not self.playing:
            self.playing = True
            self.track_idx = 0
        elif self.track_idx < 7:
            self.track_idx += 1
        else:
            self.playing = False
        self.uses += 1
        self.cooldown = 20.0
        return True

    def get_light_source(self):
        if self.alive and self.kind == "computer_terminal" and self.playing:
            return (self.x, self.y - 6.0, 155.0, 0.72)
        return None

    def interact(self, player, room):
        if not self.alive or self.cooldown > 0:
            return False
        if self.kind == "computer_terminal":
            if not self.playing:
                self.playing = True
                self.cooldown = 36.0
                self.uses += 1
                from sound import play_sound

                play_sound("computer_beep")
                return True
            return False
        self.cooldown = 20.0
        if self.kind == "blood_donation":
            if player.hp + player.soul_hp + player.black_hp <= 1:
                return False
            player.take_damage(1, ignore_invuln=True)
            for _ in range(random.randint(1, 3)):
                room.pickups.append(Pickup(self.x + random.uniform(-24, 24), self.y + 30, "coin"))
        elif self.kind == "restock_machine":
            if player.coins < 3:
                return False
            player.coins -= 3
            for ped in room.pedestals:
                if ped.alive:
                    ped.item = get_random_item(player.collected_ids)
        elif self.kind == "crane_game":
            if player.coins < 3:
                return False
            player.coins -= 3
            if random.random() < 0.35:
                it = get_random_item(player.collected_ids, "passive")
                room.pedestals.append(ItemPedestal(self.x, self.y + 32, it))
                self.alive = False
            else:
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 30, random.choice(["soul_heart", "key", "bomb"])))
        elif self.kind == "fortune_teller":
            if player.coins < 1:
                return False
            player.coins -= 1
            player.compass_reveal = True
            if random.random() < 0.5:
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 30, random.choice(["soul_heart", "card", "coin"])))
        elif self.kind == "donation_box":
            if player.coins < 1:
                return False
            player.coins -= 1
            player.luck += 0.25
            if random.random() < 0.35:
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 30, "soul_heart"))
        elif self.kind == "confessional":
            if player.coins < 1:
                return False
            player.coins -= 1
            if player.hp < player.max_hp:
                player.heal_red(1)
            elif random.random() < 0.4:
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 30, "soul_heart"))
            if hasattr(player, "add_charge"):
                player.add_charge(1)
        else:
            if player.coins < 1:
                return False
            player.coins -= 1
            roll = random.random()
            if roll < 0.40:
                drop = random.choice(["coin", "heart", "soul_heart", "bomb", "key", "battery"])
                room.pickups.append(Pickup(self.x + random.uniform(-20, 20), self.y + 30, drop))
            elif roll < 0.48:
                it = get_random_item(player.collected_ids, "passive")
                room.pedestals.append(ItemPedestal(self.x, self.y + 32, it))
        self.uses += 1
        return True

    def explode(self, player, room):
        if not self.alive:
            return False
        if self.kind == "restock_machine":
            for ped in room.pedestals:
                if ped.alive:
                    ped.item = get_random_item(player.collected_ids)
        self.alive = False
        for _ in range(random.randint(2, 4)):
            room.pickups.append(Pickup(self.x + random.uniform(-24, 24), self.y + random.uniform(-10, 24), random.choice(["coin", "coin", "heart", "bomb"])))
        return True

    def draw(self, screen):
        if not self.alive:
            return
        sh_outer = get_shadow_surf(58, 22, 96)
        sh_core = get_shadow_surf(44, 14, 162)
        screen.blit(sh_outer, (int(self.x - sh_outer.get_width() // 2), int(self.y + 16)))
        screen.blit(sh_core, (int(self.x - sh_core.get_width() // 2), int(self.y + 19)))
        draw_npc_visual(screen, self.kind, self.x, self.y, scale=1.0, age=self.age, activated=False)
        if self.kind == "computer_terminal":
            draw_computer_screen_fx(screen, self.x, self.y, scale=1.0, age=self.age, playing=self.playing, track_idx=self.track_idx)


class SacrificeSpike:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.radius = 24.0
        self.hits = 0
        self.cooldown = 0.0

    def update(self, dt=1.0):
        if self.cooldown > 0:
            self.cooldown = max(0.0, self.cooldown - dt)

    def trigger(self, player, room):
        if self.cooldown > 0:
            return None
        self.cooldown = 36.0
        self.hits += 1
        h = self.hits
        if h in (1, 2):
            if random.random() < 0.5:
                room.pickups.append(Pickup(self.x + 42, self.y, "coin"))
        elif h in (3, 4):
            room.pickups.append(Pickup(self.x - 42, self.y, "soul_heart"))
        elif h == 5:
            for i in range(3):
                room.pickups.append(Pickup(self.x + (i - 1) * 28, self.y + 42, "coin"))
        elif h == 6:
            room.pickups.append(Pickup(self.x, self.y + 44, "soul_heart"))
        elif h == 7:
            it = get_random_item(player.collected_ids, "passive")
            room.pedestals.append(ItemPedestal(self.x, self.y - 54, it))
        elif h == 8:
            for i in range(4):
                room.pickups.append(Pickup(self.x + (i - 1.5) * 24, self.y + 42, "bomb" if i % 2 == 0 else "key"))
        elif h == 9:
            return "uriel"
        elif h == 10:
            for i in range(5):
                room.pickups.append(Pickup(self.x + (i - 2) * 22, self.y + 42, "soul_heart" if i == 0 else "coin"))
        elif h == 11:
            return "gabriel"
        else:
            room.pickups.append(Pickup(self.x, self.y + 44, "soul_heart"))
        return None

    def draw(self, screen):
        cached = _SACRIFICE_CACHE.get(1)
        if cached is None:
            gl = get_glow_surf(42, 224, 54)
            sz = max(96, gl.get_width())
            surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
            cx = cy = sz // 2
            surf.blit(gl, (cx - gl.get_width() // 2, cy - gl.get_height() // 2))
            # Carved octagonal Oath & Sacrifice Altar dais with drainage rune channels
            oct_out = [(cx + math.cos(math.pi / 8 + i * math.pi / 4) * 38, cy + math.sin(math.pi / 8 + i * math.pi / 4) * 34) for i in range(8)]
            oct_in = [(cx + math.cos(math.pi / 8 + i * math.pi / 4) * 31, cy + math.sin(math.pi / 8 + i * math.pi / 4) * 28) for i in range(8)]
            draw_aa_poly(surf, (18, 18, 18, 245), oct_out)
            draw_aa_poly(surf, (62, 62, 62, 245), oct_in)
            pygame.draw.aalines(surf, (168, 168, 168, 255), True, oct_in)
            for k in range(8):
                a = k * (math.pi / 4.0)
                pygame.draw.line(surf, (24, 24, 24, 235), (int(cx + math.cos(a) * 16), int(cy + math.sin(a) * 16)), (int(cx + math.cos(a) * 31), int(cy + math.sin(a) * 28)), 2)
            draw_aa_ring(surf, (206, 206, 206, 255), cx, cy, 26, 2)
            spr = _get_obstacle_sprite("spike", 48, 220, 48)
            surf.blit(spr, (cx - 24, cy - 24))
            cached = _finalize_alpha_surf(surf)
            _SACRIFICE_CACHE[1] = cached
        screen.blit(cached, (int(self.x - cached.get_width() // 2), int(self.y - cached.get_height() // 2)))


class DiceFloor:
    def __init__(self, x, y, pips=None):
        self.x = float(x)
        self.y = float(y)
        self.pips = pips if pips is not None else random.randint(1, 6)
        self.used = False
        self.radius = 44.0

    def draw(self, screen):
        key = (int(self.pips), bool(self.used))
        cached = _DICE_CACHE.get(key)
        if cached is None:
            surf = pygame.Surface((92, 92), pygame.SRCALPHA)
            rect = pygame.Rect(4, 4, 84, 84)
            col = (64, 64, 64, 255) if self.used else (224, 224, 224, 255)
            pygame.draw.rect(surf, (18, 18, 18, 255), rect.inflate(6, 6), border_radius=12)
            pygame.draw.rect(surf, col, rect, border_radius=10)
            pygame.draw.rect(surf, (36, 36, 36, 255), rect, 2, border_radius=10)
            dot_col = (128, 128, 128, 255) if self.used else (18, 18, 18, 255)
            offsets = {
                1: [(0, 0)],
                2: [(-18, -18), (18, 18)],
                3: [(-18, -18), (0, 0), (18, 18)],
                4: [(-18, -18), (18, -18), (-18, 18), (18, 18)],
                5: [(-18, -18), (18, -18), (0, 0), (-18, 18), (18, 18)],
                6: [(-18, -20), (18, -20), (-18, 0), (18, 0), (-18, 20), (18, 20)],
            }[self.pips]
            for ox, oy in offsets:
                draw_aa_circle(surf, dot_col, 46 + ox, 46 + oy, 6)
            cached = _finalize_alpha_surf(surf)
            _DICE_CACHE[key] = cached
        screen.blit(cached, (int(self.x - 46), int(self.y - 46)))


class Door:
    def __init__(self, direction, target_coord, target_type="normal", locked=False, secret=False):
        self.direction = direction
        self.target_coord = target_coord
        self.target_type = target_type
        self.locked = bool(locked)
        self.secret = bool(secret)
        self.opened = False
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        if direction == "N":
            self.rect = pygame.Rect(cx - DOOR_WIDTH // 2, PLAYABLE_TOP - DOOR_THICKNESS, DOOR_WIDTH, DOOR_THICKNESS + 10)
        elif direction == "S":
            self.rect = pygame.Rect(cx - DOOR_WIDTH // 2, PLAYABLE_BOTTOM - 10, DOOR_WIDTH, DOOR_THICKNESS + 10)
        elif direction == "W":
            self.rect = pygame.Rect(PLAYABLE_LEFT - DOOR_THICKNESS, cy - DOOR_WIDTH // 2, DOOR_THICKNESS + 10, DOOR_WIDTH)
        else:
            self.rect = pygame.Rect(PLAYABLE_RIGHT - 10, cy - DOOR_WIDTH // 2, DOOR_THICKNESS + 10, DOOR_WIDTH)

    def draw(self, screen, open_flag, force_curse_spikes=False):
        if self.secret and not self.opened:
            return
        is_open = bool(open_flag and not self.locked)
        is_curse_spikes = (self.target_type == "curse") or bool(force_curse_spikes)
        key = (self.direction, self.target_type, is_open, bool(self.locked), is_curse_spikes, self.rect.w, self.rect.h)
        cached = _DOOR_CACHE.get(key)
        if cached is None:
            _prune_cache(_DOOR_CACHE, 128)
            pad = 14
            surf = pygame.Surface((self.rect.w + pad * 2, self.rect.h + pad * 2), pygame.SRCALPHA)
            local_rect = pygame.Rect(pad, pad, self.rect.w, self.rect.h)
            frame_lum = 228 if (self.target_type in ("boss", "devil", "curse") or is_curse_spikes) else (216 if self.target_type in ("treasure", "shop", "library") else 148)
            inner_lum = 5 if is_open else 40
            pygame.draw.rect(surf, (10, 10, 10, 255), local_rect.inflate(12, 12), border_radius=8)
            pygame.draw.rect(surf, (frame_lum, frame_lum, frame_lum, 255), local_rect, border_radius=5)
            inner = local_rect.inflate(-10, -10)
            pygame.draw.rect(surf, (inner_lum, inner_lum, inner_lum, 255), inner, border_radius=3)
            if is_open:
                pygame.draw.rect(surf, (210, 210, 210, 255), inner, 1, border_radius=3)
            else:
                pygame.draw.line(surf, (158, 158, 158, 255), (inner.left, inner.top), (inner.right, inner.bottom), 2)
                pygame.draw.line(surf, (158, 158, 158, 255), (inner.right, inner.top), (inner.left, inner.bottom), 2)

            rcx, rcy = local_rect.centerx, local_rect.centery
            if self.target_type == "devil":
                draw_aa_poly(surf, (236, 236, 236, 255), [(rcx - 16, local_rect.top), (rcx - 24, local_rect.top - 12), (rcx - 6, local_rect.top - 2)])
                draw_aa_poly(surf, (236, 236, 236, 255), [(rcx + 16, local_rect.top), (rcx + 24, local_rect.top - 12), (rcx + 6, local_rect.top - 2)])
            elif self.target_type == "boss":
                draw_aa_circle(surf, (242, 242, 242, 255), rcx, rcy, 6)
                draw_aa_circle(surf, (16, 16, 16, 255), rcx - 2, rcy - 1, 1.5)
                draw_aa_circle(surf, (16, 16, 16, 255), rcx + 2, rcy - 1, 1.5)
            elif self.target_type == "shop":
                draw_aa_circle(surf, (240, 240, 240, 255), rcx, rcy, 5.5)
                pygame.draw.line(surf, (20, 20, 20, 255), (rcx, rcy - 3), (rcx, rcy + 3), 2)
            elif self.target_type == "treasure":
                draw_aa_poly(surf, (248, 248, 248, 255), [(rcx, rcy - 6), (rcx + 6, rcy), (rcx, rcy + 6), (rcx - 6, rcy)])
            if is_curse_spikes:
                for off in (-18, -6, 6, 18):
                    if self.direction in ("N", "S"):
                        draw_aa_poly(surf, (232, 232, 232, 255), [(rcx + off - 4, rcy + 5), (rcx + off + 4, rcy + 5), (rcx + off, rcy - 7)])
                        draw_aa_poly(surf, (232, 232, 232, 255), [(rcx + off - 4, rcy - 5), (rcx + off + 4, rcy - 5), (rcx + off, rcy + 7)])
                    else:
                        draw_aa_poly(surf, (232, 232, 232, 255), [(rcx - 5, rcy + off - 4), (rcx - 5, rcy + off + 4), (rcx + 7, rcy + off)])
                        draw_aa_poly(surf, (232, 232, 232, 255), [(rcx + 5, rcy + off - 4), (rcx + 5, rcy + off + 4), (rcx - 7, rcy + off)])
            if self.locked:
                draw_aa_circle(surf, (244, 244, 244, 255), inner.centerx, inner.centery, 6)
                draw_aa_circle(surf, (16, 16, 16, 255), inner.centerx, inner.centery, 2.5)
            cached = _finalize_alpha_surf(surf)
            _DOOR_CACHE[key] = cached
        screen.blit(cached, (self.rect.x - 14, self.rect.y - 14))


class Room:
    def __init__(self, coord, room_type="normal", floor_level=1, layout_key=None, game_mode="classic", floor_modifier=None, seed=None, build_contents=True, used_npcs=None):
        self.coord = coord
        self.room_type = room_type
        self.floor_level = int(floor_level)
        self.game_mode = game_mode
        self.floor_modifier = floor_modifier
        self._floor_used_npcs = used_npcs if isinstance(used_npcs, set) else set()
        self.doors = {}
        self.obstacles = []
        self.enemies = []
        self.bosses = []
        self.pickups = []
        self.pedestals = []
        self.beggars = []
        self.shopkeepers = []
        self.machines = []
        self.monoliths = []
        self.mystical_npcs = []
        self.chests = []
        self.remains = []
        self.benches = []
        self.floor_hazards = []
        self.combat_totems = []
        self.pending_shards = []
        self.sacrifice_spike = None
        self.dice_floor = None
        self.trapdoor_rect = None
        self.victory_portal_rect = None
        self.devil_door = None
        self.visited = False
        self.cleared = room_type in ("start", "treasure", "shop", "arcade", "sacrifice", "library", "dice", "secret", "devil")
        self.combat_theme = None
        self.theme = get_floor_theme(floor_level)
        if floor_modifier is not None:
            self.theme["ambient"] = clamp(self.theme["ambient"] * floor_modifier.get("ambient_mult", 1.0), 0.16, 0.45)
        self.scheme = ROOM_COLOR_SCHEMES.get(room_type, ROOM_COLOR_SCHEMES["normal"])
        self.rng = random.Random(seed) if seed is not None else random.Random()
        self.layout_key = layout_key or self.rng.choice(list(LAYOUT_TEMPLATES.keys()) + ["procedural"] * 4)
        self.torch_positions = [
            (PLAYABLE_LEFT + 28, PLAYABLE_TOP + 26),
            (PLAYABLE_RIGHT - 28, PLAYABLE_TOP + 26),
            (PLAYABLE_LEFT + 28, PLAYABLE_BOTTOM - 26),
            (PLAYABLE_RIGHT - 28, PLAYABLE_BOTTOM - 26),
        ]
        self.dust_motes = [
            {
                "x": self.rng.uniform(PLAYABLE_LEFT + 30, PLAYABLE_RIGHT - 30),
                "y": self.rng.uniform(PLAYABLE_TOP + 30, PLAYABLE_BOTTOM - 30),
                "vx": self.rng.uniform(-0.18, 0.18),
                "vy": self.rng.uniform(-0.22, -0.05),
                "r": self.rng.choice([1, 2]),
                "lum": self.rng.randint(176, 236),
                "alpha": self.rng.randint(36, 108),
            }
            for _ in range(22)
        ]
        self._baked_bg = None
        if build_contents:
            self._build_contents()

    @property
    def center_x(self):
        return (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2

    @property
    def center_y(self):
        return (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2

    def spawn_pickup(self, x, y, kind="coin", price=0):
        px = clamp(float(x), PLAYABLE_LEFT + 22, PLAYABLE_RIGHT - 22)
        py = clamp(float(y), PLAYABLE_TOP + 22, PLAYABLE_BOTTOM - 22)
        p = Pickup(px, py, kind, price=price)
        self.pickups.append(p)
        return p

    def add_floor_hazard(self, hazard, max_hazards=16):
        if hazard is None:
            return None
        self.floor_hazards = [h for h in self.floor_hazards if getattr(h, "alive", True)]
        if len(self.floor_hazards) >= max(1, int(max_hazards)):
            self.floor_hazards.pop(0)
        self.floor_hazards.append(hazard)
        return hazard

    def add_combat_totem(self, totem, max_totems=4):
        if totem is None:
            return None
        self.combat_totems = [t for t in self.combat_totems if getattr(t, "alive", True)]
        if len(self.combat_totems) >= max(1, int(max_totems)):
            self.combat_totems.pop(0)
        self.combat_totems.append(totem)
        return totem

    def _is_safe_spawn(self, ox, oy):
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        if math.hypot(ox - cx, oy - cy) < 80:
            return False
        door_centers = [
            (cx, PLAYABLE_TOP),
            (cx, PLAYABLE_BOTTOM),
            (PLAYABLE_LEFT, cy),
            (PLAYABLE_RIGHT, cy),
        ]
        for dx, dy in door_centers:
            if math.hypot(ox - dx, oy - dy) < 104:
                return False
        return True

    def _doors_connected(self, obs_list):
        cell = 16
        cols = max(5, (PLAYABLE_RIGHT - PLAYABLE_LEFT) // cell)
        rows = max(5, (PLAYABLE_BOTTOM - PLAYABLE_TOP) // cell)
        grid = bytearray(cols * rows)
        for obs in obs_list:
            if not getattr(obs, "alive", True) or not obs.blocks_movement:
                continue
            infl = obs.rect.inflate(34, 34)
            gx0 = max(0, (infl.left - PLAYABLE_LEFT) // cell)
            gx1 = min(cols - 1, (infl.right - PLAYABLE_LEFT) // cell)
            gy0 = max(0, (infl.top - PLAYABLE_TOP) // cell)
            gy1 = min(rows - 1, (infl.bottom - PLAYABLE_TOP) // cell)
            for gy in range(gy0, gy1 + 1):
                py = PLAYABLE_TOP + (gy + 0.5) * cell
                if infl.top <= py <= infl.bottom:
                    row_off = gy * cols
                    for gx in range(gx0, gx1 + 1):
                        px = PLAYABLE_LEFT + (gx + 0.5) * cell
                        if infl.left <= px <= infl.right:
                            grid[row_off + gx] = 1

        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        def _pt_cell(px, py):
            return (
                int(clamp((px - PLAYABLE_LEFT) // cell, 0, cols - 1)),
                int(clamp((py - PLAYABLE_TOP) // cell, 0, rows - 1)),
            )

        center = _pt_cell(cx, cy)
        targets = (
            _pt_cell(cx, PLAYABLE_TOP + 26),
            _pt_cell(cx, PLAYABLE_BOTTOM - 26),
            _pt_cell(PLAYABLE_LEFT + 26, cy),
            _pt_cell(PLAYABLE_RIGHT - 26, cy),
        )
        if grid[center[1] * cols + center[0]]:
            return False
        for tx, ty in targets:
            if grid[ty * cols + tx]:
                return False

        visited = bytearray(cols * rows)
        visited[center[1] * cols + center[0]] = 1
        q = deque([center])
        while q:
            x, y = q.popleft()
            if x + 1 < cols:
                idx = y * cols + (x + 1)
                if not grid[idx] and not visited[idx]:
                    visited[idx] = 1
                    q.append((x + 1, y))
            if x - 1 >= 0:
                idx = y * cols + (x - 1)
                if not grid[idx] and not visited[idx]:
                    visited[idx] = 1
                    q.append((x - 1, y))
            if y + 1 < rows:
                idx = (y + 1) * cols + x
                if not grid[idx] and not visited[idx]:
                    visited[idx] = 1
                    q.append((x, y + 1))
            if y - 1 >= 0:
                idx = (y - 1) * cols + x
                if not grid[idx] and not visited[idx]:
                    visited[idx] = 1
                    q.append((x, y - 1))
        return all(visited[ty * cols + tx] for tx, ty in targets)

    def _procedural_points(self, theme_obs):
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        pattern = self.rng.choice(["clusters", "colonnade_jitter", "chasm_islands", "l_barricades", "altar_ring"])
        pts = []
        if pattern == "clusters":
            for _ in range(self.rng.randint(3, 5)):
                bx = self.rng.randrange(PLAYABLE_LEFT + 130, PLAYABLE_RIGHT - 130, 56)
                by = self.rng.randrange(PLAYABLE_TOP + 110, PLAYABLE_BOTTOM - 110, 56)
                k_main = self.rng.choice(theme_obs)
                pts.append((bx, by, k_main))
                for _ in range(self.rng.randint(1, 2)):
                    dx, dy = self.rng.choice([(54, 0), (-54, 0), (0, 54), (0, -54)])
                    pts.append((bx + dx, by + dy, self.rng.choice(theme_obs)))
        elif pattern == "colonnade_jitter":
            cols = self.rng.sample([310, 450, 640, 830, 970], self.rng.randint(2, 4))
            rows = [230 + self.rng.randint(-18, 18), 490 + self.rng.randint(-18, 18)]
            for x in cols:
                for y in rows:
                    if self.rng.random() < 0.78:
                        pts.append((x + self.rng.randint(-16, 16), y, self.rng.choice(["pillar", theme_obs[0]])))
            pts.append((cx + self.rng.choice([-190, 190]), cy, "brazier"))
        elif pattern == "chasm_islands":
            pit_x = self.rng.sample([310, 460, 820, 960], 2)
            for x in pit_x:
                base_y = self.rng.choice([210, 260, 430, 480])
                for step in range(self.rng.randint(1, 2)):
                    pts.append((x + step * 76, base_y, "pit"))
            for _ in range(self.rng.randint(2, 4)):
                pts.append((self.rng.randrange(PLAYABLE_LEFT + 140, PLAYABLE_RIGHT - 140, 64), self.rng.randrange(PLAYABLE_TOP + 110, PLAYABLE_BOTTOM - 110, 64), self.rng.choice(["pillar", "rock", "urn"])))
        elif pattern == "l_barricades":
            for sx, sy in ((-1, -1), (1, 1), (-1, 1), (1, -1)):
                if self.rng.random() < 0.65:
                    ax = cx + sx * self.rng.randint(150, 290)
                    ay = cy + sy * self.rng.randint(95, 160)
                    k = self.rng.choice(["rock", "pillar"])
                    pts.append((ax, ay, k))
                    pts.append((ax - sx * 56, ay, k))
                    pts.append((ax, ay - sy * 56, self.rng.choice(["urn", "brazier", k])))
        else:
            rad_x = self.rng.randint(150, 230)
            rad_y = self.rng.randint(100, 145)
            n = self.rng.randint(5, 8)
            phase = self.rng.uniform(0.0, math.pi)
            for i in range(n):
                a = phase + i * (math.pi * 2.0 / n)
                px = int(cx + math.cos(a) * rad_x)
                py = int(cy + math.sin(a) * rad_y)
                pts.append((px, py, self.rng.choice(theme_obs)))
        return pts

    @staticmethod
    def _overlaps_existing(cand, built):
        for o in built:
            # Pits must NEVER overlap each other or sit flush inside another obstacle
            if cand.kind == "pit" and o.kind == "pit":
                if o.rect.inflate(18, 18).colliderect(cand.rect):
                    return True
            elif cand.kind == "pit" or o.kind == "pit":
                if o.rect.inflate(14, 14).colliderect(cand.rect):
                    return True
            else:
                if o.rect.inflate(6, 6).colliderect(cand.rect):
                    return True
        return False

    def _build_normal_obstacles(self, theme_obs=None):
        theme_obs = list(theme_obs or ("rock", "pillar", "urn", "brazier"))
        use_proc = self.layout_key == "procedural" or (self.layout_key != "empty" and self.rng.random() < 0.46)
        if use_proc:
            raw_pts = self._procedural_points(theme_obs)
            flip_x = False
            flip_y = False
            jitter = 6
        else:
            raw_pts = list(LAYOUT_TEMPLATES.get(self.layout_key, []))
            flip_x = self.rng.choice((False, True))
            flip_y = self.rng.choice((False, True))
            jitter = 8

        built = []
        for ox, oy, kind in raw_pts:
            j = 0 if kind == "pit" else jitter
            px = (SCREEN_WIDTH - ox if flip_x else ox) + (self.rng.randint(-j, j) if j > 0 else 0)
            py = (SCREEN_HEIGHT - oy if flip_y else oy) + (self.rng.randint(-j, j) if j > 0 else 0)
            px = clamp(px, PLAYABLE_LEFT + 62, PLAYABLE_RIGHT - 62)
            py = clamp(py, PLAYABLE_TOP + 58, PLAYABLE_BOTTOM - 58)
            if not self._is_safe_spawn(px, py):
                continue
            if kind == "rock" and self.rng.random() < 0.14:
                kind = "tinted_rock"
            elif kind == "rock" and self.floor_level >= 3 and self.rng.random() < 0.25:
                kind = "pillar"
            elif kind == "rock" and "poop" in theme_obs and self.rng.random() < 0.22:
                kind = "poop"
            cand = Obstacle(px, py, kind)
            if self._overlaps_existing(cand, built):
                continue
            if not cand.blocks_movement or self._doors_connected(built + [cand]):
                built.append(cand)

        extra_slots = self.rng.randint(2, 5)
        turret_count = 0
        non_pit_theme = [t for t in theme_obs if t != "pit"] or ["rock", "pillar"]
        for _ in range(extra_slots):
            ex = self.rng.randrange(PLAYABLE_LEFT + 110, PLAYABLE_RIGHT - 110, 62)
            ey = self.rng.randrange(PLAYABLE_TOP + 96, PLAYABLE_BOTTOM - 96, 62)
            if not self._is_safe_spawn(ex, ey):
                continue
            if self.floor_level >= 2 and turret_count < 1 and self.rng.random() < 0.22:
                ekind = "turret"
                turret_count += 1
            elif self.rng.random() < 0.20:
                ekind = "broken_wall"
            elif self.rng.random() < 0.18:
                ekind = "crate"
            elif self.rng.random() < 0.22:
                ekind = "barrier"
            else:
                ekind = self.rng.choice(non_pit_theme + ["urn", "brazier"])
            cand = Obstacle(ex, ey, ekind)
            if self._overlaps_existing(cand, built):
                continue
            if not cand.blocks_movement or self._doors_connected(built + [cand]):
                built.append(cand)

        if not self._doors_connected(built):
            built = [o for o in built if o.kind in ("brazier", "urn")]
        self.obstacles = built

    def _build_contents(self):
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2

        if self.game_mode == "endless_abyss":
            for px, py, kind in LAYOUT_TEMPLATES["pillars_4"]:
                self.obstacles.append(Obstacle(px, py, kind))
            self.obstacles.append(Obstacle(cx - 260, cy, "brazier"))
            self.obstacles.append(Obstacle(cx + 260, cy, "brazier"))
            self.cleared = False
            return

        if self.room_type == "normal":
            max_e_types = 2 if self.floor_level <= 1 else 3
            theme_key, enemy_pool = pick_combat_theme_enemies(self.floor_level, self.rng, max_types=max_e_types)
            self.combat_theme = theme_key
            theme_obs = COMBAT_ROOM_THEMES.get(theme_key, {}).get("obstacles", ("rock", "pillar", "urn", "brazier"))
            self._build_normal_obstacles(theme_obs)
            fl_pool = FLOOR_NPC_ROTATION.get(((self.floor_level - 1) % 5) + 1, MYSTICAL_NPC_TYPES + BEGGAR_TYPES)
            full_humanoid_pool = list(fl_pool) + [k for k in (MYSTICAL_NPC_TYPES + BEGGAR_TYPES) if k not in fl_pool]
            if self.game_mode == "free_roam" and self.rng.random() < 0.40:
                self.cleared = True
                if self.rng.random() < 0.72:
                    self.monoliths.append(LoreMonolith(cx, cy))
                if self.rng.random() < 0.62:
                    self._spawn_unique_humanoid_npc(cx - 120, cy + 40, full_humanoid_pool)
            else:
                base_cnt = 3 + min(3, (self.floor_level + 1) // 2)
                count = self.rng.randint(base_cnt, base_cnt + 2)
                for _ in range(count):
                    for _attempt in range(14):
                        ex = self.rng.uniform(PLAYABLE_LEFT + 92, PLAYABLE_RIGHT - 92)
                        ey = self.rng.uniform(PLAYABLE_TOP + 82, PLAYABLE_BOTTOM - 82)
                        if not self._is_safe_spawn(ex, ey):
                            continue
                        if any(obs.rect.inflate(34, 34).collidepoint(ex, ey) for obs in self.obstacles):
                            continue
                        et = self.rng.choice(enemy_pool)
                        self.enemies.append(create_enemy(et, ex, ey, self.floor_level, self.floor_modifier))
                        break
                if self.rng.random() < 0.24:
                    nx = self.rng.choice([cx - 148, cx + 148])
                    ny = self.rng.choice([cy - 44, cy + 44])
                    self._spawn_unique_humanoid_npc(nx, ny, full_humanoid_pool)
            # Atmospheric & interactive remains, chests, and occasional stone rest benches
            if self.rng.random() < 0.55:
                rx = self.rng.choice([PLAYABLE_LEFT + 115, PLAYABLE_RIGHT - 115, cx + self.rng.randint(-150, 150)])
                ry = self.rng.choice([PLAYABLE_TOP + 96, PLAYABLE_BOTTOM - 96])
                self.remains.append(Remains(rx, ry, self.rng.choice(["skeleton", "knight_husk", "scholar_bones"])))
            if self.rng.random() < 0.28:
                ckind = self.rng.choices(["normal", "locked", "cursed"], weights=[55, 30, 15], k=1)[0]
                ch_x = self.rng.choice([PLAYABLE_LEFT + 128, PLAYABLE_RIGHT - 128])
                ch_y = self.rng.choice([PLAYABLE_TOP + 104, PLAYABLE_BOTTOM - 104])
                self.chests.append(Chest(ch_x, ch_y, ckind))
            if self.rng.random() < 0.22:
                bx_s = cx + self.rng.choice([-240, 240])
                by_s = PLAYABLE_TOP + 82
                self.benches.append(RestBench(bx_s, by_s))
            if self.game_mode == "fading_light" and not self.monoliths and self.rng.random() < 0.58:
                self.monoliths.append(LoreMonolith(cx - 210, cy))

        elif self.room_type == "start":
            self.obstacles.append(Obstacle(cx - 250, cy - 135, "brazier"))
            self.obstacles.append(Obstacle(cx + 250, cy - 135, "brazier"))
            # Dedicated corner stone plinth alcove for the music terminal
            self.machines.append(
                Machine(
                    PLAYABLE_LEFT + 92,
                    PLAYABLE_TOP + 68,
                    "computer_terminal",
                    track_idx=self.rng.randint(0, 7),
                    playing=True,
                )
            )
            self.benches.append(RestBench(PLAYABLE_RIGHT - 118, PLAYABLE_TOP + 76))
            self.remains.append(Remains(PLAYABLE_LEFT + 124, PLAYABLE_BOTTOM - 82, "knight_husk"))

        elif self.room_type == "treasure":
            ped_dx = self.rng.choice([0, -24, 24])
            ped_type = "active" if self.rng.random() < 0.30 else "passive"
            self.pedestals.append(ItemPedestal(cx + ped_dx, cy, get_random_item(item_type=ped_type)))
            p_dx = self.rng.randint(155, 195)
            p_dy = self.rng.randint(105, 130)
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                self.obstacles.append(Obstacle(cx + sx * p_dx, cy + sy * p_dy, "pillar"))
            self.obstacles.append(Obstacle(cx - 255, cy, "brazier"))
            self.obstacles.append(Obstacle(cx + 255, cy, "brazier"))
            if self.rng.random() < 0.55:
                self.chests.append(Chest(cx + self.rng.choice([-118, 118]), cy + 72, self.rng.choice(["normal", "locked"])))
            if self.rng.random() < 0.38:
                if self.rng.random() < 0.5:
                    self._spawn_unique_humanoid_npc(cx + self.rng.choice([-132, 132]), cy - 82, ["key_master", "relic_beggar", "pale_wanderer"])
                else:
                    mk = self._pick_unique_npc(["donation_box", "crane_game", "fortune_teller"])
                    self.machines.append(Machine(cx + self.rng.choice([-132, 132]), cy - 82, mk))
            if self.game_mode in ("free_roam", "fading_light"):
                self.monoliths.append(LoreMonolith(cx, cy - 140))

        elif self.room_type == "shop":
            rotated_keepers = SHOPKEEPER_VARIANTS[(self.floor_level - 1) % len(SHOPKEEPER_VARIANTS):] + SHOPKEEPER_VARIANTS[:(self.floor_level - 1) % len(SHOPKEEPER_VARIANTS)]
            sk_kind = self._pick_unique_npc(rotated_keepers)
            self.shopkeepers.append(Shopkeeper(cx, cy - 125, sk_kind))
            mac_kind = self._pick_unique_npc(["restock_machine", "donation_box", "crane_game", "slot_machine"])
            mac_side = self.rng.choice([-210, 210])
            self.machines.append(Machine(cx + mac_side, cy - 120, mac_kind))
            self.pedestals.append(ItemPedestal(cx - 120, cy + 15, get_random_item(), price=15))
            self.pedestals.append(ItemPedestal(cx + 120, cy + 15, get_random_item(), price=15))
            p1 = self.rng.choice(["soul_heart", "heart", "battery"])
            p2 = self.rng.choice(["bomb", "key", "nickel"])
            self.pickups.append(Pickup(cx - 42, cy + 48, p1, price=5))
            self.pickups.append(Pickup(cx + 42, cy + 48, p2, price=5))
            self.obstacles.append(Obstacle(cx - 280, cy + 120, "urn"))
            self.obstacles.append(Obstacle(cx + 280, cy + 120, "urn"))

        elif self.room_type == "curse":
            self.pedestals.append(ItemPedestal(cx, cy - 25, get_random_item(item_type="passive"), devil_cost=1))
            self.pickups.append(Pickup(cx - 110, cy + 40, "black_heart"))
            self.pickups.append(Pickup(cx + 110, cy + 40, self.rng.choice(["black_heart", "soul_heart"])))
            self._spawn_unique_humanoid_npc(cx + self.rng.choice([-165, 165]), cy - 86, ["devil_beggar", "blood_bank_keeper", "silent_shadow", "rotten_beggar"])
            for bx, by in ((-220, -110), (220, 110)):
                self.obstacles.append(Obstacle(cx + bx, cy + by, "brazier"))

        elif self.room_type == "arcade":
            arc_pool = ["slot_machine", "blood_donation", "fortune_teller", "crane_game", "confessional", "donation_box"]
            m1 = self._pick_unique_npc(arc_pool)
            m2 = self._pick_unique_npc([k for k in arc_pool if k != m1])
            self.machines.append(Machine(cx - 140, cy - 40, m1))
            self.machines.append(Machine(cx + 140, cy - 40, m2))
            self.machines.append(Machine(PLAYABLE_LEFT + 92, PLAYABLE_TOP + 68, "computer_terminal", track_idx=self.rng.randint(0, 7), playing=True))
            beg_kind = self._pick_unique_npc(BEGGAR_TYPES)
            self.beggars.append(Beggar(cx, cy + 75, beg_kind))

        elif self.room_type == "sacrifice":
            self.sacrifice_spike = SacrificeSpike(cx, cy)
            if self.rng.random() < 0.60:
                self._spawn_unique_humanoid_npc(cx - 165, cy, ["blood_bank_keeper", "devil_beggar", "ancient_oracle"])
            else:
                mk = self._pick_unique_npc(["confessional", "blood_donation"])
                self.machines.append(Machine(cx - 165, cy, mk))
            for sx, sy in ((-200, -120), (200, -120), (-200, 120), (200, 120)):
                self.obstacles.append(Obstacle(cx + sx, cy + sy, "brazier"))

        elif self.room_type == "library":
            self.pedestals.append(ItemPedestal(cx - 110, cy, get_random_item(item_type="active")))
            self.pedestals.append(ItemPedestal(cx + 110, cy, get_random_item(item_type="active")))
            self.monoliths.append(LoreMonolith(cx, cy - 135))
            self._spawn_unique_humanoid_npc(cx + 175, cy - 90, ["ancient_oracle", "relic_beggar", "pale_wanderer", "battery_bum"])
            self.machines.append(Machine(PLAYABLE_LEFT + 92, PLAYABLE_BOTTOM - 68, "computer_terminal", track_idx=self.rng.randint(0, 7), playing=True))
            self.obstacles.append(Obstacle(cx - 240, cy - 115, "pillar"))
            self.obstacles.append(Obstacle(cx + 240, cy - 115, "pillar"))

        elif self.room_type == "dice":
            self.dice_floor = DiceFloor(cx, cy, self.rng.randint(1, 6))
            if self.rng.random() < 0.55:
                mk = self._pick_unique_npc(["fortune_teller", "slot_machine", "crane_game"])
                self.machines.append(Machine(cx + 190, cy - 90, mk))
            else:
                self._spawn_unique_humanoid_npc(cx + 190, cy - 90, ["coin_beggar", "bomb_bum", "key_master"])

        elif self.room_type == "secret":
            for i in range(4):
                self.pickups.append(Pickup(cx + (i - 1.5) * 42, cy - 20, self.rng.choice(["coin", "nickel", "bomb", "key"])))
            self.pedestals.append(ItemPedestal(cx, cy + 45, get_random_item()))
            side = self.rng.choice([-210, 210])
            self.obstacles.append(Obstacle(cx + side, cy - 110, "urn"))
            self.obstacles.append(Obstacle(cx + side, cy + 110, "urn"))
            self.chests.append(Chest(cx - side * 0.65, cy, self.rng.choice(["locked", "cursed"])))
            self.remains.append(Remains(cx + side * 0.5, cy + 76, "scholar_bones"))
            self._spawn_unique_humanoid_npc(cx + side * 0.45, cy - 92, ["relic_beggar", "key_master", "bomb_bum", "battery_bum", "rotten_beggar", "silent_shadow"])

        if self.obstacles and not self._doors_connected(self.obstacles):
            self.obstacles = [o for o in self.obstacles if not o.blocks_movement]

    def _pick_unique_npc(self, pool):
        opts = [k for k in pool if k not in self._floor_used_npcs]
        if not opts:
            opts = list(pool)
        choice = self.rng.choice(opts)
        self._floor_used_npcs.add(choice)
        return choice

    def _spawn_unique_humanoid_npc(self, x, y, pool):
        kind = self._pick_unique_npc(pool)
        if kind in MYSTICAL_NPC_TYPES:
            self.mystical_npcs.append(MysticalNPC(x, y, kind))
        else:
            self.beggars.append(Beggar(x, y, kind))

    def _draw_wall_masonry(self, surf, outer_rect, arena, wall, wall_top, trim):
        pygame.draw.rect(surf, wall, outer_rect, border_radius=12)
        top_face = pygame.Rect(outer_rect.x, outer_rect.y, outer_rect.w, arena.y - outer_rect.y)
        pygame.draw.rect(surf, wall_top, top_face, border_top_left_radius=12, border_top_right_radius=12)

        mortar = (max(6, wall_top[0] - 24), max(6, wall_top[1] - 24), max(6, wall_top[2] - 24))
        hi_brick = (min(234, wall_top[0] + 22), min(234, wall_top[1] + 22), min(234, wall_top[2] + 22))
        row_h = 18
        for row_i, by in enumerate(range(outer_rect.y + 4, arena.y - 4, row_h)):
            offset = 28 if row_i % 2 == 1 else 0
            pygame.draw.line(surf, mortar, (outer_rect.x + 8, by), (outer_rect.right - 8, by), 1)
            for bx in range(outer_rect.x + 12 + offset, outer_rect.right - 16, 62):
                bw = min(56, outer_rect.right - 12 - bx)
                if bw > 14:
                    bh = min(row_h - 2, arena.y - by - 2)
                    shade = int(clamp(wall_top[0] + self.rng.randint(-7, 9), 12, 220))
                    pygame.draw.rect(surf, (shade, shade, shade), (bx + 1, by + 1, bw - 2, bh), border_radius=2)
                    pygame.draw.line(surf, hi_brick, (bx + 2, by + 1), (bx + bw - 3, by + 1), 1)
                    pygame.draw.line(surf, mortar, (bx + 2, by + bh), (bx + bw - 2, by + bh), 1)
                    pygame.draw.line(surf, mortar, (bx, by), (bx, min(by + row_h, arena.y)), 1)
                    # Chisel weathering mark & micro stone crack on select wall blocks
                    if self.rng.random() < 0.30 and bh >= 8:
                        wx = bx + self.rng.randint(8, max(9, bw - 10))
                        pygame.draw.line(surf, mortar, (wx, by + 2), (wx + self.rng.randint(-4, 4), by + bh - 1), 1)
                    if self.rng.random() < 0.22 and bw >= 28:
                        px = bx + self.rng.randint(6, bw - 6)
                        py = by + self.rng.randint(4, max(4, bh - 3))
                        pygame.draw.rect(surf, (max(8, shade - 14), max(8, shade - 14), max(8, shade - 14)), (px, py, 2, 2))

        # Molded stone cornice ledge separating upper wall from chamber floor
        pygame.draw.line(surf, hi_brick, (arena.x, arena.y - 3), (arena.right, arena.y - 3), 1)
        pygame.draw.line(surf, mortar, (arena.x, arena.y - 1), (arena.right, arena.y - 1), 2)

        # Recessed gothic blind-arches along upper parapet wall
        for ax in range(arena.x + 150, arena.right - 130, 220):
            arch_rc = pygame.Rect(ax - 16, outer_rect.y + 8, 32, max(12, arena.y - outer_rect.y - 14))
            pygame.draw.rect(surf, mortar, arch_rc, border_top_left_radius=12, border_top_right_radius=12, border_bottom_left_radius=2, border_bottom_right_radius=2)
            pygame.draw.rect(surf, (max(6, wall_top[0] - 10), max(6, wall_top[1] - 10), max(6, wall_top[2] - 10)), arch_rc.inflate(-4, -4), border_top_left_radius=10, border_top_right_radius=10)
            pygame.draw.line(surf, hi_brick, (arch_rc.left + 3, arch_rc.bottom - 2), (arch_rc.right - 3, arch_rc.bottom - 2), 1)

        for sx in (arena.x - 36, arena.right):
            for by in range(arena.y, arena.bottom - 8, 28):
                shade = int(clamp(wall[0] + self.rng.randint(4, 16), 10, 210))
                pygame.draw.rect(surf, (shade, shade, shade), (sx + 2, by + 1, 32, 26), border_radius=2)
                pygame.draw.line(surf, hi_brick, (sx + 3, by + 2), (sx + 32, by + 2), 1)
                pygame.draw.line(surf, mortar, (sx + 3, by + 25), (sx + 32, by + 25), 1)
                if self.rng.random() < 0.28:
                    pygame.draw.line(surf, mortar, (sx + 8, by + 12), (sx + 22, by + 16), 1)

        for bx in range(arena.x, arena.right - 12, 54):
            shade = int(clamp(wall[0] + self.rng.randint(5, 17), 10, 210))
            pygame.draw.rect(surf, (shade, shade, shade), (bx + 1, arena.bottom + 2, 50, 32), border_radius=2)
            pygame.draw.line(surf, hi_brick, (bx + 2, arena.bottom + 3), (bx + 48, arena.bottom + 3), 1)
            pygame.draw.line(surf, mortar, (bx + 2, arena.bottom + 32), (bx + 48, arena.bottom + 32), 1)
            if self.rng.random() < 0.25:
                pygame.draw.line(surf, mortar, (bx + 12, arena.bottom + 8), (bx + 32, arena.bottom + 24), 1)

        # Corner pilaster buttresses framing all 4 chamber corners
        for cx_p, cy_p in (
            (arena.left - 34, arena.top - 42),
            (arena.right - 2, arena.top - 42),
            (arena.left - 34, arena.bottom - 2),
            (arena.right - 2, arena.bottom - 2),
        ):
            pil = pygame.Rect(cx_p, cy_p, 36, 44)
            pygame.draw.rect(surf, mortar, pil, border_radius=4)
            pygame.draw.rect(surf, wall_top, pil.inflate(-6, -6), border_radius=3)
            pygame.draw.rect(surf, hi_brick, pil.inflate(-10, -10), 1, border_radius=2)

        # Wrought-iron wall rivets & decorative brackets
        for rx in range(arena.x + 96, arena.right - 72, 168):
            draw_aa_circle(surf, mortar, rx, outer_rect.y + 22, 4)
            draw_aa_circle(surf, hi_brick, rx - 1, outer_rect.y + 21, 2)

        if self.floor_level >= 2 or self.room_type in ("boss", "sacrifice", "devil", "curse"):
            for cx_link in range(arena.x + 120, arena.right - 80, 195):
                chain_len = arena.y - 2 if self.rng.random() < 0.5 else arena.y - 10
                for cy_link in range(outer_rect.y + 8, chain_len, 7):
                    pygame.draw.circle(surf, (66, 66, 66), (cx_link, cy_link), 3, 1)

        if self.room_type == "shop":
            for bx in range(arena.x + 80, arena.right - 80, 120):
                pts = [(bx - 16, arena.y - 28), (bx + 16, arena.y - 28), (bx, arena.y - 6)]
                draw_aa_poly(surf, (168, 168, 168), pts)
                pygame.draw.polygon(surf, (42, 42, 42), pts, 1)

        pygame.draw.rect(surf, trim, outer_rect, 2, border_radius=12)

    def _draw_mode_floor_rune(self, surf, arena, base_lum):
        mode = str(getattr(self, "game_mode", "classic") or "classic")
        cx, cy = arena.centerx, arena.centery
        l_dark = max(8, base_lum - 16)
        l_mid = min(226, base_lum + 18)
        l_hi = min(236, base_lum + 30)
        c_d = (l_dark, l_dark, l_dark)
        c_m = (l_mid, l_mid, l_mid)
        c_h = (l_hi, l_hi, l_hi)

        if mode == "pact_run":
            # Oath scale diamond & dual sworn rings
            draw_aa_ring(surf, c_m, cx, cy, 114, 1)
            pygame.draw.line(surf, c_m, (cx - 46, cy - 16), (cx + 46, cy - 16), 2)
            pygame.draw.line(surf, c_m, (cx, cy - 38), (cx, cy + 34), 2)
            for sx in (-46, 46):
                pygame.draw.polygon(surf, c_m, [(cx + sx, cy - 16), (cx + sx - 12, cy + 8), (cx + sx + 12, cy + 8)], 1)
        elif mode == "dark_trial":
            # Interlocking judgment diamond + four directional execution chevrons
            draw_aa_ring(surf, c_d, cx, cy, 122, 1)
            pygame.draw.polygon(surf, c_m, [(cx, cy - 92), (cx + 92, cy), (cx, cy + 92), (cx - 92, cy)], 1)
            for k in range(4):
                a = k * (math.pi * 0.5)
                pygame.draw.line(surf, c_h, (int(cx + math.cos(a) * 44), int(cy + math.sin(a) * 44)), (int(cx + math.cos(a) * 84), int(cy + math.sin(a) * 84)), 2)
        elif mode == "symbiosis":
            # Twin interlocking vesica rings
            draw_aa_ring(surf, c_m, cx - 34, cy, 62, 1)
            draw_aa_ring(surf, c_m, cx + 34, cy, 62, 1)
            draw_aa_ring(surf, c_d, cx, cy, 108, 1)
        elif mode == "abyss_echo":
            # Tilted concentric anomaly fracture diamonds
            for r_sz, col in ((118, c_d), (88, c_m), (56, c_h)):
                pts = [(cx + math.cos(i * math.pi / 2 + 0.35) * r_sz, cy + math.sin(i * math.pi / 2 + 0.35) * r_sz) for i in range(4)]
                pygame.draw.aalines(surf, col, True, pts)
        elif mode == "fading_light":
            draw_aa_ring(surf, c_m, cx, cy, 94, 1)
            for k in range(8):
                a = k * (math.pi / 4.0)
                pygame.draw.line(surf, c_m if k % 2 == 0 else c_d, (int(cx + math.cos(a) * 30), int(cy + math.sin(a) * 30)), (int(cx + math.cos(a) * 90), int(cy + math.sin(a) * 90)), 1)
        elif mode == "vampire_pact":
            draw_aa_ring(surf, c_d, cx, cy, 102, 1)
            pygame.draw.polygon(surf, c_m, [(cx, cy - 64), (cx + 42, cy), (cx, cy + 64), (cx - 42, cy)], 1)
        elif mode in ("chaos", "endless_abyss", "boss_rush"):
            draw_aa_ring(surf, c_m, cx, cy, 112, 1)
            for k in range(6):
                a = k * (math.pi / 3.0)
                pygame.draw.line(surf, c_d, (int(cx + math.cos(a) * 36), int(cy + math.sin(a) * 36)), (int(cx + math.cos(a) * 110), int(cy + math.sin(a) * 110)), 1)

        # Corner floor sigil runes anchored near the 4 torches
        for tx, ty in self.torch_positions:
            sx = tx + (34 if tx < cx else -34)
            sy = ty + (28 if ty < cy else -28)
            pygame.draw.polygon(surf, c_d, [(sx, sy - 10), (sx + 10, sy), (sx, sy + 10), (sx - 10, sy)], 1)
            draw_aa_circle(surf, c_m, sx, sy, 2.2)

    def _draw_oath_altar_plinth(self, surf, x, y, base_lum):
        l_dark = max(8, base_lum - 20)
        l_mid = min(228, base_lum + 14)
        l_hi = min(244, base_lum + 32)
        cx, cy = int(x), int(y)
        oct_o = [(cx + math.cos(math.pi / 8 + i * math.pi / 4) * 52, cy + math.sin(math.pi / 8 + i * math.pi / 4) * 40) for i in range(8)]
        oct_i = [(cx + math.cos(math.pi / 8 + i * math.pi / 4) * 38, cy + math.sin(math.pi / 8 + i * math.pi / 4) * 28) for i in range(8)]
        draw_aa_poly(surf, (l_dark, l_dark, l_dark), oct_o)
        pygame.draw.aalines(surf, (l_hi, l_hi, l_hi), True, oct_o)
        draw_aa_poly(surf, (base_lum, base_lum, base_lum), oct_i)
        pygame.draw.aalines(surf, (l_mid, l_mid, l_mid), True, oct_i)
        # Carved oath chalice rune & corner wax candle stubs
        pygame.draw.line(surf, (l_hi, l_hi, l_hi), (cx - 12, cy), (cx + 12, cy), 1)
        pygame.draw.line(surf, (l_hi, l_hi, l_hi), (cx, cy - 12), (cx, cy + 12), 1)
        for ox, oy in ((-34, -22), (34, -22), (-34, 22), (34, 22)):
            draw_aa_circle(surf, (l_dark, l_dark, l_dark), cx + ox, cy + oy, 4)
            draw_aa_circle(surf, (l_hi, l_hi, l_hi), cx + ox, cy + oy, 2)

    def _draw_floor_debris(self, surf, arena, base_lum):
        lo = max(8, base_lum - 20)
        mid = max(14, base_lum - 8)
        hi = min(232, base_lum + 18)
        # 1. Scattered masonry shards & rubble clusters
        rubble_cnt = self.rng.randint(10, 18)
        for _ in range(rubble_cnt):
            rx = self.rng.randint(arena.left + 26, arena.right - 26)
            ry = self.rng.randint(arena.top + 24, arena.bottom - 24)
            if abs(rx - arena.centerx) < 88 and abs(ry - arena.centery) < 68:
                continue
            for _sub in range(self.rng.randint(1, 3)):
                px = rx + self.rng.randint(-10, 10)
                py = ry + self.rng.randint(-8, 8)
                sz = self.rng.randint(2, 5)
                pts = [(px, py - sz), (px + sz, py), (px - 1, py + sz - 1), (px - sz, py + 1)]
                draw_aa_poly(surf, (lo, lo, lo), pts)
                pygame.draw.line(surf, (hi, hi, hi), (px - sz + 1, py), (px, py - sz + 1), 1)

        # 2. Atmospheric bone splinters & rusted links in battle/deep/sacrifice rooms
        if self.room_type in ("normal", "boss", "sacrifice", "devil", "curse", "secret") or self.floor_level >= 2:
            bone_cnt = self.rng.randint(4, 9)
            for _ in range(bone_cnt):
                bx = self.rng.randint(arena.left + 40, arena.right - 40)
                by = self.rng.randint(arena.top + 36, arena.bottom - 36)
                ang = self.rng.uniform(0.0, math.pi)
                blen = self.rng.uniform(5.0, 11.0)
                ex = bx + math.cos(ang) * blen
                ey = by + math.sin(ang) * blen
                pygame.draw.line(surf, (lo, lo, lo), (int(bx) + 1, int(by) + 1), (int(ex) + 1, int(ey) + 1), 2)
                pygame.draw.line(surf, (hi, hi, hi), (int(bx), int(by)), (int(ex), int(ey)), 2)

        # 3. Fallen floor chain links & ash scorch stains near room corners
        for cx_c, cy_c in (
            (arena.left + 58, arena.top + 48),
            (arena.right - 58, arena.top + 48),
            (arena.left + 58, arena.bottom - 48),
            (arena.right - 58, arena.bottom - 48),
        ):
            if self.rng.random() < 0.65:
                draw_aa_ellipse(surf, (lo, lo, lo), cx_c, cy_c, self.rng.randint(14, 24), self.rng.randint(8, 14))
            if self.rng.random() < 0.55:
                for li in range(4):
                    lx = cx_c + li * 6 - 9
                    ly = cy_c + (li % 2) * 3 - 2
                    pygame.draw.ellipse(surf, (mid, mid, mid), (lx, ly, 7, 4), 1)

    def _draw_floor_masonry(self, surf, arena, fa, fb):
        mortar_col = (max(6, fb[0] - 18), max(6, fb[1] - 18), max(6, fb[2] - 18))
        pygame.draw.rect(surf, mortar_col, arena)
        style = self.theme.get("tile_style", "ashlar")
        base_lum = (fa[0] + fb[0]) // 2
        row_h = 46 if style in ("ashlar", "catacomb") else (34 if style == "cobbled" else 42)
        y = arena.y
        row_idx = 0
        while y < arena.bottom:
            th = min(row_h, arena.bottom - y)
            x = arena.x - ((row_idx % 2) * 34 if style != "catacomb" else (row_idx % 3) * 26)
            while x < arena.right:
                if style == "cobbled":
                    span = self.rng.choice([40, 48, 56])
                elif style == "obsidian":
                    span = self.rng.choice([58, 72, 86])
                elif style == "catacomb":
                    span = self.rng.choice([68, 82])
                else:
                    span = self.rng.choice([64, 78, 92])
                sx = max(arena.x, x)
                ex = min(arena.right, x + span)
                tw = ex - sx
                if tw > 8:
                    dx_n = abs((sx + tw * 0.5) - arena.centerx) / max(1.0, arena.w * 0.5)
                    dy_n = abs((y + th * 0.5) - arena.centery) / max(1.0, arena.h * 0.5)
                    rad_n = min(1.0, math.hypot(dx_n, dy_n) * 0.78)
                    center_lift = int(round(10.0 * (1.0 - rad_n * rad_n)))
                    jitter = self.rng.randint(-9, 10)
                    lum = int(clamp(base_lum + jitter + center_lift, 16, 224))
                    rad_corner = 9 if style == "cobbled" else (2 if style == "obsidian" else 4)
                    # Main stone slab + multi-layered relief variant
                    pygame.draw.rect(surf, (lum, lum, lum), (sx + 1, y + 1, tw - 2, th - 2), border_radius=rad_corner)
                    hi = min(238, lum + 14)
                    lo = max(6, lum - 16)
                    mid_hi = min(232, lum + 6)
                    variant_roll = self.rng.random()
                    if variant_roll < 0.08 and tw > 34 and th > 24:
                        # Recessed iron floor drainage grate tile
                        gr = pygame.Rect(sx + 8, y + 6, tw - 16, th - 12)
                        pygame.draw.rect(surf, (max(8, lum - 20), max(8, lum - 20), max(8, lum - 20)), gr, border_radius=2)
                        for gx in range(gr.left + 5, gr.right - 3, 7):
                            pygame.draw.line(surf, (lo, lo, lo), (gx, gr.top + 2), (gx, gr.bottom - 2), 2)
                        pygame.draw.rect(surf, (hi, hi, hi), gr, 1, border_radius=2)
                    elif variant_roll < 0.24 and tw > 28 and th > 20:
                        # Double-beveled inset stone slab
                        pygame.draw.rect(surf, (max(8, lum - 6), max(8, lum - 6), max(8, lum - 6)), (sx + 5, y + 5, tw - 10, th - 10), border_radius=2)
                        pygame.draw.rect(surf, (mid_hi, mid_hi, mid_hi), (sx + 5, y + 5, tw - 10, th - 10), 1, border_radius=2)
                    elif variant_roll < 0.36 and tw > 24 and th > 18:
                        # Soot / moss corner weathering smudge
                        sm = (max(8, lum - 12), max(8, lum - 12), max(8, lum - 12))
                        pygame.draw.polygon(surf, sm, [(sx + 2, y + 2), (sx + min(18, tw // 2), y + 2), (sx + 2, y + min(14, th // 2))])
                    if style == "catacomb" and tw > 26 and th > 20:
                        pygame.draw.rect(surf, (max(8, lum - 6), max(8, lum - 6), max(8, lum - 6)), (sx + 6, y + 6, tw - 12, th - 12), 1, border_radius=2)
                    elif style == "obsidian" and tw > 22 and th > 18:
                        pygame.draw.line(surf, (hi, hi, hi), (sx + 4, y + th - 6), (sx + tw - 8, y + 4), 1)
                    elif style == "abyss" and tw > 30 and th > 22 and self.rng.random() < 0.22:
                        mx_t, my_t = sx + tw // 2, y + th // 2
                        pygame.draw.line(surf, (lo, lo, lo), (mx_t - 6, my_t), (mx_t + 6, my_t), 1)
                        pygame.draw.line(surf, (mid_hi, mid_hi, mid_hi), (mx_t, my_t - 5), (mx_t, my_t + 5), 1)
                    pygame.draw.line(surf, (hi, hi, hi), (sx + 3, y + 2), (sx + tw - 4, y + 2), 1)
                    pygame.draw.line(surf, (mid_hi, mid_hi, mid_hi), (sx + 2, y + 3), (sx + 2, y + th - 4), 1)
                    pygame.draw.line(surf, (lo, lo, lo), (sx + 3, y + th - 2), (sx + tw - 4, y + th - 2), 1)
                    pygame.draw.line(surf, (lo, lo, lo), (sx + tw - 2, y + 3), (sx + tw - 2, y + th - 3), 1)

                    # Subtle stone mineral flecks & pitting
                    if tw > 18 and th > 14:
                        for _ in range(2):
                            fx = sx + self.rng.randint(4, tw - 5)
                            fy = y + self.rng.randint(4, th - 5)
                            fl = hi if self.rng.random() < 0.42 else lo
                            pygame.draw.rect(surf, (fl, fl, fl), (fx, fy, 2, 1))

                    roll = self.rng.random()
                    if roll < 0.34 and tw > 16 and th > 14:
                        cx1 = sx + self.rng.randint(6, max(7, tw - 10))
                        cy1 = y + self.rng.randint(6, max(7, th - 9))
                        cx2 = int(clamp(cx1 + self.rng.randint(-15, 15), sx + 3, sx + tw - 4))
                        cy2 = int(clamp(cy1 + self.rng.randint(-10, 10), y + 3, y + th - 4))
                        pygame.draw.line(surf, (lo, lo, lo), (cx1, cy1), (cx2, cy2), 1)
                        pygame.draw.line(surf, (mid_hi, mid_hi, mid_hi), (cx1, max(y + 2, cy1 - 1)), (cx2, max(y + 2, cy2 - 1)), 1)
                        if self.rng.random() < 0.52:
                            cx3 = int(clamp(cx2 + self.rng.randint(-8, 8), sx + 3, sx + tw - 4))
                            cy3 = int(clamp(cy2 + self.rng.randint(-6, 6), y + 3, y + th - 4))
                            pygame.draw.line(surf, (lo, lo, lo), (cx2, cy2), (cx3, cy3), 1)
                    elif roll < 0.46 and tw > 24 and th > 16:
                        px = sx + self.rng.randint(6, tw - 8)
                        py = y + self.rng.randint(6, th - 8)
                        pygame.draw.circle(surf, (lo, lo, lo), (px, py), 2)
                        pygame.draw.rect(surf, (hi, hi, hi), (px - 1, py - 1, 1, 1))
                x += span
            y += row_h
            row_idx += 1

        # Subtle baked micro-grain mineral texture across the floor (cached once per floor/room type!)
        try:
            grain_seed = self.floor_level * 131 + (sum(ord(ch) for ch in str(self.room_type)) & 0xFF)
            grain = get_stone_grain_overlay(arena.w, arena.h, seed=grain_seed, contrast=17)
            surf.blit(grain, arena.topleft)
        except Exception:
            pass

        self._draw_floor_debris(surf, arena, base_lum)
        self._draw_mode_floor_rune(surf, arena, base_lum)

        for m in self.machines:
            if getattr(m, "kind", "") == "computer_terminal":
                pad = pygame.Rect(int(m.x) - 38, int(m.y) - 24, 76, 56)
                pygame.draw.rect(surf, (max(10, base_lum - 16), max(10, base_lum - 16), max(10, base_lum - 16)), pad, border_radius=8)
                pygame.draw.rect(surf, (min(210, base_lum + 30), min(210, base_lum + 30), min(210, base_lum + 30)), pad, 1, border_radius=8)
                wall_y = arena.top if (m.y - arena.top) < (arena.bottom - m.y) else arena.bottom
                pygame.draw.line(surf, (max(8, base_lum - 22), max(8, base_lum - 22), max(8, base_lum - 22)), (int(m.x), int(m.y)), (int(m.x), int(wall_y)), 3)
                pygame.draw.line(surf, (min(180, base_lum + 14), min(180, base_lum + 14), min(180, base_lum + 14)), (int(m.x), int(m.y)), (int(m.x), int(wall_y)), 1)

        # Oath & Sanctuary Altar floor plinths beneath mystical NPCs / monoliths / sacrifice shrines
        if self.room_type in ("sacrifice", "library", "devil") or getattr(self, "game_mode", "classic") == "pact_run":
            for mon in getattr(self, "monoliths", ()):
                self._draw_oath_altar_plinth(surf, mon.x, mon.y + 8, base_lum)
        for npc in getattr(self, "mystical_npcs", ()):
            self._draw_oath_altar_plinth(surf, npc.x, npc.y + 10, base_lum)

        if self.room_type == "start":
            # Carved monochrome compass rose medallion in the center of the starting chamber
            draw_aa_ring(surf, (min(210, base_lum + 26), min(210, base_lum + 26), min(210, base_lum + 26)), arena.centerx, arena.centery, 78, 2)
            draw_aa_ring(surf, (max(14, base_lum - 14), max(14, base_lum - 14), max(14, base_lum - 14)), arena.centerx, arena.centery, 64, 1)
            for k in range(8):
                a = k * (math.pi / 4.0)
                r_in = 22 if k % 2 == 0 else 36
                r_out = 76 if k % 2 == 0 else 60
                col_l = min(220, base_lum + (28 if k % 2 == 0 else 16))
                pygame.draw.line(
                    surf,
                    (col_l, col_l, col_l),
                    (int(arena.centerx + math.cos(a) * r_in), int(arena.centery + math.sin(a) * r_in)),
                    (int(arena.centerx + math.cos(a) * r_out), int(arena.centery + math.sin(a) * r_out)),
                    2 if k % 2 == 0 else 1,
                )
        elif self.room_type == "treasure":
            # Sunburst inlaid stone medallion highlighting the relic pedestal
            draw_aa_ring(surf, (min(228, base_lum + 38), min(228, base_lum + 38), min(228, base_lum + 38)), arena.centerx, arena.centery, 96, 2)
            draw_aa_ring(surf, (min(212, base_lum + 22), min(212, base_lum + 22), min(212, base_lum + 22)), arena.centerx, arena.centery, 58, 1)
            for k in range(12):
                a = k * (math.pi / 6.0)
                pygame.draw.line(
                    surf,
                    (min(220, base_lum + 26), min(220, base_lum + 26), min(220, base_lum + 26)),
                    (int(arena.centerx + math.cos(a) * 58), int(arena.centery + math.sin(a) * 58)),
                    (int(arena.centerx + math.cos(a) * 94), int(arena.centery + math.sin(a) * 94)),
                    1,
                )
        elif self.room_type == "shop":
            rug = pygame.Rect(arena.centerx - 246, arena.centery - 134, 492, 268)
            pygame.draw.rect(surf, (38, 38, 38), rug, border_radius=12)
            # Woven diamond damask rug pattern
            for rx in range(rug.left + 44, rug.right - 36, 48):
                for ry in range(rug.top + 38, rug.bottom - 30, 44):
                    pygame.draw.polygon(surf, (52, 52, 52), [(rx, ry - 11), (rx + 12, ry), (rx, ry + 11), (rx - 12, ry)], 1)
            pygame.draw.rect(surf, (114, 114, 114), rug.inflate(-14, -14), 2, border_radius=9)
            pygame.draw.rect(surf, (74, 74, 74), rug.inflate(-30, -30), 1, border_radius=6)
            for ty in range(rug.top + 12, rug.bottom - 10, 14):
                pygame.draw.line(surf, (138, 138, 138), (rug.left - 9, ty), (rug.left, ty), 2)
                pygame.draw.line(surf, (138, 138, 138), (rug.right, ty), (rug.right + 9, ty), 2)
            draw_aa_ring(surf, (128, 128, 128), arena.centerx, arena.centery, 48, 1)
            counter = pygame.Rect(arena.centerx - 165, arena.centery - 92, 330, 18)
            pygame.draw.rect(surf, (20, 20, 20), counter.inflate(4, 4), border_radius=5)
            pygame.draw.rect(surf, (96, 96, 96), counter, border_radius=4)
            for gx in range(counter.left + 16, counter.right - 12, 34):
                pygame.draw.line(surf, (74, 74, 74), (gx, counter.top + 3), (gx, counter.bottom - 3), 1)
            pygame.draw.line(surf, (172, 172, 172), (counter.left + 4, counter.top + 2), (counter.right - 4, counter.top + 2), 1)
        elif self.room_type == "library":
            rug = pygame.Rect(arena.centerx - 220, arena.centery - 120, 440, 240)
            pygame.draw.rect(surf, (40, 40, 40), rug, border_radius=12)
            for rx in range(rug.left + 44, rug.right - 36, 54):
                pygame.draw.line(surf, (54, 54, 54), (rx, rug.top + 34), (rx, rug.bottom - 34), 1)
            pygame.draw.rect(surf, (96, 96, 96), rug.inflate(-16, -16), 2, border_radius=9)
            pygame.draw.rect(surf, (64, 64, 64), rug.inflate(-32, -32), 1, border_radius=6)
            draw_aa_ring(surf, (108, 108, 108), arena.centerx, arena.centery, 44, 1)
        elif self.room_type in ("boss", "sacrifice", "curse", "devil") or self.game_mode == "endless_abyss":
            draw_aa_ring(surf, (84, 84, 84), arena.centerx, arena.centery, 140, 2)
            draw_aa_ring(surf, (62, 62, 62), arena.centerx, arena.centery, 128, 1)
            draw_aa_ring(surf, (66, 66, 66), arena.centerx, arena.centery, 88, 1)
            for k in range(16):
                a = k * (math.pi / 8.0)
                r0 = 88 if k % 2 == 0 else 110
                x1 = arena.centerx + math.cos(a) * r0
                y1 = arena.centery + math.sin(a) * r0
                x2 = arena.centerx + math.cos(a) * 138
                y2 = arena.centery + math.sin(a) * 138
                pygame.draw.line(surf, (76, 76, 76) if k % 2 == 0 else (56, 56, 56), (int(x1), int(y1)), (int(x2), int(y2)), 1)

    def _bake_background(self):
        surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        bg = gray(self.theme["bg"])
        wall = gray(self.scheme["wall"])
        wall_top = gray(self.theme["wall_top"])
        trim = gray(self.scheme["trim"])
        fa = gray(self.scheme["floor_a"])
        fb = gray(self.scheme["floor_b"])
        surf.fill(bg)

        outer_rect = pygame.Rect(PLAYABLE_LEFT - 38, PLAYABLE_TOP - 46, PLAYABLE_RIGHT - PLAYABLE_LEFT + 76, PLAYABLE_BOTTOM - PLAYABLE_TOP + 86)
        arena = pygame.Rect(PLAYABLE_LEFT, PLAYABLE_TOP, PLAYABLE_RIGHT - PLAYABLE_LEFT, PLAYABLE_BOTTOM - PLAYABLE_TOP)

        # Layered outer brick masonry flanking the chamber so 16:9 and wide wings match seamlessly
        outer_bw, outer_bh = 64, 38
        outer_hi = min(60, wall_top[0] + 10)
        for row_i, by in enumerate(range(0, SCREEN_HEIGHT, outer_bh)):
            shift = (row_i % 2) * (outer_bw // 2)
            for bx in range(-shift, SCREEN_WIDTH, outer_bw):
                if outer_rect.left + 8 <= bx and bx + outer_bw <= outer_rect.right - 8 and outer_rect.top + 8 <= by and by + outer_bh <= outer_rect.bottom - 8:
                    continue
                lum = int(clamp(bg[0] + 8 + self.rng.randint(-2, 6), 6, 44))
                rc = pygame.Rect(bx + 2, by + 2, outer_bw - 4, outer_bh - 4)
                pygame.draw.rect(surf, (lum, lum, lum), rc, border_radius=3)
                pygame.draw.line(surf, (outer_hi, outer_hi, outer_hi), (rc.left + 2, rc.top + 1), (rc.right - 2, rc.top + 1), 1)
                pygame.draw.line(surf, (max(4, lum - 5), max(4, lum - 5), max(4, lum - 5)), (rc.left + 2, rc.bottom - 1), (rc.right - 2, rc.bottom - 1), 1)

        self._draw_wall_masonry(surf, outer_rect, arena, wall, wall_top, trim)
        self._draw_floor_masonry(surf, arena, fa, fb)

        ao = pygame.Surface((arena.w, arena.h), pygame.SRCALPHA)
        for i in range(18):
            a = int(78 * ((18 - i) / 18.0) ** 2.0)
            pygame.draw.rect(ao, (0, 0, 0, a), (i, i, max(1, arena.w - i * 2), max(1, arena.h - i * 2)), 1)
        surf.blit(ao, arena.topleft)
        pygame.draw.rect(surf, trim, arena, 2)

        for tx, ty in self.torch_positions:
            draw_aa_circle(surf, (16, 16, 16), tx, ty, 12)
            draw_aa_circle(surf, (78, 78, 78), tx, ty, 8)
            draw_aa_circle(surf, (148, 148, 148), tx, ty, 4)

        self._baked_bg = _finalize_surf(surf)

    def release_baked_bg(self):
        self._baked_bg = None

    def update(self, dt=1.0):
        for p in self.pickups:
            p.update(dt)
        for ped in self.pedestals:
            ped.update(dt)
        for b in self.beggars:
            b.update(dt)
        for sk in self.shopkeepers:
            if hasattr(sk, "update"):
                sk.update(dt)
        for m in self.machines:
            m.update(dt)
        for mon in self.monoliths:
            mon.update(dt)
        for npc in self.mystical_npcs:
            npc.update(dt)
        if self.sacrifice_spike is not None:
            self.sacrifice_spike.update(dt)
        for dm in self.dust_motes:
            dm["x"] += dm["vx"] * dt
            dm["y"] += dm["vy"] * dt
            if dm["y"] < PLAYABLE_TOP + 10:
                dm["y"] = PLAYABLE_BOTTOM - 12
                dm["x"] = random.uniform(PLAYABLE_LEFT + 30, PLAYABLE_RIGHT - 30)

    def update_turrets(self, dt=1.0, players=None, enemy_projectiles=None):
        if not players or enemy_projectiles is None or self.cleared:
            return
        active_targets = [
            p for p in players
            if p is not None and not getattr(p, "is_dead", lambda: False)() and getattr(p, "invis_timer", 0.0) <= 0.0
        ]
        for obs in self.obstacles:
            if not obs.alive or obs.kind != "turret":
                continue
            if obs.fire_flash > 0.0:
                obs.fire_flash = max(0.0, obs.fire_flash - dt)
            if not active_targets:
                continue
            cx, cy = obs.rect.center
            target = min(active_targets, key=lambda p: (p.x - cx) ** 2 + (p.y - cy) ** 2)
            obs.aim_angle = math.atan2(target.y - cy, target.x - cx)
            obs.fire_cd -= dt
            if obs.fire_cd <= 0.0:
                sx = cx + math.cos(obs.aim_angle) * (obs.size * 0.48)
                sy = cy + math.sin(obs.aim_angle) * (obs.size * 0.48)
                spd = 4.2 + min(1.8, self.floor_level * 0.25)
                enemy_projectiles.append(EnemyProjectile(sx, sy, math.cos(obs.aim_angle) * spd, math.sin(obs.aim_angle) * spd, radius=5.5))
                obs.fire_flash = 10.0
                obs.fire_cd = max(58.0, 108.0 - self.floor_level * 5.0)

    def get_dynamic_light_sources(self, players=None):
        lights = []
        for tx, ty in self.torch_positions:
            lights.append((float(tx), float(ty), 230.0, 0.95))
        for obs in self.obstacles:
            if not obs.alive:
                continue
            if obs.kind == "brazier":
                lights.append((float(obs.rect.centerx), float(obs.rect.centery), 250.0, 1.1))
            elif obs.kind == "turret":
                lights.append((float(obs.rect.centerx), float(obs.rect.centery), 150.0, 0.55))
        for mon in self.monoliths:
            if getattr(mon, "alive", True):
                lights.append((float(mon.x), float(mon.y), 190.0, 0.7))
        for m in self.machines:
            ls = m.get_light_source() if hasattr(m, "get_light_source") else None
            if ls is not None:
                lights.append((ls[0], ls[1], ls[2], ls[3]))
        for p in (players or ()):
            if p is not None and not getattr(p, "is_dead", lambda: False)():
                rad = 260.0 * clamp(float(getattr(p, "lantern_fuel", 1.0)), 0.45, 1.6)
                lights.append((float(p.x), float(p.y), rad, 1.15))
                break
        return lights

    def draw_floor(self, screen, time_acc=0.0, draw_dust=True):
        """Draw static floor/walls, floor decals, trapdoors, portals, and flat floor obstacles (pits/spikes)."""
        if self._baked_bg is None:
            self._bake_background()
        screen.blit(self._baked_bg, (0, 0))

        for idx, (tx, ty) in enumerate(self.torch_positions):
            flicker = 0.5 + 0.5 * math.sin(time_acc * 0.18 + idx * 1.7)
            step = int(clamp(round(flicker * 5.0), 0, 5))
            t_spr = _get_flame_sprite("torch", step)
            screen.blit(t_spr, (tx - t_spr.get_width() // 2, ty - 1 - t_spr.get_height() // 2))

        if draw_dust:
            dust_mult = float(get_effects_config().get("dust_mult", 1.0))
            max_dust = max(0, int(round(len(self.dust_motes) * dust_mult)))
            for dm in self.dust_motes[:max_dust]:
                p_surf = get_particle_surf(dm["r"], dm["lum"], dm["alpha"])
                screen.blit(p_surf, (int(round(dm["x"] - p_surf.get_width() * 0.5)), int(round(dm["y"] - p_surf.get_height() * 0.5))))

        if self.dice_floor is not None:
            self.dice_floor.draw(screen)
        if self.sacrifice_spike is not None:
            self.sacrifice_spike.draw(screen)
        if self.trapdoor_rect is not None:
            pygame.draw.rect(screen, (216, 216, 216), self.trapdoor_rect.inflate(8, 8), border_radius=8)
            pygame.draw.rect(screen, (10, 10, 10), self.trapdoor_rect, border_radius=6)
            for ry in range(self.trapdoor_rect.top + 8, self.trapdoor_rect.bottom - 4, 9):
                pygame.draw.line(screen, (148, 148, 148), (self.trapdoor_rect.left + 8, ry), (self.trapdoor_rect.right - 8, ry), 2)
        if self.victory_portal_rect is not None:
            vcx, vcy = self.victory_portal_rect.center
            pulse = 0.5 + 0.5 * math.sin(time_acc * 0.14)
            step = int(clamp(round(pulse * 5.0), 0, 5))
            p_spr = _get_portal_sprite(step)
            screen.blit(p_spr, (vcx - p_spr.get_width() // 2, vcy - p_spr.get_height() // 2))

        for obs in self.obstacles:
            if obs.kind in ("pit", "spike"):
                obs.draw(screen, self.theme, time_acc, light_sources=None)

    def draw_objects(self, screen, time_acc=0.0, light_sources=None):
        """Draw standing obstacles, monoliths, NPCs, doors, shopkeepers, machines, and beggars ABOVE floor shadows."""
        if light_sources is None:
            light_sources = self.get_dynamic_light_sources()
        for rem in getattr(self, "remains", ()):
            rem.draw(screen)
        for bn in getattr(self, "benches", ()):
            bn.draw(screen, time_acc=time_acc)
        for ch in getattr(self, "chests", ()):
            ch.draw(screen, time_acc=time_acc)
        for obs in self.obstacles:
            if obs.kind not in ("pit", "spike"):
                obs.draw(screen, self.theme, time_acc, light_sources=light_sources)
        for mon in self.monoliths:
            mon.draw(screen)
        for npc in self.mystical_npcs:
            npc.draw(screen)
        is_curse_room = self.room_type == "curse"
        for door in self.doors.values():
            door.draw(screen, self.cleared, force_curse_spikes=is_curse_room)
        if self.devil_door is not None:
            self.devil_door.draw(screen, True, force_curse_spikes=False)
        for sk in self.shopkeepers:
            sk.draw(screen)
        for m in self.machines:
            m.draw(screen)
        for b in self.beggars:
            b.draw(screen)

    def draw_floor_tactical(self, screen, time_acc=0.0):
        """Draw floor hazard pools and crisp enemy/boss telegraph warnings beneath standing entities."""
        for hz in getattr(self, "floor_hazards", ()):
            if getattr(hz, "alive", True):
                hz.draw(screen, time_acc=time_acc)
        for en in self.enemies:
            if getattr(en, "alive", False) and hasattr(en, "draw_floor_telegraph"):
                en.draw_floor_telegraph(screen)
        for b in self.bosses:
            if getattr(b, "alive", False) and hasattr(b, "draw_floor_telegraph"):
                b.draw_floor_telegraph(screen)

    def draw(self, screen, time_acc=0.0, light_sources=None, draw_dust=True):
        self.draw_floor(screen, time_acc=time_acc, draw_dust=draw_dust)
        self.draw_floor_tactical(screen, time_acc=time_acc)
        self.draw_objects(screen, time_acc=time_acc, light_sources=light_sources)


_WIDE_BACKDROP_CACHE = register_render_cache({})


def draw_wide_backdrop(screen, view_w, world_ox, theme=None, extra_pad=28):
    if world_ox <= 0 or view_w <= SCREEN_WIDTH:
        return
    th = theme if isinstance(theme, dict) else get_floor_theme(1)
    bg = gray(th.get("bg", (8, 8, 8)))
    wall = gray(th.get("wall", (14, 14, 14)))
    wall_top = gray(th.get("wall_top", (30, 30, 30)))
    wall_trim = gray(th.get("wall_trim", (74, 74, 74)))
    pad = max(0, int(extra_pad))
    key = (int(view_w), int(world_ox), pad, int(bg[0]), int(wall[0]), int(wall_top[0]), int(wall_trim[0]))
    cached = _WIDE_BACKDROP_CACHE.get(key)
    if cached is not None:
        left_wing, right_wing = cached
        screen.blit(left_wing, (0, 0))
        screen.blit(right_wing, (max(0, world_ox + SCREEN_WIDTH - pad), 0))
        return

    _prune_cache(_WIDE_BACKDROP_CACHE, 24)
    wing_w = world_ox + pad
    right_x = max(0, world_ox + SCREEN_WIDTH - pad)
    right_w = max(1, view_w - right_x)

    def _build_wing(w_px, is_right):
        s = pygame.Surface((max(1, w_px), SCREEN_HEIGHT))
        s.fill(bg)
        rng = random.Random(4201 if not is_right else 4202)

        # Layer 1 (Back depth): larger chiseled stone masonry blocks
        brick_w = 72
        brick_h = 44
        for row_i, by in enumerate(range(0, SCREEN_HEIGHT, brick_h)):
            shift = (row_i % 2) * (brick_w // 2)
            for bx in range(-shift, w_px, brick_w):
                lum = int(clamp(bg[0] + 7 + rng.randint(-2, 6), 6, 40))
                rc = pygame.Rect(bx + 2, by + 2, brick_w - 4, brick_h - 4)
                pygame.draw.rect(s, (lum, lum, lum), rc, border_radius=4)
                hi = min(58, lum + 9)
                lo = max(4, lum - 5)
                pygame.draw.line(s, (hi, hi, hi), (rc.left + 3, rc.top + 1), (rc.right - 3, rc.top + 1), 1)
                pygame.draw.line(s, (lo, lo, lo), (rc.left + 3, rc.bottom - 1), (rc.right - 3, rc.bottom - 1), 1)

        # Layer 2 (Foreground relief): stepped inner stone buttress wall framing the dungeon chamber
        inner_span = min(w_px, max(44, int((w_px - pad) * 0.48) + pad))
        layer_x = 0 if is_right else max(0, w_px - inner_span)
        fg_bw = 62
        fg_bh = 38
        for row_i, by in enumerate(range(0, SCREEN_HEIGHT, fg_bh)):
            shift = ((row_i + 1) % 2) * (fg_bw // 2)
            for bx in range(layer_x - shift, layer_x + inner_span, fg_bw):
                x0 = max(layer_x, bx + 2)
                x1 = min(layer_x + inner_span, bx + fg_bw - 2)
                if x1 - x0 < 10:
                    continue
                lum = int(clamp(wall[0] + 8 + rng.randint(-2, 5), 10, 48))
                rc = pygame.Rect(x0, by + 2, x1 - x0, fg_bh - 4)
                pygame.draw.rect(s, (lum, lum, lum), rc, border_radius=3)
                hi = min(68, lum + 11)
                pygame.draw.line(s, (hi, hi, hi), (rc.left + 2, rc.top + 1), (rc.right - 2, rc.top + 1), 1)

        # Architectural pilaster molding separating outer masonry from the stepped inner course
        pil_x = (layer_x + inner_span - 8) if is_right else layer_x
        pygame.draw.rect(s, (max(8, wall[0]), max(8, wall[0]), max(8, wall[0])), (pil_x, 0, 8, SCREEN_HEIGHT))
        pygame.draw.line(s, (min(88, wall_trim[0]), min(88, wall_trim[0]), min(88, wall_trim[0])), (pil_x, 0), (pil_x, SCREEN_HEIGHT), 1)
        pygame.draw.line(s, (min(88, wall_trim[0]), min(88, wall_trim[0]), min(88, wall_trim[0])), (pil_x + 7, 0), (pil_x + 7, SCREEN_HEIGHT), 1)

        # Soft vignette gradient toward the outer screen edges via 1px strip scaled vertically
        strip = pygame.Surface((max(1, w_px), 1), pygame.SRCALPHA)
        visible_w = max(1, w_px - pad)
        for x in range(w_px):
            if is_right:
                dist_edge = max(0, w_px - 1 - x)
            else:
                dist_edge = max(0, x)
            outer_t = 1.0 - min(1.0, dist_edge / float(visible_w))
            a = int(clamp(16 + (outer_t ** 1.4) * 124, 0, 155))
            strip.set_at((x, 0), (bg[0], bg[1], bg[2], a))
        fade = pygame.transform.scale(strip, (max(1, w_px), SCREEN_HEIGHT))
        s.blit(fade, (0, 0))
        seam_x = pad if is_right else max(0, w_px - 1 - pad)
        seam_s = pygame.Surface((2, SCREEN_HEIGHT), pygame.SRCALPHA)
        seam_s.fill((wall_top[0], wall_top[1], wall_top[2], 96))
        s.blit(seam_s, (seam_x, 0))
        return _finalize_surf(s)

    pair = (_build_wing(wing_w, False), _build_wing(right_w, True))
    _WIDE_BACKDROP_CACHE[key] = pair
    screen.blit(pair[0], (0, 0))
    screen.blit(pair[1], (right_x, 0))

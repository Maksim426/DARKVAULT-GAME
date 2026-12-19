import json
import math
import os
import shutil
import sys
import tempfile
import threading
import pygame
import pygame.gfxdraw

try:
    from PIL import Image, ImageFilter
    HAS_PIL = True
except Exception:
    Image = None
    ImageFilter = None
    HAS_PIL = False

BASE_WIDTH = 1280
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60
APP_AUTHOR = "WeaveNode Lab"
GAME_VERSION_SEMVER = "2.7.0"
GAME_VERSION = "Alpha 2.7"
TITLE = f"Подземелье Тьмы · DarkVault {GAME_VERSION}"

_VIEW_WIDTH = BASE_WIDTH


def get_view_width():
    return _VIEW_WIDTH


def get_view_size():
    return (_VIEW_WIDTH, SCREEN_HEIGHT)


def get_world_offset_x():
    return max(0, (_VIEW_WIDTH - BASE_WIDTH) // 2)


def set_view_width(width):
    global _VIEW_WIDTH
    nw = int(clamp(round(float(width) / 8.0) * 8, BASE_WIDTH, 1840))
    changed = nw != _VIEW_WIDTH
    _VIEW_WIDTH = nw
    return changed

TARGET_FLOOR_COUNT = 5

ROOM_MARGIN_X = 84
ROOM_MARGIN_Y = 72
PLAYABLE_LEFT = 84
PLAYABLE_RIGHT = 1196
PLAYABLE_TOP = 88
PLAYABLE_BOTTOM = 648
DOOR_WIDTH = 86
DOOR_THICKNESS = 26

BLACK = (5, 5, 5)
WHITE = (245, 245, 245)

GAME_MODES = [
    "classic",
    "fading_light",
    "endless_abyss",
    "free_roam",
    "boss_rush",
    "chaos_draft",
    "glass_cannon",
    "eclipse_curse",
    "ricochet_arena",
    "vampire_pact",
    "pact_run",
    "dark_trial",
    "symbiosis",
    "abyss_echo",
]

ENDLESS_MODIFIERS = [
    {"id": "ashen_mist", "ru": "Пепельный туман", "en": "Ashen Mist", "ambient_mult": 0.85, "hp_mult": 1.15, "spd_mult": 1.04},
    {"id": "abyss_frenzy", "ru": "Ярость Бездны", "en": "Abyssal Frenzy", "ambient_mult": 0.95, "hp_mult": 1.10, "spd_mult": 1.12},
    {"id": "stone_curse", "ru": "Проклятие камня", "en": "Stone Curse", "ambient_mult": 0.82, "hp_mult": 1.25, "spd_mult": 1.00},
    {"id": "echo_of_void", "ru": "Эхо Пустоты", "en": "Echo of the Void", "ambient_mult": 0.78, "hp_mult": 1.20, "spd_mult": 1.08},
]

FLOOR_THEMES = {
    1: {
        "bg": (16, 16, 16),
        "floor_a": (56, 56, 56),
        "floor_b": (46, 46, 46),
        "floor_speck": (76, 76, 76),
        "wall": (28, 28, 28),
        "wall_top": (60, 60, 60),
        "wall_trim": (108, 108, 108),
        "wall_inner": (128, 128, 128),
        "rock": (106, 106, 106),
        "rock_hi": (156, 156, 156),
        "poop": (114, 114, 114),
        "pit": (6, 6, 6),
        "fog": (168, 168, 168),
        "ambient": 0.52,
        "tile_style": "ashlar",
    },
    2: {
        "bg": (14, 14, 14),
        "floor_a": (50, 50, 50),
        "floor_b": (40, 40, 40),
        "floor_speck": (70, 70, 70),
        "wall": (25, 25, 25),
        "wall_top": (54, 54, 54),
        "wall_trim": (98, 98, 98),
        "wall_inner": (118, 118, 118),
        "rock": (98, 98, 98),
        "rock_hi": (148, 148, 148),
        "poop": (106, 106, 106),
        "pit": (6, 6, 6),
        "fog": (156, 156, 156),
        "ambient": 0.48,
        "tile_style": "cobbled",
    },
    3: {
        "bg": (13, 13, 13),
        "floor_a": (46, 46, 46),
        "floor_b": (36, 36, 36),
        "floor_speck": (64, 64, 64),
        "wall": (22, 22, 22),
        "wall_top": (48, 48, 48),
        "wall_trim": (92, 92, 92),
        "wall_inner": (112, 112, 112),
        "rock": (92, 92, 92),
        "rock_hi": (140, 140, 140),
        "poop": (100, 100, 100),
        "pit": (5, 5, 5),
        "fog": (148, 148, 148),
        "ambient": 0.45,
        "tile_style": "catacomb",
    },
    4: {
        "bg": (11, 11, 11),
        "floor_a": (42, 42, 42),
        "floor_b": (33, 33, 33),
        "floor_speck": (60, 60, 60),
        "wall": (20, 20, 20),
        "wall_top": (44, 44, 44),
        "wall_trim": (86, 86, 86),
        "wall_inner": (106, 106, 106),
        "rock": (88, 88, 88),
        "rock_hi": (134, 134, 134),
        "poop": (96, 96, 96),
        "pit": (4, 4, 4),
        "fog": (140, 140, 140),
        "ambient": 0.42,
        "tile_style": "obsidian",
    },
    5: {
        "bg": (10, 10, 10),
        "floor_a": (38, 38, 38),
        "floor_b": (29, 29, 29),
        "floor_speck": (56, 56, 56),
        "wall": (18, 18, 18),
        "wall_top": (40, 40, 40),
        "wall_trim": (82, 82, 82),
        "wall_inner": (102, 102, 102),
        "rock": (84, 84, 84),
        "rock_hi": (130, 130, 130),
        "poop": (92, 92, 92),
        "pit": (4, 4, 4),
        "fog": (132, 132, 132),
        "ambient": 0.40,
        "tile_style": "abyss",
    },
}


def get_floor_theme(level):
    lv = int(level)
    if lv in FLOOR_THEMES:
        return dict(FLOOR_THEMES[lv])
    base = dict(FLOOR_THEMES[((lv - 1) % 5) + 1])
    depth_shift = min(6, max(0, lv - 5))
    base["ambient"] = max(0.34, base["ambient"] - depth_shift * 0.009)
    return base


ROOM_COLOR_SCHEMES = {
    "start": {"floor_a": (56, 56, 56), "floor_b": (46, 46, 46), "wall": (28, 28, 28), "trim": (110, 110, 110), "accent": (232, 232, 232)},
    "normal": {"floor_a": (52, 52, 52), "floor_b": (42, 42, 42), "wall": (26, 26, 26), "trim": (100, 100, 100), "accent": (204, 204, 204)},
    "boss": {"floor_a": (44, 44, 44), "floor_b": (34, 34, 34), "wall": (20, 20, 20), "trim": (122, 122, 122), "accent": (244, 244, 244)},
    "miniboss": {"floor_a": (46, 46, 46), "floor_b": (36, 36, 36), "wall": (22, 22, 22), "trim": (114, 114, 114), "accent": (234, 234, 234)},
    "treasure": {"floor_a": (62, 62, 62), "floor_b": (52, 52, 52), "wall": (32, 32, 32), "trim": (138, 138, 138), "accent": (250, 250, 250)},
    "shop": {"floor_a": (62, 62, 62), "floor_b": (54, 54, 54), "wall": (34, 34, 34), "trim": (130, 130, 130), "accent": (242, 242, 242)},
    "curse": {"floor_a": (40, 40, 40), "floor_b": (30, 30, 30), "wall": (18, 18, 18), "trim": (116, 116, 116), "accent": (224, 224, 224)},
    "arcade": {"floor_a": (56, 56, 56), "floor_b": (46, 46, 46), "wall": (28, 28, 28), "trim": (120, 120, 120), "accent": (242, 242, 242)},
    "sacrifice": {"floor_a": (46, 46, 46), "floor_b": (36, 36, 36), "wall": (22, 22, 22), "trim": (118, 118, 118), "accent": (244, 244, 244)},
    "library": {"floor_a": (58, 58, 58), "floor_b": (48, 48, 48), "wall": (30, 30, 30), "trim": (130, 130, 130), "accent": (238, 238, 238)},
    "dice": {"floor_a": (56, 56, 56), "floor_b": (46, 46, 46), "wall": (29, 29, 29), "trim": (126, 126, 126), "accent": (246, 246, 246)},
    "secret": {"floor_a": (48, 48, 48), "floor_b": (38, 38, 38), "wall": (24, 24, 24), "trim": (108, 108, 108), "accent": (228, 228, 228)},
    "devil": {"floor_a": (38, 38, 38), "floor_b": (28, 28, 28), "wall": (16, 16, 16), "trim": (128, 128, 128), "accent": (250, 250, 250)},
}

PALETTE = {
    "bg_dark": (5, 5, 5),
    "panel_bg": (15, 15, 15),
    "panel_border": (84, 84, 84),
    "text_main": (244, 244, 244),
    "text_muted": (168, 168, 168),
    "text_dim": (112, 112, 112),
    "accent": (240, 240, 240),
    "accent_soft": (196, 196, 196),
    "heart_full": (238, 238, 238),
    "heart_empty": (46, 46, 46),
    "soul_heart": (198, 198, 198),
    "black_heart": (36, 36, 36),
    "coin": (224, 224, 224),
    "bomb": (164, 164, 164),
    "key": (210, 210, 210),
    "hud_bar": (14, 14, 14),
    "shots": (246, 246, 246),
    "shots_rim": (26, 26, 26),
    "enemy_shot": (22, 22, 22),
    "enemy_shot_rim": (244, 244, 244),
}

ENEMY_BASE_STATS = {
    "fly": {"hp": 10, "speed": 2.0, "radius": 13},
    "spider": {"hp": 12, "speed": 3.0, "radius": 13},
    "pooter": {"hp": 14, "speed": 1.4, "radius": 15},
    "gaper": {"hp": 22, "speed": 2.0, "radius": 17},
    "maggot": {"hp": 18, "speed": 2.1, "radius": 14},
    "clot": {"hp": 26, "speed": 1.3, "radius": 16},
    "hopper": {"hp": 20, "speed": 3.4, "radius": 15},
    "horf": {"hp": 22, "speed": 0.4, "radius": 17},
    "bony": {"hp": 28, "speed": 1.6, "radius": 16},
    "vis": {"hp": 34, "speed": 1.2, "radius": 19},
    "boil": {"hp": 28, "speed": 0.0, "radius": 18},
    "leech": {"hp": 20, "speed": 2.8, "radius": 13},
    "shadow_weaver": {"hp": 32, "speed": 2.3, "radius": 17},
    "whispering_phantom": {"hp": 28, "speed": 2.4, "radius": 16},
    "mimic_double": {"hp": 38, "speed": 2.9, "radius": 18},
    "many_eyed_watcher": {"hp": 40, "speed": 1.35, "radius": 19},
    "ash_stalker": {"hp": 26, "speed": 3.2, "radius": 15},
    "obsidian_automaton": {"hp": 38, "speed": 0.95, "radius": 19},
    "thread_serpent": {"hp": 30, "speed": 2.7, "radius": 14},
    "abyss_leaper": {"hp": 28, "speed": 2.9, "radius": 17},
    "mortar_cultist": {"hp": 26, "speed": 1.25, "radius": 16},
    "cinder_bomber": {"hp": 24, "speed": 2.35, "radius": 15},
    "pulse_sentinel": {"hp": 36, "speed": 1.1, "radius": 18},
    "mirage_stalker": {"hp": 30, "speed": 2.8, "radius": 16},
    "vortex_mage": {"hp": 32, "speed": 1.35, "radius": 17},
    "chain_warden": {"hp": 38, "speed": 1.75, "radius": 18},
}

def is_android_apk():
    """Return True when running from an APK build containing the build-time android_build.json marker."""
    try:
        marker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "android_build.json")
        return os.path.isfile(marker)
    except Exception:
        return False


def is_android():
    return (
        is_android_apk()
        or "ANDROID_ARGUMENT" in os.environ
        or "ANDROID_PRIVATE" in os.environ
        or "ANDROID_BOOTLOGO" in os.environ
        or "ANDROID_ROOT" in os.environ
        or "ANDROID_DATA" in os.environ
        or "ANDROID_STORAGE" in os.environ
        or "P4A_BOOTSTRAP" in os.environ
        or sys.platform == "android"
    )


_CACHED_USER_DATA_DIR = None


def _migrate_legacy_linux_data(legacy_dir, target_dir):
    """Non-destructively copy legacy user files out of the Linux app install directory."""
    if not legacy_dir or not target_dir or os.path.abspath(legacy_dir) == os.path.abspath(target_dir):
        return
    if not os.path.isdir(legacy_dir):
        return
    import shutil

    user_items = (
        "accounts.json",
        "accounts.json.bak",
        "user_settings.json",
        "user_settings.json.bak",
        "save_slot_1.json",
        "save_slot_1.json.bak",
        "save_slot_2.json",
        "save_slot_2.json.bak",
        "save_slot_3.json",
        "save_slot_3.json.bak",
        "mods_config.json",
        "ai_agent_config.json",
        "quests_state.json",
        "shared_seeds.json",
        "crash_log.txt",
    )
    for fn in user_items:
        src = os.path.join(legacy_dir, fn)
        dst = os.path.join(target_dir, fn)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except Exception:
                pass
    for sub in ("backups", "mods"):
        src_sub = os.path.join(legacy_dir, sub)
        dst_sub = os.path.join(target_dir, sub)
        if os.path.isdir(src_sub) and not os.path.exists(dst_sub):
            try:
                shutil.copytree(src_sub, dst_sub)
            except Exception:
                pass


_DATA_DIR_LOCK = threading.Lock()


def get_user_data_dir():
    global _CACHED_USER_DATA_DIR
    with _DATA_DIR_LOCK:
        if _CACHED_USER_DATA_DIR and os.path.isdir(_CACHED_USER_DATA_DIR):
            return _CACHED_USER_DATA_DIR

        candidates = []
        legacy_dirs = []
        if is_android():
            android_private = os.environ.get("ANDROID_PRIVATE", "").strip()
            android_arg = os.environ.get("ANDROID_ARGUMENT", "").strip()
            if android_private:
                parent_private = os.path.dirname(os.path.normpath(android_private))
                if parent_private and os.path.basename(os.path.normpath(android_private)) == "app":
                    candidates.append(os.path.join(parent_private, "darkvault_data"))
                    legacy_dirs.append(os.path.join(android_private, "darkvault_data"))
                candidates.append(os.path.join(android_private, "darkvault_data"))
                candidates.append(android_private)
            if android_arg:
                candidates.append(os.path.join(android_arg, "darkvault_data"))
            base = android_private or android_arg or os.path.dirname(os.path.abspath(__file__))
            candidates.append(os.path.join(base, "darkvault_data"))
            candidates.append(base)
        else:
            if sys.platform == "win32":
                base = os.environ.get("APPDATA") or os.path.expanduser("~")
                candidates.append(os.path.join(base, "DarkVault"))
            else:
                # Linux & POSIX: separate user saves/settings from ~/.local/share/DarkVault install dir
                xdg_data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
                legacy_dirs.append(os.path.join(xdg_data, "DarkVault"))
                candidates.append(os.path.join(xdg_data, "DarkVaultData"))
                xdg_cfg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
                candidates.append(os.path.join(xdg_cfg, "DarkVault"))
                candidates.append(os.path.join(os.path.expanduser("~"), ".darkvault"))

            game_dir = os.path.dirname(os.path.abspath(__file__))
            candidates.append(game_dir)
            if getattr(sys, "frozen", False) and getattr(sys, "executable", None):
                candidates.append(os.path.dirname(os.path.abspath(sys.executable)))
            user_name = os.environ.get("USER", os.environ.get("USERNAME", "user"))
            candidates.append(os.path.join(tempfile.gettempdir(), f"DarkVault_{user_name}"))

        probe_name = f".dv_test_rw_{os.getpid()}_{threading.get_ident()}"
        for cand in candidates:
            try:
                os.makedirs(cand, exist_ok=True)
                test_path = os.path.join(cand, probe_name)
                with open(test_path, "w", encoding="utf-8") as tf:
                    tf.write("rw_ok")
                if os.path.exists(test_path):
                    os.remove(test_path)
                for leg_dir in legacy_dirs:
                    if leg_dir and os.path.isdir(leg_dir):
                        _migrate_legacy_linux_data(leg_dir, cand)
                _CACHED_USER_DATA_DIR = cand
                return cand
            except Exception:
                continue

        fallback = os.path.dirname(os.path.abspath(__file__))
        _CACHED_USER_DATA_DIR = fallback
        return fallback


def append_crash_log(title, details):
    """Safely append a crash report to crash_log.txt with automatic size rotation."""
    try:
        import time as _time

        data_dir = get_user_data_dir()
        os.makedirs(data_dir, exist_ok=True)
        log_path = os.path.join(data_dir, "crash_log.txt")
        if os.path.isfile(log_path) and os.path.getsize(log_path) > 262144:
            bak = log_path + ".old"
            try:
                if os.path.exists(bak):
                    os.remove(bak)
                os.replace(log_path, bak)
            except Exception:
                pass
        stamp = _time.strftime("%Y-%m-%d %H:%M:%S")
        entry = (
            f"\n[{stamp}] [{sys.platform}] {title}\n"
            f"{str(details).rstrip()}\n"
            + ("-" * 60)
            + "\n"
        )
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(entry)
        return log_path
    except Exception:
        return ""


_CRASH_HOOKS_INSTALLED = False
_PREV_SYS_EXCEPTHOOK = None
_FAULTHANDLER_FH = None


def install_global_exception_hooks(force: bool = False):
    """Install global sys.excepthook, threading.excepthook, and faulthandler crash dump."""
    global _CRASH_HOOKS_INSTALLED, _PREV_SYS_EXCEPTHOOK, _FAULTHANDLER_FH
    if _CRASH_HOOKS_INSTALLED and not force:
        return
    import traceback as _tb

    if _PREV_SYS_EXCEPTHOOK is None:
        _PREV_SYS_EXCEPTHOOK = sys.excepthook

    def _on_uncaught_exc(exc_type, exc_value, exc_tb):
        if isinstance(exc_value, (KeyboardInterrupt, SystemExit)) or issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            if callable(_PREV_SYS_EXCEPTHOOK):
                _PREV_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)
            return
        try:
            tb_txt = "".join(_tb.format_exception(exc_type, exc_value, exc_tb))
            append_crash_log(f"Unhandled {getattr(exc_type, '__name__', 'Exception')}: {exc_value}", tb_txt)
        except Exception:
            pass
        if callable(_PREV_SYS_EXCEPTHOOK) and _PREV_SYS_EXCEPTHOOK is not _on_uncaught_exc:
            try:
                _PREV_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)
            except Exception:
                pass

    sys.excepthook = _on_uncaught_exc

    if hasattr(threading, "excepthook"):
        def _on_thread_exc(args):
            try:
                tb_txt = "".join(_tb.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
                append_crash_log(f"Thread error ({getattr(args.thread, 'name', 'worker')})", tb_txt)
            except Exception:
                pass

        threading.excepthook = _on_thread_exc

    try:
        import faulthandler as _fh

        if _FAULTHANDLER_FH is None:
            fh_path = os.path.join(get_user_data_dir(), "faulthandler.log")
            if os.path.isfile(fh_path) and os.path.getsize(fh_path) > 131072:
                try:
                    os.replace(fh_path, fh_path + ".old")
                except Exception:
                    pass
            _FAULTHANDLER_FH = open(fh_path, "a", encoding="utf-8")
            _fh.enable(file=_FAULTHANDLER_FH, all_threads=True)
    except Exception:
        pass

    _CRASH_HOOKS_INSTALLED = True


def _boot_marker_path():
    return os.path.join(get_user_data_dir(), ".boot_in_progress")


def was_unclean_boot():
    try:
        return os.path.isfile(_boot_marker_path())
    except Exception:
        return False


def mark_boot_start():
    try:
        p = _boot_marker_path()
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("1")
    except Exception:
        pass


def clear_boot_marker():
    try:
        p = _boot_marker_path()
        if os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def apply_safe_boot_settings():
    """Reset display/risky flags to safe windowed defaults after an unclean startup crash."""
    GAME_SETTINGS["fullscreen"] = False
    GAME_SETTINGS["resolution"] = "auto"
    GAME_SETTINGS["wide_mode"] = "auto"
    GAME_SETTINGS["effects_quality"] = "medium"
    GAME_SETTINGS["coop_enabled"] = False
    try:
        save_user_settings()
    except Exception:
        pass


_SETTINGS_PATH = os.path.join(get_user_data_dir(), "user_settings.json")
_INITIAL_SETTINGS_PATH = _SETTINGS_PATH


def get_settings_path():
    if _SETTINGS_PATH and _SETTINGS_PATH != _INITIAL_SETTINGS_PATH:
        return _SETTINGS_PATH
    return os.path.join(get_user_data_dir(), "user_settings.json")

EFFECTS_CHOICES = ("low", "medium", "high", "ultra")
EFFECTS_PRESETS = {
    "low": {
        "light_w": 256,
        "light_h": 144,
        "shadows": False,
        "dust_mult": 0.18,
        "max_particles": 40,
        "glow": False,
        "vignette": False,
        "bloom": False,
        "god_rays": False,
        "film_grain": False,
        "rim_light": False,
        "ambient_bias": 24,
        "vignette_mult": 0.0,
        "shadow_sec_mult": 0.0,
        "smooth_scale": False,
    },
    "medium": {
        "light_w": 512,
        "light_h": 288,
        "shadows": True,
        "dust_mult": 0.60,
        "max_particles": 95,
        "glow": True,
        "vignette": True,
        "bloom": False,
        "god_rays": False,
        "film_grain": False,
        "rim_light": False,
        "ambient_bias": 4,
        "vignette_mult": 0.78,
        "shadow_sec_mult": 0.58,
        "smooth_scale": True,
    },
    "high": {
        "light_w": 960,
        "light_h": 540,
        "shadows": True,
        "dust_mult": 1.15,
        "max_particles": 180,
        "glow": True,
        "vignette": True,
        "bloom": False,
        "god_rays": False,
        "film_grain": False,
        "rim_light": True,
        "ambient_bias": -8,
        "vignette_mult": 1.04,
        "shadow_sec_mult": 0.72,
        "smooth_scale": True,
    },
    "ultra": {
        "light_w": 1280,
        "light_h": 720,
        "shadows": True,
        "dust_mult": 1.75,
        "max_particles": 280,
        "glow": True,
        "vignette": True,
        "bloom": True,
        "god_rays": True,
        "film_grain": True,
        "rim_light": True,
        "ambient_bias": -16,
        "vignette_mult": 1.24,
        "shadow_sec_mult": 0.82,
        "smooth_scale": True,
    },
}

RESOLUTION_CHOICES = ("auto", "854x480", "960x540", "1280x720", "1600x900", "1920x1080", "2560x1440")
UI_SCALE_CHOICES = ("auto", "standard", "phone")
WIDE_MODE_CHOICES = ("auto", "16:9", "19.5:9", "20:9", "21:9")
TOUCH_LAYOUT_PRESETS = ("wide", "raised", "custom")
_WIDE_RATIOS = {
    "16:9": 1280,
    "19.5:9": 1560,
    "20:9": 1600,
    "21:9": 1680,
}

KEYBIND_ACTIONS = (
    "up",
    "down",
    "left",
    "right",
    "fire_up",
    "fire_down",
    "fire_left",
    "fire_right",
    "dash",
    "jump",
    "stealth",
    "melee",
    "bomb",
    "relic",
    "quests",
)

DEFAULT_KEYBINDS = {
    "up": int(getattr(pygame, "K_w", 119)),
    "down": int(getattr(pygame, "K_s", 115)),
    "left": int(getattr(pygame, "K_a", 97)),
    "right": int(getattr(pygame, "K_d", 100)),
    "fire_up": int(getattr(pygame, "K_UP", 1073741906)),
    "fire_down": int(getattr(pygame, "K_DOWN", 1073741905)),
    "fire_left": int(getattr(pygame, "K_LEFT", 1073741904)),
    "fire_right": int(getattr(pygame, "K_RIGHT", 1073741903)),
    "dash": int(getattr(pygame, "K_LSHIFT", 1073742049)),
    "jump": int(getattr(pygame, "K_f", 102)),
    "stealth": int(getattr(pygame, "K_v", 118)),
    "melee": int(getattr(pygame, "K_x", 120)),
    "bomb": int(getattr(pygame, "K_e", 101)),
    "relic": int(getattr(pygame, "K_SPACE", 32)),
    "quests": int(getattr(pygame, "K_TAB", 9)),
}

_FALLBACK_KEY_NAMES = {
    9: "TAB",
    32: "SPACE",
    97: "A",
    98: "B",
    99: "C",
    100: "D",
    101: "E",
    102: "F",
    103: "G",
    113: "Q",
    114: "R",
    115: "S",
    118: "V",
    119: "W",
    120: "X",
    122: "Z",
    1073741903: "RIGHT",
    1073741904: "LEFT",
    1073741905: "DOWN",
    1073741906: "UP",
    1073742049: "LSHIFT",
    1073742053: "RSHIFT",
}

_DESKTOP_BOUNDS = (0, 0)


def capture_desktop_bounds():
    global _DESKTOP_BOUNDS
    try:
        if pygame.display.get_init():
            if hasattr(pygame.display, "get_desktop_sizes"):
                sizes = pygame.display.get_desktop_sizes()
                if sizes and len(sizes[0]) >= 2:
                    dw, dh = int(sizes[0][0] or 0), int(sizes[0][1] or 0)
                    if dw >= 320 and dh >= 240:
                        _DESKTOP_BOUNDS = (dw, dh)
                        return _DESKTOP_BOUNDS
            if _DESKTOP_BOUNDS[0] <= 0 or _DESKTOP_BOUNDS[1] <= 0:
                info = pygame.display.Info()
                cw = int(getattr(info, "current_w", 0) or 0)
                ch = int(getattr(info, "current_h", 0) or 0)
                if cw >= 320 and ch >= 240:
                    _DESKTOP_BOUNDS = (cw, ch)
    except Exception:
        pass
    return _DESKTOP_BOUNDS


def get_desktop_bounds():
    return _DESKTOP_BOUNDS


def get_native_display_size(fallback=(1280, 720)):
    """Return physical monitor resolution, preferring captured desktop bounds on desktop and live Info on Android."""
    if is_android():
        try:
            if pygame.display.get_init():
                info = pygame.display.Info()
                cw = int(getattr(info, "current_w", 0) or 0)
                ch = int(getattr(info, "current_h", 0) or 0)
                if cw >= 320 and ch >= 240:
                    return (cw, ch)
        except Exception:
            pass
    try:
        if pygame.display.get_init() and hasattr(pygame.display, "get_desktop_sizes"):
            sizes = pygame.display.get_desktop_sizes()
            if sizes and len(sizes[0]) >= 2:
                dw, dh = int(sizes[0][0] or 0), int(sizes[0][1] or 0)
                if dw >= 320 and dh >= 240:
                    return (dw, dh)
    except Exception:
        pass
    bw, bh = _DESKTOP_BOUNDS
    if bw >= 320 and bh >= 240:
        return (bw, bh)
    try:
        if pygame.display.get_init():
            info = pygame.display.Info()
            cw = int(getattr(info, "current_w", 0) or 0)
            ch = int(getattr(info, "current_h", 0) or 0)
            if cw >= 320 and ch >= 240:
                return (cw, ch)
    except Exception:
        pass
    return tuple(fallback)


GAME_SETTINGS = {
    "language": "ru",
    "sound_enabled": True,
    "music_enabled": True,
    "music_track": 0,
    "shake_enabled": True,
    "show_fps": False,
    "fullscreen": False,
    "console_enabled": False,
    "touch_controls": "auto",
    "touch_layout_preset": "wide",
    "touch_custom_offsets": {},
    "effects_quality": "medium" if is_android() else "high",
    "resolution": "auto",
    "ui_scale": "auto",
    "wide_mode": "auto",
    "coop_enabled": False,
    "p2_hero_id": "magdalene",
    "shared_seed": "DV-GENESIS-001",
    "github_token": "",
    "keybinds": dict(DEFAULT_KEYBINDS),
}


_CYRILLIC_TO_LATIN_CHAR = {
    "й": "q", "ц": "w", "у": "e", "к": "r", "е": "t", "н": "y", "г": "u", "ш": "i", "щ": "o", "з": "p",
    "х": "[", "ъ": "]", "ф": "a", "ы": "s", "в": "d", "а": "f", "п": "g", "р": "h", "о": "j", "л": "k",
    "д": "l", "ж": ";", "э": "'", "я": "z", "ч": "x", "с": "c", "м": "v", "и": "b", "т": "n", "ь": "m",
    "б": ",", "ю": ".", "ё": "`",
}
_CYRILLIC_TO_LATIN_KEY = {}
for _cyr, _lat in list(_CYRILLIC_TO_LATIN_CHAR.items()):
    _lat_code = ord(_lat)
    _CYRILLIC_TO_LATIN_KEY[ord(_cyr)] = _lat_code
    _CYRILLIC_TO_LATIN_KEY[ord(_cyr.upper())] = _lat_code


def normalize_key_code(key_code, scancode=None):
    """Normalize keyboard keycodes across Latin/Cyrillic layouts and uppercase keysyms."""
    try:
        code = int(key_code)
    except Exception:
        code = 0
    if code in _CYRILLIC_TO_LATIN_KEY:
        code = _CYRILLIC_TO_LATIN_KEY[code]
    elif 65 <= code <= 90:
        code = code + 32
    if code <= 0 and scancode is not None:
        try:
            if hasattr(pygame, "key") and hasattr(pygame.key, "get_key_from_scancode"):
                mapped = int(pygame.key.get_key_from_scancode(int(scancode)))
                if mapped in _CYRILLIC_TO_LATIN_KEY:
                    mapped = _CYRILLIC_TO_LATIN_KEY[mapped]
                elif 65 <= mapped <= 90:
                    mapped = mapped + 32
                if mapped > 0:
                    code = mapped
        except Exception:
            pass
    return code if code > 0 else 0


def get_keybind(action):
    kmap = GAME_SETTINGS.get("keybinds")
    if isinstance(kmap, dict) and action in kmap:
        try:
            norm = normalize_key_code(kmap[action])
            if norm > 0:
                return norm
        except Exception:
            pass
    return int(DEFAULT_KEYBINDS.get(action, 0))


def is_key_bound_to_any(key_code, exclude_actions=()):
    code = normalize_key_code(key_code)
    if code <= 0:
        return False
    excl = set(exclude_actions or ())
    for act in KEYBIND_ACTIONS:
        if act in excl:
            continue
        if get_keybind(act) == code:
            return True
    return False


def set_keybind(action, key_code, scancode=None, persist=True):
    if action not in KEYBIND_ACTIONS:
        return False
    code = normalize_key_code(key_code, scancode=scancode)
    if code <= 0:
        return False
    kmap = GAME_SETTINGS.setdefault("keybinds", dict(DEFAULT_KEYBINDS))
    if not isinstance(kmap, dict):
        kmap = dict(DEFAULT_KEYBINDS)
        GAME_SETTINGS["keybinds"] = kmap
    # Swap cleanly if another action already used this key
    prev_code = get_keybind(action)
    for other_act, other_code in list(kmap.items()):
        if other_act != action and normalize_key_code(other_code) == code:
            kmap[other_act] = prev_code
    kmap[action] = code
    if persist:
        save_user_settings()
    return True


def reset_keybinds(persist=True):
    GAME_SETTINGS["keybinds"] = dict(DEFAULT_KEYBINDS)
    if persist:
        save_user_settings()
    return dict(DEFAULT_KEYBINDS)


def format_key_name(key_code):
    try:
        code = int(key_code)
    except Exception:
        return "?"
    if code in _FALLBACK_KEY_NAMES:
        return _FALLBACK_KEY_NAMES[code]
    try:
        if hasattr(pygame, "key") and hasattr(pygame.key, "name"):
            name = str(pygame.key.name(code)).strip()
            if name:
                return name.replace("left ", "L").replace("right ", "R").upper()[:8]
    except Exception:
        pass
    if 32 <= code <= 126:
        return chr(code).upper()
    return f"K{code}"


def compute_wide_view_width(display_w=0, display_h=0, resolution_choice=None, wide_mode=None):
    mode = GAME_SETTINGS.get("wide_mode", "auto") if wide_mode is None else wide_mode
    if mode in _WIDE_RATIOS:
        return _WIDE_RATIOS[mode]
    if resolution_choice is not None and len(resolution_choice) >= 2 and resolution_choice[0] > 0 and resolution_choice[1] > 0:
        ref_w, ref_h = resolution_choice[0], resolution_choice[1]
    else:
        ref_w, ref_h = display_w, display_h
    if ref_w > 0 and ref_h > 0:
        w = float(ref_w)
        h = float(ref_h)
        if is_android() and h > w:
            w, h = h, w
        ratio = w / max(1.0, h)
        if ratio >= 1.79:
            raw = int(round((SCREEN_HEIGHT * ratio) / 8.0) * 8)
            return int(clamp(raw, BASE_WIDTH, 1840))
    return BASE_WIDTH


def _fit_size_within_bounds(target_w, target_h, max_w, max_h):
    tw = max(320, int(round(target_w)))
    th = max(240, int(round(target_h)))
    if max_w > 320 and max_h > 240 and (tw > max_w or th > max_h):
        scale = min(max_w / float(tw), max_h / float(th))
        tw = max(320, int(round(tw * scale)))
        th = max(240, int(round(th * scale)))
    return (tw, th)


def resolve_display_metrics(native_size, resolution_choice=None, wide_mode="auto", fullscreen=False, android=False):
    """Compute consistent (mode_size, view_width) binding resolution, widescreen, and desktop bounds."""
    nat_w = max(320, int(native_size[0] if native_size and len(native_size) >= 2 else BASE_WIDTH))
    nat_h = max(240, int(native_size[1] if native_size and len(native_size) >= 2 else SCREEN_HEIGHT))
    w_mode = str(wide_mode or "auto")
    if android:
        vw = compute_wide_view_width(nat_w, nat_h, resolution_choice=None, wide_mode=w_mode)
        return {"mode_size": (0, 0), "view_width": vw}

    res = tuple(int(x) for x in resolution_choice) if (resolution_choice and len(resolution_choice) >= 2) else None
    if fullscreen:
        if w_mode in _WIDE_RATIOS:
            vw = _WIDE_RATIOS[w_mode]
        elif res is not None:
            vw = compute_wide_view_width(res[0], res[1], resolution_choice=res, wide_mode=w_mode)
        else:
            vw = compute_wide_view_width(nat_w, nat_h, resolution_choice=None, wide_mode=w_mode)
        return {"mode_size": (0, 0), "view_width": vw}

    max_win_w = max(640, nat_w - 32)
    max_win_h = max(360, nat_h - 64)
    if res is not None:
        win_w, win_h = _fit_size_within_bounds(res[0], res[1], max_win_w, max_win_h)
        vw = compute_wide_view_width(win_w, win_h, resolution_choice=res, wide_mode=w_mode)
        return {"mode_size": (win_w, win_h), "view_width": vw}

    if w_mode in _WIDE_RATIOS:
        vw = _WIDE_RATIOS[w_mode]
        win_w, win_h = _fit_size_within_bounds(vw, SCREEN_HEIGHT, max_win_w, max_win_h)
        return {"mode_size": (win_w, win_h), "view_width": vw}

    vw = compute_wide_view_width(nat_w, nat_h, resolution_choice=None, wide_mode=w_mode)
    win_w, win_h = _fit_size_within_bounds(vw, SCREEN_HEIGHT, max_win_w, max_win_h)
    return {"mode_size": (win_w, win_h), "view_width": vw}


def get_effects_config():
    q = GAME_SETTINGS.get("effects_quality", "high")
    if q not in EFFECTS_PRESETS:
        q = "medium" if is_android() else "high"
    base = EFFECTS_PRESETS[q]
    if is_android():
        tuned = dict(base)
        if q != "ultra":
            tuned["light_w"] = min(int(tuned["light_w"]), 320)
            tuned["light_h"] = min(int(tuned["light_h"]), 180)
            tuned["max_particles"] = min(int(tuned["max_particles"]), 56)
            tuned["dust_mult"] = min(float(tuned["dust_mult"]), 0.35)
            # Keep fast low-res directional raycast shadows enabled on medium/high Android!
            tuned["shadows"] = (q != "low")
            tuned["bloom"] = False
        tuned["smooth_scale"] = False
        return tuned
    return base


def get_resolution_choice():
    res = str(GAME_SETTINGS.get("resolution", "auto"))
    if res == "auto" or "x" not in res:
        return None
    try:
        w_s, h_s = res.split("x", 1)
        return (max(640, int(w_s)), max(360, int(h_s)))
    except Exception:
        return None


def get_resolution_light_scale():
    rc = get_resolution_choice()
    if rc is None:
        return 0.78 if is_android() else 1.0
    rw = rc[0]
    if rw <= 860:
        return 0.72
    if rw <= 980:
        return 0.84
    if rw <= 1300:
        return 0.85 if is_android() else 1.0
    if rw <= 1620:
        return 1.08
    if rw <= 1960:
        return 1.18
    return 1.28


def is_phone_layout(touch_active=False):
    mode = GAME_SETTINGS.get("ui_scale", "auto")
    if mode == "phone":
        return True
    if mode == "standard":
        return False
    if is_android():
        return True
    if touch_active and GAME_SETTINGS.get("touch_controls") == "on":
        return True
    try:
        if get_view_width() <= 860:
            return True
    except Exception:
        pass
    return False


def get_desktop_ui_scale():
    """Return compact desktop UI scaling factor (PC / external monitors including 75 Hz)."""
    return 1.0


def get_android_ui_scale(screen_size=None):
    """Return touch-friendly Android UI scaling factor adjusted for orientation."""
    w, h = 0, 0
    if isinstance(screen_size, (tuple, list)) and len(screen_size) >= 2:
        try:
            w, h = int(screen_size[0]), int(screen_size[1])
        except Exception:
            w, h = 0, 0
    elif pygame.display.get_init():
        try:
            surf = pygame.display.get_surface()
            if surf is not None:
                w, h = surf.get_size()
        except Exception:
            w, h = 0, 0
    if w > 0 and h > w:
        return 1.18
    return 1.30


def get_ui_scale(touch_active=False, screen_size=None):
    """Return platform-separated UI scaling factor (compact 1.0 on PC, adaptive on Android)."""
    if is_android() or is_phone_layout(touch_active):
        return get_android_ui_scale(screen_size=screen_size)
    return get_desktop_ui_scale()


def atomic_write_json(path, data, indent=2, ensure_ascii=False, backup=True, verify=True):
    """Atomically write JSON via a .tmp file, fsync, optional verification, .bak backup, and os.replace."""
    if not path:
        return False, "empty_path"
    tmp_path = f"{path}.tmp"
    bak_path = f"{path}.bak"
    try:
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=ensure_ascii, indent=indent)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        if verify:
            with open(tmp_path, "r", encoding="utf-8") as vf:
                json.load(vf)
        if backup and os.path.isfile(path):
            try:
                if os.path.getsize(path) > 0:
                    shutil.copy2(path, bak_path)
            except OSError:
                pass
        try:
            os.replace(tmp_path, path)
        except OSError:
            shutil.move(tmp_path, path)
        try:
            os.chmod(path, 0o666)
        except OSError:
            pass
        return True, ""
    except (OSError, TypeError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False, f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False, f"{type(exc).__name__}: {exc}"


def safe_read_json(path, default=None, expected_type=None, try_backups=True, self_heal=True):
    """Safely read JSON with fallback to .bak / .tmp backups and self-healing."""
    if not path:
        return default
    candidates = [path, f"{path}.bak", f"{path}.tmp"] if try_backups else [path]
    for idx, cand in enumerate(candidates):
        try:
            if not os.path.isfile(cand) or os.path.getsize(cand) <= 0:
                continue
            with open(cand, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if expected_type is not None and not isinstance(data, expected_type):
                continue
            if idx > 0 and self_heal:
                atomic_write_json(path, data, backup=False, verify=True)
            return data
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
            continue
        except Exception:
            continue
    return default


def load_user_settings():
    data = safe_read_json(get_settings_path(), default=None, expected_type=dict, try_backups=True, self_heal=True)
    if isinstance(data, dict):
        for k in (
            "language",
            "sound_enabled",
            "music_enabled",
            "music_track",
            "shake_enabled",
            "show_fps",
            "fullscreen",
            "console_enabled",
            "touch_controls",
            "touch_layout_preset",
            "touch_custom_offsets",
            "effects_quality",
            "resolution",
            "ui_scale",
            "wide_mode",
            "coop_enabled",
            "p2_hero_id",
            "shared_seed",
            "github_token",
            "keybinds",
        ):
            if k in data:
                GAME_SETTINGS[k] = data[k]
    if GAME_SETTINGS.get("touch_controls") not in ("auto", "on", "off"):
        GAME_SETTINGS["touch_controls"] = "auto"
    if GAME_SETTINGS.get("effects_quality") not in EFFECTS_PRESETS:
        GAME_SETTINGS["effects_quality"] = "medium" if is_android() else "high"
    if GAME_SETTINGS.get("resolution") not in RESOLUTION_CHOICES:
        GAME_SETTINGS["resolution"] = "auto"
    if GAME_SETTINGS.get("ui_scale") not in UI_SCALE_CHOICES:
        GAME_SETTINGS["ui_scale"] = "auto"
    if GAME_SETTINGS.get("wide_mode") not in WIDE_MODE_CHOICES:
        GAME_SETTINGS["wide_mode"] = "auto"
    if GAME_SETTINGS.get("touch_layout_preset") not in TOUCH_LAYOUT_PRESETS:
        GAME_SETTINGS["touch_layout_preset"] = "wide"
    raw_offsets = GAME_SETTINGS.get("touch_custom_offsets")
    clean_offsets = {}
    if isinstance(raw_offsets, dict):
        for k, v in raw_offsets.items():
            if isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) >= 2:
                try:
                    clean_offsets[k] = [round(clamp(float(v[0]), -1840.0, 1840.0), 1), round(clamp(float(v[1]), -720.0, 720.0), 1)]
                except Exception:
                    pass
    GAME_SETTINGS["touch_custom_offsets"] = clean_offsets
    raw_kb = GAME_SETTINGS.get("keybinds")
    clean_kb = dict(DEFAULT_KEYBINDS)
    if isinstance(raw_kb, dict):
        for act in KEYBIND_ACTIONS:
            if act in raw_kb:
                try:
                    val = normalize_key_code(raw_kb[act])
                    if val > 0:
                        clean_kb[act] = val
                except Exception:
                    pass
    GAME_SETTINGS["keybinds"] = clean_kb
    if is_android():
        GAME_SETTINGS["coop_enabled"] = False
        GAME_SETTINGS["fullscreen"] = True
        GAME_SETTINGS["resolution"] = "auto"
        if is_android_apk():
            if GAME_SETTINGS.get("touch_controls", "auto") == "auto":
                GAME_SETTINGS["touch_controls"] = "on"
            if GAME_SETTINGS.get("ui_scale", "auto") == "auto":
                GAME_SETTINGS["ui_scale"] = "phone"


def save_user_settings():
    ok, _ = atomic_write_json(get_settings_path(), GAME_SETTINGS, indent=2, ensure_ascii=False, backup=True, verify=True)
    return ok


load_user_settings()

_SHADOW_CACHE = {}
_GLOW_CACHE = {}
_BLOOM_CACHE = {}
_RADIAL_LIGHT_CACHE = {}
_DISC_CACHE = {}
_PARTICLE_CACHE = {}
_PANEL_CACHE = {}
_VIGNETTE_CACHE = {}
_TEXT_CACHE = {}


_EXTERNAL_RENDER_CACHES = []


def register_render_cache(cache_dict, text_cache: bool = False):
    """Register an external module surface/font cache so clear_render_caches() cleans it."""
    if not isinstance(cache_dict, dict):
        return cache_dict
    entry = (cache_dict, bool(text_cache))
    if not any(c is cache_dict for c, _ in _EXTERNAL_RENDER_CACHES):
        _EXTERNAL_RENDER_CACHES.append(entry)
    return cache_dict


def _prune_cache(cache, max_size):
    cap = max(8, int(max_size // 2)) if is_android() else int(max_size)
    cur_len = len(cache)
    if cur_len >= cap:
        drop = max(1, cur_len - cap + max(1, cap // 4))
        for k in list(cache.keys())[:drop]:
            cache.pop(k, None)


def clear_render_caches(include_text=False):
    for c in (
        _SHADOW_CACHE,
        _GLOW_CACHE,
        _BLOOM_CACHE,
        _RADIAL_LIGHT_CACHE,
        _DISC_CACHE,
        _PARTICLE_CACHE,
        _PANEL_CACHE,
        _VIGNETTE_CACHE,
        _STONE_GRAIN_CACHE,
    ):
        c.clear()
    for ext_c, is_text in _EXTERNAL_RENDER_CACHES:
        if not is_text or include_text:
            ext_c.clear()
    if include_text:
        _TEXT_CACHE.clear()


def render_text_cached(font, text, color, antialias=True):
    s = str(text)
    if len(color) >= 3:
        ckey = (int(color[0]), int(color[1]), int(color[2]))
    else:
        ckey = (244, 244, 244)
    key = (id(font), s, ckey, bool(antialias))
    surf = _TEXT_CACHE.pop(key, None)
    if surf is not None:
        _TEXT_CACHE[key] = surf
        return surf
    _prune_cache(_TEXT_CACHE, 2048)
    try:
        surf = font.render(s, bool(antialias), ckey)
    except Exception:
        try:
            def_font = pygame.font.Font(None, 16)
            surf = def_font.render(s, False, ckey)
        except Exception:
            surf = pygame.Surface((max(10, len(s) * 6), 16), pygame.SRCALPHA)
            surf.fill(ckey)
    if surf is None or surf.get_width() == 0 or surf.get_height() == 0:
        surf = pygame.Surface((max(10, len(s) * 6), 16), pygame.SRCALPHA)
        surf.fill(ckey)
    _TEXT_CACHE[key] = surf
    return surf


def fit_text_surf(font, text, color, max_w, max_h=0, min_scale=0.52, antialias=True):
    """Render text and smoothly downscale (or ellipsis-truncate past min_scale) so width <= max_w."""
    s_txt = str(text)
    base = render_text_cached(font, s_txt, color, antialias=antialias)
    mw = max(8, int(round(max_w)))
    mh = max(0, int(round(max_h)))
    tw, th = base.get_size()
    if tw <= mw and (mh <= 0 or th <= mh):
        return base
    floor_s = max(0.25, float(min_scale))
    scale_x = mw / float(max(1, tw))
    scale_y = (mh / float(max(1, th))) if mh > 0 else 1.0
    if scale_x < floor_s and len(s_txt) > 3:
        max_unscaled_w = max(mw, int(mw / floor_s))
        lo, hi = 1, len(s_txt) - 1
        best = "…"
        while lo <= hi:
            mid = (lo + hi) // 2
            cand = s_txt[:mid].rstrip() + "…"
            try:
                cw = font.size(cand)[0]
            except Exception:
                cw = len(cand) * 8
            if cw <= max_unscaled_w:
                best = cand
                lo = mid + 1
            else:
                hi = mid - 1
        s_txt = best
        base = render_text_cached(font, s_txt, color, antialias=antialias)
        tw, th = base.get_size()
        scale_x = mw / float(max(1, tw))
        scale_y = (mh / float(max(1, th))) if mh > 0 else 1.0
        if tw <= mw and (mh <= 0 or th <= mh):
            return base
    scale = min(1.0, scale_x, scale_y)
    if scale >= floor_s:
        nw = max(4, min(mw, int(round(tw * scale))))
    else:
        nw = max(4, min(mw, int(round(tw * min(1.0, scale_x)))))
    nh = max(4, int(round(th * (nw / float(max(1, tw))))))
    if mh > 0 and nh > mh:
        nh = mh
        nw = max(4, min(mw, int(round(tw * (nh / float(max(1, th)))))))
    if len(color) >= 3:
        ckey = (int(color[0]), int(color[1]), int(color[2]))
    else:
        ckey = (244, 244, 244)
    key = ("fit", id(font), s_txt, ckey, bool(antialias), nw, nh)
    cached = _TEXT_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_TEXT_CACHE, 2048)
    try:
        scaled = pygame.transform.smoothscale(base, (nw, nh))
    except Exception:
        scaled = base
    _TEXT_CACHE[key] = scaled
    return scaled


def blit_text_fitted(
    surf,
    rect,
    font,
    text,
    color,
    align="center",
    pad_x=8,
    pad_y=2,
    min_scale=0.50,
    antialias=True,
):
    """Draw text guaranteed to stay within rect with smooth scaling and safe clipping."""
    box = rect if isinstance(rect, pygame.Rect) else pygame.Rect(rect)
    inner_w = max(8, box.w - pad_x * 2)
    inner_h = max(8, box.h - pad_y * 2)
    ts = fit_text_surf(font, text, color, inner_w, inner_h, min_scale=min_scale, antialias=antialias)
    if align == "left":
        tx = box.x + pad_x
    elif align == "right":
        tx = box.right - pad_x - ts.get_width()
    else:
        tx = box.centerx - ts.get_width() // 2
    ty = box.centery - ts.get_height() // 2
    clip_prev = surf.get_clip()
    clip_rc = box.inflate(-max(2, min(pad_x, box.w // 4)), -2) if box.w > 8 and box.h > 6 else box
    surf.set_clip(clip_rc)
    surf.blit(ts, (tx, ty))
    surf.set_clip(clip_prev)
    return ts


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def ease_in_out(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def spring_step(cur, vel, target, stiffness=0.18, damping=0.76, dt=1.0):
    force = (target - cur) * stiffness
    vel = (vel + force * dt) * (damping ** dt)
    cur = cur + vel * dt
    return cur, vel


def angle_slerp(cur_a, target_a, t):
    diff = (target_a - cur_a + math.pi) % (2.0 * math.pi) - math.pi
    return cur_a + diff * clamp(t, 0.0, 1.0)


def m(lum, alpha=None):
    g = int(clamp(round(lum), 0, 255))
    if alpha is None:
        return (g, g, g)
    return (g, g, g, int(clamp(round(alpha), 0, 255)))


def gray(col):
    if isinstance(col, (int, float)):
        return m(col)
    if len(col) == 4:
        g = int(clamp(round((col[0] + col[1] + col[2]) / 3.0), 0, 255))
        return (g, g, g, int(clamp(round(col[3]), 0, 255)))
    g = int(clamp(round((col[0] + col[1] + col[2]) / 3.0), 0, 255))
    return (g, g, g)


def _has_per_pixel_alpha(surf):
    if surf is None:
        return False
    try:
        srcalpha = getattr(pygame, "SRCALPHA", 0)
        if srcalpha and (surf.get_flags() & srcalpha):
            return True
    except Exception:
        pass
    try:
        masks = surf.get_masks()
        if masks and len(masks) >= 4 and masks[3] != 0:
            return True
    except Exception:
        pass
    return False


def can_scale_into(src, dst, target_size):
    """Return True only when pygame.transform.scale/smoothscale(src, size, dst) is format-safe."""
    if src is None or dst is None:
        return False
    try:
        if dst.get_size() != tuple(target_size):
            return False
        if dst.get_bitsize() != src.get_bitsize():
            return False
        srcalpha = getattr(pygame, "SRCALPHA", 0)
        if srcalpha and ((dst.get_flags() & srcalpha) != (src.get_flags() & srcalpha)):
            return False
        if hasattr(src, "get_masks") and hasattr(dst, "get_masks"):
            if tuple(src.get_masks()) != tuple(dst.get_masks()):
                return False
        return True
    except Exception:
        return False


def make_opaque_surface(size, ref=None):
    """Create a fast opaque RGB surface without per-pixel alpha (safe on Linux Wayland ARGB8888)."""
    w = max(1, int(size[0]))
    h = max(1, int(size[1]))
    if ref is None and pygame.display.get_init():
        try:
            ref = pygame.display.get_surface()
        except Exception:
            ref = None
    if ref is not None and not _has_per_pixel_alpha(ref):
        try:
            s = pygame.Surface((w, h)).convert(ref)
            if not _has_per_pixel_alpha(s):
                s.set_alpha(None)
                return s
        except Exception:
            pass
    try:
        # 32-bit XRGB (amask=0): fast word-aligned blits, zero alpha-channel corruption on BLEND_MULT
        s = pygame.Surface((w, h), 0, 32, (0x00FF0000, 0x0000FF00, 0x000000FF, 0))
        s.set_alpha(None)
        return s
    except Exception:
        pass
    try:
        s = pygame.Surface((w, h), 0, 24)
        s.set_alpha(None)
        return s
    except Exception:
        s = pygame.Surface((w, h))
        try:
            s.set_alpha(None)
        except Exception:
            pass
        return s


def to_opaque_surface(surf, ref=None):
    """Convert an existing surface into an opaque RGB surface without per-pixel alpha."""
    if surf is None:
        return None
    if ref is None and pygame.display.get_init():
        try:
            ref = pygame.display.get_surface()
        except Exception:
            ref = None
    if ref is not None and not _has_per_pixel_alpha(ref):
        try:
            conv = surf.convert(ref)
            if not _has_per_pixel_alpha(conv):
                conv.set_alpha(None)
                return conv
        except Exception:
            pass
    if not _has_per_pixel_alpha(surf):
        try:
            surf.set_alpha(None)
        except Exception:
            pass
        return surf
    out = make_opaque_surface(surf.get_size(), ref=ref)
    out.fill((0, 0, 0))
    out.blit(surf, (0, 0))
    return out


def _finalize_alpha_surf(surf):
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        return surf.convert_alpha()
    return surf


def _finalize_surf(surf):
    return to_opaque_surface(surf)


def _rgba_from_bytes(buf, w, h):
    if hasattr(pygame.image, "frombytes"):
        surf = pygame.image.frombytes(bytes(buf), (w, h), "RGBA")
    else:
        surf = pygame.image.fromstring(bytes(buf), (w, h), "RGBA")
    return _finalize_alpha_surf(surf)


def pil_lanczos_blur(surf, target_w, target_h, blur_radius=0.0):
    tw, th = max(1, int(target_w)), max(1, int(target_h))
    if HAS_PIL and hasattr(pygame.image, "tobytes"):
        try:
            raw = pygame.image.tobytes(surf, "RGBA")
            img = Image.frombytes("RGBA", surf.get_size(), raw)
            if blur_radius > 0.05:
                img = img.filter(ImageFilter.GaussianBlur(radius=float(blur_radius)))
            if img.size != (tw, th):
                img = img.resize((tw, th), Image.Resampling.LANCZOS)
            out = pygame.image.frombytes(img.tobytes(), (tw, th), "RGBA")
            return _finalize_alpha_surf(out)
        except Exception:
            pass
    cur = surf
    cw, ch = cur.get_size()
    while cw > tw * 2 and ch > th * 2:
        cw = max(tw, cw // 2)
        ch = max(th, ch // 2)
        cur = pygame.transform.smoothscale(cur, (cw, ch))
    if blur_radius >= 1.2 and tw > 4 and th > 4 and not is_android():
        down = pygame.transform.smoothscale(cur, (max(2, int(tw * 0.60)), max(2, int(th * 0.60))))
        cur = pygame.transform.smoothscale(down, (tw, th))
    elif cur.get_size() != (tw, th):
        cur = pygame.transform.smoothscale(cur, (tw, th))
    return _finalize_alpha_surf(cur)


def render_4x_smooth(target_w, target_h, draw_fn, blur_radius=0.0):
    tw, th = max(2, int(target_w)), max(2, int(target_h))
    hi = pygame.Surface((tw * 4, th * 4), pygame.SRCALPHA)
    draw_fn(hi, tw * 4, th * 4)
    return pil_lanczos_blur(hi, tw, th, blur_radius=blur_radius)


def draw_aa_circle(surf, col, cx, cy, r):
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(r)):
        return
    ix, iy, ir = int(round(cx)), int(round(cy)), int(round(r))
    if ir <= 0 or ir > 4096 or abs(ix) > 8192 or abs(iy) > 8192:
        return
    c = gray(col)
    try:
        pygame.gfxdraw.filled_circle(surf, ix, iy, ir, c)
        pygame.gfxdraw.aacircle(surf, ix, iy, ir, c)
    except Exception:
        pygame.draw.circle(surf, c[:3], (ix, iy), ir)


def draw_aa_ring(surf, col, cx, cy, r, width=1):
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(r)):
        return
    ix, iy, ir = int(round(cx)), int(round(cy)), int(round(r))
    if ir <= 0 or ir > 4096 or abs(ix) > 8192 or abs(iy) > 8192:
        return
    c = gray(col)
    try:
        for w in range(max(1, int(width))):
            if ir - w >= 1:
                pygame.gfxdraw.aacircle(surf, ix, iy, ir - w, c)
    except Exception:
        pygame.draw.circle(surf, c[:3], (ix, iy), ir, max(1, int(width)))


def draw_aa_ellipse(surf, col, cx, cy, rx, ry):
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(rx) and math.isfinite(ry)):
        return
    ix, iy = int(round(cx)), int(round(cy))
    irx, iry = int(round(rx)), int(round(ry))
    if irx <= 0 or iry <= 0 or irx > 4096 or iry > 4096 or abs(ix) > 8192 or abs(iy) > 8192:
        return
    c = gray(col)
    try:
        pygame.gfxdraw.filled_ellipse(surf, ix, iy, irx, iry, c)
        pygame.gfxdraw.aaellipse(surf, ix, iy, irx, iry, c)
    except Exception:
        pygame.draw.ellipse(surf, c[:3], pygame.Rect(ix - irx, iy - iry, irx * 2, iry * 2))


def draw_aa_poly(surf, col, pts):
    if len(pts) < 3:
        return
    ipts = []
    for px, py in pts:
        if not (math.isfinite(px) and math.isfinite(py)):
            return
        ipx, ipy = int(round(px)), int(round(py))
        if abs(ipx) > 8192 or abs(ipy) > 8192:
            return
        ipts.append((ipx, ipy))
    xs = [p[0] for p in ipts]
    ys = [p[1] for p in ipts]
    if max(xs) - min(xs) <= 0 and max(ys) - min(ys) <= 0:
        return
    c = gray(col)
    try:
        pygame.gfxdraw.filled_polygon(surf, ipts, c)
        pygame.gfxdraw.aapolygon(surf, ipts, c)
    except Exception:
        pygame.draw.polygon(surf, c[:3], ipts)


def get_shadow_surf(w, h, alpha=110, smooth=None):
    """Generate a grounded oval shadow: silky Lanczos-feathered on Ultra PC, crisp pixel-art on standard/Android."""
    rw = max(8, int(round(w)))
    rh = max(4, int(round(h)))
    iw = rw if rw < 14 else max(8, ((rw + 1) // 2) * 2)
    ih = rh if rh < 8 else max(4, ((rh + 1) // 2) * 2)
    ia = int(clamp((int(alpha) // 16) * 16, 16, 240))
    if smooth is None:
        smooth = (not is_android()) and (GAME_SETTINGS.get("effects_quality", "high") == "ultra")
    smooth = bool(smooth)
    high_mode = (not is_android()) and (GAME_SETTINGS.get("effects_quality", "high") == "high")
    key = (iw, ih, ia, smooth, high_mode)
    cached = _SHADOW_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_SHADOW_CACHE, 320)

    if smooth:
        # Ultra PC: high-res soft multi-stop ambient occlusion core fading into velvety penumbra
        gw = max(24, min(128, iw * 2))
        gh = max(14, min(80, ih * 2))
        buf = bytearray(gw * gh * 4)
        hx = gw * 0.5
        hy = gh * 0.5
        inv_rx = 1.0 / max(1.0, hx * 0.96)
        inv_ry = 1.0 / max(1.0, hy * 0.96)
        stride = gw * 4
        sqrt = math.sqrt
        for y in range(gh):
            dy = (y + 0.5 - hy) * inv_ry
            dy2 = dy * dy
            row = y * stride
            for x in range(gw):
                dx = (x + 0.5 - hx) * inv_rx
                d2 = dx * dx + dy2
                if d2 < 1.0:
                    d = sqrt(d2)
                    # Smooth contact core inside d<=0.45, then gentle Gaussian penumbra tail
                    core = clamp(1.0 - max(0.0, d - 0.18) / 0.82, 0.0, 1.0)
                    fall = core * core * (3.0 - 2.0 * core)
                    fall = 0.28 * fall + 0.72 * (fall ** 1.65)
                    a = int(ia * fall)
                    if a > 0:
                        buf[row + x * 4 + 3] = a
        raw_surf = _rgba_from_bytes(buf, gw, gh)
        surf = pil_lanczos_blur(raw_surf, iw, ih, blur_radius=1.1)
        _SHADOW_CACHE[key] = surf
        return surf

    # Quantized pixel-art shadow (finer 2px grain on High PC, 3px on medium/low/mobile)
    px_step = 2 if (high_mode or iw <= 18 or ih <= 8) else 3
    gw = max(4, int(round(iw / float(px_step))))
    gh = max(3, int(round(ih / float(px_step))))
    buf = bytearray(gw * gh * 4)
    hx = gw * 0.5
    hy = gh * 0.5
    inv_rx = 1.0 / max(1.0, hx * 0.94)
    inv_ry = 1.0 / max(1.0, hy * 0.94)
    stride = gw * 4
    a_core = ia
    a_mid = int(ia * 0.64)
    a_edge = int(ia * 0.34)
    for y in range(gh):
        dy = (y + 0.5 - hy) * inv_ry
        dy2 = dy * dy
        row = y * stride
        for x in range(gw):
            dx = (x + 0.5 - hx) * inv_rx
            d2 = dx * dx + dy2
            if d2 <= 0.44:
                a = a_core
            elif d2 <= 0.76:
                a = a_mid
            elif d2 <= 0.98 and ((x + y) & 1) == 0:
                a = a_edge
            else:
                a = 0
            if a > 0:
                buf[row + x * 4 + 3] = a
    raw_surf = _rgba_from_bytes(buf, gw, gh)
    surf = pygame.transform.scale(raw_surf, (iw, ih))
    surf = _finalize_alpha_surf(surf)
    _SHADOW_CACHE[key] = surf
    return surf


def get_bloom_surf(radius, peak_lum=28):
    """Premultiplied RGB bloom surface (opaque black background) safe for BLEND_ADD without white-circle artifacts."""
    rr = max(8, int(round(radius)))
    ir = rr if rr <= 20 else max(12, ((rr + 2) // 4) * 4)
    il = int(clamp((int(peak_lum) // 4) * 4, 4, 140))
    key = (ir, il)
    cached = _BLOOM_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_BLOOM_CACHE, 128)
    size = ir * 2
    gs = 112
    buf = bytearray(gs * gs * 4)
    half = gs * 0.5
    inv_r = 1.0 / half
    half_i = gs // 2
    stride = gs * 4
    exp = math.exp
    for y in range(half_i):
        dy = (y + 0.5 - half) * inv_r
        dy2 = dy * dy
        row_top = y * stride
        row_bot = (gs - 1 - y) * stride
        for x in range(half_i):
            dx = (x + 0.5 - half) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                edge = 1.0 - d2
                # Smooth optical Gaussian tail reaching exact 0 well before boundary
                val = int(round(il * exp(-3.6 * d2) * (edge * edge)))
                if val > 0:
                    lx = x * 4
                    rx = (gs - 1 - x) * 4
                    for off in (row_top + lx, row_top + rx, row_bot + lx, row_bot + rx):
                        buf[off] = val
                        buf[off + 1] = val
                        buf[off + 2] = val
                        buf[off + 3] = 255
    raw_surf = _rgba_from_bytes(buf, gs, gs)
    scaled = pil_lanczos_blur(raw_surf, size, size, blur_radius=1.6)
    out = make_opaque_surface((size, size))
    out.fill((0, 0, 0))
    out.blit(scaled, (0, 0))
    _BLOOM_CACHE[key] = out
    return out


def get_glow_surf(radius, lum=235, max_alpha=90):
    rr = max(6, int(round(radius)))
    ir = rr if rr <= 16 else max(8, ((rr + 2) // 4) * 4)
    il = int(clamp((int(lum) // 16) * 16, 0, 255))
    ia = int(clamp((int(max_alpha) // 12) * 12, 12, 255))
    key = (ir, il, ia)
    cached = _GLOW_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_GLOW_CACHE, 256)
    size = ir * 2 + 4
    gs = 64 if (not is_android() and ir > 28) else 40
    buf = bytearray(gs * gs * 4)
    half = gs * 0.5
    inv_r = 1.0 / half
    half_i = gs // 2
    stride = gs * 4
    sqrt = math.sqrt
    for y in range(half_i):
        dy = (y + 0.5 - half) * inv_r
        dy2 = dy * dy
        row_top = y * stride
        row_bot = (gs - 1 - y) * stride
        for x in range(half_i):
            dx = (x + 0.5 - half) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                t = 1.0 - sqrt(d2)
                fall = t * t * (3.0 - 2.0 * t)
                fall = fall * (0.45 + 0.55 * t)
                a = int(ia * fall)
                if a > 0:
                    lx = x * 4
                    rx = (gs - 1 - x) * 4
                    buf[row_top + lx] = il
                    buf[row_top + lx + 1] = il
                    buf[row_top + lx + 2] = il
                    buf[row_top + lx + 3] = a
                    buf[row_top + rx] = il
                    buf[row_top + rx + 1] = il
                    buf[row_top + rx + 2] = il
                    buf[row_top + rx + 3] = a
                    buf[row_bot + lx] = il
                    buf[row_bot + lx + 1] = il
                    buf[row_bot + lx + 2] = il
                    buf[row_bot + lx + 3] = a
                    buf[row_bot + rx] = il
                    buf[row_bot + rx + 1] = il
                    buf[row_bot + rx + 2] = il
                    buf[row_bot + rx + 3] = a
    raw_surf = _rgba_from_bytes(buf, gs, gs)
    surf = pil_lanczos_blur(raw_surf, size, size, blur_radius=1.0)
    _GLOW_CACHE[key] = surf
    return surf


def get_radial_light_surf(radius, peak_lum=235):
    rr = max(12, int(round(radius)))
    step_r = 8 if (is_android() or rr > 48) else 4
    ir = rr if rr <= 24 else max(16, ((rr + step_r // 2) // step_r) * step_r)
    il = int(clamp((int(peak_lum) // 16) * 16, 16, 255))
    key = (ir, il)
    cached = _RADIAL_LIGHT_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_RADIAL_LIGHT_CACHE, 256)
    gs = 40 if (is_android() or ir <= 44) else 72
    buf = bytearray(gs * gs * 4)
    half = gs * 0.5
    inv_r = 1.0 / half
    half_i = gs // 2
    stride = gs * 4
    sqrt = math.sqrt
    bayer2 = ((0.15, 0.65), (0.85, 0.35))
    for y in range(half_i):
        dy = (y + 0.5 - half) * inv_r
        dy2 = dy * dy
        row_top = y * stride
        row_bot = (gs - 1 - y) * stride
        by_row = bayer2[y & 1]
        for x in range(half_i):
            dx = (x + 0.5 - half) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                d = sqrt(d2)
                smooth = 1.0 - d * d * (3.0 - 2.0 * d)
                raw_val = il * (smooth ** 1.85) + by_row[x & 1] * 0.75
                val = int(raw_val)
                if val > 255:
                    val = 255
                if val > 0:
                    lx = x * 4
                    rx = (gs - 1 - x) * 4
                    buf[row_top + lx] = val
                    buf[row_top + lx + 1] = val
                    buf[row_top + lx + 2] = val
                    buf[row_top + lx + 3] = 255
                    buf[row_top + rx] = val
                    buf[row_top + rx + 1] = val
                    buf[row_top + rx + 2] = val
                    buf[row_top + rx + 3] = 255
                    buf[row_bot + lx] = val
                    buf[row_bot + lx + 1] = val
                    buf[row_bot + lx + 2] = val
                    buf[row_bot + lx + 3] = 255
                    buf[row_bot + rx] = val
                    buf[row_bot + rx + 1] = val
                    buf[row_bot + rx + 2] = val
                    buf[row_bot + rx + 3] = 255
    raw_surf = _rgba_from_bytes(buf, gs, gs)
    scaled = pil_lanczos_blur(raw_surf, ir * 2, ir * 2, blur_radius=1.4)
    out = make_opaque_surface((ir * 2, ir * 2))
    out.fill((0, 0, 0))
    out.blit(scaled, (0, 0))
    _RADIAL_LIGHT_CACHE[key] = out
    return out


def get_disc_sprite(radius, lum=230, outline_lum=20, hi_lum=252):
    ir = max(3, int(round(radius)))
    il = int(clamp(int(lum), 0, 255))
    iol = int(clamp(int(outline_lum), 0, 255))
    ihl = int(clamp(int(hi_lum), 0, 255))
    key = (ir, il, iol, ihl)
    cached = _DISC_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_DISC_CACHE, 512)
    size = (ir + 3) * 2

    def _draw(hi, hw, hh):
        cx = cy = hw // 2
        hr = ir * 4
        draw_aa_circle(hi, (iol, iol, iol, 255), cx, cy, hr + 6)
        draw_aa_circle(hi, (il, il, il, 255), cx, cy, hr)
        shade_lum = max(0, il - 44)
        draw_aa_circle(hi, (shade_lum, shade_lum, shade_lum, 130), cx + hr * 0.14, cy + hr * 0.16, max(2, hr * 0.74))
        mid_lum = int(clamp(il + 12, 0, 255))
        draw_aa_circle(hi, (mid_lum, mid_lum, mid_lum, 180), cx - hr * 0.12, cy - hr * 0.14, max(2, hr * 0.68))
        draw_aa_circle(hi, (ihl, ihl, ihl, 230), cx - hr * 0.30, cy - hr * 0.32, max(2, hr * 0.28))

    surf = render_4x_smooth(size, size, _draw, blur_radius=0.35)
    _DISC_CACHE[key] = surf
    return surf


def get_particle_surf(radius, lum, alpha):
    ir = max(1, int(round(radius)))
    il = int(clamp((int(lum) // 16) * 16, 0, 255))
    ia = int(clamp((int(alpha) // 32) * 32, 32, 255))
    key = (ir, il, ia)
    cached = _PARTICLE_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_PARTICLE_CACHE, 512)
    size = ir * 2 + 4
    if is_android():
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        draw_aa_circle(surf, (il, il, il, ia), size // 2, size // 2, ir)
        surf = _finalize_alpha_surf(surf)
    else:
        hi = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
        draw_aa_circle(hi, (il, il, il, ia), size, size, ir * 2)
        surf = _finalize_alpha_surf(pygame.transform.smoothscale(hi, (size, size)))
    _PARTICLE_CACHE[key] = surf
    return surf


def get_panel_surf(w, h, fill_lum=14, fill_alpha=210, border_lum=86, radius=10):
    iw = max(12, int(round(w)))
    ih = max(12, int(round(h)))
    key = (iw, ih, int(fill_lum), int(fill_alpha), int(border_lum), int(radius))
    cached = _PANEL_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_PANEL_CACHE, 256)
    surf = pygame.Surface((iw, ih), pygame.SRCALPHA)
    fl = int(clamp(fill_lum, 0, 255))
    fa = int(clamp(fill_alpha, 0, 255))
    bl = int(clamp(border_lum, 0, 255))
    pygame.draw.rect(surf, (fl, fl, fl, fa), (0, 0, iw, ih), border_radius=radius)
    pygame.draw.rect(surf, (bl, bl, bl, min(255, fa + 25)), (0, 0, iw, ih), 1, border_radius=radius)
    hi = min(255, bl + 44)
    if iw > radius * 2 + 8:
        pygame.draw.line(surf, (hi, hi, hi, 84), (radius + 2, 1), (iw - radius - 3, 1), 1)
    surf = _finalize_alpha_surf(surf)
    _PANEL_CACHE[key] = surf
    return surf


def get_vignette_surf(w=SCREEN_WIDTH, h=SCREEN_HEIGHT, strength=175):
    ist = int(clamp((int(strength) // 16) * 16, 48, 224))
    key = (int(w), int(h), ist)
    cached = _VIGNETTE_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_VIGNETTE_CACHE, 64)
    bw, bh = (128, 72) if is_android() else (192, 108)
    buf = bytearray(bw * bh * 4)
    hx = bw * 0.5
    hy = bh * 0.5
    inv_hx = 1.0 / (bw * 0.56)
    inv_hy = 1.0 / (bh * 0.58)
    half_w = bw // 2
    half_h = bh // 2
    stride = bw * 4
    sqrt = math.sqrt
    for y in range(half_h):
        dy = (y + 0.5 - hy) * inv_hy
        dy2 = dy * dy
        row_top = y * stride
        row_bot = (bh - 1 - y) * stride
        for x in range(half_w):
            dx = (x + 0.5 - hx) * inv_hx
            r = sqrt(dx * dx + dy2)
            t = clamp((r - 0.52) / 0.74, 0.0, 1.0)
            s = t * t * (3.0 - 2.0 * t)
            a = int(ist * (s ** 1.35))
            if a > 0:
                lx = x * 4 + 3
                rx = (bw - 1 - x) * 4 + 3
                buf[row_top + lx] = a
                buf[row_top + rx] = a
                buf[row_bot + lx] = a
                buf[row_bot + rx] = a
    raw_surf = _rgba_from_bytes(buf, bw, bh)
    surf = pil_lanczos_blur(raw_surf, int(w), int(h), blur_radius=2.0)
    _VIGNETTE_CACHE[key] = surf
    return surf


_STONE_GRAIN_CACHE = {}


def get_stone_grain_overlay(w, h, seed=1, contrast=18):
    """Generate and cache a subtle tiled monochrome stone micro-grain alpha texture (baked into room BG once)."""
    iw = max(32, int(w))
    ih = max(32, int(h))
    sd = int(seed) & 0xFFFF
    ct = int(clamp(contrast, 6, 48))
    key = (iw, ih, sd, ct)
    cached = _STONE_GRAIN_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_STONE_GRAIN_CACHE, 24)
    # Compact procedural tile upscaled softly for natural mineral pitting & grain with minimal CPU cost
    tw = 96 if is_android() else 160
    th = 54 if is_android() else 90
    buf = bytearray(tw * th * 4)
    st = (sd * 1103515245 + 12345) & 0xFFFFFFFF
    for y in range(th):
        row = y * tw * 4
        for x in range(tw):
            st = (st * 1664525 + 1013904223 + x * 31 + y * 97) & 0xFFFFFFFF
            v = (st >> 24) & 0xFF
            idx = row + x * 4
            if v < 96:
                buf[idx] = 0
                buf[idx + 1] = 0
                buf[idx + 2] = 0
                buf[idx + 3] = int(((96 - v) / 96.0) * ct * 1.15)
            elif v > 176:
                buf[idx] = 255
                buf[idx + 1] = 255
                buf[idx + 2] = 255
                buf[idx + 3] = int(((v - 176) / 79.0) * ct * 0.72)
    raw = _rgba_from_bytes(buf, tw, th)
    if is_android():
        surf = _finalize_alpha_surf(pygame.transform.scale(raw, (iw, ih)))
    else:
        surf = _finalize_alpha_surf(pygame.transform.smoothscale(raw, (iw, ih)))
    _STONE_GRAIN_CACHE[key] = surf
    return surf


def _draw_projected_shadow_wedge(surf, x, y, base_w, base_h, dx, dy, length, alpha):
    """Draw a smooth, rounded tapered-oval/capsule directional cast shadow hugging the entity's feet."""
    if length < 3.0 or alpha < 10:
        return
    a = int(clamp(round(alpha), 0, 175))
    # Perpendicular axis for elliptical footprint width at entity feet
    px = -dy
    py = dx
    hw = max(4.0, base_w * 0.44)
    hh = max(2.5, base_h * 0.46)
    tip_hw = hw * 0.56
    bx = float(x)
    by = float(y)
    ex = bx + dx * length
    ey = by + dy * length * 0.72
    cx_end = bx + dx * (length * 0.66)
    cy_end = by + dy * (length * 0.66) * 0.72

    def _build_capsule_poly(rx0, ry0, tip_x, tip_y, r_tip, tip_ext):
        pts = []
        # Rounded heel arc curving tightly behind feet (no flat square base!)
        for k in range(5):
            ang = math.pi * (0.5 + 0.25 * k)  # +90° .. +270° (back side)
            ca, sa = math.cos(ang), math.sin(ang)
            pts.append((
                int(round(bx + dx * (ca * ry0) + px * (sa * rx0))),
                int(round(by + dy * (ca * ry0 * 0.72) + py * (sa * rx0 * 0.58))),
            ))
        # Tapered mid waist -> rounded tip arc -> opposite waist
        mx = (bx + tip_x) * 0.52
        my = (by + tip_y) * 0.52
        rm = (rx0 + r_tip) * 0.52
        pts.append((int(round(mx - px * rm)), int(round(my - py * rm * 0.58))))
        for k in range(5):
            ang = math.pi * (-0.5 + 0.25 * k)  # -90° .. +90° (front tip)
            ca, sa = math.cos(ang), math.sin(ang)
            pts.append((
                int(round(tip_x + dx * (ca * tip_ext) + px * (sa * r_tip))),
                int(round(tip_y + dy * (ca * tip_ext * 0.72) + py * (sa * r_tip * 0.58))),
            ))
        pts.append((int(round(mx + px * rm)), int(round(my + py * rm * 0.58))))
        return pts

    pen_a = max(6, int(a * 0.44))
    pen_pts = _build_capsule_poly(hw * 1.06, hh * 0.96, ex, ey, tip_hw * 1.12, max(3.5, length * 0.14))
    umb_pts = _build_capsule_poly(hw * 0.84, hh * 0.78, cx_end, cy_end, tip_hw * 0.72, max(2.5, length * 0.10))
    try:
        pygame.gfxdraw.filled_polygon(surf, pen_pts, (0, 0, 0, pen_a))
        pygame.gfxdraw.filled_polygon(surf, umb_pts, (0, 0, 0, a))
    except Exception:
        pass


def draw_monochrome_shadow(surf, x, y, w, h, alpha=105):
    sh = get_shadow_surf(w, h, alpha)
    bx = int(round((x - sh.get_width() * 0.5) / 2.0)) * 2
    by = int(round((y - sh.get_height() * 0.5) / 2.0)) * 2
    surf.blit(sh, (bx, by))


def draw_dynamic_shadow(surf, x, y, w, h, light_sources=None, air_z=0.0, alpha=110):
    """Draw a single unified grounded contact-occlusion shadow under an entity.

    Directional cast shadows are rendered exclusively by LightingSystem.render_floor_shadows()
    so sprite contact occlusion never double-stacks or overlaps with raycast floor shadows.
    """
    az = max(0.0, float(air_z))
    cfg = get_effects_config()
    raycast_on = bool(cfg.get("shadows", True))

    # Subtle height-aware shift along the strongest light only when airborne (jumping/flying)
    off_x = 0.0
    off_y = 1.0
    if light_sources and az > 1.5:
        best_w = 0.0
        best_dx = 0.0
        best_dy = 0.0
        for src in light_sources:
            if not src or len(src) < 2:
                continue
            lx = float(src[0])
            ly = float(src[1])
            lrad = float(src[2]) if len(src) > 2 else 220.0
            lint = float(src[3]) if len(src) > 3 else 1.0
            dx = x - lx
            dy = y - ly
            d2 = dx * dx + dy * dy
            if d2 < 4.0:
                continue
            dist = math.sqrt(d2)
            reach = max(48.0, lrad * 1.45)
            if dist > reach:
                continue
            falloff = max(0.0, 1.0 - dist / reach) * lint
            if falloff > best_w:
                best_w = falloff
                best_dx = dx / dist
                best_dy = dy / dist
        if best_w > 0.03:
            shift = min(10.0, az * 0.16 * (0.4 + 0.6 * min(1.0, best_w)))
            off_x = best_dx * shift
            off_y = 1.0 + best_dy * shift * 0.55

    elev_scale = max(0.56, 1.0 - az * 0.0085)
    # Keep contact occlusion crisp and subtle when raycast floor shadows are active (no dark double halo)
    base_mult = 0.62 if raycast_on else 0.78
    eff_alpha = float(alpha) * base_mult * max(0.36, 1.0 - az * 0.012)
    if eff_alpha < 8.0:
        return

    sw = max(8, w * 0.90 * elev_scale)
    sh_h = max(4, h * 0.80 * elev_scale)
    sh = get_shadow_surf(sw, sh_h, eff_alpha)
    bx = int(round((x + off_x - sh.get_width() * 0.5) / 2.0)) * 2
    by = int(round((y + off_y - sh.get_height() * 0.5) / 2.0)) * 2
    surf.blit(sh, (bx, by))


def draw_monochrome_glow(surf, x, y, radius, lum=235, max_alpha=80):
    if not get_effects_config().get("glow", True):
        return
    gl = get_glow_surf(radius, lum, max_alpha)
    surf.blit(gl, (int(round(x - gl.get_width() * 0.5)), int(round(y - gl.get_height() * 0.5))))


def prewarm_common_render_caches(view_w=None, light_w=None, light_h=None):
    """Pre-populate core radial light, shadow, particle, disc, and vignette caches quickly."""
    cfg = get_effects_config()
    vw = max(BASE_WIDTH, int(view_w or get_view_width() or BASE_WIDTH))
    r_scale = get_resolution_light_scale()
    wide_scale = vw / float(SCREEN_WIDTH) if vw > SCREEN_WIDTH else 1.0
    lw = int(light_w or clamp(round(cfg["light_w"] * wide_scale * r_scale), 192, vw))
    lh = int(light_h or clamp(round(cfg["light_h"] * r_scale), 108, SCREEN_HEIGHT))
    sx = lw / float(vw)
    android = is_android()

    if cfg.get("vignette", True):
        for v_str in ((80,) if android else (80, 96)):
            get_vignette_surf(lw, lh, v_str)

    base_radii = (118.0, 180.0, 230.0, 348.0, 460.0) if android else (118.0, 180.0, 198.0, 266.0, 348.0, 460.0)
    base_lums = (80, 144, 208) if android else (64, 96, 144, 208)
    for rad in base_radii:
        lr = max(10, int(round(rad * sx)))
        for lum in base_lums:
            get_radial_light_surf(lr, lum)

    for sw, sh in ((14, 6), (28, 12), (44, 18)):
        for sa in (80, 112):
            get_shadow_surf(sw, sh, sa)

    for pr in (2, 3):
        for plum in (208, 240):
            for pa in (96, 192):
                get_particle_surf(pr, plum, pa)

    for dr in (4, 5, 6):
        get_disc_sprite(dr, 235, 20, 252)

    if cfg.get("glow", True) and not android:
        for gr in (10, 18):
            get_glow_surf(gr, 235, 80)



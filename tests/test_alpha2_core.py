import math
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)

from tests.test_overhaul import _IsolatedDataMixin, _ensure_full_pygame_stub  # noqa: E402
from tests.test_input_events import _ensure_event_queue  # noqa: E402

_ensure_full_pygame_stub()

import pygame  # noqa: E402
import accounts  # noqa: E402
import bosses  # noqa: E402
import build_common  # noqa: E402
import bullet  # noqa: E402
import enemy  # noqa: E402
import i18n  # noqa: E402
import items  # noqa: E402
import lighting  # noqa: E402
import main as main_mod  # noqa: E402
import mods  # noqa: E402
import player as player_mod  # noqa: E402
import room as room_mod  # noqa: E402
import saves  # noqa: E402
import settings  # noqa: E402
import social_systems  # noqa: E402
import ui as ui_mod  # noqa: E402


class Alpha2CoreAndStabilizationTests(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._enter_temp_data()
        self.patches = [
            patch.object(main_mod, "play_sound", lambda *a, **k: None),
            patch.object(main_mod, "update_music", lambda *a, **k: None),
            patch.object(main_mod, "stop_computer_audio", lambda *a, **k: None),
            patch.object(main_mod, "update_computer_audio", lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._exit_temp_data()

    def test_alpha2_branding_and_author(self):
        self.assertEqual(settings.APP_AUTHOR, "WeaveNode Lab")
        self.assertEqual(settings.GAME_VERSION, "Alpha 2.7")
        self.assertEqual(settings.GAME_VERSION_SEMVER, "2.7.0")
        self.assertIn("Alpha 2.7", settings.TITLE)
        self.assertEqual(build_common.APP_PUBLISHER, "WeaveNode Lab")
        self.assertEqual(build_common.APP_VERSION_DISPLAY, "Alpha 2.7")
        self.assertIn("ALPHA 2.7", i18n.TEXTS["en"]["game_subtitle"])
        self.assertIn("АЛЬФА 2.7", i18n.TEXTS["ru"]["game_subtitle"])

    def test_global_exception_hook_logs_crash_file(self):
        old_sys_hook = sys.excepthook
        old_installed = settings._CRASH_HOOKS_INSTALLED
        old_prev = settings._PREV_SYS_EXCEPTHOOK
        try:
            settings._CRASH_HOOKS_INSTALLED = False
            settings._PREV_SYS_EXCEPTHOOK = None
            with patch.object(settings, "get_user_data_dir", return_value=self._td.name):
                with patch.object(sys, "excepthook", lambda *a, **k: None):
                    settings.install_global_exception_hooks(force=True)
                    try:
                        raise RuntimeError("alpha2_synthetic_crash")
                    except RuntimeError as exc:
                        sys.excepthook(type(exc), exc, exc.__traceback__)
                    # KeyboardInterrupt must not create a crash log entry
                    before_sz = os.path.getsize(os.path.join(self._td.name, "crash_log.txt"))
                    sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
                    after_sz = os.path.getsize(os.path.join(self._td.name, "crash_log.txt"))
                    self.assertEqual(before_sz, after_sz)
            crash_path = os.path.join(self._td.name, "crash_log.txt")
            self.assertTrue(os.path.isfile(crash_path))
            with open(crash_path, "r", encoding="utf-8") as fh:
                content = fh.read()
            self.assertIn("alpha2_synthetic_crash", content)
        finally:
            sys.excepthook = old_sys_hook
            settings._CRASH_HOOKS_INSTALLED = old_installed
            settings._PREV_SYS_EXCEPTHOOK = old_prev

    def test_lru_cache_pruning_and_clear_render_caches(self):
        c = {}
        for k in ("a", "b", "c"):
            settings._prune_cache(c, 3)
            c[k] = k
        # Simulate LRU refresh of "a"
        c["a"] = c.pop("a")
        settings._prune_cache(c, 3)
        c["d"] = "d"
        self.assertIn("a", c)
        self.assertNotIn("b", c)

        # Register & populate module caches, verify clear_render_caches flushes all
        settings._STONE_GRAIN_CACHE["k_test"] = "v"
        player_mod._ORB_SPRITE_CACHE["k_test"] = "v"
        player_mod._PLAYER_TAG_CACHE["k_test"] = "v"
        items.ICON_CACHE["k_test"] = "v"
        items._PICKUP_SPRITE_CACHE["k_test"] = "v"
        room_mod._OBSTACLE_SPRITE_CACHE["k_test"] = "v"
        lighting._LOCAL_RADIAL_CACHE["k_test"] = "v"
        bosses._BOSS_BASE_CACHE["k_test"] = "v"
        social_systems._FONT_CACHE["k_test"] = "v"
        social_systems._DIM_OVERLAY_CACHE["k_test"] = "v"
        ui_mod._HEART_SPRITE_CACHE["k_test"] = "v"
        enemy._ALLY_CACHE["k_test"] = "v"
        bullet._ENEMY_PROJ_CACHE["k_test"] = "v"
        mods._MONO_FONT_CACHE["k_test"] = "v"

        settings.clear_render_caches(include_text=True)

        for bucket in (
            settings._STONE_GRAIN_CACHE,
            player_mod._ORB_SPRITE_CACHE,
            player_mod._PLAYER_TAG_CACHE,
            items.ICON_CACHE,
            items._PICKUP_SPRITE_CACHE,
            room_mod._OBSTACLE_SPRITE_CACHE,
            lighting._LOCAL_RADIAL_CACHE,
            bosses._BOSS_BASE_CACHE,
            social_systems._FONT_CACHE,
            social_systems._DIM_OVERLAY_CACHE,
            ui_mod._HEART_SPRITE_CACHE,
            enemy._ALLY_CACHE,
            bullet._ENEMY_PROJ_CACHE,
            mods._MONO_FONT_CACHE,
        ):
            self.assertEqual(len(bucket), 0)

    def test_save_deserialization_sanitizes_nan_inf_and_oob(self):
        bad_player = {
            "hero_id": "isaac",
            "x": float("nan"),
            "y": float("inf"),
            "vx": float("-inf"),
            "vy": float("nan"),
            "hp": 999999,
            "max_hp": -5,
            "damage": float("nan"),
            "speed": -99.0,
            "shot_speed": float("inf"),
            "shot_range": 9999999,
        }
        p = saves._deserialize_player(bad_player)
        self.assertTrue(math.isfinite(p.x))
        self.assertTrue(math.isfinite(p.y))
        self.assertGreaterEqual(p.x, settings.PLAYABLE_LEFT)
        self.assertLessEqual(p.x, settings.PLAYABLE_RIGHT)
        self.assertGreaterEqual(p.max_hp, 2)
        self.assertLessEqual(p.hp, p.max_hp)
        self.assertTrue(math.isfinite(p.damage) and p.damage > 0.0)
        self.assertTrue(math.isfinite(p.speed) and p.speed > 0.0)
        self.assertTrue(math.isfinite(p.shot_speed) and p.shot_speed > 0.0)

        bad_room = {
            "coord": [0, 0],
            "room_type": "normal",
            "obstacles": [{"x": float("nan"), "y": 240, "w": 40, "h": 40, "kind": "rock", "hp": 3}],
            "pickups": [{"x": float("inf"), "y": -5000, "kind": "coin", "alive": True}],
        }
        rm = saves._deserialize_room(bad_room)
        for obs in rm.obstacles:
            self.assertGreaterEqual(obs.rect.left, settings.PLAYABLE_LEFT)
            self.assertLessEqual(obs.rect.right, settings.PLAYABLE_RIGHT)
        for pk in rm.pickups:
            self.assertTrue(math.isfinite(pk.x) and math.isfinite(pk.y))

    def test_player_and_projectile_anti_tunneling_substeps(self):
        rm = room_mod.Room((0, 0), "normal", 1)
        rm.doors.clear()
        rm.obstacles = [room_mod.Obstacle(412, 380, kind="rock", size=44)]

        # Fast player dash/sprint cannot tunnel across rock barrier at dt=2.5
        p = player_mod.Player(370, 380, "isaac")
        p.speed = 24.0
        p.update(1, 0, rm, [], dt=2.5)
        self.assertLess(p.x, rm.obstacles[0].rect.centerx)

        # Fast projectile cannot tunnel through the rock wall
        proj = bullet.Projectile(372, 380, 36.0, 0.0, 3.5, 500.0, radius=6)
        proj.update(rm, [], dt=2.5)
        self.assertFalse(proj.alive)

    def test_nav_grid_geometry_and_new_screens(self):
        _ensure_event_queue()
        game = main_mod.Game()
        try:
            # Solo menu nav grid non-overlapping with hero box, menu box, and mode panel
            game.coop_enabled = False
            game.state = "MENU"
            game.step_frame(1.0)
            nav_panel, nav_cards = game._menu_nav_grid_rects()
            self.assertEqual(len(nav_cards), 4)
            hero_box, _, _ = game._menu_hero_rects()
            self.assertFalse(nav_panel.colliderect(hero_box))
            for mb in game._menu_button_rects():
                self.assertFalse(nav_panel.colliderect(mb))
            for mr in game._menu_mode_rects():
                self.assertFalse(nav_panel.colliderect(mr))
            for i in range(len(nav_cards)):
                for j in range(i + 1, len(nav_cards)):
                    self.assertFalse(nav_cards[i].colliderect(nav_cards[j]))

            # Co-op nav grid strip non-overlapping with mode panel and preview bar
            game.coop_enabled = True
            nav_panel_c, nav_cards_c = game._menu_nav_grid_rects()
            self.assertEqual(len(nav_cards_c), 4)
            tab_rects, hide_rc = game._menu_preview_rects()
            self.assertFalse(nav_panel_c.colliderect(hide_rc))
            for trc in tab_rects:
                self.assertFalse(nav_panel_c.colliderect(trc))
            for mr in game._menu_mode_rects():
                self.assertFalse(nav_panel_c.colliderect(mr))

            # Activate all 4 grid items cleanly
            game.coop_enabled = False
            self.assertTrue(game._activate_nav_grid_item(0))
            self.assertEqual(game.state, "GAME_MODES")
            game.step_frame(1.0)
            # Safe MOUSEMOTION with empty buttons tuple
            pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(300, 300), buttons=()))
            self.assertTrue(game.handle_events())
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
            self.assertTrue(game.handle_events())
            self.assertEqual(game.state, "MENU")

            self.assertTrue(game._activate_nav_grid_item(1))
            self.assertEqual(game.state, "ACCOUNTS")
            self.assertEqual(game.acc_tab, 2)
            game.step_frame(1.0)
            fl_rc = game._accounts_friends_lan_rect()
            self.assertGreater(fl_rc.w, 100)

            self.assertTrue(game._activate_nav_grid_item(2))
            self.assertEqual(game.state, "LEADERBOARD")
            game.step_frame(1.0)
            pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(200, 200), buttons=()))
            self.assertTrue(game.handle_events())
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0))
            self.assertTrue(game.handle_events())
            self.assertEqual(game.lb_sort_key, "wins")
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
            self.assertTrue(game.handle_events())
            self.assertEqual(game.state, "MENU")

            self.assertTrue(game._activate_nav_grid_item(3))
            self.assertEqual(game.state, "MODS")
        finally:
            main_mod._ACTIVE_GAME = None

    def test_account_leaderboard_sorting(self):
        mgr = accounts.AccountManager(data_dir=self._td.name)
        a2 = mgr.create_account("Champion")
        a2["stats"]["wins"] = 5
        a2["stats"]["best_floor"] = 7
        a2["stats"]["best_wave"] = 14
        a2["stats"]["kills"] = 420
        mgr.save()
        board = mgr.get_leaderboard(sort_by="score")
        self.assertGreaterEqual(len(board), 2)
        self.assertEqual(board[0]["name"], "Champion")
        self.assertEqual(board[0]["rank"], 1)
        by_wave = mgr.get_leaderboard(sort_by="wave")
        self.assertEqual(by_wave[0]["best_wave"], 14)


if __name__ == "__main__":
    unittest.main()

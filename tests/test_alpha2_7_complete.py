"""Verification suite for DARKVAULT Alpha 2.7 (visuals, lighting, shards, console commands, hidden code editor, UX, smart download & hidden crashlog)."""

import os
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)
if os.path.join(ROOT_DIR, "tests") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT_DIR, "tests"))

import test_overhaul  # noqa: E402

test_overhaul._ensure_full_pygame_stub()

import pygame  # noqa: E402
import build_common  # noqa: E402
import bullet  # noqa: E402
import console  # noqa: E402
import cutscene  # noqa: E402
import game_modes  # noqa: E402
import hero_visuals  # noqa: E402
import enemy_visuals  # noqa: E402
import boss_visuals  # noqa: E402
import npc_visuals  # noqa: E402
import i18n  # noqa: E402
import settings  # noqa: E402
import ui  # noqa: E402
import main as main_mod  # noqa: E402
from heroes import HERO_ROSTER  # noqa: E402
from enemy import REGULAR_ENEMY_TYPES  # noqa: E402
from bosses import PLAYABLE_BOSS_KEYS  # noqa: E402
from room import NPC_KEYS  # noqa: E402


class Alpha27CompleteTests(unittest.TestCase):
    def test_version_and_bundle_preflight(self):
        self.assertEqual(settings.GAME_VERSION, "Alpha 2.7")
        self.assertEqual(settings.GAME_VERSION_SEMVER, "2.7.0")
        self.assertEqual(build_common.APP_VERSION_DISPLAY, "Alpha 2.7")
        self.assertEqual(build_common.APP_VERSION_SEMVER, "2.7.0")
        self.assertEqual(i18n.TEXTS["ru"]["alpha_badge"], "АЛЬФА 2.7")
        self.assertEqual(i18n.TEXTS["en"]["alpha_badge"], "ALPHA 2.7")
        pf = build_common.preflight_bundle_check(require_portal_client=True)
        self.assertEqual(pf["missing"], [])

    def test_shards_and_projectile_lights(self):
        parts = []
        bullet.spawn_obstacle_shards(parts, 320, 240, "urn", count=6)
        self.assertEqual(len(parts), 6)
        surf = pygame.Surface((1280, 720))
        for p in parts:
            self.assertEqual(p.material, "ceramic")
            p.update(1.0)
            p.draw(surf)
        shot = bullet.Projectile(200, 200, 6, 0, damage=3.0)
        ls = shot.get_light_source()
        self.assertIsNotNone(ls)
        self.assertEqual(len(ls), 4)
        eshot = bullet.EnemyProjectile(260, 200, -4, 0, radius=6.0)
        els = eshot.get_light_source()
        self.assertIsNotNone(els)
        self.assertEqual(len(els), 4)

    def test_console_commands_and_hidden_code_editor(self):
        required = {
            "help", "clear", "status", "spawn_enemy", "spawn_boss", "clear_enemies",
            "give_artifact", "remove_artifact", "heal", "set_gold", "set_combo",
            "next_room", "goto_floor", "set_mode", "companion_cmd", "god_safe",
            "reset_cooldowns", "list_ids", "code_editor",
        }
        missing = required - set(console.COMMAND_NAMES)
        self.assertEqual(missing, set())

        # Open UI must not advertise Code Editor
        self.assertNotIn("РЕДАКТОР КОДА", i18n.TEXTS["ru"]["menu_mods"].upper())
        self.assertNotIn("CODE EDITOR", i18n.TEXTS["en"]["menu_mods"].upper())
        self.assertNotIn("IDE", i18n.TEXTS["ru"]["nav_workshop_sub"].upper())

        game = main_mod.Game()
        game.start_new_run()
        self.assertFalse(game.code_editor.open)

        game.console.execute("set_gold 42", game)
        self.assertEqual(game.player.coins, 42)
        self.assertTrue(game.is_test_run)

        etype = REGULAR_ENEMY_TYPES[0]
        game.console.execute(f"spawn_enemy {etype} 2", game)
        self.assertGreaterEqual(len(game.current_room.enemies), 2)

        game.console.execute("clear_enemies", game)
        self.assertTrue(game.current_room.cleared)

        game.console.execute("give_artifact sad_onion", game)
        self.assertIn("sad_onion", game.player.collected_ids)
        game.console.execute("remove_artifact sad_onion", game)
        self.assertNotIn("sad_onion", game.player.collected_ids)

        game.console.execute("god_safe on", game)
        self.assertTrue(game.player.god_mode)
        game.console.execute("reset_cooldowns", game)
        self.assertEqual(game.player.dash_cd, 0.0)

        game.console.execute("list_ids enemies", game)
        game.console.execute("list_ids artifacts", game)

        # Hidden code editor syntax check, blocked imports, apply & rollback
        game.console.execute("code_editor open", game)
        self.assertTrue(game.code_editor.open)
        ok_bad, _ = game.code_editor.check_syntax("def broken(:")
        self.assertFalse(ok_bad)
        ok_imp, _ = game.code_editor.check_syntax("import os\n")
        self.assertFalse(ok_imp)

        game.player.coins = 5
        game.code_editor.set_source("player.coins = 77\n")
        ok_apply, _ = game.code_editor.apply(game)
        self.assertTrue(ok_apply)
        self.assertEqual(game.player.coins, 77)
        ok_rb, _ = game.code_editor.rollback(game)
        self.assertTrue(ok_rb)
        self.assertEqual(game.player.coins, 5)
        game.console.execute("code_editor close", game)
        self.assertFalse(game.code_editor.open)

    def test_ux_three_words_pause_controls_and_first_room_hint(self):
        for mk in settings.GAME_MODES:
            meta = game_modes.get_mode_meta(mk)
            self.assertTrue(meta.get("three_words_ru"))
            self.assertTrue(meta.get("three_words_en"))

        u = ui.UI()
        self.assertEqual(len(u.get_pause_rects(touch_active=False)), 8)
        self.assertIn("pause_controls", i18n.TEXTS["ru"])
        self.assertIn("pause_controls", i18n.TEXTS["en"])
        self.assertIn("first_room_hint", i18n.TEXTS["ru"])
        self.assertIn("first_room_hint", i18n.TEXTS["en"])

    def test_entity_visuals_and_ending_illustrations(self):
        surf = pygame.Surface((1280, 720))
        for h in HERO_ROSTER:
            hero_visuals.draw_humanoid_hero(surf, h["id"], 200, 200, 180, 120, 230, anim_state="cast", hurt_active=True)
        for et in REGULAR_ENEMY_TYPES:
            enemy_visuals.draw_angular_enemy(surf, et, 300, 200, 18, flash=True)
        for bk in PLAYABLE_BOSS_KEYS[:6]:
            boss_visuals.draw_angular_boss(surf, bk, 400, 200, 38, flash=True, phase=2, windup_progress=0.7)
        for nk in NPC_KEYS[:6]:
            npc_visuals.draw_npc_portrait(surf, nk, 160, 160, emotion="happy")
        for eid in game_modes.ENDINGS_CATALOG.keys():
            cutscene.draw_ending_illustration(surf, eid, HERO_ROSTER[0]["id"], 640, 360, 220, 120, timer=12.0)

    def test_index_html_smart_download_and_hidden_crashlog(self):
        html_path = os.path.join(ROOT_DIR, "index.html")
        with open(html_path, "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("btn-smart-download", html)
        self.assertIn("btn-toggle-crashlog", html)
        self.assertIn('id="acc-support-crashlog-wrap" hidden', html)
        self.assertIn("Alpha 2.7", html)


if __name__ == "__main__":
    unittest.main()

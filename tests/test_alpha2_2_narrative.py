import os
import sys
import types
import unittest
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)

from tests.test_overhaul import _IsolatedDataMixin, _ensure_full_pygame_stub  # noqa: E402

_ensure_full_pygame_stub()

import pygame  # noqa: E402
import bullet  # noqa: E402
import combat_core  # noqa: E402
import companion_ai  # noqa: E402
import cutscene  # noqa: E402
import enemy as enemy_mod  # noqa: E402
import i18n  # noqa: E402
import main as main_mod  # noqa: E402
import npc_visuals  # noqa: E402
import oaths  # noqa: E402
import player as player_mod  # noqa: E402
import room as room_mod  # noqa: E402
import saves  # noqa: E402
import settings  # noqa: E402
import social_systems  # noqa: E402
import ui as ui_mod  # noqa: E402


class Alpha22NarrativeSystemsTests(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._enter_temp_data()
        self.patches = [
            patch.object(main_mod, "play_sound", lambda *a, **k: None),
            patch.object(social_systems, "play_sound", lambda *a, **k: None),
            patch.object(companion_ai, "play_sound", lambda *a, **k: None),
            patch.object(oaths, "play_sound", lambda *a, **k: None),
            patch.object(cutscene, "play_sound", lambda *a, **k: None),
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

    def test_json_dialogue_database_covers_all_21_npcs_with_emotions(self):
        db = social_systems.load_npc_dialogues(force_reload=True)
        self.assertEqual(len(room_mod.NPC_KEYS), 21)
        for key in room_mod.NPC_KEYS:
            self.assertIn(key, db, f"Missing NPC key in npc_dialogues.json: {key}")
            self.assertIn(key, social_systems.NPC_DIALOGUE_DB, f"Missing NPC fallback DB entry: {key}")
            entry = db[key]
            self.assertEqual(len(entry["name"]), 2)
            self.assertEqual(len(entry["role"]), 2)
            nodes = entry.get("nodes", {})
            self.assertIn("start", nodes)
            for nid, node in nodes.items():
                self.assertIn(node.get("emotion", "neutral"), social_systems.EMOTION_META)
                self.assertTrue(len(node.get("text_ru", "")) >= 6, f"{key}.{nid} missing text_ru")
                self.assertTrue(len(node.get("text_en", "")) >= 6, f"{key}.{nid} missing text_en")
                self.assertTrue(len(node.get("choices", [])) >= 1, f"{key}.{nid} missing choices")

    def test_dialogue_typewriter_branching_and_artifact_requirements(self):
        p = player_mod.Player(420.0, 360.0, "isaac")
        p.coins = 20
        p.collected_ids = []
        om = oaths.OathManager()
        dlg = social_systems.DialogueScene()
        dlg.open("pale_wanderer", floor_level=3, player=p, oath_manager=om)

        self.assertTrue(dlg.active)
        self.assertTrue(dlg.is_typing())
        self.assertEqual(dlg.emotion, "mystic")

        # Typewriter advances gradually and can finish instantly
        for _ in range(10):
            dlg.update(1.0)
        self.assertGreater(dlg.typed_chars, 0)
        dlg.finish_typing()
        self.assertFalse(dlg.is_typing())

        # Artifact choice is visible but locked until player owns matching relic
        art_idx = next(i for i, ch in enumerate(dlg.visible_choices) if ch.get("next") == "artifact_secret")
        self.assertFalse(dlg.visible_choices[art_idx]["_enabled"])

        p.collected_ids.append("eclipse_shard")
        dlg._rebuild_options(p, om)
        self.assertTrue(dlg.visible_choices[art_idx]["_enabled"])

        # Executing artifact choice branches cleanly to artifact_secret
        dlg._execute_option(art_idx, p, None, om)
        self.assertEqual(dlg.node_id, "artifact_secret")
        self.assertEqual(dlg.emotion, "happy")

        # Render dialogue frame cleanly
        surf = pygame.Surface((1280, 720))
        dlg.draw(surf)
        self.assertTrue(len(dlg.option_rects) >= 2)
        dlg.close()
        self.assertFalse(dlg.active)

    def test_companion_recruitment_ai_avoidance_commands_and_room_transfer(self):
        p = player_mod.Player(420.0, 360.0, "isaac")
        rm = room_mod.Room((0, 0), "normal", 1)
        npc = room_mod.MysticalNPC(460.0, 360.0, "pale_wanderer")
        comp = companion_ai.recruit_npc_companion(p, "pale_wanderer", room=rm, source_obj=npc)
        self.assertIsNotNone(comp)
        self.assertFalse(npc.alive)
        self.assertEqual(len(p.companions), 1)

        # Place floor hazard right on companion to test avoidance push
        hz = combat_core.FloorHazard("void_mire", comp.x - 5.0, comp.y)
        rm.floor_hazards.append(hz)
        enemy_target = enemy_mod.create_enemy("hopper", comp.x + 120.0, comp.y, floor_level=1)
        en_proj = bullet.Projectile(comp.x + 25.0, comp.y, -4.0, 0.0, 1.0, 200.0)

        p_shots = []
        parts = []
        comp.attack_cd = 0.0
        comp.gcd_timer = 0.0
        for _ in range(25):
            comp.update(p, rm, [enemy_target], enemy_projectiles=[en_proj], player_shots=p_shots, particles=parts, dt=1.0)

        self.assertGreater(comp.dodged_hazards, 0)
        self.assertTrue(any(getattr(s, "from_companion", False) for s in p_shots))

        # Commands: guard, hold, follow, dismiss
        ok, _ = companion_ai.apply_companion_command(p, "guard", lang="en")
        self.assertTrue(ok)
        self.assertEqual(p.companions[0].command, "guard")

        ok, _ = companion_ai.apply_companion_command(p, "hold", lang="en")
        self.assertTrue(ok)
        self.assertEqual(p.companions[0].command, "hold")

        # Moving to new room repositions active companions safely near player (away from walls) and resets hold
        p.x, p.y = 640.0, 420.0
        p.reset_for_new_room(rm)
        self.assertEqual(p.companions[0].command, "follow")
        self.assertLess(abs(p.companions[0].x - p.x) + abs(p.companions[0].y - p.y), 96.0)
        self.assertIsNone(p.companions[0].pending_target)

        # Recruit melee Shadow and verify melee strike registers
        sh_comp = companion_ai.recruit_npc_companion(p, "silent_shadow", room=rm)
        sh_comp.x, sh_comp.y = enemy_target.x - 30.0, enemy_target.y
        sh_comp.attack_cd = 0.0
        sh_comp.gcd_timer = 0.0
        hp_before = enemy_target.hp
        for _ in range(15):
            sh_comp.update(p, rm, [enemy_target], player_shots=p_shots, particles=parts, dt=1.0)
        self.assertLess(enemy_target.hp, hp_before)

        ok, _ = companion_ai.apply_companion_command(p, "dismiss", lang="en")
        self.assertTrue(ok)
        self.assertEqual(len(p.companions), 0)

    def test_oaths_pledge_modifiers_violation_punisher_and_cleanse(self):
        rm = room_mod.Room((1, 0), "normal", 2)
        p = player_mod.Player(420.0, 360.0, "isaac")
        p.hp = 4
        p.max_hp = 6
        p.coins = 12
        om = oaths.OathManager()

        # 1. Ash Blade: forbids red-heart healing
        base_dmg = p.damage
        ok, _ = om.pledge("ash_blade", p, lang="en")
        self.assertTrue(ok)
        self.assertGreater(p.damage, base_dmg)
        self.assertGreater(om.get_modifiers(p)["crit_bonus"], 0.0)

        broken = om.check_violation("heal_red", p, room=rm, floor_level=2, lang="en")
        self.assertIn("ash_blade", broken)
        self.assertTrue(om.has_curse())
        self.assertTrue(any(getattr(e, "is_oath_punisher", False) for e in rm.enemies))
        self.assertGreater(p.sealed_timer, 0.0)

        # Confessional / cleanse lifts curses & debuffs
        ok_cl, _ = om.cleanse_curses(p, lang="en")
        self.assertTrue(ok_cl)
        self.assertFalse(om.has_curse())
        self.assertEqual(p.sealed_timer, 0.0)

        # 2. Gilded Scale: forbids dropping below 10 coins
        om.pledge("gilded_scale", p, lang="en")
        self.assertTrue(p.has_steam_sale)
        p.coins = 4
        broken2 = om.check_violation("coins_update", p, room=rm, floor_level=2, lang="en")
        self.assertIn("gilded_scale", broken2)
        self.assertFalse(p.has_steam_sale)

        # 3. Silent Step (no_bombs), Iron Resolve (no_combat_dash), Unbroken Streak (no_active_combat)
        om.pledge("silent_step", p, lang="en")
        self.assertIn("silent_step", om.check_violation("place_bomb", p, room=rm, floor_level=2, lang="en"))
        om.pledge("iron_resolve", p, lang="en")
        self.assertIn("iron_resolve", om.check_violation("combat_dash", p, room=rm, floor_level=2, lang="en"))
        om.pledge("unbroken_streak", p, lang="en")
        self.assertIn("unbroken_streak", om.check_violation("active_used_combat", p, room=rm, floor_level=2, lang="en"))

    def test_cutscene_manager_camera_pan_beats_and_render(self):
        cm = cutscene.CutsceneManager(
            kind="oath_ceremony",
            hero_id="isaac",
            npc_key="ancient_oracle",
            oath_id="iron_resolve",
            focus_pos=(880.0, 320.0),
            player_pos=(360.0, 360.0),
        )
        world_buf = pygame.Surface((1280, 720))
        surf = pygame.Surface((1280, 720))
        f_big = pygame.font.Font(None, 36)
        f_med = pygame.font.Font(None, 24)
        f_sm = pygame.font.Font(None, 18)

        off0 = cm.get_camera_offset()
        self.assertEqual(off0, (0.0, 0.0))

        for _ in range(45):
            cm.update(1.0)
        off_mid = cm.get_camera_offset()
        self.assertLess(off_mid[0], -10.0)
        idx, beat = cm.current_beat()
        self.assertGreaterEqual(idx, 0)
        self.assertIsNotNone(beat)

        cm.draw(surf, f_big, f_med, f_sm, world_surface=world_buf)
        cm.skip()
        self.assertTrue(cm.finished)

        # Backward-compatible BossCutscene also runs with world_surface pan
        bc = cutscene.BossCutscene("isaac", "monstro", focus_pos=(900.0, 260.0), player_pos=(320.0, 360.0))
        bc.update(30.0)
        bc.draw(surf, f_big, f_med, f_sm, world_surface=world_buf)
        self.assertFalse(bc.finished)

    def test_game_integration_console_hotkeys_save_load_and_version(self):
        game = main_mod.Game()
        game.start_new_run()
        self.assertEqual(game.state, "PLAYING")

        # Console /companion_cmd and /oath
        game.console.execute("/companion_cmd recruit pale_wanderer", game)
        self.assertEqual(len(game.player.companions), 1)
        game.console.execute("/companion_cmd guard", game)
        self.assertEqual(game.player.companions[0].command, "guard")

        # Hotkey [Z] cycles companion stance when squad non-empty
        fake_ev = types.SimpleNamespace(type=pygame.KEYDOWN, key=pygame.K_z, mod=0, unicode="z")
        with patch.object(pygame.event, "get", return_value=[fake_ev]):
            game.handle_events()
        self.assertEqual(game.player.companions[0].command, "hold")

        # Dialogue oath pledge launches oath_ceremony CutsceneManager
        game.dialogue_scene.open("ancient_oracle", floor_level=1, player=game.player, oath_manager=game.oath_manager, room=game.current_room)
        oath_idx = next(i for i, ch in enumerate(game.dialogue_scene.visible_choices) if ch.get("next") == "oath_offer")
        game.dialogue_scene._execute_option(oath_idx, game.player, game.current_room, game.oath_manager)
        confirm_idx = next(i for i, ch in enumerate(game.dialogue_scene.visible_choices) if ch.get("action", {}).get("type") == "pledge_oath")
        game.dialogue_scene._execute_option(confirm_idx, game.player, game.current_room, game.oath_manager)
        game._handle_dialogue_post_actions()
        self.assertEqual(game.state, "CUTSCENE")
        self.assertEqual(game.cutscene.kind, "oath_ceremony")
        game.cutscene.skip()
        game.state = "PLAYING"

        # Save / load round-trip preserves companions and oaths
        ok_save, reason_save = saves.save_run_to_slot(1, game)
        self.assertTrue(ok_save, reason_save)
        game.player.companions.clear()
        game.oath_manager.reset()
        ok_load, reason_load = saves.load_run_from_slot(1, game)
        self.assertTrue(ok_load, reason_load)
        self.assertEqual(len(game.player.companions), 1)
        self.assertEqual(game.player.companions[0].npc_key, "pale_wanderer")
        self.assertTrue(game.oath_manager.has_oath("iron_resolve"))

        # Interactive HUD draw with squad & oath strips
        game._draw_playing()

        # Shopkeeper Dialogue opens ShopChat on choice, Computer Terminal distinguishes [E] vs touch
        sk = room_mod.Shopkeeper(500, 360)
        game.current_room.shopkeepers.append(sk)
        game.player.x, game.player.y = 500.0, 360.0
        self.assertTrue(game._try_room_interact(game.player))
        self.assertTrue(game.dialogue_scene.active)
        shop_idx = next(i for i, ch in enumerate(game.dialogue_scene.visible_choices) if ch.get("next") == "__open_shop__")
        game.dialogue_scene._execute_option(shop_idx, game.player, game.current_room, game.oath_manager)
        game._handle_dialogue_post_actions()
        self.assertTrue(game.shop_chat.active)
        game.shop_chat.close()

        term = room_mod.Machine(640, 360, "computer_terminal")
        game.current_room.machines.append(term)
        game.player.x, game.player.y = 640.0, 360.0
        # [E] / allow_terminal=True opens DialogueScene for terminal
        self.assertTrue(game._try_room_interact(game.player, allow_terminal=True))
        self.assertTrue(game.dialogue_scene.active)
        self.assertEqual(game.dialogue_scene.npc_key, "computer_terminal")
        game.dialogue_scene.close()

        # Version parity
        self.assertEqual(settings.GAME_VERSION, "Alpha 2.7")
        self.assertEqual(settings.GAME_VERSION_SEMVER, "2.7.0")
        self.assertEqual(i18n.TEXTS["ru"]["alpha_badge"], "АЛЬФА 2.7")
        self.assertEqual(i18n.TEXTS["en"]["alpha_badge"], "ALPHA 2.7")


if __name__ == "__main__":
    unittest.main()

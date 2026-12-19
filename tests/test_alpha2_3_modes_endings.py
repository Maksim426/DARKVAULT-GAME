import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
for p in (GAME_DIR, TESTS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import test_stability

test_stability._install_pygame_stub()

import pygame
import accounts
import bosses as bosses_mod
import cutscene as cutscene_mod
import enemy as enemy_mod
import game_modes
import i18n
import main as main_mod
import room as room_mod
import saves
import settings


class TestAlpha23ModesAndEndings(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        patches = [
            patch.object(settings, "get_user_data_dir", return_value=self._td.name),
            patch.object(accounts, "get_user_data_dir", return_value=self._td.name),
            patch.object(saves, "get_user_data_dir", return_value=self._td.name),
            patch.object(main_mod, "play_sound", lambda *a, **k: None),
            patch.object(main_mod, "update_music", lambda *a, **k: None),
            patch.object(main_mod, "stop_computer_audio", lambda *a, **k: None),
            patch.object(main_mod, "update_computer_audio", lambda *a, **k: None),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.game = main_mod.Game()

    def tearDown(self):
        pass

    def test_14_modes_catalog_version_and_hub_ui(self):
        self.assertEqual(settings.GAME_VERSION, "Alpha 2.7")
        self.assertEqual(settings.GAME_VERSION_SEMVER, "2.7.0")
        self.assertEqual(len(settings.GAME_MODES), 14)

        for mk in settings.GAME_MODES:
            self.assertIn(mk, game_modes.MODE_CATALOG)
            meta = game_modes.get_mode_meta(mk)
            self.assertTrue(meta.get("rules_ru"))
            self.assertTrue(meta.get("rules_en"))
            self.assertIn(mk, i18n.TEXTS["ru"]["mode_names"])
            self.assertIn(mk, i18n.TEXTS["en"]["mode_names"])
            self.assertIn(mk, i18n.TEXTS["ru"]["mode_descs"])
            self.assertIn(mk, i18n.TEXTS["en"]["mode_descs"])

        # Menu 7x2 mode grid fits cleanly without overlaps
        m_rects = self.game._menu_mode_rects()
        self.assertEqual(len(m_rects), 14)
        for i, ra in enumerate(m_rects):
            for j, rb in enumerate(m_rects):
                if i != j:
                    self.assertFalse(ra.colliderect(rb), f"Menu mode rect overlap {i} vs {j}")

        # Mode Hub renders cleanly and selects + launches a mode
        self.game.state = "GAME_MODES"
        self.game._draw_game_modes_hub()
        hub_rects = self.game._game_modes_rects()
        self.assertIn("cards", hub_rects)
        self.assertIn("inspector", hub_rects)
        self.assertIn("play", hub_rects)

        # Scroll down to reach Alpha 2.3 modes and verify selection update
        self.game.modes_scroll = 4
        self.game._draw_game_modes_hub()
        target_idx = settings.GAME_MODES.index("abyss_echo")
        slot = target_idx - self.game.modes_scroll
        self.assertTrue(0 <= slot < len(hub_rects["cards"]))
        self.game.selected_mode_idx = target_idx
        self.game._draw_game_modes_hub()
        self.assertEqual(settings.GAME_MODES[self.game.selected_mode_idx], "abyss_echo")

    def test_console_set_mode_command_and_autocomplete(self):
        # Verify autocomplete lists modes
        self.game.console.toggle(True)
        self.game.console.input_text = "set_mode pac"
        self.game.console._autocomplete()
        self.assertIn("pact_run", self.game.console.input_text)

        # Execute set_mode via console during run
        self.game.selected_mode_idx = settings.GAME_MODES.index("classic")
        self.game.start_new_run()
        self.game.console.execute("/set_mode dark_trial", self.game)
        self.assertEqual(self.game.game_mode, "dark_trial")
        self.assertEqual(settings.GAME_MODES[self.game.selected_mode_idx], "dark_trial")

        self.game.console.execute("/set_mode pact_run", self.game)
        self.assertEqual(self.game.game_mode, "pact_run")
        self.assertEqual(self.game.state, "PACT_DRAFT")

    def test_pact_run_contracts_fidelity_milestones_and_punishers(self):
        self.game.selected_mode_idx = settings.GAME_MODES.index("pact_run")
        self.game.start_new_run()
        self.assertEqual(self.game.state, "PACT_DRAFT")
        opts = self.game.mode_manager.pact_draft_options
        self.assertEqual(len(opts), 3)
        self.assertEqual([o["tier"] for o in opts], [1, 2, 3])

        # Draw modal without error and pick a contract
        surf = pygame.Surface((1280, 720))
        self.game.ui.draw_pact_draft_modal(surf, opts, 0, -1, 1, self.game.mode_manager.pact_fidelity)
        self.game._select_pact_contract_idx(0)
        self.assertEqual(self.game.state, "PLAYING")
        self.assertIsNotNone(self.game.mode_manager.pact_active)

        # Increase fidelity through clean room clears to trigger 75% and 95% milestones
        self.game.mode_manager.pact_violated_floor = False
        for _ in range(6):
            self.game.mode_manager.on_pact_room_cleared(self.game.current_room, [self.game.player], lang="ru")
        self.assertIn("m75", self.game.mode_manager.pact_milestones)
        self.assertIn("m95", self.game.mode_manager.pact_milestones)
        self.assertGreaterEqual(self.game.mode_manager.pact_fidelity, 95.0)

        # Force contract violation and confirm Punisher spawn + fidelity drop
        self.game.mode_manager.pact_active = dict(
            next(c for c in game_modes.FLOOR_CONTRACT_POOL if c["rule_key"] == "no_combat_dash")
        )
        self.game.mode_manager.pact_violated_floor = False
        self.game.mode_manager.pact_fidelity = 30.0
        before_enemies = len(self.game.current_room.enemies)
        viol = self.game.mode_manager.check_pact_violation(
            "combat_dash",
            self.game.player,
            self.game.current_room,
            floor_level=2,
            lang="ru",
        )
        self.assertIsNotNone(viol)
        self.assertTrue(self.game.mode_manager.pact_violated_floor)
        self.assertLess(self.game.mode_manager.pact_fidelity, 30.0)
        self.assertGreater(len(self.game.current_room.enemies), before_enemies)

    def test_dark_trial_arena_stagger_and_three_judgments(self):
        self.game.selected_mode_idx = settings.GAME_MODES.index("dark_trial")
        self.game.start_new_run()
        self.assertEqual(self.game.state, "PLAYING")

        surf = pygame.Surface((1280, 720))
        boss = bosses_mod.spawn_boss_for_room(self.game.current_room, "monstro", 640, 320, floor_level=1)[0]
        boss.alive = True
        self.game.current_room.bosses = [boss]
        self.game.current_room.room_type = "boss"

        # 1. Sigil puzzle trial -> complete -> boss staggered
        tr = self.game.mode_manager.start_boss_trial(self.game.current_room, floor_level=1, lang="ru")
        self.assertEqual(tr["kind"], "sigil_puzzle")
        for sig in sorted(tr["sigils"], key=lambda s: s["order"]):
            self.game.player.x, self.game.player.y = sig["x"], sig["y"]
            self.game.mode_manager.draw_boss_trial_floor(surf, 10.0, self.game.ui.font_tiny)
            self.game.mode_manager.update_boss_trial(
                self.game.current_room,
                [self.game.player],
                [boss],
                self.game.particles,
                dt=1.0,
                lang="ru",
            )
        self.assertTrue(tr["completed"])
        self.assertGreater(boss.weaken_timer, 150.0)
        self.assertGreater(boss.freeze_timer, 100.0)

        # 2. Reaction traps + survival gauntlet draw & progress
        tr2 = self.game.mode_manager.start_boss_trial(self.game.current_room, floor_level=2, lang="en")
        self.assertEqual(tr2["kind"], "reaction_traps")
        self.game.mode_manager.draw_boss_trial_floor(surf, 10.0, self.game.ui.font_tiny)
        tr3 = self.game.mode_manager.start_boss_trial(self.game.current_room, floor_level=3, lang="en")
        self.assertEqual(tr3["kind"], "survival_gauntlet")
        self.game.mode_manager.draw_boss_trial_floor(surf, 10.0, self.game.ui.font_tiny)

        # 3. Moral Judgment modal: spare / subjugate / execute
        self.game.mode_manager.prepare_boss_judgment("monstro", 1)
        self.game.state = "TRIAL_JUDGMENT"
        self.game.ui.draw_judgment_modal(surf, self.game.mode_manager.pending_judgment["boss_key"], 0, -1)
        self.game._apply_trial_judgment_idx(0)  # spare
        self.assertEqual(self.game.state, "PLAYING")
        self.assertEqual(self.game.ending_tracker.boss_judgments[-1]["choice"], "spare")

        self.game.mode_manager.prepare_boss_judgment("duke", 2)
        before_comp = len(self.game.player.companions)
        self.game._apply_trial_judgment_idx(1)  # subjugate -> spectral ally
        self.assertEqual(len(self.game.player.companions), before_comp + 1)
        self.assertEqual(self.game.ending_tracker.boss_judgments[-1]["choice"], "subjugate")

        self.game.mode_manager.prepare_boss_judgment("hollow", 3)
        self.game._apply_trial_judgment_idx(2)  # execute -> escalation
        self.assertEqual(self.game.ending_tracker.boss_judgments[-1]["choice"], "execute")
        self.assertGreater(self.game.mode_manager.trial_enemy_hp_mult, 1.0)

    def test_symbiosis_possess_shield_withdrawal_and_burst(self):
        self.game.selected_mode_idx = settings.GAME_MODES.index("symbiosis")
        self.game.start_new_run()
        self.assertEqual(self.game.state, "PLAYING")

        foe = enemy_mod.create_enemy("pooter", self.game.player.x + 30.0, self.game.player.y, floor_level=1)
        foe.alive = True
        self.game.current_room.enemies.append(foe)

        # Possess enemy via [V] helper
        ok = self.game._try_symbiosis_action()
        self.assertTrue(ok)
        self.assertIsNotNone(self.game.mode_manager.sym_host)
        self.assertTrue(self.game.player._mode_flight)
        self.assertEqual(self.game.ending_tracker.hosts_possessed, 1)

        # Draw host visual overlay & trigger [H] Host Surge
        surf = pygame.Surface((1280, 720))
        replaced = self.game.mode_manager.draw_symbiosis_player_overlay(surf, self.game.player, 15.0)
        self.assertTrue(replaced)
        b_ok, _ = self.game.mode_manager.trigger_symbiosis_burst(
            self.game.player,
            self.game.current_room,
            self.game.current_room.enemies,
            self.game.shots,
            self.game.particles,
            lang="en",
        )
        self.assertTrue(b_ok)
        self.assertGreater(len(self.game.shots), 0)

        # Host HP absorbs damage first; hitting 0 triggers Forced Ejection + Withdrawal
        self.game.mode_manager.sym_host["hp"] = 1
        self.game.player.invuln_timer = 0.0
        self.game.player.take_damage(1)
        self.assertIsNone(self.game.mode_manager.sym_host)
        self.assertGreater(self.game.mode_manager.sym_withdrawal_timer, 0.0)

    def test_abyss_echo_anomalies_forecast_stabilize_and_double_loot(self):
        self.game.selected_mode_idx = settings.GAME_MODES.index("abyss_echo")
        self.game.start_new_run()
        self.assertEqual(self.game.state, "PLAYING")

        # Seed anomalies cleanly and inspect forecasts from start room
        self.assertTrue(len(self.game.mode_manager.room_anomalies) > 0)
        # Ensure at least one neighbor of start has an anomaly for forecast check
        start_rm = self.game.rooms[self.game.current_coord]
        nb_coords = [getattr(d, "target_coord", d) for d in start_rm.doors.values()]
        self.assertTrue(len(nb_coords) > 0)
        target_nb = nb_coords[0]
        self.game.mode_manager.room_anomalies[target_nb] = {
            "id": "time_surge",
            "stabilized": False,
            "risk_active": True,
            "claimed": False,
            "mirror_spawned": False,
        }
        forecasts = self.game.mode_manager.get_neighbor_forecasts(self.game.rooms, self.game.current_coord, lang="en")
        self.assertTrue(len(forecasts) >= 1)
        self.assertAlmostEqual(self.game.mode_manager.get_room_sim_dt_mult(target_nb), 1.28, places=2)

        # Stabilize with coins
        self.game.player.coins = 10
        ok_st, _ = self.game.mode_manager.stabilize_current_anomaly(
            target_nb,
            self.game.player,
            self.game.particles,
            ending_tracker=self.game.ending_tracker,
            lang="en",
        )
        self.assertTrue(ok_st)
        self.assertEqual(self.game.player.coins, 5)
        self.assertEqual(self.game.ending_tracker.anomalies_stabilized, 1)

        # Risk an unstabilized room -> x2 clear loot
        risk_coord = (99, 99)
        risk_rm = room_mod.Room((99, 99), "normal", 1)
        self.game.mode_manager.room_anomalies[risk_coord] = {
            "id": "lantern_darkness",
            "stabilized": False,
            "risk_active": True,
            "claimed": False,
            "mirror_spawned": False,
        }
        self.assertAlmostEqual(self.game.mode_manager.get_room_lantern_mult(risk_coord), 0.56, places=2)
        before_pickups = len(risk_rm.pickups)
        banner = self.game.mode_manager.on_echo_room_cleared(
            risk_coord,
            risk_rm,
            self.game.player,
            ending_tracker=self.game.ending_tracker,
            lang="ru",
        )
        self.assertIsNotNone(banner)
        self.assertEqual(self.game.ending_tracker.anomalies_risked, 1)
        self.assertEqual(len(risk_rm.pickups), before_pickups + 2)

    def test_five_branched_endings_cutscene_accounts_and_save_roundtrip(self):
        # 1. Oathkeeper Ascension
        tr = game_modes.EndingTracker()
        tr.reset("pact_run")
        tr.pact_fidelity = 88.0
        tr.broken_oaths = 0
        self.assertEqual(tr.resolve_ending()["id"], "oathkeeper_ascension")

        # 2. Merciful Dawn
        tr = game_modes.EndingTracker()
        tr.reset("dark_trial")
        tr.record_boss_judgment(1, "monstro", "spare")
        tr.record_boss_judgment(2, "duke", "spare")
        tr.record_boss_judgment(3, "hollow", "subjugate")
        self.assertEqual(tr.resolve_ending()["id"], "merciful_dawn")

        # 3. Symbiotic Sovereign
        tr = game_modes.EndingTracker()
        tr.reset("symbiosis")
        tr.hosts_possessed = 4
        self.assertEqual(tr.resolve_ending()["id"], "symbiotic_sovereign")

        # 4. Abyssal Resonator
        tr = game_modes.EndingTracker()
        tr.reset("abyss_echo")
        tr.anomalies_risked = 5
        self.assertEqual(tr.resolve_ending()["id"], "abyssal_resonator")

        # 5. Iron Tyrant
        tr = game_modes.EndingTracker()
        tr.reset("dark_trial")
        tr.record_boss_judgment(1, "monstro", "execute")
        tr.record_boss_judgment(2, "duke", "execute")
        self.assertEqual(tr.resolve_ending()["id"], "iron_tyrant")

        # Full _on_run_end -> Ending Cutscene -> VICTORY screen -> Account stats
        self.game.selected_mode_idx = settings.GAME_MODES.index("abyss_echo")
        self.game.start_new_run()
        self.game.ending_tracker.anomalies_risked = 3
        self.game._on_run_end(won=True)
        self.assertEqual(self.game.state, "CUTSCENE")
        self.assertIsNotNone(self.game.cutscene)
        self.assertEqual(self.game.cutscene.kind, "ending")

        surf = pygame.Surface((1280, 720))
        self.game.cutscene.update(12.0)
        self.game.cutscene.draw(surf, self.game.ui.font_big, self.game.ui.font_small, self.game.ui.font_tiny, world_surface=None)
        self.game.cutscene.skip()
        self.assertTrue(self.game.cutscene.finished)
        # Simulate main update frame transition from CUTSCENE to VICTORY
        if self.game.cutscene.finished:
            if self.game.cutscene.kind == "ending":
                self.game.state = "VICTORY"
        self.assertEqual(self.game.state, "VICTORY")
        self.game.ui.draw_end_screen(
            surf,
            True,
            self.game.player,
            5,
            boss_key="pale_seraph",
            game_mode="abyss_echo",
            ending_summary=self.game._last_ending_summary,
        )

        # Verify AccountManager records mode_records and unlocked_endings
        rec = self.game.account_manager.get_mode_record("abyss_echo")
        self.assertGreaterEqual(rec["wins"], 1)
        self.assertIn("abyssal_resonator", self.game.account_manager.get_unlocked_endings())

        # Verify saves.py roundtrips mode_manager + ending_tracker cleanly
        self.game.selected_mode_idx = settings.GAME_MODES.index("pact_run")
        self.game.start_new_run()
        self.game._select_pact_contract_idx(1)
        self.game.mode_manager.pact_fidelity = 82.0
        self.game.ending_tracker.pact_fidelity = 82.0
        self.game.ending_tracker.anomalies_risked = 2

        ok_save, reason_save = saves.save_run_to_slot(1, self.game)
        self.assertTrue(ok_save, reason_save)

        self.game.mode_manager.reset("classic")
        self.game.ending_tracker.reset("classic")
        ok_load, reason_load = saves.load_run_from_slot(1, self.game)
        self.assertTrue(ok_load, reason_load)
        self.assertEqual(self.game.mode_manager.mode_id, "pact_run")
        self.assertAlmostEqual(self.game.mode_manager.pact_fidelity, 82.0, places=1)
        self.assertAlmostEqual(self.game.ending_tracker.pact_fidelity, 82.0, places=1)


if __name__ == "__main__":
    unittest.main()

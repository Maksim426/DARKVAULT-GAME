import os
import random
import sys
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
import bosses  # noqa: E402
import bullet  # noqa: E402
import combat_core  # noqa: E402
import enemy  # noqa: E402
import i18n  # noqa: E402
import main as main_mod  # noqa: E402
import player as player_mod  # noqa: E402
import room as room_mod  # noqa: E402
import settings  # noqa: E402
import ui as ui_mod  # noqa: E402


class Alpha21CombatSystemTests(_IsolatedDataMixin, unittest.TestCase):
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

    def test_combo_tracker_tiers_decay_reset_and_shockwave(self):
        ct = combat_core.ComboTracker(max_timer=120.0)
        self.assertEqual(ct.tier, 0)
        self.assertEqual(ct.multiplier(), 1.0)
        self.assertFalse(ct.can_trigger_shockwave())

        ct.register_hit(5)
        self.assertEqual(ct.count, 5)
        self.assertEqual(ct.tier, 1)
        b5 = ct.get_buffs()
        self.assertTrue(b5["x5_active"])
        self.assertFalse(b5["x10_active"])
        self.assertLess(b5["fire_delay_mult"], 1.0)

        ct.register_hit(5)
        self.assertEqual(ct.count, 10)
        self.assertEqual(ct.tier, 2)
        b10 = ct.get_buffs()
        self.assertTrue(b10["x10_active"])
        self.assertGreater(b10["crit_bonus"], 0.0)
        self.assertGreater(b10["armor_pierce_bonus"], 0.0)

        ct.register_hit(10)
        self.assertEqual(ct.count, 20)
        self.assertEqual(ct.tier, 3)
        self.assertTrue(ct.can_trigger_shockwave())
        ct.consume_shockwave(cd=20.0)
        self.assertFalse(ct.can_trigger_shockwave())
        ct.tick(25.0)
        self.assertTrue(ct.can_trigger_shockwave())

        prev = ct.break_on_damage()
        self.assertEqual(prev, 20)
        self.assertEqual(ct.count, 0)
        self.assertGreater(ct.break_flash, 0.0)

        ct.set_value(12)
        self.assertEqual(ct.count, 12)
        ct.tick(130.0)
        self.assertEqual(ct.count, 0)
        self.assertEqual(ct.best_count, 20)

    def test_attack_scheduler_phases_cooldowns_gcd_and_watchdog(self):
        sched = combat_core.AttackScheduler(gcd=12.0, queue_cap=2, initial_delay=0.0, counter_mult=1.45)
        sched.register_skill("slash", windup=8.0, strike=4.0, recovery=14.0, cooldown=40.0, weight=1.0, telegraph_shape="dash")
        sched.register_skill("slam", windup=10.0, strike=5.0, recovery=14.0, cooldown=40.0, weight=1.0, telegraph_shape="circle")
        sched.cooldowns["slash"] = 0.0
        sched.cooldowns["slam"] = 0.0

        seen = []
        for _ in range(180):
            ev = sched.update(dt=1.0, combat_phase=1, can_act=True, rng=random.Random(42))
            seen.extend(ev)
            self.assertLessEqual(len(sched.queue), 2)
        event_names = [e[0] for e in seen]
        self.assertIn("telegraph_start", event_names)
        self.assertIn("strike_start", event_names)
        self.assertIn("recovery_start", event_names)
        self.assertIn("recovery_end", event_names)
        self.assertGreaterEqual(sched.completed_cycles, 1)

        # Anti-loop watchdog prevents getting stuck inside a phase forever
        sched.phase_state = "telegraph"
        sched.active_skill = sched.skills["slash"]
        sched.phase_max = 10.0
        sched.phase_timer = 9999.0
        sched.phase_elapsed = 200.0
        ev_w = sched.update(dt=1.0, combat_phase=1, can_act=True)
        self.assertEqual(ev_w[0][0], "strike_start")

    def test_all_23_regular_enemies_have_unique_mechanics_and_render_telegraphs(self):
        self.assertEqual(len(enemy.REGULAR_ENEMY_TYPES), 23)
        mech_ids = [combat_core.get_enemy_combat_style(et)["mechanic_id"] for et in enemy.REGULAR_ENEMY_TYPES]
        self.assertEqual(len(mech_ids), len(set(mech_ids)), "All 23 enemies must have distinct mechanic_id values")

        cx = (settings.PLAYABLE_LEFT + settings.PLAYABLE_RIGHT) * 0.5
        cy = (settings.PLAYABLE_TOP + settings.PLAYABLE_BOTTOM) * 0.5
        surf = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
        room = room_mod.Room((0, 0), room_type="combat", seed=101, floor_level=1)
        p = player_mod.Player(cx - 100, cy, hero_id="isaac")

        for idx, et in enumerate(enemy.REGULAR_ENEMY_TYPES):
            en = enemy.create_enemy(et, cx + 90, cy, floor_level=1)
            en.disguised = False
            en.scheduler.gcd_timer = 0.0
            for sid in en.scheduler.cooldowns:
                en.scheduler.cooldowns[sid] = 0.0
            e_bullets = []
            for step in range(95):
                en.update(p, room, e_bullets, dt=1.0)
                if step % 15 == 0:
                    en.draw_floor_telegraph(surf)
            self.assertGreaterEqual(en.scheduler.completed_cycles + (1 if en.scheduler.is_busy() else 0), 1, f"Enemy {et} failed to run scheduler")
            self.assertTrue(len(en.mechanic_id) > 0)

        # Verify totem & floor hazard lifecycle and counter vulnerability bonus
        e_vuln = enemy.create_enemy("obsidian_automaton", cx, cy)
        e_vuln.hp = e_vuln.max_hp = 100.0
        e_vuln.scheduler.phase_state = "recovery"
        self.assertTrue(e_vuln.is_vulnerable())
        e_vuln.take_damage(10.0)
        self.assertAlmostEqual(e_vuln.hp, 100.0 - 14.5, places=1)

        # Totem shield reduces damage until armor_pierce or totem destroyed
        e_armored = enemy.create_enemy("gaper", cx, cy)
        e_armored.hp = e_armored.max_hp = 100.0
        e_armored.shield_linked_timer = 30.0
        e_armored.take_damage(10.0, armor_pierce=0.0)
        self.assertGreater(e_armored.hp, 93.0)

        totem = combat_core.CombatTotem("shield_link", cx, cy, hp=12.0)
        totem.update(1.0, [e_armored])
        totem.draw(surf, [e_armored], time_acc=1.0)
        totem.take_damage(15.0)
        self.assertFalse(totem.alive)

    def test_all_66_bosses_phases_and_scheduler_telegraphs(self):
        self.assertEqual(len(bosses.PLAYABLE_BOSS_KEYS), 66)
        cx = (settings.PLAYABLE_LEFT + settings.PLAYABLE_RIGHT) * 0.5
        cy = (settings.PLAYABLE_TOP + settings.PLAYABLE_BOTTOM) * 0.5
        surf = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
        room = room_mod.Room((0, 0), room_type="boss", seed=202, floor_level=3)
        p = player_mod.Player(cx - 120, cy, hero_id="isaac")

        for bkey in bosses.PLAYABLE_BOSS_KEYS:
            b = bosses.BossBase(cx + 80, cy, bkey, floor_level=2)
            self.assertEqual(b.phase, 1)
            self.assertGreaterEqual(len(b.scheduler.skills), 4)
            b.scheduler.gcd_timer = 0.0
            for sid in b.scheduler.cooldowns:
                b.scheduler.cooldowns[sid] = 0.0
            e_bullets = []
            for _ in range(36):
                b.update(p, room, e_bullets, room.enemies, dt=1.0)
            b.draw_floor_telegraph(surf)

            # Force Phase 2 (< 68% HP) and Phase 3 (< 35% HP)
            b.hp = b.max_hp * 0.60
            b.update(p, room, e_bullets, room.enemies, dt=1.0)
            self.assertGreaterEqual(b.phase, 2)

            b.hp = b.max_hp * 0.25
            b.update(p, room, e_bullets, room.enemies, dt=1.0)
            self.assertEqual(b.phase, 3)

            # Counter vulnerability during recovery multiplies incoming damage by 1.35x
            b.scheduler.phase_state = "recovery"
            self.assertTrue(b.is_vulnerable())
            b.hp = 200.0
            b.take_damage(20.0)
            self.assertLess(b.hp, 180.0)

    def test_console_set_combo_hud_debuffs_and_combat_feedback(self):
        game = main_mod.Game()
        game.selected_hero_idx = 0
        game.selected_mode_idx = 0
        game.start_new_run()
        self.assertIsNotNone(game.player)
        self.assertIsNotNone(game.current_room)

        # Console /set_combo
        game.console.execute("/set_combo 20", game)
        self.assertEqual(game.player.combo.count, 20)
        self.assertEqual(game.player.combo.tier, 3)

        # Target enemy inside room and verify hit feedback creates DamageNumberParticle + shockwave
        t_en = enemy.create_enemy("gaper", game.player.x + 80, game.player.y)
        t_en.hp = t_en.max_hp = 120.0
        n_en = enemy.create_enemy("fly", game.player.x + 115, game.player.y)
        n_en.hp = n_en.max_hp = 60.0
        game.current_room.enemies = [t_en, n_en]
        game.current_room.cleared = False

        game._apply_player_hit_feedback(
            game.player,
            t_en.x,
            t_en.y,
            t_en.radius,
            12.5,
            game.current_room.enemies,
            is_crit=True,
            is_counter=True,
            is_armor_pierce=True,
        )
        dmg_parts = [pt for pt in game.particles if isinstance(pt, bullet.DamageNumberParticle)]
        self.assertGreaterEqual(len(dmg_parts), 2)
        self.assertTrue(any(pt.is_shockwave for pt in dmg_parts))

        # Verify sealed debuff blocks active item usage cleanly and shows localized banner
        game.player.apply_combat_debuff("sealed", 60.0)
        game.player.apply_combat_debuff("blind", 60.0)
        game.player.apply_combat_debuff("snared", 60.0)
        game.player.apply_combat_debuff("inverted", 60.0)
        ok_active = game._trigger_active_item(game.player)
        self.assertFalse(ok_active)
        self.assertIn(getattr(game.ui, "banner_title", ""), (i18n.tr("relic_sealed"), ""))

        # Verify HUD combo & room hazard/telegraph render safely without errors
        surf = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
        game.ui.draw_hud(
            surf,
            game.player,
            game.rooms,
            game.current_coord,
            game.current_room,
            game.floor_level,
            game_mode=game.game_mode,
        )
        game.current_room.add_floor_hazard(combat_core.FloorHazard("acid_pool", game.player.x + 40, game.player.y))
        game.current_room.add_combat_totem(combat_core.CombatTotem("haste_beacon", game.player.x + 60, game.player.y))
        game.current_room.draw_floor_tactical(surf, time_acc=10.0)

        # Verify real player damage resets combo
        game.player.invuln = 0
        game.player.shield_timer = 0.0
        game.player.take_damage(1)
        self.assertEqual(game.player.combo.count, 0)

    def test_alpha_2_1_version_parity(self):
        self.assertEqual(settings.GAME_VERSION, "Alpha 2.2")
        self.assertEqual(settings.GAME_VERSION_SEMVER, "2.2.0")
        self.assertEqual(i18n.TEXTS["ru"]["alpha_badge"], "АЛЬФА 2.2")
        self.assertEqual(i18n.TEXTS["en"]["alpha_badge"], "ALPHA 2.2")


if __name__ == "__main__":
    unittest.main()

import math
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("XDG_DATA_HOME", tempfile.mkdtemp(prefix="dv_audit_"))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GAME_DIR = os.path.join(ROOT, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)
if os.path.join(ROOT, "tests") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tests"))

import test_overhaul  # noqa: E402

test_overhaul._ensure_full_pygame_stub()

import pygame  # noqa: E402
from companion_ai import (
    MAX_COMPANIONS,
    NpcCompanion,
    apply_companion_command,
    recruit_npc_companion,
    reindex_companions,
    sync_companions_to_room,
)
from enemy import create_enemy
from lighting import LightingSystem
from player import Player
from room import Obstacle, Room
from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    SCREEN_HEIGHT,
    set_view_width,
)
from touch_controls import TouchControls
from ui import UI


class TestAlpha27Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1280, 720))

    def tearDown(self):
        set_view_width(1280)

    def test_companion_room_transition_relocates_clears_stale_and_avoids_walls(self):
        room_a = Room((0, 0), room_type="normal", floor_level=1)
        room_b = Room((1, 0), room_type="normal", floor_level=1)
        # Put a blocking obstacle directly near the entry door of room_b
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        room_b.obstacles.append(Obstacle(cx, PLAYABLE_BOTTOM - 72, kind="rock", size=48))
        old_enemy = create_enemy("fly", 900.0, 320.0, 1)
        room_a.enemies.append(old_enemy)

        player = Player(PLAYABLE_RIGHT - 40, 360.0, "isaac")
        player.current_room = room_a
        c1 = recruit_npc_companion(player, "pale_wanderer", room=room_a)
        c2 = recruit_npc_companion(player, "silent_shadow", room=room_a)
        c3 = recruit_npc_companion(player, "ancient_oracle", room=room_a)
        # Simulate stale combat state from room_a
        for comp in (c1, c2, c3):
            comp.vx = 3.5
            comp.vy = -2.2
            comp.command = "hold"
            comp.hold_x = 980.0
            comp.hold_y = 210.0
            comp.pending_target = old_enemy
            comp.telegraph_timer = 5.0
            comp.dodge_cd = 12.0

        # Move player to North-door entry near bottom wall of room_b
        player.x = float(cx)
        player.y = float(PLAYABLE_BOTTOM - 38)
        player.reset_for_new_room(room_b)

        pad = 15.0 + 6.0
        self.assertIs(player.current_room, room_b)
        self.assertEqual(len(player.companions), 3)
        self.assertEqual([c.slot_index for c in player.companions], [0, 1, 2])
        for comp in player.companions:
            self.assertIs(comp.room_ref, room_b)
            self.assertEqual(comp.vx, 0.0)
            self.assertEqual(comp.vy, 0.0)
            self.assertEqual(comp.command, "follow")
            self.assertIsNone(comp.pending_target)
            self.assertEqual(comp.telegraph_timer, 0.0)
            self.assertEqual(comp.dodge_cd, 0.0)
            self.assertAlmostEqual(comp.hold_x, comp.x, places=2)
            self.assertAlmostEqual(comp.hold_y, comp.y, places=2)
            self.assertGreaterEqual(comp.x, PLAYABLE_LEFT + pad)
            self.assertLessEqual(comp.x, PLAYABLE_RIGHT - pad)
            self.assertGreaterEqual(comp.y, PLAYABLE_TOP + pad)
            self.assertLessEqual(comp.y, PLAYABLE_BOTTOM - pad)
            self.assertLess(abs(comp.x - player.x) + abs(comp.y - player.y), 140.0)
            for obs in room_b.obstacles:
                if obs.alive and obs.blocks_movement:
                    self.assertFalse(obs.rect.collidepoint(comp.x, comp.y))

    def test_companion_rejects_stale_enemy_and_pushes_out_of_obstacles(self):
        room_a = Room((0, 0), room_type="normal", floor_level=1)
        room_b = Room((1, 0), room_type="normal", floor_level=1)
        rock = Obstacle(530, 350, kind="rock", size=60)
        room_b.obstacles.append(rock)
        stale_enemy = create_enemy("fly", 900.0, 200.0, 1)
        room_a.enemies.append(stale_enemy)

        player = Player(420.0, 350.0, "isaac")
        player.current_room = room_b
        comp = NpcCompanion("pale_wanderer", 530.0, 350.0, command="follow", room_ref=room_b)
        comp.pending_target = stale_enemy
        comp.telegraph_timer = 4.0

        shots = []
        comp.update(player, room_b, room_b.enemies, [], shots, [], dt=1.0)
        self.assertIsNone(comp.pending_target)
        self.assertEqual(comp.telegraph_timer, 0.0)
        self.assertEqual(shots, [])
        self.assertFalse(rock.rect.collidepoint(comp.x, comp.y))

    def test_companion_deduplication_overflow_and_dismiss_reindex(self):
        room = Room((0, 0), room_type="normal", floor_level=1)
        player = Player(640.0, 360.0, "isaac")
        player.current_room = room
        recruit_npc_companion(player, "pale_wanderer", room=room)
        recruit_npc_companion(player, "pale_wanderer", room=room)
        self.assertEqual(len(player.companions), 1)
        recruit_npc_companion(player, "silent_shadow", room=room)
        recruit_npc_companion(player, "ancient_oracle", room=room)
        recruit_npc_companion(player, "key_master", room=room)
        self.assertEqual(len(player.companions), MAX_COMPANIONS)
        self.assertEqual([c.slot_index for c in player.companions], list(range(MAX_COMPANIONS)))
        ok, _ = apply_companion_command(player, "dismiss", target_idx=0, lang="en")
        self.assertTrue(ok)
        self.assertEqual(len(player.companions), MAX_COMPANIONS - 1)
        self.assertEqual([c.slot_index for c in player.companions], list(range(MAX_COMPANIONS - 1)))

        # Duplicate injection should be cleaned by sync_companions_to_room
        player.companions.append(NpcCompanion("silent_shadow", 600.0, 300.0, room_ref=room))
        cleaned = reindex_companions(player)
        keys = [c.npc_key for c in cleaned]
        self.assertEqual(len(keys), len(set(keys)))
        sync_companions_to_room(player, room)
        self.assertEqual([c.slot_index for c in player.companions], list(range(len(player.companions))))

    def test_touch_controls_safe_area_insets_on_android_ultrawide(self):
        set_view_width(1600)
        with patch("touch_controls.is_android", return_value=True):
            tc = TouchControls()
            tc._sync_layout()
            safe_l, safe_r, safe_t, safe_b = tc.get_safe_insets(1600)
            self.assertGreaterEqual(safe_l, 24)
            self.assertGreaterEqual(safe_r, 24)
            self.assertGreaterEqual(safe_t, 10)
            self.assertGreaterEqual(safe_b, 12)
            for _nid, _lbl, (cx, cy), r in tc.get_customizer_nodes():
                self.assertGreaterEqual(cx - r, safe_l)
                self.assertLessEqual(cx + r, 1600 - safe_r)
                self.assertGreaterEqual(cy - r, safe_t)
                self.assertLessEqual(cy + r, SCREEN_HEIGHT - safe_b)
            # Zero overlapping hitboxes between any two touch controls (including Eclipse Nova)
            all_nodes = tc.get_customizer_nodes() + [("eclipse", "NOVA", tc.eclipse_center, tc.eclipse_radius)]
            for i in range(len(all_nodes)):
                n1, _, c1, r1 = all_nodes[i]
                for j in range(i + 1, len(all_nodes)):
                    n2, _, c2, r2 = all_nodes[j]
                    dist = math.hypot(c1[0] - c2[0], c1[1] - c2[1])
                    self.assertGreaterEqual(
                        dist,
                        (r1 + tc.hit_pad) + (r2 + tc.hit_pad),
                        f"Touch hitbox overlap: {n1} <-> {n2} (dist={dist:.1f})",
                    )

    def test_lighting_android_extra_light_cap_and_culling(self):
        screen = pygame.Surface((1280, 720))
        room = Room((0, 0), room_type="normal", floor_level=1)
        ls = LightingSystem(1280, 720)
        extras = [(-500.0, -500.0, 60.0, 180)] + [(200.0 + i * 25.0, 300.0, 100.0, 180) for i in range(25)]
        calls = []
        orig_blit = ls._blit_light

        def _spy(x, y, rad_px, peak_lum):
            calls.append((x, y))
            return orig_blit(x, y, rad_px, peak_lum)

        with patch("settings.is_android", return_value=True), patch.object(ls, "_blit_light", side_effect=_spy):
            ls.render(screen, 640.0, 360.0, room, extra_lights=extras, skip_shadows=True)
        # Offscreen light at (-500, -500) must never be blitted
        self.assertNotIn((-500.0, -500.0), calls)
        # Total blitted lights stays tightly bounded on Android (player + doors + <= 10 extras)
        extra_blitted = [pt for pt in calls if pt[0] >= 199.0 and pt[1] == 300.0]
        self.assertLessEqual(len(extra_blitted), 10)

    def test_single_player_banner_never_overlaps_hud_or_minimap(self):
        ui = UI()
        layout = ui.get_coop_hud_layout(vw=1024, touch_active=False, p2_present=False, has_banner_item=True)
        p1_rc = layout["p1"]
        mm_rc = layout["minimap"]
        bx, bw = layout["banner_x"], layout["banner_w"]
        self.assertGreaterEqual(bx, p1_rc.right)
        self.assertLessEqual(bx + bw, mm_rc.left)

    def test_floor_hazard_and_totem_update_in_game_loop(self):
        import main as main_mod
        from combat_core import CombatTotem, FloorHazard

        game = main_mod.Game()
        game.account_manager.enter_guest_mode()
        game.start_new_run()
        self.assertIsNotNone(game.current_room)
        hz_acid = FloorHazard("acid_pool", game.player.x, game.player.y, radius=46.0, ttl=120.0, active_delay=0.0)
        hz_mortar = FloorHazard("mortar_zone", game.player.x + 80.0, game.player.y, radius=48.0, ttl=24.0, active_delay=1.0)
        tt_shield = CombatTotem("shield_link", game.player.x + 120.0, game.player.y, hp=18.0, link_radius=260.0)
        tt_haste = CombatTotem("haste_beacon", game.player.x - 120.0, game.player.y, hp=18.0, link_radius=260.0)
        game.current_room.add_floor_hazard(hz_acid)
        game.current_room.add_floor_hazard(hz_mortar)
        game.current_room.add_combat_totem(tt_shield)
        game.current_room.add_combat_totem(tt_haste)
        game.current_room.enemies.append(create_enemy("runner", game.player.x + 110.0, game.player.y, 1))
        game.state = "PLAYING"
        # Must not raise TypeError for reversed args or unexpected kwargs
        game._update_playing(1.5)
        game._update_playing(1.5)
        self.assertTrue(hz_mortar.detonated)
        self.assertGreater(tt_shield.age, 0.0)
        # Verify drawing totems with enemy links also succeeds cleanly
        surf = pygame.Surface((1024, 720))
        tt_shield.draw(surf, enemies=game.current_room.enemies, time_acc=2.0)


if __name__ == "__main__":
    unittest.main()

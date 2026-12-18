import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GAME_DIR = os.path.join(ROOT, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)
TESTS_DIR = os.path.join(ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

try:
    import pygame
    pygame.init()
except ImportError:
    import test_overhaul
    test_overhaul._ensure_full_pygame_stub()
    import pygame

from features_alpha27 import (
    BuildShareCodec,
    GhostRunSystem,
    RoomMutationSystem,
    MUTATION_DEFS,
)
from companion_ai import NpcCompanion


class DummyEnemy:
    def __init__(self, x, y, hp=10.0, max_hp=30.0):
        self.x = float(x)
        self.y = float(y)
        self.hp = float(hp)
        self.max_hp = float(max_hp)
        self.radius = 14.0
        self.alive = True

    def take_damage(self, dmg, kx=0.0, ky=0.0, armor_pierce=0.0):
        self.hp -= dmg
        if self.hp <= 0:
            self.alive = False


class DummyPlayer:
    def __init__(self, x=400.0, y=300.0):
        self.x = float(x)
        self.y = float(y)
        self.damage = 6.0
        self.hp = 6
        self.max_hp = 6
        self.collected_ids = ["godhead"]
        self.combo = SimpleNamespace(hits=0, register_hit=lambda n=1: setattr(self.combo, "hits", self.combo.hits + n))

    def get_effective_damage(self):
        return self.damage


class Alpha27FeaturesTests(unittest.TestCase):
    def test_build_share_codec_roundtrip_and_tamper_reject(self):
        code = BuildShareCodec.encode(
            hero="azazel",
            mode="pact_run",
            seed="SEED42",
            artifacts=["godhead", "brimstone"],
            oaths=["ash_blade"],
            mods=["abyss_vortex_pack.py"],
        )
        self.assertTrue(code.startswith("DVB1-"))
        ok, data = BuildShareCodec.decode(code)
        self.assertTrue(ok)
        self.assertEqual(data["hero"], "azazel")
        self.assertEqual(data["mode"], "pact_run")
        self.assertEqual(data["seed"], "SEED42")
        self.assertEqual(data["artifacts"], ["godhead", "brimstone"])
        self.assertEqual(data["oaths"], ["ash_blade"])
        self.assertEqual(data["mods"], ["abyss_vortex_pack.py"])

        bad_ok, _ = BuildShareCodec.decode(code[:-1] + ("0" if code[-1] != "0" else "1"))
        self.assertFalse(bad_ok)

    def test_room_mutation_forced_and_echo_strike_damage(self):
        ms = RoomMutationSystem()
        res = ms.set_forced("echo_strikes", (1, 0))
        self.assertEqual(res, "echo_strikes")
        self.assertIn(res, MUTATION_DEFS)
        foe = DummyEnemy(420, 300, hp=20.0, max_hp=20.0)
        room = SimpleNamespace(room_type="normal", enemies=[foe], bosses=[])
        player = DummyPlayer(400, 300)
        ms.update(room, player, dt=170.0)
        self.assertEqual(len(ms.pending_echoes), 1)
        ms.update(room, player, dt=40.0)
        self.assertLess(foe.hp, 20.0)

    def test_ghost_run_excludes_test_runs_and_persists_honest(self):
        with tempfile.TemporaryDirectory() as tmp:
            gs = GhostRunSystem(tmp)
            gs.start_run("classic", "isaac")
            p = DummyPlayer(200, 200)
            gs.record_frame(p, dt=10.0, is_test_run=True)
            gs.record_frame(p, dt=10.0, is_test_run=True)
            self.assertIsNone(gs.finish_run(5000, floor_level=4, won=True, is_test_run=True))

            gs.start_run("classic", "isaac")
            p.x, p.y = 200, 200
            gs.record_frame(p, dt=10.0)
            p.x, p.y = 260, 240
            gs.record_frame(p, dt=10.0)
            entry = gs.finish_run(1200, floor_level=2, won=False)
            self.assertIsNotNone(entry)
            self.assertTrue(os.path.exists(gs.file_path))

            gs2 = GhostRunSystem(tmp)
            gs2.start_run("classic", "isaac")
            gs2.tick = 1
            pos = gs2.get_ghost_pos()
            self.assertIsNotNone(pos)
            self.assertFalse(gs2.toggle())
            self.assertIsNone(gs2.get_ghost_pos())

    def test_companion_sync_finisher_triggers_at_full_bond(self):
        player = DummyPlayer(400, 300)
        comp = NpcCompanion("pale_wanderer", 430, 300)
        comp.sync_bond = 100.0
        foe = DummyEnemy(460, 300, hp=8.0, max_hp=40.0)
        room = SimpleNamespace(obstacles=[], floor_hazards=[], combat_totems=[])
        fired = comp._try_sync_finisher(player, foe, room, particles=[])
        self.assertTrue(fired)
        self.assertFalse(foe.alive)
        self.assertEqual(comp.sync_bond, 0.0)
        self.assertEqual(comp.sync_finishers_count, 1)
        self.assertGreater(comp.sync_flash_timer, 0.0)


if __name__ == "__main__":
    unittest.main()

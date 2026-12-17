import atexit
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

if "XDG_DATA_HOME" not in os.environ:
    _TEST_VIS_XDG = tempfile.mkdtemp(prefix="dv_vis_xdg_")
    os.environ["XDG_DATA_HOME"] = _TEST_VIS_XDG
    atexit.register(lambda d=_TEST_VIS_XDG: shutil.rmtree(d, ignore_errors=True))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)
if os.path.join(ROOT, "tests") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tests"))

try:
    import pygame
    if not hasattr(pygame, "SRCALPHA"):
        raise ImportError("incomplete pygame")
except Exception:
    from test_overhaul import _ensure_full_pygame_stub
    _ensure_full_pygame_stub()
    import pygame


def _make_surface(w=240, h=240):
    try:
        return pygame.Surface((w, h), pygame.SRCALPHA)
    except Exception:
        return pygame.Surface((w, h))


class CharacterVisualsAndAccountsTests(unittest.TestCase):
    def test_all_22_heroes_render_all_states_without_smoothscale(self):
        import hero_visuals
        import heroes

        self.assertEqual(len(heroes.HERO_ROSTER), 22)
        surf = _make_surface(220, 220)
        smooth_calls = 0
        orig_smooth = getattr(pygame.transform, "smoothscale", None)

        def _counting_smooth(*args, **kwargs):
            nonlocal smooth_calls
            smooth_calls += 1
            return orig_smooth(*args, **kwargs) if callable(orig_smooth) else args[0]

        if hasattr(pygame, "transform") and orig_smooth is not None:
            pygame.transform.smoothscale = _counting_smooth
        try:
            for frame_i in range(3):
                if frame_i == 1:
                    smooth_calls = 0
                for idx, h in enumerate(heroes.HERO_ROSTER):
                    hid = h["id"]
                    self.assertIn(hid, hero_visuals.HERO_SILHOUETTES)
                    self.assertIn(hid, hero_visuals.HERO_WEAPON_PROFILES)
                    for state in ("idle", "move", "attack", "dash", "hurt"):
                        hero_visuals.draw_humanoid_hero(
                            surf,
                            hid,
                            110.0,
                            120.0,
                            h.get("color", (200, 200, 200))[0],
                            h.get("cloak_color", (120, 120, 120))[0],
                            238,
                            scale=1.25,
                            fx=1.0 if idx % 2 == 0 else -0.7,
                            fy=0.3,
                            walk_phase=idx * 0.4 + 0.8 + frame_i * 0.45,
                            idle_phase=idx * 0.6 + 1.2 + frame_i * 0.35,
                            anim_state=state,
                            attack_progress=0.55 if state == "attack" else 0.0,
                            swing_dir=1.0 if idx % 2 == 0 else -1.0,
                            dash_active=(state == "dash"),
                            hurt_active=(state == "hurt"),
                            has_flight=(hid in ("eden", "seraph", "lost", "azazel")),
                            show_weapon=(state != "hurt"),
                        )
        finally:
            if hasattr(pygame, "transform") and orig_smooth is not None:
                pygame.transform.smoothscale = orig_smooth

        self.assertEqual(smooth_calls, 0)

    def test_all_npcs_and_stations_render_across_states_without_smoothscale(self):
        import npc_visuals
        import room

        for nk in room.NPC_KEYS:
            self.assertIn(nk, npc_visuals.NPC_VISUAL_PROFILES)

        surf = _make_surface(220, 220)
        smooth_calls = 0
        orig_smooth = getattr(pygame.transform, "smoothscale", None)

        def _counting_smooth(*args, **kwargs):
            nonlocal smooth_calls
            smooth_calls += 1
            return orig_smooth(*args, **kwargs) if callable(orig_smooth) else args[0]

        if hasattr(pygame, "transform") and orig_smooth is not None:
            pygame.transform.smoothscale = _counting_smooth
        try:
            for frame_i in range(3):
                if frame_i == 1:
                    smooth_calls = 0
                for idx, key in enumerate(npc_visuals.NPC_VISUAL_PROFILES.keys()):
                    for activated in (False, True):
                        for near in (False, True):
                            npc_visuals.draw_humanoid_npc(
                                surf,
                                key,
                                110.0,
                                120.0,
                                scale=1.15,
                                age=idx * 0.5 + frame_i * 0.7 + (3.2 if near else 0.7),
                                activated=activated,
                                near_player=near,
                            )
                            room.draw_npc_visual(
                                surf,
                                key,
                                110.0,
                                120.0,
                                scale=1.0,
                                age=idx * 0.35 + frame_i * 0.5 + 1.1,
                                activated=activated,
                                near_player=near,
                            )
        finally:
            if hasattr(pygame, "transform") and orig_smooth is not None:
                pygame.transform.smoothscale = orig_smooth

        self.assertEqual(smooth_calls, 0)

    def test_account_manager_profiles_backup_and_hero_sync(self):
        import accounts
        import heroes

        tmp = tempfile.mkdtemp(prefix="dv_acc_test_")
        try:
            mgr = accounts.AccountManager(data_dir=tmp)
            first = mgr.get_active()
            self.assertEqual(len(mgr.accounts), 1)
            self.assertFalse(mgr.delete_account(first["id"]))

            second = mgr.create_account("Тень Бездны", tag="SHD", emblem=2)
            self.assertEqual(len(mgr.accounts), 2)
            self.assertEqual(mgr.get_active()["id"], second["id"])

            self.assertTrue(mgr.rename_account(second["id"], "Хранитель Врат", "VLT", 4))
            self.assertEqual(mgr.get_active()["name"], "Хранитель Врат")
            self.assertEqual(mgr.get_active()["tag"], "VLT")
            self.assertEqual(mgr.get_active()["emblem"], 4)

            new_emb = mgr.cycle_emblem(second["id"], step=1)
            self.assertEqual(new_emb, 5)

            summary = mgr.get_account_summary()
            self.assertEqual(summary["tag"], "VLT")
            self.assertIn("isaac", summary["unlocked_heroes"])

            # Grant explicit hero unlock via unlocked_heroes and check heroes.is_hero_unlocked
            mgr.get_active()["unlocked_heroes"].append("chrono")
            mgr.save()
            self.assertTrue(heroes.is_hero_unlocked("chrono", mgr.get_active()))
            unlocked, cur, target = heroes.get_hero_unlock_progress("chrono", mgr.get_active())
            self.assertTrue(unlocked)
            self.assertEqual(cur, target)

            # Export .dvbackup, verify inspection, tamper rejection, and merge restore
            bpath = mgr.export_full_backup()
            self.assertTrue(os.path.exists(bpath))
            self.assertTrue(bpath.endswith(accounts.BACKUP_EXTENSION))
            info = mgr.inspect_backup(bpath)
            self.assertTrue(info["ok"])
            self.assertEqual(info["accounts_count"], 2)

            with open(bpath, "r", encoding="utf-8") as fh:
                bundle = json.load(fh)
            canonical = json.dumps(bundle["payload"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            self.assertEqual(bundle["sha256"], hashlib.sha256(canonical.encode("utf-8")).hexdigest())

            # Tamper test
            bad_path = os.path.join(tmp, "tampered.dvbackup")
            bundle["payload"]["accounts"][0]["name"] = "TAMPERED"
            with open(bad_path, "w", encoding="utf-8") as fh:
                json.dump(bundle, fh)
            self.assertFalse(mgr.inspect_backup(bad_path)["ok"])

            # Merge restore into a fresh AccountManager
            tmp2 = tempfile.mkdtemp(prefix="dv_acc_merge_")
            try:
                mgr2 = accounts.AccountManager(data_dir=tmp2)
                res = mgr2.restore_full_backup(bpath, merge_accounts=True)
                self.assertTrue(res["ok"])
                merged_target = [a for a in mgr2.accounts if a["id"] == second["id"]][0]
                self.assertIn("chrono", merged_target["unlocked_heroes"])
                self.assertTrue(heroes.is_hero_unlocked("chrono", merged_target))
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)

            # Switch back and delete secondary
            self.assertTrue(mgr.set_active(first["id"]))
            self.assertTrue(mgr.delete_account(second["id"]))
            self.assertEqual(len(mgr.accounts), 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

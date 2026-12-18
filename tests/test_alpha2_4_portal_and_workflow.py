import atexit
import io
import json
import os
import shutil
import struct
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch

if "XDG_DATA_HOME" not in os.environ:
    _TEST_XDG_DIR = tempfile.mkdtemp(prefix="dv_a24_xdg_")
    os.environ["XDG_DATA_HOME"] = _TEST_XDG_DIR
    atexit.register(lambda d=_TEST_XDG_DIR: shutil.rmtree(d, ignore_errors=True))

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
for p in (ROOT_DIR, GAME_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from tests.test_overhaul import _IsolatedDataMixin, _ensure_full_pygame_stub  # noqa: E402

_ensure_full_pygame_stub()

import pygame  # noqa: E402
import accounts  # noqa: E402
import achievements  # noqa: E402
import build_common  # noqa: E402
import console as console_mod  # noqa: E402
import main as main_mod  # noqa: E402
import mods as mods_mod  # noqa: E402
import portal_client  # noqa: E402
import settings  # noqa: E402
import sound as sound_mod  # noqa: E402


class TestAlpha24PortalAndWorkflow(_IsolatedDataMixin, unittest.TestCase):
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

    def test_sound_module_imports_sys_and_initializes(self):
        self.assertIs(sound_mod.sys, sys)
        sb = sound_mod.SoundBank()
        self.assertIsNotNone(sb)

    def test_preflight_bundle_check_and_artifact_verifier(self):
        preflight = build_common.preflight_bundle_check(require_portal_client=True)
        self.assertEqual(preflight["missing"], [])
        self.assertIn("GAME/portal_client.py", preflight["present"])
        self.assertIn("GAME/main.py", preflight["present"])
        self.assertEqual(build_common.APP_VERSION_DISPLAY, "Alpha 2.4")
        self.assertEqual(build_common.APP_VERSION_SEMVER, "2.4.0")

        with tempfile.TemporaryDirectory() as td:
            # Missing artifact raises
            with self.assertRaises(FileNotFoundError):
                build_common.verify_packaged_artifact(os.path.join(td, "missing.exe"), "exe")

            # Valid PE .exe
            exe_path = os.path.join(td, "DarkVault.exe")
            pe_buf = bytearray(256)
            pe_buf[0:2] = b"MZ"
            struct.pack_into("<I", pe_buf, 0x3C, 0x80)
            pe_buf[0x80:0x84] = b"PE\x00\x00"
            with open(exe_path, "wb") as fh:
                fh.write(pe_buf)
            info_exe = build_common.verify_packaged_artifact(exe_path, "exe", min_bytes=128)
            self.assertEqual(info_exe["kind"], "exe")

            # Corrupt PE header fails
            bad_exe = os.path.join(td, "bad.exe")
            with open(bad_exe, "wb") as fh:
                fh.write(b"NOT_A_PE_BINARY" * 20)
            with self.assertRaises(RuntimeError):
                build_common.verify_packaged_artifact(bad_exe, "exe", min_bytes=64)

            # ELF & AppImage
            elf_path = os.path.join(td, "DarkVault")
            with open(elf_path, "wb") as fh:
                fh.write(b"\x7fELF" + b"\x00" * 128)
            build_common.verify_packaged_artifact(elf_path, "elf", min_bytes=64)
            build_common.verify_packaged_artifact(elf_path, "appimage", min_bytes=64)

            # tar.gz payload
            tgz_path = os.path.join(td, "DarkVault.tar.gz")
            with tarfile.open(tgz_path, "w:gz") as tar:
                ti = tarfile.TarInfo("DarkVault/DarkVault")
                data = b"\x7fELF" + b"\x00" * 64
                ti.size = len(data)
                tar.addfile(ti, io.BytesIO(data))
            info_tgz = build_common.verify_packaged_artifact(tgz_path, "tar_gz", min_bytes=32)
            self.assertEqual(info_tgz["entries"], 1)

            # Self-extracting setup.sh
            sh_path = os.path.join(td, "DarkVault_Setup.sh")
            tgz_buf = io.BytesIO()
            with tarfile.open(fileobj=tgz_buf, mode="w:gz") as tar:
                ti = tarfile.TarInfo("DarkVault")
                data = b"\x7fELF" + b"\x00" * 64
                ti.size = len(data)
                tar.addfile(ti, io.BytesIO(data))
            with open(sh_path, "wb") as fh:
                fh.write(b"#!/usr/bin/env bash\necho install\nexit 0\n\n__ARCHIVE_BELOW__\n")
                fh.write(tgz_buf.getvalue())
            info_sh = build_common.verify_packaged_artifact(sh_path, "setup_sh", min_bytes=32)
            self.assertEqual(info_sh["entries"], 1)

            # Valid vs invalid APK
            apk_ok = os.path.join(td, "darkvault.apk")
            with zipfile.ZipFile(apk_ok, "w") as zf:
                zf.writestr("AndroidManifest.xml", "<manifest/>")
                zf.writestr("classes.dex", b"dex\n035\x00" + b"\x00" * 32)
                zf.writestr("assets/main.py", "print('ok')")
            info_apk = build_common.verify_packaged_artifact(apk_ok, "apk", min_bytes=64)
            self.assertGreaterEqual(info_apk["entries"], 3)

            apk_bad = os.path.join(td, "broken.apk")
            with zipfile.ZipFile(apk_bad, "w") as zf:
                zf.writestr("AndroidManifest.xml", "<manifest/>")
            with self.assertRaises(RuntimeError):
                build_common.verify_packaged_artifact(apk_bad, "apk", min_bytes=32)

    def test_alpha2_4_skill_achievements_unlock_correctly(self):
        mgr = accounts.AccountManager(data_dir=self._td.name)
        mgr.register_account("SkillTester", "skill@darkvault.local", "pass1234")
        ach_mgr = achievements.AchievementManager(mgr)

        expected_ids = [
            "oath_clean_run",
            "boss_combo_20",
            "dark_trial_flawless",
            "companion_escort_win",
            "all_five_endings",
            "sig_mode_win_pact_run",
            "sig_mode_win_dark_trial",
            "sig_mode_win_symbiosis",
            "sig_mode_win_abyss_echo",
            "all_signature_modes",
        ]
        for aid in expected_ids:
            self.assertIn(aid, achievements.ACHIEVEMENT_MAP)
            self.assertFalse(ach_mgr.is_unlocked(aid))

        mgr.record_stat("oath_clean_wins", 1)
        mgr.record_stat("max_boss_combo", 24, mode="max")
        mgr.record_stat("dark_trial_flawless", 1)
        mgr.record_stat("companion_escort_wins", 1)
        for end_id in ("monolith_breaker", "oath_keeper", "shadow_ascendant", "abyssal_vessel", "pacifist_seal"):
            mgr.record_stat("unlocked_endings", end_id, mode="append_unique")
        for mid in ("pact_run", "dark_trial", "symbiosis", "abyss_echo"):
            mgr.record_stat(f"mode_win_{mid}", 1)
            mgr.record_stat("signature_modes_won", mid, mode="append_unique")

        newly = ach_mgr.evaluate()
        newly_ids = {a["id"] for a in newly}
        for aid in expected_ids:
            self.assertTrue(ach_mgr.is_unlocked(aid), f"Expected {aid} to be unlocked")
            self.assertIn(aid, newly_ids)

    def test_cheat_and_editor_guard_marks_test_run_and_excludes_records(self):
        self.assertTrue(console_mod.is_cheat_console_command("god", []))
        self.assertTrue(console_mod.is_cheat_console_command("give", ["brimstone"]))
        self.assertTrue(console_mod.is_cheat_console_command("set_combo", ["20"]))
        self.assertFalse(console_mod.is_cheat_console_command("help", []))
        self.assertFalse(console_mod.is_cheat_console_command("pos", []))

        game = main_mod.Game()
        game.account_manager.register_account("HonestRunner", "runner@darkvault.local", "pass1234")
        game.game_mode = "pact_run"
        game.start_new_run()
        self.assertFalse(game.is_test_run)

        # Executing non-cheat /pos keeps run honest
        game.console.execute("pos", game)
        self.assertFalse(game.is_test_run)

        # Cheat command marks run as test run
        game.console.execute("god on", game)
        self.assertTrue(game.is_test_run)
        self.assertIn("god", game.cheat_flags)

        # HUD & Game Over render [TEST RUN] badge cleanly without errors
        surf = pygame.Surface((settings.BASE_WIDTH, settings.SCREEN_HEIGHT), pygame.SRCALPHA)
        game.ui.draw_hud(
            surf,
            game.player,
            game.rooms,
            game.current_coord,
            game.current_room,
            game.floor_level,
            is_test_run=game.is_test_run,
        )
        game.ui.draw_end_screen(surf, True, game.player, game.floor_level, is_test_run=game.is_test_run)

        # Winning in test run increments test_runs_count, not honest mode_records.wins
        game.floor_level = 5
        game._on_run_end(won=True)
        mrec = game.account_manager.get_mode_record("pact_run")
        self.assertEqual(mrec["wins"], 0)
        self.assertEqual(game.account_manager.get_active()["stats"]["test_runs_count"], 1)

        # Starting fresh run keeps honest state, and Room Editor [F2] flags it
        game.game_mode = "classic"
        game.start_new_run()
        self.assertFalse(game.is_test_run)
        game.editor.active = True
        game.mark_test_run("editor")
        self.assertTrue(game.is_test_run)
        self.assertIn("editor", game.cheat_flags)

    def test_portal_client_guest_lock_offline_cache_outbox_and_mod_portal(self):
        mgr = accounts.AccountManager(data_dir=self._td.name)
        guest_res = mgr.enter_guest_mode()
        self.assertTrue(guest_res["ok"])
        self.assertTrue(guest_res["account"]["is_guest"])

        requests_seen = []

        def _fake_requester(method, url, headers, data_bytes, timeout):
            requests_seen.append((method, url, json.loads(data_bytes.decode("utf-8")) if data_bytes else None))
            if "/api/mods" in url and method == "GET":
                return 200, {
                    "mods": [
                        {
                            "id": "mod_oath_1",
                            "title": "Silent Oath Pack",
                            "filename": "silent_oath_pack.py",
                            "category": "oaths",
                            "authorName": "Archivist",
                            "description": "Adds silent pact relics.",
                            "code": "MOD_NAME = 'Silent Oath Pack'\ndef on_register(api):\n    api.log('loaded')\n",
                        }
                    ]
                }
            if "/api/support" in url and method == "POST":
                return 201, {"ok": True, "ticket": {"id": "DV-TEST0001", "status": "open", "messages": []}}
            if "/api/auth/sync" in url and method == "POST":
                return 200, {"ok": True, "user": {"uid": "u_test"}}
            return 200, {"ok": True}

        pc = portal_client.PortalClient(data_dir=self._td.name, requester=_fake_requester)

        # Guest strictly blocked from portal writes
        self.assertTrue(pc.sync_account(mgr).get("guest_blocked"))
        self.assertTrue(pc.send_friend_request(mgr, "friend_1").get("guest_blocked"))
        self.assertTrue(pc.submit_leaderboard_run(mgr, {"mode": "classic", "floor": 3}).get("guest_blocked"))
        self.assertTrue(pc.submit_support_ticket(mgr, "Help me", category="bug").get("guest_blocked"))
        self.assertTrue(pc.publish_local_mod(mgr, "a.py", "def on_register(api): pass").get("guest_blocked"))
        self.assertEqual(len(requests_seen), 0)

        # Register local user without token -> support ticket queues offline cleanly
        reg_res = mgr.register_account("OfflinePlayer", "off@darkvault.local", "pass1234")
        self.assertTrue(reg_res["ok"])
        reg = reg_res["account"]
        t_res = pc.submit_support_ticket(mgr, "Offline crash report", category="bug", subject="Crash")
        self.assertTrue(t_res["ok"])
        self.assertTrue(t_res["queued"])
        self.assertEqual(len(pc.outbox), 1)

        # Give token and flush outbox
        reg["portal_token"] = "tok_demo_123"
        mgr.save()
        flushed = pc.flush_outbox(mgr)
        self.assertEqual(flushed["flushed"], 1)
        self.assertEqual(flushed["remaining"], 0)

        # Fetch mod catalog caches results, then works offline when requester raises
        cat_online = pc.fetch_mod_catalog(mgr, category="all")
        self.assertFalse(cat_online["offline"])
        self.assertEqual(len(cat_online["mods"]), 1)

        def _offline_req(*a, **k):
            raise OSError("Network unreachable")

        pc_offline = portal_client.PortalClient(data_dir=self._td.name, requester=_offline_req)
        cat_cached = pc_offline.fetch_mod_catalog(mgr, category="oaths")
        self.assertTrue(cat_cached["offline"])
        self.assertTrue(cat_cached["from_cache"])
        self.assertEqual(len(cat_cached["mods"]), 1)

        # Install portal mod writes cleanly to community_mods
        mods_dir = os.path.join(self._td.name, "community_mods")
        inst = pc_offline.install_portal_mod(cat_cached["mods"][0], mods_dir)
        self.assertTrue(inst["ok"])
        self.assertTrue(os.path.isfile(inst["path"]))

        # Test ModBrowserScreen PORTAL tab and category cycle
        game = main_mod.Game()
        game.mod_browser.on_enter(game.account_manager)
        game.mod_browser.tab = "portal"
        game.mod_browser.portal_mods = cat_cached["mods"]
        self.assertIn("oaths", portal_client.PORTAL_MOD_CATEGORIES)
        self.assertIn("dialogues", portal_client.PORTAL_MOD_CATEGORIES)
        self.assertIn("companions", portal_client.PORTAL_MOD_CATEGORIES)
        self.assertIn("rooms", portal_client.PORTAL_MOD_CATEGORIES)


if __name__ == "__main__":
    unittest.main()

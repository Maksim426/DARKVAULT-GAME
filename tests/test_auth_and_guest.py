import json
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
import accounts as accounts_mod  # noqa: E402
import main as main_mod  # noqa: E402


class TestAuthValidationAndAccounts(unittest.TestCase):
    def test_validation_and_scrypt_hash(self):
        ok, _, val = accounts_mod.validate_username("shadow_01", lang="ru")
        self.assertTrue(ok)
        self.assertEqual(val, "shadow_01")

        ok_bad, fld, _ = accounts_mod.validate_username("ab", lang="ru")
        self.assertFalse(ok_bad)
        self.assertEqual(fld, "username")

        ok_em, _, em = accounts_mod.validate_email("Player@DarkVault.org", lang="ru")
        self.assertTrue(ok_em)
        self.assertEqual(em, "player@darkvault.org")

        ok_bad_em, fld_em, _ = accounts_mod.validate_email("not-an-email", lang="ru")
        self.assertFalse(ok_bad_em)
        self.assertEqual(fld_em, "email")

        ok_pw, _, _ = accounts_mod.validate_password("secret123", "secret123", require_confirm=True, lang="ru")
        self.assertTrue(ok_pw)

        ok_mismatch, fld_mm, _ = accounts_mod.validate_password("secret123", "other123", require_confirm=True, lang="ru")
        self.assertFalse(ok_mismatch)
        self.assertEqual(fld_mm, "confirm")

        h = accounts_mod.hash_password("hunter2pass")
        self.assertTrue(h.startswith(("scrypt$", "pbkdf2$")))
        self.assertTrue(accounts_mod.verify_password("hunter2pass", h))
        self.assertFalse(accounts_mod.verify_password("wrongpass", h))

    def test_register_login_guest_and_bind(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            am = accounts_mod.AccountManager(data_dir=tmpdir)
            self.assertTrue(am.needs_auth_gate())
            self.assertFalse(am.has_registered_accounts())

            # Enter guest mode first (no sync!)
            g_res = am.enter_guest_mode(lang="ru")
            self.assertTrue(g_res["ok"])
            self.assertTrue(am.is_active_guest())
            self.assertFalse(am.can_sync_active())
            sync_res = am.sync_active_with_portal("http://127.0.0.1:3000")
            self.assertFalse(sync_res["ok"])
            self.assertEqual(sync_res["reason"], "guest_no_sync")

            # Record local guest progress
            am.record_stat("best_floor", 6, mode="max")
            am.record_stat("kills", 45, mode="add")
            am.get_active()["unlocked_heroes"].append("chrono")
            am.save()

            # Bind guest progress into a newly registered account
            b_res = am.bind_guest_to_registered(
                "dark_knight",
                "knight@vault.local",
                "pass1234",
                confirm_password="pass1234",
                lang="ru",
            )
            self.assertTrue(b_res["ok"], b_res)
            self.assertFalse(am.is_active_guest())
            self.assertTrue(am.can_sync_active())
            self.assertTrue(am.has_registered_accounts())
            active = am.get_active()
            self.assertEqual(active["username"], "dark_knight")
            self.assertEqual(active["stats"]["best_floor"], 6)
            self.assertEqual(active["stats"]["kills"], 45)
            self.assertIn("chrono", active["unlocked_heroes"])

            # Duplicate username/email blocked
            dup_u = am.register_account("dark_knight", "other@vault.local", "pass1234", "pass1234", lang="ru")
            self.assertFalse(dup_u["ok"])
            self.assertEqual(dup_u["field"], "username")
            dup_e = am.register_account("second_user", "knight@vault.local", "pass1234", "pass1234", lang="ru")
            self.assertFalse(dup_e["ok"])
            self.assertEqual(dup_e["field"], "email")

            # Logout -> wrong password rejected -> email login succeeds
            am.logout_to_gate()
            self.assertTrue(am.needs_auth_gate())
            bad_login = am.login_account("knight@vault.local", "wrong_pwd", lang="ru")
            self.assertFalse(bad_login["ok"])
            ok_login = am.login_account("knight@vault.local", "pass1234", lang="ru")
            self.assertTrue(ok_login["ok"])
            self.assertFalse(am.needs_auth_gate())

            # Verify backups strip password_hash
            bak_path = am.export_full_backup()
            with open(bak_path, "r", encoding="utf-8") as fh:
                parsed = json.load(fh)
            for a in parsed["payload"]["accounts"]:
                self.assertNotIn("password_hash", a)


class TestGameAuthGateFlow(_IsolatedDataMixin, unittest.TestCase):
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

    def _win_pos(self, game, pt):
        pr = game._present_rect
        vw = main_mod.get_view_width()
        sh = main_mod.SCREEN_HEIGHT
        return (int(round(pr.x + pt[0] * pr.w / vw)), int(round(pr.y + pt[1] * pr.h / sh)))

    def test_game_starts_in_auth_gate_and_transitions_cleanly(self):
        q = _ensure_event_queue()
        q.clear()

        game = main_mod.Game()
        self.assertEqual(game.state, "AUTH_GATE")
        game.step_frame(1.0)

        # Switch to guest tab and click guest button
        game.auth_tab = 2
        arc = game._auth_gate_rects()
        gm_rc = arc["guest_main"]
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=self._win_pos(game, gm_rc.center)))
        self.assertTrue(game.handle_events())
        self.assertEqual(game.state, "MENU")
        self.assertTrue(game.account_manager.is_active_guest())
        self.assertFalse(game.account_manager.can_sync_active())
        game.step_frame(1.0)

        # Click menu account badge to bind guest -> opens AUTH_GATE on Register tab
        badge_rc = game._menu_account_badge_rect()
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=self._win_pos(game, badge_rc.center)))
        self.assertTrue(game.handle_events())
        self.assertEqual(game.state, "AUTH_GATE")
        self.assertEqual(game.auth_tab, 1)
        self.assertTrue(game.auth_bind_guest)

        # Fill registration fields & submit via Enter
        game.auth_fields["reg_user"] = "alpha_tester"
        game.auth_fields["reg_email"] = "alpha@darkvault.local"
        game.auth_fields["reg_pass"] = "vaultpass99"
        game.auth_fields["reg_pass2"] = "vaultpass99"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="\r"))
        self.assertTrue(game.handle_events())
        self.assertEqual(game.state, "MENU")
        self.assertFalse(game.account_manager.is_active_guest())
        self.assertTrue(game.account_manager.can_sync_active())


if __name__ == "__main__":
    unittest.main()

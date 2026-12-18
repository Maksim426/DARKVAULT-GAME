import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid

from settings import (
    GAME_SETTINGS,
    atomic_write_json,
    get_user_data_dir,
    load_user_settings,
    safe_read_json,
)


BACKUP_EXTENSION = ".dvbackup"
BACKUP_FORMAT = "darkvault_full_backup_v1"

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.\-а-яА-ЯёЁ]{3,24}$")
EMAIL_RE = re.compile(r"^[^\s@<>]{1,64}@[^\s@<>]{1,120}\.[^\s@<>]{2,24}$")

EMBLEM_NAMES_RU = [
    "Око Бездны",
    "Тень Кинжала",
    "Серп Луны",
    "Корона Пепла",
    "Череп Мастера",
    "Крыло Фантома",
    "Ключ Склепа",
    "Руна Затмения",
]

EMBLEM_NAMES_EN = [
    "Abyss Eye",
    "Dagger Shade",
    "Moon Sickle",
    "Ash Crown",
    "Master Skull",
    "Phantom Wing",
    "Vault Key",
    "Eclipse Rune",
]


def _safe_read_json(path, default=None):
    return safe_read_json(path, default=default, try_backups=True, self_heal=True)


def _safe_write_json(path, data):
    ok, err = atomic_write_json(path, data, indent=2, ensure_ascii=False, backup=True, verify=True)
    if not ok:
        raise OSError(err or "atomic_write_json failed")
    return True


def _compute_payload_sha256(payload_obj):
    canonical = json.dumps(payload_obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_username(username, lang="ru"):
    clean = str(username or "").strip()
    if not clean:
        return False, "username", ("Введите логин (3–24 символа)." if lang == "ru" else "Enter a username (3–24 chars).")
    if len(clean) < 3 or len(clean) > 24:
        return False, "username", ("Логин должен содержать от 3 до 24 символов." if lang == "ru" else "Username must be 3–24 characters.")
    if not USERNAME_RE.match(clean):
        return (
            False,
            "username",
            ("Логин: только буквы, цифры и _ . -" if lang == "ru" else "Username: letters, digits, and _ . - only."),
        )
    return True, "", clean


def validate_email(email, lang="ru"):
    clean = str(email or "").strip().lower()
    if not clean:
        return False, "email", ("Укажите адрес электронной почты." if lang == "ru" else "Enter an email address.")
    if len(clean) > 120 or not EMAIL_RE.match(clean):
        return False, "email", ("Введите корректный email." if lang == "ru" else "Enter a valid email address.")
    return True, "", clean


def validate_password(password, confirm_password=None, require_confirm=False, lang="ru"):
    pwd = password if isinstance(password, str) else ""
    if not pwd:
        return False, "password", ("Введите пароль (минимум 6 символов)." if lang == "ru" else "Enter a password (min 6 chars).")
    if len(pwd) < 6:
        return False, "password", ("Пароль слишком короткий (минимум 6 символов)." if lang == "ru" else "Password too short (min 6 chars).")
    if len(pwd) > 128:
        return False, "password", ("Пароль не должен превышать 128 символов." if lang == "ru" else "Password max length is 128.")
    if require_confirm:
        conf = confirm_password if isinstance(confirm_password, str) else ""
        if pwd != conf:
            return False, "confirm", ("Пароли не совпадают." if lang == "ru" else "Passwords do not match.")
    return True, "", pwd


def hash_password(password):
    salt = os.urandom(16).hex()
    pwd_bytes = str(password or "").encode("utf-8")
    salt_bytes = salt.encode("utf-8")
    if hasattr(hashlib, "scrypt"):
        digest = hashlib.scrypt(pwd_bytes, salt=salt_bytes, n=16384, r=8, p=1, dklen=64).hex()
        return f"scrypt${salt}${digest}"
    digest = hashlib.pbkdf2_hmac("sha256", pwd_bytes, salt_bytes, 120000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password, stored_hash):
    parts = str(stored_hash or "").split("$")
    if len(parts) != 3:
        return False
    algo, salt, expected_hex = parts
    if not salt or not expected_hex:
        return False
    pwd_bytes = str(password or "").encode("utf-8")
    salt_bytes = salt.encode("utf-8")
    try:
        if algo == "scrypt" and hasattr(hashlib, "scrypt"):
            actual_hex = hashlib.scrypt(pwd_bytes, salt=salt_bytes, n=16384, r=8, p=1, dklen=64).hex()
        elif algo == "pbkdf2":
            actual_hex = hashlib.pbkdf2_hmac("sha256", pwd_bytes, salt_bytes, 120000).hex()
        else:
            return False
        return hmac.compare_digest(actual_hex, expected_hex)
    except Exception:
        return False


DAILY_REWARD_TABLE = [
    {"day": 1, "coins": 5, "bombs": 0, "keys": 0, "soul_hp": 0, "damage": 0.0, "speed": 0.0, "ru": "+5 монет на спуск", "en": "+5 Starting Coins"},
    {"day": 2, "coins": 0, "bombs": 2, "keys": 2, "soul_hp": 0, "damage": 0.0, "speed": 0.0, "ru": "+2 бомбы и +2 ключа", "en": "+2 Bombs & +2 Keys"},
    {"day": 3, "coins": 2, "bombs": 0, "keys": 0, "soul_hp": 2, "damage": 0.0, "speed": 0.0, "ru": "+1 Сердце души и +2 монеты", "en": "+1 Soul Heart & +2 Coins"},
    {"day": 4, "coins": 8, "bombs": 1, "keys": 1, "soul_hp": 0, "damage": 0.0, "speed": 0.0, "ru": "+8 монет, бомба и ключ", "en": "+8 Coins, 1 Bomb & 1 Key"},
    {"day": 5, "coins": 3, "bombs": 0, "keys": 0, "soul_hp": 0, "damage": 0.5, "speed": 0.25, "ru": "+0.5 Урона, +0.25 Скор. и +3 монеты", "en": "+0.5 DMG, +0.25 SPD & +3 Coins"},
    {"day": 6, "coins": 4, "bombs": 2, "keys": 0, "soul_hp": 4, "damage": 0.0, "speed": 0.0, "ru": "+2 Сердца души, +2 бомбы, +4 м.", "en": "+2 Soul Hearts, +2 Bombs, +4c"},
    {"day": 7, "coins": 10, "bombs": 2, "keys": 2, "soul_hp": 2, "damage": 0.8, "speed": 0.25, "ru": "+10 м., +1 Душа, +0.8 Урона!", "en": "+10c, +1 Soul Heart, +0.8 DMG!"},
]


def _default_stats():
    return {
        "runs": 0,
        "wins": 0,
        "coop_wins": 0,
        "kills": 0,
        "bosses_killed": 0,
        "best_floor": 1,
        "best_wave": 0,
        "coins_collected": 0,
        "secrets_found": 0,
        "ambush_kills": 0,
        "slam_kills": 0,
        "explosion_kills": 0,
        "shop_purchases": 0,
        "machine_uses": 0,
        "beggar_uses": 0,
        "items_collected": 0,
        "playtime_sec": 0,
        "modes_played": [],
        "heroes_won": [],
        "boss_types_killed": [],
        "tutorial_done": False,
        "flawless_floors": 0,
        "quests_completed": 0,
        "dashes_used": 0,
        "stealth_uses": 0,
        "bombs_used": 0,
        "active_uses": 0,
        "melee_hits": 0,
        "melee_kills": 0,
        "turrets_destroyed": 0,
        "obstacles_destroyed": 0,
        "doors_opened": 0,
        "rooms_visited": 0,
        "dice_uses": 0,
        "sacrifice_uses": 0,
        "no_damage_rooms": 0,
        "seeded_runs": 0,
        "daily_claims": 0,
        "daily_streak": 0,
        "max_daily_streak": 0,
        "last_daily_date": "",
        "runs_by_hero": {},
        "wins_by_hero": {},
        "computer_uses": 0,
        "computer_tracks_heard": [],
        "projectiles_deflected": 0,
        "melee_finishers": 0,
        "boss_flawless": 0,
        "low_hp_clutches": 0,
        "monoliths_activated": 0,
        "devil_deals": 0,
        "tinted_rocks_bombed": 0,
        "machines_bombed": 0,
        "special_rooms_visited": [],
        "libraries_visited": 0,
        "curse_rooms_visited": 0,
        "chaos_drafts": 0,
        "boss_rush_wins": 0,
        "fading_light_wins": 0,
        "lan_runs": 0,
        "modded_runs": 0,
        "codex_opened": 0,
        "peak_dmg_x10": 0,
        "peak_speed_x10": 0,
        "max_run_items": 0,
        "max_run_coins": 0,
        "mode_records": {},
        "unlocked_endings": [],
        "oath_clean_wins": 0,
        "oaths_completed": 0,
        "max_boss_combo": 0,
        "dark_trial_flawless": 0,
        "companion_escort_wins": 0,
        "mode_win_pact_run": 0,
        "mode_win_dark_trial": 0,
        "mode_win_symbiosis": 0,
        "mode_win_abyss_echo": 0,
        "signature_modes_won": [],
        "test_runs_count": 0,
    }


def _make_account(
    name="Скиталец",
    tag="DV-01",
    emblem=0,
    *,
    acc_id=None,
    auth_type="local",
    is_guest=False,
    sync_enabled=False,
    username="",
    email="",
    password_hash="",
):
    clean_name = (str(name).strip() or "Скиталец")[:20]
    clean_tag = (str(tag).strip() or "DV-01").upper()[:10]
    now = int(time.time())
    guest_flag = bool(is_guest or auth_type == "guest")
    return {
        "id": str(acc_id) if acc_id else uuid.uuid4().hex[:12],
        "name": clean_name,
        "tag": clean_tag,
        "emblem": int(emblem) % 8,
        "auth_type": "guest" if guest_flag else ("registered" if auth_type == "registered" else "local"),
        "is_guest": guest_flag,
        "sync_enabled": False if guest_flag else bool(sync_enabled),
        "username": "" if guest_flag else str(username or clean_name)[:24],
        "email": "" if guest_flag else str(email or "").strip().lower()[:120],
        "password_hash": "" if guest_flag else str(password_hash or ""),
        "cloud_uid": "",
        "portal_uid": "",
        "portal_token": "",
        "portal_url": "",
        "friends": [],
        "friend_requests_in": [],
        "friend_requests_out": [],
        "created_at": now,
        "updated_at": now,
        "stats": _default_stats(),
        "unlocked_heroes": ["isaac", "magdalene", "cain"],
        "achievements": {},
        "recent_runs": [],
        "pending_daily_bonus": None,
    }


class AccountManager:
    def __init__(self, data_dir=None):
        self.data_dir = data_dir or get_user_data_dir()
        self.path = os.path.join(self.data_dir, "accounts.json")
        self.backup_dir = os.path.join(self.data_dir, "backups")
        self.accounts = []
        self.active_id = None
        self.remember_session = False
        self.last_auth_mode = ""
        self.load()

    def load(self):
        raw = _safe_read_json(self.path, None)
        if isinstance(raw, dict):
            self.remember_session = bool(raw.get("remember_session", False))
            self.last_auth_mode = str(raw.get("last_auth_mode", "") or "")
        if isinstance(raw, dict) and isinstance(raw.get("accounts"), list) and raw["accounts"]:
            self.accounts = []
            for acc in raw["accounts"]:
                if not isinstance(acc, dict) or not acc.get("id"):
                    continue
                st = _default_stats()
                if isinstance(acc.get("stats"), dict):
                    for k, v in acc["stats"].items():
                        if k in st:
                            if isinstance(st[k], dict):
                                st[k] = dict(v) if isinstance(v, dict) else {}
                            elif isinstance(st[k], list):
                                st[k] = list(v) if isinstance(v, list) else []
                            else:
                                st[k] = v
                pending = acc.get("pending_daily_bonus")
                raw_uh = acc.get("unlocked_heroes")
                uh_list = []
                if isinstance(raw_uh, list):
                    for hid in raw_uh:
                        hs = str(hid).strip()
                        if hs and hs not in uh_list:
                            uh_list.append(hs)
                is_guest = bool(acc.get("is_guest", False) or acc.get("auth_type") == "guest")
                auth_type = "guest" if is_guest else (
                    "registered" if acc.get("auth_type") == "registered" or acc.get("password_hash") else "local"
                )
                sync_enabled = False if is_guest else bool(acc.get("sync_enabled", auth_type == "registered"))
                self.accounts.append(
                    {
                        "id": str(acc["id"]),
                        "name": str(acc.get("name", "Скиталец"))[:20],
                        "tag": str(acc.get("tag", "DV-01"))[:10],
                        "emblem": int(acc.get("emblem", 0)) % 8,
                        "auth_type": auth_type,
                        "is_guest": is_guest,
                        "sync_enabled": sync_enabled,
                        "username": "" if is_guest else str(acc.get("username", acc.get("name", "")) or "")[:24],
                        "email": "" if is_guest else str(acc.get("email", "") or "").strip().lower()[:120],
                        "password_hash": "" if is_guest else str(acc.get("password_hash", "") or ""),
                        "cloud_uid": "" if is_guest else str(acc.get("cloud_uid", "") or ""),
                        "portal_uid": "" if is_guest else str(acc.get("portal_uid", "") or ""),
                        "portal_token": "" if is_guest else str(acc.get("portal_token", "") or ""),
                        "portal_url": "" if is_guest else str(acc.get("portal_url", "") or ""),
                        "friends": [] if is_guest or not isinstance(acc.get("friends"), list) else list(acc.get("friends", [])),
                        "friend_requests_in": [] if is_guest or not isinstance(acc.get("friend_requests_in"), list) else list(acc.get("friend_requests_in", [])),
                        "friend_requests_out": [] if is_guest or not isinstance(acc.get("friend_requests_out"), list) else list(acc.get("friend_requests_out", [])),
                        "created_at": int(acc.get("created_at", int(time.time()))),
                        "updated_at": int(acc.get("updated_at", int(time.time()))),
                        "stats": st,
                        "unlocked_heroes": uh_list,
                        "achievements": dict(acc.get("achievements", {})) if isinstance(acc.get("achievements"), dict) else {},
                        "recent_runs": list(acc.get("recent_runs", []))[:12] if isinstance(acc.get("recent_runs"), list) else [],
                        "pending_daily_bonus": dict(pending) if isinstance(pending, dict) else None,
                    }
                )
            self.active_id = raw.get("active_id")
        if not self.accounts:
            default_name = "Guest" if GAME_SETTINGS.get("language") == "en" else "Гость"
            acc = _make_account(
                default_name,
                "GUEST",
                0,
                auth_type="guest",
                is_guest=True,
                sync_enabled=False,
            )
            self.accounts = [acc]
            self.active_id = acc["id"]
            self.remember_session = False
            self.last_auth_mode = ""
            self.save()
        if not any(a["id"] == self.active_id for a in self.accounts):
            self.active_id = self.accounts[0]["id"]
            self.save()

    def save(self):
        try:
            _safe_write_json(
                self.path,
                {
                    "version": 2,
                    "active_id": self.active_id,
                    "remember_session": bool(self.remember_session),
                    "last_auth_mode": self.last_auth_mode,
                    "accounts": self.accounts,
                },
            )
            return True
        except Exception:
            return False

    def get_active(self):
        for acc in self.accounts:
            if acc["id"] == self.active_id:
                return acc
        return self.accounts[0]

    def is_active_guest(self):
        acc = self.get_active()
        return bool(acc.get("is_guest", False) or acc.get("auth_type") == "guest")

    def can_sync_active(self):
        acc = self.get_active()
        return bool(
            not acc.get("is_guest", False)
            and acc.get("auth_type") == "registered"
            and acc.get("sync_enabled", False)
        )

    def has_registered_accounts(self):
        return any(a.get("auth_type") == "registered" and not a.get("is_guest", False) for a in self.accounts)

    def get_registered_accounts(self):
        return [a for a in self.accounts if a.get("auth_type") == "registered" and not a.get("is_guest", False)]

    def needs_auth_gate(self):
        acc = self.get_active()
        if self.remember_session and acc.get("auth_type") == "registered" and not acc.get("is_guest", False):
            return False
        return True

    def set_active(self, acc_id):
        for acc in self.accounts:
            if acc["id"] == acc_id:
                self.active_id = acc_id
                self.save()
                return True
        return False

    def register_account(self, username, email, password, confirm_password=None, tag="", emblem=0, lang=None, remember=True):
        lang = lang or GAME_SETTINGS.get("language", "ru")
        ok, field, res = validate_username(username, lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_user = res

        ok, field, res = validate_email(email, lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_email = res

        ok, field, res = validate_password(password, confirm_password, require_confirm=(confirm_password is not None), lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_pwd = res

        u_low = clean_user.lower()
        for existing in self.accounts:
            if existing.get("is_guest"):
                continue
            ex_user = str(existing.get("username") or existing.get("name") or "").strip().lower()
            ex_email = str(existing.get("email") or "").strip().lower()
            if existing.get("auth_type") == "registered":
                if ex_user == u_low:
                    return {
                        "ok": False,
                        "field": "username",
                        "error": "Пользователь с таким логином уже существует." if lang == "ru" else "Username already exists.",
                    }
                if ex_email and ex_email == clean_email:
                    return {
                        "ok": False,
                        "field": "email",
                        "error": "Этот email уже зарегистрирован." if lang == "ru" else "Email is already registered.",
                    }

        idx = len([a for a in self.accounts if not a.get("is_guest")]) + 1
        auto_tag = str(tag).strip().upper()[:10] if str(tag).strip() else f"DV-{idx:02d}"
        pwd_hash = hash_password(clean_pwd)
        acc = _make_account(
            clean_user[:20],
            auto_tag,
            emblem,
            auth_type="registered",
            is_guest=False,
            sync_enabled=True,
            username=clean_user,
            email=clean_email,
            password_hash=pwd_hash,
        )
        self.accounts.append(acc)
        self.active_id = acc["id"]
        self.remember_session = bool(remember)
        self.last_auth_mode = "registered"
        self.save()
        return {"ok": True, "account": acc}

    def login_account(self, login_or_email, password, lang=None, remember=True):
        lang = lang or GAME_SETTINGS.get("language", "ru")
        ident = str(login_or_email or "").strip().lower()
        if not ident:
            return {"ok": False, "field": "login", "error": "Введите логин или email." if lang == "ru" else "Enter username or email."}
        if not isinstance(password, str) or not password:
            return {"ok": False, "field": "password", "error": "Введите пароль." if lang == "ru" else "Enter password."}

        matched = None
        for acc in self.accounts:
            if acc.get("is_guest") or acc.get("auth_type") != "registered":
                continue
            u_low = str(acc.get("username") or acc.get("name") or "").strip().lower()
            e_low = str(acc.get("email") or "").strip().lower()
            if ident in (u_low, e_low):
                matched = acc
                break

        if matched is None or not verify_password(password, matched.get("password_hash", "")):
            return {
                "ok": False,
                "field": "password",
                "error": "Неверный логин/email или пароль." if lang == "ru" else "Invalid username/email or password.",
            }

        matched["updated_at"] = int(time.time())
        self.active_id = matched["id"]
        self.remember_session = bool(remember)
        self.last_auth_mode = "registered"
        self.save()
        return {"ok": True, "account": matched}

    def enter_guest_mode(self, lang=None):
        lang = lang or GAME_SETTINGS.get("language", "ru")
        guest = None
        for acc in self.accounts:
            if acc.get("is_guest") or acc.get("auth_type") == "guest":
                guest = acc
                break
        if guest is None:
            g_name = "Guest" if lang == "en" else "Гость"
            guest = _make_account(
                g_name,
                "GUEST",
                0,
                auth_type="guest",
                is_guest=True,
                sync_enabled=False,
            )
            self.accounts.append(guest)
        else:
            guest["is_guest"] = True
            guest["auth_type"] = "guest"
            guest["sync_enabled"] = False
            guest["password_hash"] = ""
            guest["email"] = ""
            guest["cloud_uid"] = ""
        self.active_id = guest["id"]
        self.remember_session = False
        self.last_auth_mode = "guest"
        self.save()
        return {"ok": True, "account": guest}

    def bind_guest_to_registered(self, username, email, password, confirm_password=None, lang=None, remember=True):
        lang = lang or GAME_SETTINGS.get("language", "ru")
        active = self.get_active()
        if not active.get("is_guest"):
            return self.register_account(username, email, password, confirm_password=confirm_password, lang=lang, remember=remember)

        ok, field, res = validate_username(username, lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_user = res

        ok, field, res = validate_email(email, lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_email = res

        ok, field, res = validate_password(password, confirm_password, require_confirm=(confirm_password is not None), lang=lang)
        if not ok:
            return {"ok": False, "field": field, "error": res}
        clean_pwd = res

        u_low = clean_user.lower()
        for existing in self.accounts:
            if existing["id"] == active["id"] or existing.get("is_guest"):
                continue
            if existing.get("auth_type") == "registered":
                if str(existing.get("username", "")).strip().lower() == u_low:
                    return {"ok": False, "field": "username", "error": "Логин уже занят." if lang == "ru" else "Username already taken."}
                if str(existing.get("email", "")).strip().lower() == clean_email:
                    return {"ok": False, "field": "email", "error": "Email уже используется." if lang == "ru" else "Email already in use."}

        idx = len([a for a in self.accounts if not a.get("is_guest")]) + 1
        active["name"] = clean_user[:20]
        active["username"] = clean_user
        active["email"] = clean_email
        active["password_hash"] = hash_password(clean_pwd)
        active["tag"] = f"DV-{idx:02d}"
        active["auth_type"] = "registered"
        active["is_guest"] = False
        active["sync_enabled"] = True
        active["updated_at"] = int(time.time())
        self.remember_session = bool(remember)
        self.last_auth_mode = "registered"
        self.save()
        return {"ok": True, "account": active}

    def logout_to_gate(self):
        self.remember_session = False
        self.last_auth_mode = ""
        self.save()
        return True

    def sync_active_with_portal(self, portal_url="http://127.0.0.1:3000", password=None, timeout=2.5):
        """
        Optionally syncs a registered account with the DarkVault portal.
        Strictly blocked in Guest Mode (is_guest=True / sync_enabled=False).
        """
        if not self.can_sync_active():
            return {"ok": False, "reason": "guest_no_sync"}
        acc = self.get_active()
        base = str(portal_url or "").rstrip("/")
        if not base.startswith(("http://", "https://")):
            return {"ok": False, "reason": "invalid_url"}
        summ = self.get_account_summary(acc)
        progress_payload = {
            "accountId": acc["id"],
            "accountName": summ["name"],
            "accountTag": summ["tag"],
            "emblem": summ["emblem"],
            "bestFloor": summ["best_floor"],
            "bestWave": summ["best_wave"],
            "runs": summ["runs"],
            "wins": summ["wins"],
            "coopWins": int(acc.get("stats", {}).get("coop_wins", 0)),
            "kills": summ["kills"],
            "bossesKilled": int(acc.get("stats", {}).get("bosses_killed", 0)),
            "unlockedHeroes": summ["unlocked_heroes"],
            "achievementsUnlocked": list((acc.get("achievements") or {}).keys()),
        }
        def _post_json(url, payload):
            req = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8", "Accept": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    return int(getattr(resp, "status", 200)), (json.loads(raw) if raw.strip() else {})
            except urllib.error.HTTPError as herr:
                raw = ""
                try:
                    raw = herr.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                try:
                    parsed = json.loads(raw) if raw.strip() else {"ok": False, "error": str(herr)}
                except Exception:
                    parsed = {"ok": False, "error": raw or str(herr)}
                return int(herr.code), parsed

        try:
            if not password:
                req = urllib.request.Request(f"{base}/api/health", headers={"Accept": "application/json"}, method="GET")
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    return {"ok": True, "data": data}

            ident = acc.get("username") or acc.get("email") or acc.get("name")
            st, data = _post_json(
                f"{base}/api/auth/login",
                {
                    "login": ident,
                    "password": password,
                    "guestProgress": progress_payload,
                    "mergeGuest": True,
                },
            )
            if st == 401 and acc.get("email"):
                reg_st, reg_data = _post_json(
                    f"{base}/api/auth/register",
                    {
                        "username": acc.get("username") or acc.get("name"),
                        "email": acc.get("email"),
                        "password": password,
                        "confirmPassword": password,
                        "accountTag": summ["tag"],
                        "emblem": summ["emblem"],
                        "guestProgress": progress_payload,
                    },
                )
                if 200 <= reg_st < 300 and reg_data.get("ok"):
                    st, data = reg_st, reg_data
                elif reg_st == 409:
                    # Existing portal account uses a different password; do not claim success.
                    return {"ok": False, "status": 401, "reason": data.get("error", "invalid_credentials")}
                else:
                    return {"ok": False, "status": reg_st, "reason": reg_data.get("error", "register_failed")}

            if 200 <= st < 300 and data.get("ok"):
                usr = data.get("user") or {}
                if usr.get("uid"):
                    acc["portal_uid"] = str(usr.get("uid"))
                if data.get("token"):
                    acc["portal_token"] = str(data.get("token"))
                acc["portal_url"] = base
                acc["sync_enabled"] = True
                self.save()
                return {"ok": True, "status": st, "data": data}
            return {"ok": False, "status": st, "reason": data.get("error", "auth_failed")}
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            return {"ok": False, "reason": str(exc)}

    def create_account(self, name, tag="", emblem=0):
        idx = len(self.accounts) + 1
        auto_tag = tag.strip() if tag and tag.strip() else f"DV-{idx:02d}"
        acc = _make_account(name, auto_tag, emblem, auth_type="local", is_guest=False, sync_enabled=False)
        self.accounts.append(acc)
        self.active_id = acc["id"]
        self.save()
        return acc

    def rename_account(self, acc_id, new_name, new_tag=None, emblem=None):
        for acc in self.accounts:
            if acc["id"] == acc_id:
                clean = str(new_name).strip()
                if clean:
                    acc["name"] = clean[:20]
                if new_tag is not None and str(new_tag).strip():
                    acc["tag"] = str(new_tag).strip().upper()[:10]
                if emblem is not None:
                    acc["emblem"] = int(emblem) % 8
                acc["updated_at"] = int(time.time())
                self.save()
                return True
        return False

    def cycle_emblem(self, acc_id, step=1):
        for acc in self.accounts:
            if acc["id"] == acc_id:
                acc["emblem"] = (int(acc.get("emblem", 0)) + int(step)) % len(EMBLEM_NAMES_RU)
                acc["updated_at"] = int(time.time())
                self.save()
                return acc["emblem"]
        return None

    def delete_account(self, acc_id):
        if len(self.accounts) <= 1:
            return False
        kept = [a for a in self.accounts if a["id"] != acc_id]
        if len(kept) == len(self.accounts):
            return False
        self.accounts = kept
        if self.active_id == acc_id:
            self.active_id = self.accounts[0]["id"]
        self.save()
        return True

    def record_stat(self, key, delta=1, mode="add"):
        acc = self.get_active()
        st = acc["stats"]
        if mode == "max":
            st[key] = max(int(st.get(key, 0)), int(delta))
        elif mode == "set":
            st[key] = delta
        elif mode == "append_unique":
            lst = st.setdefault(key, [])
            if delta not in lst:
                lst.append(delta)
        else:
            st[key] = int(st.get(key, 0)) + int(delta)
        acc["updated_at"] = int(time.time())
        self.save()

    def record_run(self, summary):
        acc = self.get_active()
        entry = {
            "ts": int(time.time()),
            "hero": str(summary.get("hero", "")),
            "mode": str(summary.get("mode", "classic")),
            "floor": int(summary.get("floor", 1)),
            "wave": int(summary.get("wave", 0)),
            "kills": int(summary.get("kills", 0)),
            "won": bool(summary.get("won", False)),
            "coop": bool(summary.get("coop", False)),
            "seed": str(summary.get("seed", "")),
            "test_run": bool(summary.get("test_run", False)),
        }
        runs = acc.setdefault("recent_runs", [])
        runs.insert(0, entry)
        acc["recent_runs"] = runs[:12]
        st = acc["stats"]
        if entry["test_run"]:
            st["test_runs_count"] = int(st.get("test_runs_count", 0)) + 1
        st["runs"] = int(st.get("runs", 0)) + 1
        st["best_floor"] = max(int(st.get("best_floor", 1)), entry["floor"])
        if entry["wave"] > 0:
            st["best_wave"] = max(int(st.get("best_wave", 0)), entry["wave"])
        modes = st.setdefault("modes_played", [])
        if entry["mode"] and entry["mode"] not in modes:
            modes.append(entry["mode"])
        if entry["hero"]:
            rbh = st.setdefault("runs_by_hero", {})
            if not isinstance(rbh, dict):
                rbh = {}
                st["runs_by_hero"] = rbh
            rbh[entry["hero"]] = int(rbh.get(entry["hero"], 0)) + 1
        if entry["seed"]:
            st["seeded_runs"] = int(st.get("seeded_runs", 0)) + 1
        if entry["won"]:
            st["wins"] = int(st.get("wins", 0)) + 1
            if entry["coop"]:
                st["coop_wins"] = int(st.get("coop_wins", 0)) + 1
            hw = st.setdefault("heroes_won", [])
            if entry["hero"] and entry["hero"] not in hw:
                hw.append(entry["hero"])
            if entry["hero"]:
                wbh = st.setdefault("wins_by_hero", {})
                if not isinstance(wbh, dict):
                    wbh = {}
                    st["wins_by_hero"] = wbh
                wbh[entry["hero"]] = int(wbh.get(entry["hero"], 0)) + 1

        mode_id = str(entry.get("mode") or "classic")
        mrecs = st.setdefault("mode_records", {})
        if not isinstance(mrecs, dict):
            mrecs = {}
            st["mode_records"] = mrecs
        mrec = mrecs.setdefault(
            mode_id,
            {"runs": 0, "wins": 0, "best_floor": 1, "best_wave": 0, "best_kills": 0, "endings": []},
        )
        mrec["runs"] = int(mrec.get("runs", 0)) + 1
        if not entry["test_run"]:
            mrec["best_floor"] = max(int(mrec.get("best_floor", 1)), entry["floor"])
            mrec["best_wave"] = max(int(mrec.get("best_wave", 0)), entry["wave"])
            mrec["best_kills"] = max(int(mrec.get("best_kills", 0)), entry["kills"])
        if entry["won"]:
            if not entry["test_run"]:
                mrec["wins"] = int(mrec.get("wins", 0)) + 1
            eid = str(summary.get("ending_id", "") or "").strip()
            if eid:
                ul_end = st.setdefault("unlocked_endings", [])
                if eid not in ul_end:
                    ul_end.append(eid)
                mend = mrec.setdefault("endings", [])
                if eid not in mend:
                    mend.append(eid)

        acc["updated_at"] = int(time.time())
        self.save()

    def get_mode_record(self, mode_id):
        acc = self.get_active()
        st = acc.get("stats", {}) if isinstance(acc, dict) else {}
        mrecs = st.get("mode_records", {}) if isinstance(st, dict) else {}
        rec = mrecs.get(str(mode_id or "classic")) if isinstance(mrecs, dict) else None
        if not isinstance(rec, dict):
            return {"runs": 0, "wins": 0, "best_floor": 1, "best_wave": 0, "best_kills": 0, "endings": []}
        return {
            "runs": int(rec.get("runs", 0)),
            "wins": int(rec.get("wins", 0)),
            "best_floor": int(rec.get("best_floor", 1)),
            "best_wave": int(rec.get("best_wave", 0)),
            "best_kills": int(rec.get("best_kills", 0)),
            "endings": list(rec.get("endings", ())),
        }

    def get_unlocked_endings(self):
        acc = self.get_active()
        st = acc.get("stats", {}) if isinstance(acc, dict) else {}
        raw = st.get("unlocked_endings", []) if isinstance(st, dict) else []
        return list(raw) if isinstance(raw, list) else []

    @staticmethod
    def _today_str(today_str=None):
        if today_str:
            return str(today_str)
        return time.strftime("%Y-%m-%d")

    @staticmethod
    def _is_yesterday(prev_date, today_str):
        if not prev_date:
            return False
        try:
            import datetime as _dt

            d1 = _dt.date.fromisoformat(str(prev_date))
            d2 = _dt.date.fromisoformat(str(today_str))
            return (d2 - d1).days == 1
        except Exception:
            return False

    def get_daily_reward_info(self, today_str=None):
        acc = self.get_active()
        st = acc.get("stats", {})
        today = self._today_str(today_str)
        last_d = str(st.get("last_daily_date", "") or "")
        cur_streak = int(st.get("daily_streak", 0))
        can_claim = last_d != today
        if can_claim:
            next_streak = (cur_streak + 1) if self._is_yesterday(last_d, today) else 1
        else:
            next_streak = max(1, cur_streak)
        day_idx = (max(1, next_streak) - 1) % len(DAILY_REWARD_TABLE)
        rew = dict(DAILY_REWARD_TABLE[day_idx])
        return {
            "can_claim": can_claim,
            "today": today,
            "last_date": last_d,
            "streak": cur_streak,
            "next_streak": next_streak,
            "day_num": day_idx + 1,
            "reward": rew,
            "pending_bonus": acc.get("pending_daily_bonus"),
        }

    def can_claim_daily_reward(self, today_str=None):
        return bool(self.get_daily_reward_info(today_str=today_str)["can_claim"])

    def claim_daily_reward(self, today_str=None):
        info = self.get_daily_reward_info(today_str=today_str)
        if not info["can_claim"]:
            return {"ok": False, "reason": "already_claimed", "info": info}
        acc = self.get_active()
        st = acc["stats"]
        new_streak = info["next_streak"]
        st["last_daily_date"] = info["today"]
        st["daily_streak"] = new_streak
        st["max_daily_streak"] = max(int(st.get("max_daily_streak", 0)), new_streak)
        st["daily_claims"] = int(st.get("daily_claims", 0)) + 1

        rew = info["reward"]
        cur_b = dict(acc.get("pending_daily_bonus") or {})
        for k in ("coins", "bombs", "keys", "soul_hp"):
            cur_b[k] = int(cur_b.get(k, 0)) + int(rew.get(k, 0))
        for k in ("damage", "speed"):
            cur_b[k] = round(float(cur_b.get(k, 0.0)) + float(rew.get(k, 0.0)), 2)
        cur_b["ru"] = rew["ru"]
        cur_b["en"] = rew["en"]
        cur_b["day"] = info["day_num"]
        cur_b["streak"] = new_streak
        acc["pending_daily_bonus"] = cur_b
        acc["updated_at"] = int(time.time())
        self.save()
        return {"ok": True, "streak": new_streak, "day": info["day_num"], "reward": rew, "bonus": cur_b}

    def consume_daily_bonus(self):
        acc = self.get_active()
        bonus = acc.get("pending_daily_bonus")
        if not isinstance(bonus, dict):
            return None
        acc["pending_daily_bonus"] = None
        acc["updated_at"] = int(time.time())
        self.save()
        return bonus

    def get_roster(self):
        def _score(acc):
            ach_cnt = len(acc.get("achievements", {}))
            st = acc.get("stats", {})
            return (ach_cnt, int(st.get("wins", 0)), int(st.get("best_floor", 1)), int(st.get("kills", 0)))

        return sorted(self.accounts, key=_score, reverse=True)

    def _collect_backup_payload(self):
        game_dir = os.path.dirname(os.path.abspath(__file__))
        saves = {}
        for slot in (1, 2, 3):
            sp = os.path.join(self.data_dir, f"save_slot_{slot}.json")
            data = _safe_read_json(sp, None)
            if data is not None:
                saves[str(slot)] = data

        user_settings = _safe_read_json(os.path.join(self.data_dir, "user_settings.json"), dict(GAME_SETTINGS))
        mods_config = _safe_read_json(os.path.join(self.data_dir, "mods_config.json"), None)
        if mods_config is None:
            mods_config = _safe_read_json(os.path.join(game_dir, "mods_config.json"), {})

        mods_files = {}
        for folder in (os.path.join(self.data_dir, "mods"), os.path.join(game_dir, "mods")):
            if os.path.isdir(folder):
                for fn in sorted(os.listdir(folder)):
                    if fn.endswith(".py") and fn not in mods_files:
                        try:
                            with open(os.path.join(folder, fn), "r", encoding="utf-8") as fh:
                                mods_files[fn] = fh.read()
                        except Exception:
                            pass

        shared_seeds = _safe_read_json(os.path.join(self.data_dir, "shared_seeds.json"), None)
        if shared_seeds is None:
            shared_seeds = _safe_read_json(os.path.join(game_dir, "shared_seeds.json"), [])

        quests_state = _safe_read_json(os.path.join(self.data_dir, "quests_state.json"), None)

        export_accounts = []
        try:
            from heroes import HERO_ROSTER, is_hero_unlocked
        except Exception:
            HERO_ROSTER = ()
            is_hero_unlocked = None

        for acc in self.accounts:
            copy_acc = dict(acc)
            # Never leak credential hashes inside portable backups
            copy_acc.pop("password_hash", None)
            uh = list(copy_acc.get("unlocked_heroes") or [])
            if is_hero_unlocked is not None:
                for h in HERO_ROSTER:
                    hid = h.get("id")
                    if hid and hid not in uh and is_hero_unlocked(hid, copy_acc):
                        uh.append(hid)
            copy_acc["unlocked_heroes"] = uh
            export_accounts.append(copy_acc)

        return {
            "active_id": self.active_id,
            "accounts": export_accounts,
            "user_settings": user_settings,
            "saves": saves,
            "mods_config": mods_config,
            "mods_files": mods_files,
            "shared_seeds": shared_seeds,
            "quests_state": quests_state,
        }

    def get_account_summary(self, acc=None):
        target = acc if isinstance(acc, dict) else self.get_active()
        st = target.get("stats", {})
        uh = list(target.get("unlocked_heroes") or [])
        try:
            from heroes import HERO_ROSTER, is_hero_unlocked

            for h in HERO_ROSTER:
                hid = h.get("id")
                if hid and hid not in uh and is_hero_unlocked(hid, target):
                    uh.append(hid)
        except Exception:
            pass
        rbh = st.get("runs_by_hero", {}) if isinstance(st.get("runs_by_hero"), dict) else {}
        fav_hero = ""
        if rbh:
            fav_hero = max(rbh.items(), key=lambda kv: (int(kv[1] or 0), str(kv[0])))[0]
        return {
            "id": target.get("id", ""),
            "name": target.get("name", "Скиталец"),
            "tag": target.get("tag", "DV-01"),
            "emblem": int(target.get("emblem", 0)) % len(EMBLEM_NAMES_RU),
            "auth_type": target.get("auth_type", "guest" if target.get("is_guest") else "local"),
            "is_guest": bool(target.get("is_guest", False)),
            "sync_enabled": bool(target.get("sync_enabled", False) and not target.get("is_guest", False)),
            "runs": int(st.get("runs", 0)),
            "wins": int(st.get("wins", 0)),
            "best_floor": int(st.get("best_floor", 1)),
            "best_wave": int(st.get("best_wave", 0)),
            "kills": int(st.get("kills", 0)),
            "favorite_hero": fav_hero or (uh[0] if uh else "isaac"),
            "unlocked_endings": list(st.get("unlocked_endings", []) or []),
            "unlocked_heroes": uh,
            "achievements_count": len(target.get("achievements", {})),
            "oaths_completed": int(st.get("oaths_completed", 0)),
        }

    def get_leaderboard(self, sort_by="score"):
        rows = []
        active_id = self.active_id
        for acc in self.accounts:
            summ = self.get_account_summary(acc)
            score = (
                int(summ["wins"]) * 1200
                + int(summ["best_floor"]) * 250
                + int(summ["best_wave"]) * 180
                + int(summ["kills"]) * 3
                + int(summ["achievements_count"]) * 150
            )
            rows.append(
                {
                    **summ,
                    "score": int(score),
                    "is_active": summ["id"] == active_id,
                    "heroes_count": len(summ["unlocked_heroes"]),
                    "updated_at": int(acc.get("updated_at", 0) or 0),
                }
            )
        key_map = {
            "score": lambda r: (r["score"], r["wins"], r["best_floor"], r["kills"]),
            "wins": lambda r: (r["wins"], r["score"], r["best_floor"], r["kills"]),
            "floor": lambda r: (r["best_floor"], r["wins"], r["score"], r["kills"]),
            "kills": lambda r: (r["kills"], r["score"], r["wins"], r["best_floor"]),
            "wave": lambda r: (r["best_wave"], r["score"], r["wins"], r["best_floor"]),
        }
        sort_fn = key_map.get(str(sort_by), key_map["score"])
        rows.sort(key=sort_fn, reverse=True)
        for rank, row in enumerate(rows, 1):
            row["rank"] = rank
        return rows

    def export_full_backup(self, filename=None):
        os.makedirs(self.backup_dir, exist_ok=True)
        acc = self.get_active()
        safe_tag = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in acc.get("tag", "DV"))
        stamp = time.strftime("%Y%m%d_%H%M%S")
        fname = filename or f"darkvault_{safe_tag}_{stamp}{BACKUP_EXTENSION}"
        if not fname.endswith(BACKUP_EXTENSION):
            fname += BACKUP_EXTENSION
        out_path = fname if os.path.isabs(fname) else os.path.join(self.backup_dir, fname)

        payload = self._collect_backup_payload()
        checksum = _compute_payload_sha256(payload)
        bundle = {
            "format": BACKUP_FORMAT,
            "exported_at": int(time.time()),
            "app": "DarkVault",
            "sha256": checksum,
            "payload": payload,
        }
        _safe_write_json(out_path, bundle)
        return out_path

    def list_backups(self):
        if not os.path.isdir(self.backup_dir):
            return []
        files = []
        for fn in sorted(os.listdir(self.backup_dir), reverse=True):
            if fn.endswith(BACKUP_EXTENSION) or fn.endswith(".json"):
                fp = os.path.join(self.backup_dir, fn)
                info = self.inspect_backup(fp)
                files.append({"name": fn, "path": fp, "valid": info.get("ok", False), "info": info})
        return files

    def inspect_backup(self, path):
        bundle = _safe_read_json(path, None)
        if not isinstance(bundle, dict) or bundle.get("format") != BACKUP_FORMAT:
            return {"ok": False, "error": "invalid_format"}
        payload = bundle.get("payload")
        if not isinstance(payload, dict):
            return {"ok": False, "error": "missing_payload"}
        expected = bundle.get("sha256", "")
        actual = _compute_payload_sha256(payload)
        if expected != actual:
            return {"ok": False, "error": "checksum_mismatch"}
        accounts = payload.get("accounts", [])
        saves = payload.get("saves", {})
        mods = payload.get("mods_files", {})
        total_ach = sum(len(a.get("achievements", {})) for a in accounts if isinstance(a, dict))
        return {
            "ok": True,
            "exported_at": int(bundle.get("exported_at", 0)),
            "accounts_count": len(accounts),
            "saves_count": len(saves),
            "mods_count": len(mods),
            "achievements_count": total_ach,
            "sha256_short": actual[:12],
        }

    def restore_full_backup(self, path, merge_accounts=False):
        check = self.inspect_backup(path)
        if not check.get("ok"):
            return check
        bundle = _safe_read_json(path, {})
        payload = bundle["payload"]

        if merge_accounts:
            existing_ids = {a["id"]: a for a in self.accounts}
            for inc in payload.get("accounts", []):
                if not isinstance(inc, dict) or not inc.get("id"):
                    continue
                eid = inc["id"]
                if eid in existing_ids:
                    cur = existing_ids[eid]
                    cur_ach = cur.setdefault("achievements", {})
                    for k, v in (inc.get("achievements") or {}).items():
                        cur_ach[k] = min(cur_ach.get(k, v), v) if k in cur_ach else v
                    for sk, sv in (inc.get("stats") or {}).items():
                        if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                            cur["stats"][sk] = max(cur["stats"].get(sk, 0), sv)
                        elif isinstance(sv, list):
                            cur_list = cur["stats"].setdefault(sk, [])
                            for elem in sv:
                                if elem not in cur_list:
                                    cur_list.append(elem)
                    cur_uh = cur.setdefault("unlocked_heroes", [])
                    for hid in (inc.get("unlocked_heroes") or []):
                        if hid not in cur_uh:
                            cur_uh.append(hid)
                else:
                    self.accounts.append(inc)
        else:
            self.accounts = list(payload.get("accounts", [])) or self.accounts
            self.active_id = payload.get("active_id") or self.accounts[0]["id"]
            if not any(a["id"] == self.active_id for a in self.accounts):
                self.active_id = self.accounts[0]["id"]
        self.save()

        if not merge_accounts:
            us = payload.get("user_settings")
            if isinstance(us, dict):
                _safe_write_json(os.path.join(self.data_dir, "user_settings.json"), us)
                load_user_settings()
            saves = payload.get("saves", {})
            for slot in ("1", "2", "3"):
                sp = os.path.join(self.data_dir, f"save_slot_{slot}.json")
                if slot in saves and isinstance(saves[slot], dict):
                    _safe_write_json(sp, saves[slot])
                elif os.path.exists(sp):
                    try:
                        os.remove(sp)
                    except Exception:
                        pass
            mc = payload.get("mods_config")
            if isinstance(mc, dict):
                _safe_write_json(os.path.join(self.data_dir, "mods_config.json"), mc)
            if isinstance(payload.get("quests_state"), dict):
                _safe_write_json(os.path.join(self.data_dir, "quests_state.json"), payload["quests_state"])

        mods_files = payload.get("mods_files", {})
        if isinstance(mods_files, dict) and mods_files:
            mods_dir = os.path.join(self.data_dir, "mods")
            os.makedirs(mods_dir, exist_ok=True)
            for fn, code in mods_files.items():
                if isinstance(fn, str) and fn.endswith(".py") and "/" not in fn and "\\" not in fn and isinstance(code, str):
                    with open(os.path.join(mods_dir, fn), "w", encoding="utf-8") as fh:
                        fh.write(code)

        seeds = payload.get("shared_seeds")
        if isinstance(seeds, list):
            _safe_write_json(os.path.join(self.data_dir, "shared_seeds.json"), seeds)

        self.load()
        return {"ok": True, "restored_accounts": len(self.accounts), "saves_restored": len(payload.get("saves", {}))}

"""Offline-first DarkVault Portal client for accounts, friends, leaderboards, mods & support tickets."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from settings import GAME_SETTINGS, atomic_write_json, get_user_data_dir, safe_read_json

DEFAULT_PORTAL_URL = "http://127.0.0.1:3000"
PORTAL_MOD_CATEGORIES = (
    "all",
    "item",
    "hero",
    "gameplay",
    "balance",
    "coop",
    "dialogues",
    "oaths",
    "companions",
    "rooms",
    "other",
)
SUPPORT_CATEGORIES = ("bug", "account", "mods", "report")

_SAFE_MOD_FN_RE = re.compile(r"^[a-zA-Z0-9_\-\.]+\.py$")


def get_portal_base_url(account_manager=None) -> str:
    if account_manager is not None:
        try:
            acc = account_manager.get_active()
            if isinstance(acc, dict) and acc.get("portal_url"):
                return str(acc["portal_url"]).strip().rstrip("/")
        except Exception:
            pass
    env_url = os.environ.get("DARKVAULT_PORTAL_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    cfg_url = str(GAME_SETTINGS.get("portal_url", "") or "").strip()
    if cfg_url:
        return cfg_url.rstrip("/")
    return DEFAULT_PORTAL_URL


def read_crash_log_tail(data_dir: str | None = None, max_bytes: int = 16384) -> str:
    base = data_dir or get_user_data_dir()
    path = os.path.join(base, "crash_log.txt")
    if not os.path.isfile(path):
        return ""
    try:
        sz = os.path.getsize(path)
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            if sz > max_bytes:
                fh.seek(max(0, sz - max_bytes))
            return fh.read().strip()
    except Exception:
        return ""


class PortalClient:
    """Autonomous offline-first portal integration with local JSON cache and deferred outbox."""

    def __init__(self, data_dir: str | None = None, timeout: float = 2.5, requester=None):
        self.data_dir = data_dir or get_user_data_dir()
        self.timeout = float(timeout)
        self._requester = requester
        self.cache_path = os.path.join(self.data_dir, "portal_cache.json")
        self.outbox_path = os.path.join(self.data_dir, "portal_outbox.json")
        self.last_online = False
        self.last_error = ""
        self.cache = self._load_cache()
        self.outbox = self._load_outbox()

    def _default_cache(self) -> dict:
        return {
            "profiles": [],
            "profile_details": {},
            "leaderboards": {},
            "mods_catalog": [],
            "support_tickets": {},
            "friends": {},
            "updated_at": 0,
        }

    def _load_cache(self) -> dict:
        raw = safe_read_json(self.cache_path, None)
        base = self._default_cache()
        if isinstance(raw, dict):
            for k in base:
                if isinstance(raw.get(k), type(base[k])):
                    base[k] = raw[k]
        return base

    def _save_cache(self):
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            self.cache["updated_at"] = int(time.time())
            atomic_write_json(self.cache_path, self.cache, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _load_outbox(self) -> list:
        raw = safe_read_json(self.outbox_path, [])
        return raw if isinstance(raw, list) else []

    def _save_outbox(self):
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            atomic_write_json(self.outbox_path, self.outbox[-120:], indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _queue_outbox(self, kind: str, account_id: str, payload: dict):
        if kind == "sync_profile":
            self.outbox = [
                item
                for item in self.outbox
                if not (item.get("kind") == "sync_profile" and item.get("account_id") == account_id)
            ]
        self.outbox.append(
            {
                "id": uuid.uuid4().hex[:12],
                "kind": str(kind),
                "account_id": str(account_id or ""),
                "payload": dict(payload or {}),
                "ts": int(time.time()),
            }
        )
        self._save_outbox()

    @staticmethod
    def _is_guest(acc: dict | None) -> bool:
        if not isinstance(acc, dict):
            return True
        return bool(acc.get("is_guest", False) or acc.get("auth_type") == "guest")

    def _request(self, method: str, url: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
        headers = {"Accept": "application/json", "User-Agent": "DarkVault-Client/2.7.0"}
        data_bytes = None
        if body is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
            data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        if self._requester is not None:
            status, res = self._requester(method, url, headers, data_bytes, self.timeout)
            return int(status), (res if isinstance(res, dict) else {})

        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                self.last_online = True
                self.last_error = ""
                return int(getattr(resp, "status", 200)), parsed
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
            self.last_online = True
            self.last_error = str(parsed.get("error") or f"HTTP {herr.code}")
            return int(herr.code), parsed
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            self.last_online = False
            self.last_error = str(exc)
            raise

    # ------------------------------------------------------------------
    # Authentication & Profile Sync (strictly non-guest)
    # ------------------------------------------------------------------
    def sync_account(self, account_manager) -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "offline": False, "error": "Guest mode has no portal sync"}

        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        summ = account_manager.get_account_summary(acc)
        payload = {
            "username": acc.get("username") or acc.get("name"),
            "displayName": acc.get("name"),
            "tag": acc.get("tag"),
            "emblem": acc.get("emblem", 0),
            "accountState": {
                "stats": acc.get("stats", {}),
                "achievements": acc.get("achievements", {}),
                "unlockedHeroes": summ.get("unlocked_heroes", []),
                "favoriteHero": summ.get("favorite_hero", ""),
                "unlockedEndings": summ.get("unlocked_endings", []),
            },
        }
        if not token:
            self._queue_outbox("sync_profile", acc["id"], payload)
            return {"ok": False, "queued": True, "offline": True, "error": "missing_portal_token"}
        try:
            st, res = self._request("POST", f"{base_url}/api/auth/sync", payload, token=token)
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "status": st, "user": res.get("user")}
            if st == 401:
                acc["portal_token"] = ""
                account_manager.save()
            return {"ok": False, "offline": False, "status": st, "error": res.get("error", "sync_failed")}
        except Exception as exc:
            self._queue_outbox("sync_profile", acc["id"], payload)
            return {"ok": False, "offline": True, "queued": True, "error": str(exc)}

    def login_or_register(
        self,
        account_manager,
        mode: str,
        username: str,
        email: str,
        password: str,
        target_account_id: str | None = None,
    ) -> dict:
        base_url = get_portal_base_url(account_manager)
        endpoint = "/api/auth/register" if mode == "register" else "/api/auth/login"
        body = (
            {
                "username": username,
                "email": email,
                "password": password,
                "confirmPassword": password,
                "displayName": username,
            }
            if mode == "register"
            else {"login": username or email, "password": password}
        )
        try:
            st, res = self._request("POST", f"{base_url}{endpoint}", body)
            if 200 <= st < 300 and res.get("ok"):
                user = res.get("user") or {}
                token = str(res.get("token", "") or "")
                if account_manager is not None:
                    acc = None
                    if target_account_id:
                        acc = next(
                            (a for a in getattr(account_manager, "accounts", []) if a.get("id") == target_account_id),
                            None,
                        )
                    else:
                        acc = account_manager.get_active()
                    if acc is not None and not self._is_guest(acc):
                        acc["portal_uid"] = str(user.get("uid", "") or "")
                        acc["portal_token"] = token
                        acc["sync_enabled"] = True
                        account_manager.save()
                return {"ok": True, "offline": False, "status": st, "user": user, "token": token}
            return {
                "ok": False,
                "offline": False,
                "status": st,
                "field": str(res.get("field", "") or ""),
                "error": res.get("error", "auth_failed"),
            }
        except Exception as exc:
            return {"ok": False, "offline": True, "status": 0, "error": str(exc)}

    # ------------------------------------------------------------------
    # Public Profiles & Friends
    # ------------------------------------------------------------------
    def fetch_profiles(self, account_manager=None, query: str = "") -> dict:
        base_url = get_portal_base_url(account_manager)
        token = ""
        if account_manager is not None and not self._is_guest(account_manager.get_active()):
            token = str(account_manager.get_active().get("portal_token", "") or "")
        q = urllib.parse.urlencode({"q": str(query or "").strip()})
        try:
            st, res = self._request("GET", f"{base_url}/api/profiles?{q}", token=token)
            if 200 <= st < 300 and res.get("ok"):
                profiles = list(res.get("profiles") or [])
                self.cache["profiles"] = profiles
                self._save_cache()
                return {"ok": True, "offline": False, "from_cache": False, "profiles": profiles}
        except Exception:
            pass

        cached = list(self.cache.get("profiles") or [])
        if account_manager is not None:
            known_ids = {p.get("uid") for p in cached}
            for loc in getattr(account_manager, "accounts", []):
                if loc.get("is_guest"):
                    continue
                if loc.get("id") not in known_ids:
                    s = account_manager.get_account_summary(loc)
                    cached.append(
                        {
                            "uid": loc.get("portal_uid") or loc.get("id"),
                            "username": loc.get("username") or loc.get("name"),
                            "displayName": loc.get("name"),
                            "tag": loc.get("tag"),
                            "emblem": loc.get("emblem", 0),
                            "online": False,
                            "runs": s["runs"],
                            "wins": s["wins"],
                            "bestFloor": s["best_floor"],
                            "bestWave": s["best_wave"],
                            "kills": s["kills"],
                            "favoriteHero": s["favorite_hero"],
                            "achievementsCount": s["achievements_count"],
                            "unlockedEndings": s["unlocked_endings"],
                            "oathsCompleted": s["oaths_completed"],
                        }
                    )
        ql = str(query or "").strip().lower()
        if ql:
            cached = [
                p
                for p in cached
                if ql in str(p.get("displayName", "")).lower()
                or ql in str(p.get("username", "")).lower()
                or ql in str(p.get("tag", "")).lower()
            ]
        return {"ok": True, "offline": True, "from_cache": True, "profiles": cached}

    def fetch_friends_state(self, account_manager=None) -> dict:
        if account_manager is None:
            return {"ok": False, "offline": True, "friends": [], "requestsIn": [], "requestsOut": []}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "friends": [], "requestsIn": [], "requestsOut": []}
        base_url = get_portal_base_url(account_manager)
        token = str(acc.get("portal_token", "") or "")
        if token:
            try:
                st, res = self._request("GET", f"{base_url}/api/friends", token=token)
                if 200 <= st < 300 and res.get("ok"):
                    acc["friends"] = list(res.get("friends") or [])
                    acc["friend_requests_in"] = list(res.get("requestsIn") or [])
                    acc["friend_requests_out"] = list(res.get("requestsOut") or [])
                    account_manager.save()
                    return {
                        "ok": True,
                        "offline": False,
                        "friends": acc["friends"],
                        "requestsIn": acc["friend_requests_in"],
                        "requestsOut": acc["friend_requests_out"],
                    }
            except Exception:
                pass
        return {
            "ok": True,
            "offline": True,
            "from_cache": True,
            "friends": list(acc.get("friends") or []),
            "requestsIn": list(acc.get("friend_requests_in") or []),
            "requestsOut": list(acc.get("friend_requests_out") or []),
        }

    def send_friend_request(self, account_manager, target_query: str) -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "error": "Guest mode cannot add friends"}
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        payload = {"target": str(target_query or "").strip()}
        if not payload["target"]:
            return {"ok": False, "error": "empty_target"}
        try:
            st, res = self._request("POST", f"{base_url}/api/friends/request", payload, token=token)
            if 200 <= st < 300 and res.get("ok"):
                self.fetch_friends_state(account_manager)
                return {"ok": True, "offline": False, **res}
            return {"ok": False, "offline": False, "error": res.get("error", "friend_request_failed")}
        except Exception as exc:
            self._queue_outbox("friend_request", acc["id"], payload)
            return {"ok": False, "offline": True, "queued": True, "error": str(exc)}

    def respond_friend_request(self, account_manager, requester_uid: str, action: str = "accept") -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "error": "Guest mode cannot respond to friends"}
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request(
                "POST",
                f"{base_url}/api/friends/respond",
                {"uid": requester_uid, "action": action},
                token=token,
            )
            if 200 <= st < 300 and res.get("ok"):
                self.fetch_friends_state(account_manager)
                return {"ok": True, "offline": False}
            return {"ok": False, "offline": False, "error": res.get("error", "respond_failed")}
        except Exception as exc:
            return {"ok": False, "offline": True, "error": str(exc)}

    def remove_friend(self, account_manager, friend_uid: str) -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True}
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request("DELETE", f"{base_url}/api/friends/{urllib.parse.quote(str(friend_uid))}", token=token)
            if 200 <= st < 300 and res.get("ok"):
                self.fetch_friends_state(account_manager)
                return {"ok": True, "offline": False}
            return {"ok": False, "offline": False, "error": res.get("error", "remove_failed")}
        except Exception as exc:
            return {"ok": False, "offline": True, "error": str(exc)}

    # ------------------------------------------------------------------
    # Honest Leaderboards (14 modes + Global/Friends)
    # ------------------------------------------------------------------
    def submit_leaderboard_run(self, account_manager, run_summary: dict) -> dict:
        if bool((run_summary or {}).get("test_run", False)):
            return {"ok": False, "rejected": True, "reason": "test_run", "error": "Test runs are excluded"}
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "error": "Guest runs stay local"}
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        summ = account_manager.get_account_summary(acc)
        payload = {
            "mode": str(run_summary.get("mode", "classic")),
            "hero": str(run_summary.get("hero", summ.get("favorite_hero", "isaac"))),
            "floor": int(run_summary.get("floor", 1)),
            "wave": int(run_summary.get("wave", 0)),
            "kills": int(run_summary.get("kills", 0)),
            "won": bool(run_summary.get("won", False)),
            "isTestRun": False,
            "score": int(run_summary.get("score") or (
                (1200 if run_summary.get("won") else 0)
                + int(run_summary.get("floor", 1)) * 250
                + int(run_summary.get("wave", 0)) * 180
                + int(run_summary.get("kills", 0)) * 4
            )),
            "playerName": acc.get("name", "Wanderer"),
            "playerTag": acc.get("tag", "DV-01"),
        }
        if not token:
            self._queue_outbox("submit_leaderboard", acc["id"], payload)
            return {"ok": False, "queued": True, "offline": True}
        try:
            st, res = self._request("POST", f"{base_url}/api/leaderboards", payload, token=token)
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "entry": res.get("entry")}
            return {"ok": False, "offline": False, "error": res.get("error", "leaderboard_submit_failed")}
        except Exception as exc:
            self._queue_outbox("submit_leaderboard", acc["id"], payload)
            return {"ok": False, "offline": True, "queued": True, "error": str(exc)}

    def fetch_leaderboards(self, account_manager=None, mode: str = "all", scope: str = "global", sort_by: str = "score") -> dict:
        base_url = get_portal_base_url(account_manager)
        token = ""
        if account_manager is not None and not self._is_guest(account_manager.get_active()):
            token = str(account_manager.get_active().get("portal_token", "") or "")
        cache_key = f"{mode}:{scope}:{sort_by}"
        qs = urllib.parse.urlencode({"mode": mode, "scope": scope, "sort": sort_by})
        try:
            st, res = self._request("GET", f"{base_url}/api/leaderboards?{qs}", token=token)
            if 200 <= st < 300 and res.get("ok"):
                rows = list(res.get("entries") or [])
                self.cache.setdefault("leaderboards", {})[cache_key] = rows
                self._save_cache()
                return {"ok": True, "offline": False, "from_cache": False, "entries": rows}
        except Exception:
            pass

        cached = list((self.cache.get("leaderboards") or {}).get(cache_key) or [])
        if not cached and account_manager is not None:
            local_rows = account_manager.get_leaderboard(sort_by=sort_by)
            for row in local_rows:
                if row.get("is_guest"):
                    continue
                if mode != "all":
                    acc_obj = next((a for a in account_manager.accounts if a["id"] == row["id"]), None)
                    mrec = ((acc_obj or {}).get("stats") or {}).get("mode_records", {}).get(mode, {})
                    if not mrec:
                        continue
                    row = {
                        **row,
                        "best_floor": int(mrec.get("best_floor", 1)),
                        "best_wave": int(mrec.get("best_wave", 0)),
                        "kills": int(mrec.get("best_kills", 0)),
                        "wins": int(mrec.get("wins", 0)),
                    }
                cached.append(row)
        return {"ok": True, "offline": True, "from_cache": True, "entries": cached}

    # ------------------------------------------------------------------
    # In-Game Mod Portal
    # ------------------------------------------------------------------
    def fetch_mod_catalog(self, account_manager=None, category: str = "all", query: str = "") -> dict:
        base_url = get_portal_base_url(account_manager)
        qs = urllib.parse.urlencode({"category": category, "q": query})
        try:
            st, res = self._request("GET", f"{base_url}/api/mods?{qs}")
            if 200 <= st < 300 and isinstance(res.get("mods"), list):
                mods = list(res["mods"])
                if category == "all" and not query:
                    self.cache["mods_catalog"] = mods
                    self._save_cache()
                return {"ok": True, "offline": False, "from_cache": False, "mods": mods}
        except Exception:
            pass

        cached = list(self.cache.get("mods_catalog") or [])
        cat_l = str(category or "all").lower()
        q_l = str(query or "").strip().lower()
        filtered = []
        for m in cached:
            if cat_l != "all" and str(m.get("category", "other")).lower() != cat_l:
                continue
            if q_l and q_l not in str(m.get("name", "")).lower() and q_l not in str(m.get("description", "")).lower():
                continue
            filtered.append(m)
        return {"ok": True, "offline": True, "from_cache": True, "mods": filtered}

    def install_portal_mod(self, mod_entry: dict, mods_dir: str) -> dict:
        if not isinstance(mod_entry, dict):
            return {"ok": False, "error": "invalid_mod"}
        code = str(mod_entry.get("code", "") or "")
        if not code.strip():
            return {"ok": False, "error": "empty_mod_code"}
        raw_fn = os.path.basename(str(mod_entry.get("filename") or f"{mod_entry.get('id', 'portal_mod')}.py"))
        clean_fn = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", raw_fn)
        if not clean_fn.endswith(".py"):
            clean_fn += ".py"
        if not _SAFE_MOD_FN_RE.match(clean_fn):
            clean_fn = "portal_mod.py"
        os.makedirs(mods_dir, exist_ok=True)
        dest = os.path.join(mods_dir, clean_fn)
        with open(dest, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(code)
            if not code.endswith("\n"):
                fh.write("\n")
        return {"ok": True, "filename": clean_fn, "path": dest}

    def publish_local_mod(
        self,
        account_manager,
        filename: str,
        code: str,
        category: str = "other",
        name: str = "",
        description: str = "",
    ) -> dict:
        acc = account_manager.get_active() if account_manager is not None else None
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "error": "Guest mode cannot publish mods"}
        base_url = get_portal_base_url(account_manager)
        token = str(acc.get("portal_token", "") or "")
        payload = {
            "filename": os.path.basename(str(filename or "custom_mod.py")),
            "name": str(name or os.path.splitext(filename)[0]).strip()[:64],
            "category": str(category or "other").strip().lower(),
            "description": str(description or "Published from DarkVault in-game editor").strip()[:400],
            "code": str(code or ""),
            "authorName": acc.get("name", "Wanderer"),
            "authorEmail": acc.get("email", "") or f"{acc.get('username', 'wanderer')}@darkvault.local",
        }
        try:
            st, res = self._request("POST", f"{base_url}/api/mods", payload, token=token)
            if 200 <= st < 300 and (res.get("ok") or res.get("id") or res.get("submission")):
                return {"ok": True, "offline": False, **res}
            return {"ok": False, "offline": False, "error": res.get("error", "publish_failed")}
        except Exception as exc:
            return {"ok": False, "offline": True, "error": str(exc)}

    # ------------------------------------------------------------------
    # Account-Linked Support Tickets
    # ------------------------------------------------------------------
    def _acc_ticket_key(self, acc: dict) -> str:
        return str(acc.get("portal_uid") or acc.get("id") or "local")

    def fetch_my_tickets(self, account_manager) -> dict:
        if account_manager is None:
            return {"ok": False, "tickets": []}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "tickets": []}
        tkey = self._acc_ticket_key(acc)
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        if token:
            try:
                st, res = self._request("GET", f"{base_url}/api/support/my", token=token)
                if 200 <= st < 300 and res.get("ok"):
                    tickets = list(res.get("tickets") or [])
                    self.cache.setdefault("support_tickets", {})[tkey] = tickets
                    self._save_cache()
                    return {"ok": True, "offline": False, "from_cache": False, "tickets": tickets}
            except Exception:
                pass
        cached = list((self.cache.get("support_tickets") or {}).get(tkey) or [])
        return {"ok": True, "offline": True, "from_cache": True, "tickets": cached}

    def submit_support_ticket(
        self,
        account_manager,
        message: str,
        category: str = "bug",
        subject: str = "",
        attach_crash_log: bool = False,
    ) -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True, "error": "Sign in to submit support tickets"}
        msg = str(message or "").strip()
        if not msg:
            return {"ok": False, "error": "empty_message"}
        cat = str(category or "bug").strip().lower()
        if cat not in SUPPORT_CATEGORIES:
            cat = "bug"
        crash_tail = read_crash_log_tail(self.data_dir) if attach_crash_log else ""
        payload = {
            "category": cat,
            "subject": str(subject or f"[{cat.upper()}] {acc.get('name', 'Player')}")[:120],
            "message": msg[:2000],
            "authorName": acc.get("name", "Wanderer"),
            "authorTag": acc.get("tag", "DV-01"),
            "crashLog": crash_tail,
            "platform": "game_client",
        }
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        tkey = self._acc_ticket_key(acc)
        if token:
            try:
                st, res = self._request("POST", f"{base_url}/api/support", payload, token=token)
                if 200 <= st < 300 and res.get("ok"):
                    tkt = res.get("ticket")
                    if isinstance(tkt, dict):
                        cur = list((self.cache.get("support_tickets") or {}).get(tkey) or [])
                        cur.insert(0, tkt)
                        self.cache.setdefault("support_tickets", {})[tkey] = cur[:30]
                        self._save_cache()
                    return {"ok": True, "offline": False, "ticket": tkt}
                return {"ok": False, "offline": False, "error": res.get("error", "ticket_failed")}
            except Exception as exc:
                self._queue_outbox("support_ticket", acc["id"], payload)
                local_t = {
                    "id": f"LOCAL-{uuid.uuid4().hex[:6].upper()}",
                    "category": cat,
                    "subject": payload["subject"],
                    "status": "open",
                    "pendingSync": True,
                    "hasCrashLog": bool(crash_tail),
                    "messages": [{"id": "m1", "senderRole": "user", "authorName": acc.get("name", "Player"), "text": msg, "createdAtMs": int(time.time() * 1000)}],
                }
                cur = list((self.cache.get("support_tickets") or {}).get(tkey) or [])
                cur.insert(0, local_t)
                self.cache.setdefault("support_tickets", {})[tkey] = cur[:30]
                self._save_cache()
                return {"ok": True, "offline": True, "queued": True, "ticket": local_t, "error": str(exc)}
        self._queue_outbox("support_ticket", acc["id"], payload)
        local_t = {
            "id": f"LOCAL-{uuid.uuid4().hex[:6].upper()}",
            "category": cat,
            "subject": payload["subject"],
            "status": "open",
            "pendingSync": True,
            "hasCrashLog": bool(crash_tail),
            "messages": [{"id": "m1", "senderRole": "user", "authorName": acc.get("name", "Player"), "text": msg, "createdAtMs": int(time.time() * 1000)}],
        }
        cur = list((self.cache.get("support_tickets") or {}).get(tkey) or [])
        cur.insert(0, local_t)
        self.cache.setdefault("support_tickets", {})[tkey] = cur[:30]
        self._save_cache()
        return {"ok": True, "offline": True, "queued": True, "ticket": local_t}

    def reply_support_ticket(self, account_manager, ticket_id: str, message: str) -> dict:
        if account_manager is None:
            return {"ok": False, "error": "missing_account_manager"}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True}
        msg = str(message or "").strip()
        if not msg:
            return {"ok": False, "error": "empty_message"}
        token = str(acc.get("portal_token", "") or "")
        base_url = get_portal_base_url(account_manager)
        payload = {"ticketId": str(ticket_id), "message": msg[:2000]}
        if token and not str(ticket_id).startswith("LOCAL-"):
            try:
                st, res = self._request(
                    "POST",
                    f"{base_url}/api/support/{urllib.parse.quote(str(ticket_id))}/reply",
                    {"message": msg[:2000]},
                    token=token,
                )
                if 200 <= st < 300 and res.get("ok"):
                    return {"ok": True, "offline": False, "ticket": res.get("ticket")}
                return {"ok": False, "offline": False, "error": res.get("error", "reply_failed")}
            except Exception as exc:
                self._queue_outbox("support_reply", acc["id"], payload)
                return {"ok": False, "offline": True, "queued": True, "error": str(exc)}
        self._queue_outbox("support_reply", acc["id"], payload)
        return {"ok": False, "offline": True, "queued": True}

    def flush_outbox(self, account_manager) -> dict:
        if not self.outbox or account_manager is None:
            return {"flushed": 0, "remaining": len(self.outbox)}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"flushed": 0, "remaining": len(self.outbox)}
        token = str(acc.get("portal_token", "") or "")
        if not token:
            return {"flushed": 0, "remaining": len(self.outbox)}
        base_url = get_portal_base_url(account_manager)
        kept = []
        flushed = 0
        for item in self.outbox:
            if item.get("account_id") and item["account_id"] != acc["id"]:
                kept.append(item)
                continue
            kind = item.get("kind")
            pl = item.get("payload") or {}
            try:
                if kind == "sync_profile":
                    st, _ = self._request("POST", f"{base_url}/api/auth/sync", pl, token=token)
                elif kind == "submit_leaderboard":
                    st, _ = self._request("POST", f"{base_url}/api/leaderboards", pl, token=token)
                elif kind == "support_ticket":
                    st, _ = self._request("POST", f"{base_url}/api/support", pl, token=token)
                elif kind == "support_reply":
                    tid = urllib.parse.quote(str(pl.get("ticketId", "")))
                    st, _ = self._request("POST", f"{base_url}/api/support/{tid}/reply", {"message": pl.get("message", "")}, token=token)
                elif kind == "friend_request":
                    st, _ = self._request("POST", f"{base_url}/api/friends/request", pl, token=token)
                else:
                    continue
                if 200 <= st < 500:
                    flushed += 1
                else:
                    kept.append(item)
            except Exception:
                kept.append(item)
        self.outbox = kept
        self._save_outbox()
        return {"flushed": flushed, "remaining": len(self.outbox)}

    def update_presence(self, account_manager, in_run: bool = False, current_mode: str = "classic") -> dict:
        if account_manager is None:
            return {"ok": False, "offline": True}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True}
        token = str(acc.get("portal_token", "") or "")
        if not token:
            return {"ok": False, "offline": True}
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request(
                "POST",
                f"{base_url}/api/auth/presence",
                {"inRun": bool(in_run), "currentMode": str(current_mode or "classic")},
                token=token,
            )
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "presence": res.get("presence")}
        except Exception:
            pass
        return {"ok": False, "offline": True}

    def fetch_ghost(self, account_manager, mode: str = "classic") -> dict:
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request("GET", f"{base_url}/api/ghosts/{urllib.parse.quote(str(mode or 'classic'))}")
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "ghost": res.get("ghost")}
        except Exception:
            pass
        return {"ok": False, "offline": True, "ghost": None}

    def upload_ghost(self, account_manager, mode: str, ghost_payload: dict) -> dict:
        if account_manager is None:
            return {"ok": False, "offline": True}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True}
        if ghost_payload.get("isTestRun") or ghost_payload.get("test_run") or ghost_payload.get("cheatFlags"):
            return {"ok": False, "rejected": True, "error": "test_run_excluded"}
        token = str(acc.get("portal_token", "") or "")
        if not token:
            return {"ok": False, "offline": True}
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request(
                "POST",
                f"{base_url}/api/ghosts/{urllib.parse.quote(str(mode or 'classic'))}",
                ghost_payload,
                token=token,
            )
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "replaced": bool(res.get("replaced"))}
            return {"ok": False, "offline": False, "error": res.get("error", "upload_failed")}
        except Exception:
            return {"ok": False, "offline": True}

    def rate_mod(self, account_manager, mod_id: str, stars: int) -> dict:
        base_url = get_portal_base_url(account_manager)
        acc = account_manager.get_active() if account_manager is not None else {}
        token = str((acc or {}).get("portal_token", "") or "")
        try:
            st, res = self._request(
                "POST",
                f"{base_url}/api/mods/{urllib.parse.quote(str(mod_id))}/rate",
                {"stars": int(stars)},
                token=token,
            )
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "ratingAvg": res.get("ratingAvg"), "ratingCount": res.get("ratingCount")}
            return {"ok": False, "offline": False, "error": res.get("error", "rate_failed")}
        except Exception:
            return {"ok": False, "offline": True}

    def rollback_mod(self, account_manager, mod_id: str, version_index: int = 0) -> dict:
        if account_manager is None:
            return {"ok": False, "offline": True}
        acc = account_manager.get_active()
        if self._is_guest(acc):
            return {"ok": False, "guest_blocked": True}
        token = str(acc.get("portal_token", "") or "")
        if not token:
            return {"ok": False, "offline": True}
        base_url = get_portal_base_url(account_manager)
        try:
            st, res = self._request(
                "POST",
                f"{base_url}/api/mods/{urllib.parse.quote(str(mod_id))}/rollback",
                {"versionIndex": int(version_index)},
                token=token,
            )
            if 200 <= st < 300 and res.get("ok"):
                return {"ok": True, "offline": False, "mod": res.get("mod")}
            return {"ok": False, "offline": False, "error": res.get("error", "rollback_failed")}
        except Exception:
            return {"ok": False, "offline": True}


#!/usr/bin/env python3
"""
DARKVAULT («Подземелье Тьмы») — безопасный сбор и синхронизация секретов
из окружения / локальных файлов AI Studio в приватный файл
`.studio_secrets.private.env` (chmod 0600) и в GitHub Actions Secrets (`gh secret set`).

ГАРАНТИИ БЕЗОПАСНОСТИ:
- Значения секретов НИКОГДА не выводятся в stdout, stderr, логи или аргументы командной строки.
- В `gh secret set` значения передаются строго через stdin (`input=...`, без `shell=True`).
- `.studio_secrets.private.env` и локальные `*.env` / `secrets.json` проверяются на наличие в `.gitignore`.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile

PRIVATE_ENV_FILENAME = ".studio_secrets.private.env"

DEFAULT_SOURCE_FILES = (
    ".env.local",
    ".env",
    "studio.env",
    ".studio.env",
    "ai_studio.env",
    "secrets.env",
    "secrets.json",
    ".secrets.json",
)

KNOWN_SECRET_KEYS = (
    "TELEGRAM_BOT_TOKEN",
    "BOT_TOKEN",
    "TELEGRAM_WEBHOOK_SECRET",
    "WEBHOOK_SECRET",
    "TELEGRAM_ADMIN_ID",
    "TELEGRAM_CHANNEL_ID",
    "TELEGRAM_GROUP_ID",
    "TELEGRAM_UPDATES_TOPIC_ID",
    "GEMINI_API_KEY",
    "VK_GROUP_TOKEN",
    "VK_USER_TOKEN",
    "VK_SECRET",
    "VK_CONFIRMATION",
    "BUTLER_API_KEY",
    "ITCH_API_KEY",
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "NEXT_UPDATE_VAULT_KEY",
    "WINDOWS_CERT_PFX_B64",
    "WINDOWS_CERT_PASSWORD",
    "ANDROID_KEYSTORE_B64",
)

SELF_OWNED_AUTO_KEYS = (
    "WEBHOOK_SECRET",
    "VK_SECRET",
    "NEXT_UPDATE_VAULT_KEY",
)

EXTERNAL_FALLBACK_MODE = {
    "TELEGRAM_BOT_TOKEN": "локальный симулятор и веб-портал",
    "BOT_TOKEN": "алиас TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHANNEL_ID": "локальный дайджест",
    "TELEGRAM_GROUP_ID": "локальный режим",
    "TELEGRAM_UPDATES_TOPIC_ID": "не требуется",
    "GEMINI_API_KEY": "шаблонный движок ответов и анонсов",
    "VK_GROUP_TOKEN": "локальный симулятор ВК",
    "VK_USER_TOKEN": "публикация без фото-сервера",
    "VK_CONFIRMATION": "дефолт 0375280e",
    "BUTLER_API_KEY": "публикация только в GitHub Releases",
    "ITCH_API_KEY": "алиас BUTLER_API_KEY",
    "CLOUDFLARE_API_TOKEN": "локальный Express-бэкенд",
    "CLOUDFLARE_ACCOUNT_ID": "локальный Express-бэкенд",
    "WINDOWS_CERT_PFX_B64": "встроенная мета-подпись WeaveNode Lab",
    "WINDOWS_CERT_PASSWORD": "не требуется без PFX",
    "ANDROID_KEYSTORE_B64": "автогенерация ключа WeaveNode Lab в CI",
}

KEY_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GITIGNORE_REQUIRED = (
    ".env*",
    ".studio_secrets.private.env",
    "studio.env",
    "secrets.json",
)


def parse_env_text(text: str) -> dict[str, str]:
    """Parses .env content into a key->value mapping without executing shell code."""
    result: dict[str, str] = {}
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if not KEY_NAME_RE.match(key):
            continue
        val = val.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            quote = val[0]
            val = val[1:-1]
            if quote == '"':
                val = val.replace('\\n', "\n").replace('\\"', '"').replace("\\\\", "\\")
        if val:
            result[key] = val
    return result


def parse_secrets_json_text(text: str) -> dict[str, str]:
    """Parses flat or shallow-nested JSON secret files into a key->value mapping."""
    result: dict[str, str] = {}
    try:
        data = json.loads(text)
    except Exception:
        return result
    if not isinstance(data, dict):
        return result

    def _visit(obj: dict) -> None:
        for k, v in obj.items():
            if isinstance(v, dict):
                _visit(v)
            elif isinstance(v, (str, int, float)) and not isinstance(v, bool):
                kn = str(k).strip().upper()
                sv = str(v).strip()
                if KEY_NAME_RE.match(kn) and sv:
                    result[kn] = sv

    _visit(data)
    return result


def _format_env_value(val: str) -> str:
    clean = str(val).replace("\r", "")
    escaped = clean.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def redact_secrets(text: str, values: dict[str, str]) -> str:
    """Replaces any known secret value found inside diagnostic strings with [REDACTED]."""
    out = str(text or "")
    for v in values.values():
        if v and len(v) >= 4 and v in out:
            out = out.replace(v, "[REDACTED]")
    return out


def collect_secrets(
    root_dir: pathlib.Path,
    environ: dict[str, str] | None = None,
    source_files: tuple[str, ...] = DEFAULT_SOURCE_FILES,
    allowed_keys: tuple[str, ...] = KNOWN_SECRET_KEYS,
) -> tuple[dict[str, str], dict[str, str]]:
    """
    Collects non-empty allowlisted secrets from process environment (highest priority)
    and optional local AI Studio env/json files.
    Returns (secrets_map, sources_map).
    """
    env_src = os.environ if environ is None else environ
    allowed = set(allowed_keys)
    found: dict[str, str] = {}
    sources: dict[str, str] = {}

    # 1. Process environment (highest priority)
    for key in allowed_keys:
        raw = env_src.get(key)
        if raw is not None and str(raw).strip() != "":
            found[key] = str(raw).strip()
            sources[key] = "env"

    # 2. Local env / JSON files inside root_dir
    base_resolved = root_dir.resolve()
    for rel in source_files:
        cand = (base_resolved / rel).resolve()
        if not (str(cand).startswith(str(base_resolved) + os.sep) or cand == base_resolved):
            continue
        if not cand.is_file():
            continue
        try:
            content = cand.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        parsed = parse_secrets_json_text(content) if cand.suffix.lower() == ".json" else parse_env_text(content)
        for key, val in parsed.items():
            if key in allowed and key not in found and val:
                found[key] = val
                sources[key] = rel

    # Normalize alias pairs without dropping the original key
    alias_pairs = (
        ("TELEGRAM_BOT_TOKEN", "BOT_TOKEN"),
        ("WEBHOOK_SECRET", "TELEGRAM_WEBHOOK_SECRET"),
        ("BUTLER_API_KEY", "ITCH_API_KEY"),
    )
    for primary, alias in alias_pairs:
        if primary not in found and alias in found:
            found[primary] = found[alias]
            sources[primary] = f"alias:{alias}"

    return found, sources


def ensure_self_owned_secrets(
    secrets_map: dict[str, str],
    sources_map: dict[str, str],
) -> list[str]:
    """
    Populates missing self-owned symmetric keys (webhook/vault) using CSPRNG tokens.
    Never overwrites existing values and never returns or logs secret contents.
    """
    generated: list[str] = []
    for key in SELF_OWNED_AUTO_KEYS:
        if key not in secrets_map or not str(secrets_map.get(key, "")).strip():
            secrets_map[key] = secrets.token_urlsafe(32)
            sources_map[key] = "auto-generated"
            generated.append(key)
    if "TELEGRAM_WEBHOOK_SECRET" not in secrets_map and "WEBHOOK_SECRET" in secrets_map:
        secrets_map["TELEGRAM_WEBHOOK_SECRET"] = secrets_map["WEBHOOK_SECRET"]
        sources_map["TELEGRAM_WEBHOOK_SECRET"] = "alias:WEBHOOK_SECRET"
    return generated


def ensure_gitignore_guards(root_dir: pathlib.Path) -> list[str]:
    """Ensures private secret filenames are listed in .gitignore. Returns newly added entries."""
    gi_path = root_dir / ".gitignore"
    existing_lines: list[str] = []
    if gi_path.is_file():
        existing_lines = gi_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    existing_set = {ln.strip() for ln in existing_lines if ln.strip()}
    missing = [item for item in GITIGNORE_REQUIRED if item not in existing_set]
    if missing:
        prefix = "\n" if (existing_lines and existing_lines[-1].strip() != "") else ""
        addition = prefix + "\n".join(missing) + "\n"
        with gi_path.open("a", encoding="utf-8") as fh:
            fh.write(addition)
    return missing


def write_private_env_file(dest_path: pathlib.Path, secrets_map: dict[str, str]) -> pathlib.Path:
    """Atomically writes secrets to dest_path and applies 0600 permissions on POSIX."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# PRIVATE FILE — DO NOT COMMIT OR PRINT",
        "# Generated by scripts/sync_studio_secrets.py",
    ]
    for key in sorted(secrets_map.keys()):
        if KEY_NAME_RE.match(key) and secrets_map[key]:
            lines.append(f"{key}={_format_env_value(secrets_map[key])}")
    payload = "\n".join(lines) + "\n"

    fd, tmp_name = tempfile.mkstemp(prefix=".studio_sec_", suffix=".tmp", dir=str(dest_path.parent))
    tmp_path = pathlib.Path(tmp_name)
    try:
        if os.name == "posix":
            try:
                os.chmod(tmp_path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_path, dest_path)
        if os.name == "posix":
            try:
                os.chmod(dest_path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise
    return dest_path


def detect_github_repo(root_dir: pathlib.Path, environ: dict[str, str] | None = None) -> str:
    """Detects owner/repo from GITHUB_REPOSITORY or `git remote get-url origin`."""
    env_src = os.environ if environ is None else environ
    env_repo = str(env_src.get("GITHUB_REPOSITORY", "") or "").strip()
    if REPO_SLUG_RE.match(env_repo):
        return env_repo
    git_bin = shutil.which("git")
    if not git_bin:
        return ""
    try:
        proc = subprocess.run(
            [git_bin, "remote", "get-url", "origin"],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return ""
        url = proc.stdout.strip()
        m = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$", url)
        if m and REPO_SLUG_RE.match(m.group(1)):
            return m.group(1)
    except Exception:
        return ""
    return ""


def push_secrets_to_github(
    secrets_map: dict[str, str],
    repo: str,
    dry_run: bool = False,
) -> dict[str, str]:
    """
    Uploads each secret to GitHub Actions Secrets via `gh secret set <NAME> --repo <REPO>`
    passing the value ONLY through stdin. Never prints secret values.
    Returns mapping of key -> status ('OK' | 'DRY_RUN' | 'SKIP_NO_GH' | 'SKIP_NO_REPO' | 'ERROR:...').
    """
    statuses: dict[str, str] = {}
    if not secrets_map:
        return statuses
    if not repo or not REPO_SLUG_RE.match(repo):
        return {k: "SKIP_NO_REPO" for k in secrets_map}
    gh_bin = shutil.which("gh")
    if not gh_bin:
        return {k: "SKIP_NO_GH" for k in secrets_map}

    for key in sorted(secrets_map.keys()):
        if not KEY_NAME_RE.match(key):
            statuses[key] = "SKIP_INVALID_NAME"
            continue
        if dry_run:
            statuses[key] = "DRY_RUN"
            continue
        try:
            proc = subprocess.run(
                [gh_bin, "secret", "set", key, "--repo", repo],
                input=secrets_map[key],
                text=True,
                capture_output=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0:
                statuses[key] = "OK"
            else:
                reason = redact_secrets((proc.stderr or proc.stdout or f"exit {proc.returncode}").strip(), secrets_map)
                statuses[key] = f"ERROR:{reason[:120]}"
        except Exception as exc:
            statuses[key] = f"ERROR:{redact_secrets(type(exc).__name__, secrets_map)}"
    return statuses


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely collect AI Studio secrets into .studio_secrets.private.env (0600) and sync to GitHub Secrets."
    )
    parser.add_argument("--root", default=".", help="Project root directory")
    parser.add_argument("--output", default=PRIVATE_ENV_FILENAME, help="Private env file name inside project root")
    parser.add_argument("--repo", default="", help="GitHub repository slug (owner/repo)")
    parser.add_argument("--no-push", action="store_true", help="Only write private env file; skip gh secret set")
    parser.add_argument("--init-missing", action="store_true", help="Auto-generate missing self-owned keys (webhook/vault) locally")
    parser.add_argument("--dry-run", action="store_true", help="Report detected secret names without writing or pushing")
    args = parser.parse_args(argv)

    root_dir = pathlib.Path(args.root).resolve()
    out_path = (root_dir / args.output).resolve()
    if not str(out_path).startswith(str(root_dir) + os.sep):
        print("[ERROR] Output path must stay inside project root.", file=sys.stderr)
        return 2

    if not args.dry_run:
        added_gi = ensure_gitignore_guards(root_dir)
        if added_gi:
            print(f"[OK]   .gitignore updated with: {', '.join(added_gi)}")

    source_files = DEFAULT_SOURCE_FILES + (PRIVATE_ENV_FILENAME,)
    secrets_map, sources_map = collect_secrets(root_dir, source_files=source_files)
    if args.init_missing:
        generated = ensure_self_owned_secrets(secrets_map, sources_map)
        if generated:
            print(f"[AUTO] Generated self-owned local keys: {', '.join(generated)}")

    print("=== DARKVAULT Secret Audit (values masked) ===")
    for key in KNOWN_SECRET_KEYS:
        if key in secrets_map:
            print(f"[OK]   {key} (source: {sources_map[key]})")
        else:
            fb = EXTERNAL_FALLBACK_MODE.get(key, "безопасный режим без токена")
            print(f"[FALLBACK] {key} (not set -> {fb})")

    if not args.dry_run:
        write_private_env_file(out_path, secrets_map)
        print(f"[OK]   Private file written: {out_path.name} ({len(secrets_map)} keys, mode 0600 on POSIX)")
    else:
        print(f"[DRY]  Would write {len(secrets_map)} keys to {out_path.name}")

    if args.no_push:
        print("[SKIP] GitHub Secrets push skipped (--no-push)")
        return 0

    repo = args.repo.strip() if args.repo else detect_github_repo(root_dir)
    if not repo:
        print("[SKIP] GitHub Secrets push skipped (GITHUB_REPOSITORY / git origin not set)")
        return 0

    gh_statuses = push_secrets_to_github(secrets_map, repo, dry_run=args.dry_run)
    if not gh_statuses:
        print("[SKIP] No secrets to push to GitHub")
        return 0

    print(f"=== GitHub Secrets Sync ({repo}) ===")
    had_error = False
    for key, st in gh_statuses.items():
        if st.startswith("ERROR:"):
            had_error = True
        print(f"[{st}] {key}")
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())

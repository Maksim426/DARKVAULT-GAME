#!/usr/bin/env python3
"""
scripts/validate_no_tears_no_bell.py
Automated data & code validator ensuring DARKVAULT has:
1) Zero references to "tears" (tear/tears/слёз/слез) in code identifiers, projectile logic,
   abilities, items, localizations, web codex, UI, and tests (excluding bytearray & tearDown).
2) Zero references to the removed enemy "Hollow Bell" (hollow_bell / hollow bell / колокол).
3) Consistent renamed projectile & relic keys across Python game code and web_codex_data.mjs.
"""
import os
import re
import sys
from pathlib import Path

SEARCH_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_DIRS = ["GAME", "workers", "tests"]
TARGET_FILES = [
    "web_codex_data.mjs",
    "web_codex.mjs",
    "web_mod_editor.mjs",
    "index.html",
    "README.md",
]

# Remove safe stdlib tokens containing the letter sequence "tear" before checking
SAFE_TOKEN_RE = re.compile(r"\b(?:bytearray|tearDown)\b")

FORBIDDEN_PATTERNS = [
    (re.compile(r"hollow[_\s-]*bell", re.IGNORECASE), "Hollow Bell enemy reference"),
    (re.compile(r"seraph[_\s-]*bell", re.IGNORECASE), "Deprecated Seraph's Bell key"),
    (re.compile(r"колокол\w*", re.IGNORECASE), "Russian bell root (колокол)"),
    (re.compile(r"слёз\w*", re.IGNORECASE), "Russian tear root (слёз)"),
    (re.compile(r"слез\w*", re.IGNORECASE), "Russian tear root (слез)"),
    (re.compile(r"(?<![a-zA-Z])tears?(?![a-zA-Z])", re.IGNORECASE), "English tear/tears token or identifier segment"),
    (re.compile(r"teardrop", re.IGNORECASE), "English teardrop reference"),
]

EXCLUDE_EXTENSIONS = {".pyc", ".png", ".jpg", ".jpeg", ".ico", ".wav", ".ogg", ".vault", ".db", ".lock"}
EXCLUDE_DIRS = {"__pycache__", ".git", "node_modules", "dist"}


def scan_file(filepath: str, root: str = SEARCH_ROOT) -> list[tuple[str, int, str]]:
    """Scan a single file and return a list of (rel_path, line_no, reason) violations."""
    issues: list[tuple[str, int, str]] = []
    rel_path = os.path.relpath(filepath, root)
    if os.path.basename(filepath) == "validate_no_tears_no_bell.py":
        return issues

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as exc:
        return [(rel_path, 0, f"Could not read file: {exc}")]

    for line_idx, raw_line in enumerate(lines, 1):
        sanitized = SAFE_TOKEN_RE.sub("", raw_line)
        for pattern, desc in FORBIDDEN_PATTERNS:
            if pattern.search(sanitized):
                issues.append((rel_path, line_idx, f"{desc}: {raw_line.strip()[:110]}"))
                break
    return issues


def validate_key_parity(root: str = SEARCH_ROOT) -> list[tuple[str, int, str]]:
    """Ensure renamed projectile and relic identifiers stay synchronized across modules."""
    issues: list[tuple[str, int, str]] = []
    base = Path(root)

    checks = [
        ("GAME/bullet.py", "class Projectile:", "Missing Projectile class in GAME/bullet.py"),
        ("GAME/room.py", "self.blocks_shots =", "Missing self.blocks_shots in GAME/room.py"),
        ("GAME/settings.py", '"shots": (246, 246, 246),', 'Missing PALETTE["shots"] in GAME/settings.py'),
        ("GAME/settings.py", '"obsidian_automaton"', "Missing obsidian_automaton replacement enemy in GAME/settings.py"),
        ("GAME/codex.py", '"obsidian_automaton":', "Missing obsidian_automaton entry in GAME/codex.py"),
    ]
    for rel, needle, msg in checks:
        p = base / rel
        if p.exists() and needle not in p.read_text(encoding="utf-8"):
            issues.append((rel, 0, msg))

    heroes_p = base / "GAME/heroes.py"
    if heroes_p.exists():
        heroes_src = heroes_p.read_text(encoding="utf-8")
        for key in ('"shot_speed":', '"shot_range":', '"color_shot":'):
            cnt = heroes_src.count(key)
            if cnt != 22:
                issues.append(("GAME/heroes.py", 0, f"Expected 22 occurrences of {key}, found {cnt}"))

    items_p = base / "GAME/items.py"
    codex_js_p = base / "web_codex_data.mjs"
    if items_p.exists() and codex_js_p.exists():
        items_src = items_p.read_text(encoding="utf-8")
        codex_js = codex_js_p.read_text(encoding="utf-8")
        for rid in ("monolith_spike", "blast_charge", "seraph_resonator"):
            if f'"id": "{rid}"' not in items_src:
                issues.append(("GAME/items.py", 0, f"Missing relic id {rid}"))
            if f'"id": "{rid}"' not in codex_js:
                issues.append(("web_codex_data.mjs", 0, f"Missing relic id {rid}"))

    return issues


def validate_repository(root: str = SEARCH_ROOT) -> list[tuple[str, int, str]]:
    """Run full repository validation and return all detected issues."""
    all_issues: list[tuple[str, int, str]] = []

    for td in TARGET_DIRS:
        full_dir = os.path.join(root, td)
        if not os.path.isdir(full_dir):
            continue
        for walk_root, dirs, files in os.walk(full_dir):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
            for fname in sorted(files):
                if os.path.splitext(fname)[1].lower() in EXCLUDE_EXTENSIONS:
                    continue
                all_issues.extend(scan_file(os.path.join(walk_root, fname), root=root))

    for tf in TARGET_FILES:
        full_file = os.path.join(root, tf)
        if os.path.isfile(full_file):
            all_issues.extend(scan_file(full_file, root=root))

    all_issues.extend(validate_key_parity(root=root))
    return all_issues


def assert_clean_repository(root: str = SEARCH_ROOT) -> None:
    """Raise ValueError if any forbidden tear/bell reference or key mismatch exists."""
    issues = validate_repository(root=root)
    if issues:
        preview = "\n".join(f"  {p}:{ln} -> {m}" for p, ln, m in issues[:20])
        raise ValueError(f"DARKVAULT validation failed with {len(issues)} issue(s):\n{preview}")


def main() -> int:
    print("=== DARKVAULT: Strict validation (no tears / no hollow_bell / key parity) ===")
    issues = validate_repository(SEARCH_ROOT)
    if issues:
        print(f"\n[FAIL] Found {len(issues)} issue(s):")
        for file_path, line_no, msg in issues[:40]:
            print(f"  {file_path}:{line_no} -> {msg}")
        if len(issues) > 40:
            print(f"  ... and {len(issues) - 40} more.")
        return 1
    print("\n[PASS] 0 references to tears/слёз/слез, 0 references to hollow_bell/колокол, key parity OK!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

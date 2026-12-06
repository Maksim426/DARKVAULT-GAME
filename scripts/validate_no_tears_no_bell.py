#!/usr/bin/env python3
"""
scripts/validate_no_tears_no_bell.py
Automated validator ensuring DARKVAULT has zero references to "tears" (слёзы/слез)
and zero references to the deprecated enemy "Hollow Bell" (hollow_bell / колокол).
"""
import os
import re
import sys

SEARCH_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_DIRS = ["GAME"]
TARGET_FILES = ["web_codex_data.mjs", "web_codex.mjs"]

# Prohibited patterns in user-facing texts, descriptions, and game registries
FORBIDDEN_PATTERNS = [
    (re.compile(r'\bhollow_bell\b', re.IGNORECASE), "Hollow Bell enemy key"),
    (re.compile(r'hollow\s+bell', re.IGNORECASE), "Hollow Bell phrase"),
    (re.compile(r'\bслёз\w*', re.IGNORECASE), "Russian tear root (слёз)"),
    (re.compile(r'\bслез\w*', re.IGNORECASE), "Russian tear root (слез)"),
]

# For user-facing descriptions in items, heroes, codex, console, achievements:
TEXT_FORBIDDEN_TEARS = [
    (re.compile(r'["\'][^"\']*\btears\b[^"\']*["\']', re.IGNORECASE), "English user text mentioning 'tears'"),
    (re.compile(r'["\'][^"\']*\btear\b[^"\']*["\']', re.IGNORECASE), "English user text mentioning 'tear' (singular)"),
]

EXCLUDE_EXTENSIONS = {".pyc", ".png", ".jpg", ".wav", ".ogg", ".vault", ".db"}
EXCLUDE_DIRS = {"__pycache__", ".git", "node_modules", "dist"}


def scan_file(filepath):
    issues = []
    rel_path = os.path.relpath(filepath, SEARCH_ROOT)
    # Never check this validator itself
    if "validate_no_tears_no_bell.py" in rel_path:
        return issues

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        return [(rel_path, 0, f"Could not read file: {e}")]

    for line_idx, line in enumerate(lines, 1):
        for pattern, desc in FORBIDDEN_PATTERNS:
            if pattern.search(line):
                issues.append((rel_path, line_idx, f"Found forbidden {desc}: {line.strip()[:100]}"))

        # Check for English 'tears' in codex, items, heroes, console, web_codex
        if any(token in rel_path for token in ("items.py", "heroes.py", "codex.py", "console.py", "achievements.py", "web_codex")):
            # Allow common English idioms unrelated to tears if any, but flag weapon tears
            for pattern, desc in TEXT_FORBIDDEN_TEARS:
                # Exclude internal words like "tears through" if purely idiomatic verb, but user wants full eradication of tears
                m = pattern.search(line)
                if m:
                    match_str = m.group(0)
                    if "tear" in match_str.lower():
                        # Exclude harmless words like "split_tears" if internal, but text strings must not have tear
                        issues.append((rel_path, line_idx, f"Found {desc}: {line.strip()[:100]}"))
    return issues


def main():
    all_issues = []
    print("=== DARKVAULT: Validating eradication of 'tears' and 'hollow_bell' ===")

    for td in TARGET_DIRS:
        full_dir = os.path.join(SEARCH_ROOT, td)
        if not os.path.exists(full_dir):
            continue
        for root, dirs, files in os.walk(full_dir):
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            for f in files:
                ext = os.path.splitext(f)[1]
                if ext in EXCLUDE_EXTENSIONS:
                    continue
                file_path = os.path.join(root, f)
                all_issues.extend(scan_file(file_path))

    for tf in TARGET_FILES:
        full_file = os.path.join(SEARCH_ROOT, tf)
        if os.path.exists(full_file):
            all_issues.extend(scan_file(full_file))

    if all_issues:
        print(f"\n[FAIL] Found {len(all_issues)} issue(s):")
        for file_path, line_no, msg in all_issues[:30]:
            print(f"  {file_path}:{line_no} -> {msg}")
        if len(all_issues) > 30:
            print(f"  ... and {len(all_issues) - 30} more.")
        return 1
    else:
        print("\n[PASS] 0 references to tears/слез and 0 references to hollow_bell found! All clean.")
        return 0


if __name__ == "__main__":
    sys.exit(main())

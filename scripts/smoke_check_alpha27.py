#!/usr/bin/env python3
"""Compact anti-regression smoke validator for DARKVAULT Alpha 2.7.

Validates:
- Bundle modules & assets (GAME/build_common.py preflight)
- JSON schemas (npc_dialogues.json, shared_seeds.json, mods_config.json)
- Python syntax & mod file syntax (GAME/*.py, GAME/mods/*.py, GAME/community_mods/*.py)
- Sound key parity (no undefined play_sound keys across GAME/*.py)
- Content contracts (22 heroes, 4 author modes, 5 endings, 21 NPC dialogues)
- Room transition & companion deduplication contract
- BuildShareCodec roundtrip/tamper check & GhostRunSystem test-run exclusion
- Workflow & buildozer.spec packaging sanity
"""

import ast
import glob
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT, "GAME")
TESTS_DIR = os.path.join(ROOT, "tests")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)


def _check_bundle_and_syntax() -> list[str]:
    errs: list[str] = []
    import build_common

    try:
        build_common.preflight_bundle_check()
    except Exception as exc:
        errs.append(f"preflight_bundle_check failed: {exc}")

    if "features_alpha27" not in build_common.GAME_MODULES:
        errs.append("features_alpha27 missing from GAME_MODULES")

    py_targets = (
        sorted(glob.glob(os.path.join(GAME_DIR, "*.py")))
        + sorted(glob.glob(os.path.join(GAME_DIR, "mods", "*.py")))
        + sorted(glob.glob(os.path.join(GAME_DIR, "community_mods", "*.py")))
    )
    for path in py_targets:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                ast.parse(fh.read(), path)
        except Exception as exc:
            errs.append(f"Syntax error in {os.path.relpath(path, ROOT)}: {exc}")
    return errs


def _check_json_schemas() -> list[str]:
    errs: list[str] = []
    dlg_path = os.path.join(GAME_DIR, "npc_dialogues.json")
    try:
        data = json.load(open(dlg_path, encoding="utf-8"))
        npcs = data.get("npcs")
        if not isinstance(npcs, dict) or len(npcs) < 21:
            errs.append(f"npc_dialogues.json expected >=21 npcs, got {len(npcs) if isinstance(npcs, dict) else type(npcs)}")
        else:
            for npc_id, spec in npcs.items():
                if not isinstance(spec, dict) or not spec.get("nodes"):
                    errs.append(f"npc_dialogues.json npc '{npc_id}' missing nodes")
    except Exception as exc:
        errs.append(f"Invalid npc_dialogues.json: {exc}")

    seeds_path = os.path.join(GAME_DIR, "shared_seeds.json")
    try:
        seeds = json.load(open(seeds_path, encoding="utf-8"))
        if not isinstance(seeds, list) or not seeds:
            errs.append("shared_seeds.json must be a non-empty list")
        else:
            for i, entry in enumerate(seeds):
                if not isinstance(entry, dict) or not str(entry.get("seed", "")).strip():
                    errs.append(f"shared_seeds.json[{i}] missing 'seed'")
    except Exception as exc:
        errs.append(f"Invalid shared_seeds.json: {exc}")

    mods_cfg_path = os.path.join(GAME_DIR, "mods_config.json")
    try:
        cfg = json.load(open(mods_cfg_path, encoding="utf-8"))
        if not isinstance(cfg, dict) or not isinstance(cfg.get("enabled"), dict):
            errs.append("mods_config.json must contain dict key 'enabled'")
    except Exception as exc:
        errs.append(f"Invalid mods_config.json: {exc}")

    return errs


def _check_sound_parity() -> list[str]:
    sound_src = open(os.path.join(GAME_DIR, "sound.py"), encoding="utf-8").read()
    defined = set(re.findall(r'self\.sounds\["([^"]+)"\]\s*=', sound_src))
    used: set[str] = set()
    for p in glob.glob(os.path.join(GAME_DIR, "*.py")):
        src = open(p, encoding="utf-8").read()
        for m in re.finditer(r'\bplay_sound\(\s*["\']([a-z0-9_]+)["\']', src):
            used.add(m.group(1))
    missing = sorted(used - defined)
    return [f"Undefined sound keys: {missing}"] if missing else []


def _check_game_contracts() -> list[str]:
    errs: list[str] = []
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    try:
        import pygame  # noqa: F401
    except ImportError:
        import test_overhaul
        test_overhaul._ensure_full_pygame_stub()

    from heroes import HERO_ROSTER
    from game_modes import ENDINGS_CATALOG
    from settings import GAME_MODES
    from features_alpha27 import BuildShareCodec, GhostRunSystem
    from companion_ai import NpcCompanion, sync_companions_to_room
    from types import SimpleNamespace

    if len(HERO_ROSTER) < 22:
        errs.append(f"Expected >=22 heroes, got {len(HERO_ROSTER)}")
    for req_mode in ("pact_run", "dark_trial", "symbiosis", "abyss_echo"):
        if req_mode not in GAME_MODES:
            errs.append(f"Author mode missing: {req_mode}")
    if len(ENDINGS_CATALOG) < 5:
        errs.append(f"Expected >=5 endings, got {len(ENDINGS_CATALOG)}")

    code = BuildShareCodec.encode("isaac", "pact_run", "SMOKE1", ["godhead"], ["ash_blade"], [])
    ok, decoded = BuildShareCodec.decode(code)
    if not ok or decoded.get("seed") != "SMOKE1":
        errs.append("BuildShareCodec roundtrip failed")
    bad_ok, _ = BuildShareCodec.decode(code[:-1] + ("0" if code[-1] != "0" else "1"))
    if bad_ok:
        errs.append("BuildShareCodec accepted tampered code")

    with tempfile.TemporaryDirectory() as tmp:
        gs = GhostRunSystem(tmp)
        gs.start_run("pact_run", "isaac")
        p = SimpleNamespace(x=100.0, y=100.0)
        gs.record_frame(p, dt=10.0, is_test_run=True)
        gs.record_frame(p, dt=10.0, is_test_run=True)
        if gs.finish_run(9999, 5, True, is_test_run=True) is not None:
            errs.append("GhostRunSystem saved a test run")

    # Companion room transition contract
    old_room = SimpleNamespace(obstacles=[], floor_hazards=[], combat_totems=[])
    new_room = SimpleNamespace(obstacles=[], floor_hazards=[], combat_totems=[])
    c1 = NpcCompanion("pale_wanderer", 999.0, 999.0)
    c1.room_ref = old_room
    c1.pending_target = object()
    player = SimpleNamespace(x=400.0, y=300.0, companions=[c1, c1], current_room=new_room)
    sync_companions_to_room(player, new_room)
    if len(player.companions) != 1:
        errs.append(f"Companion dedup failed: count={len(player.companions)}")
    if c1.room_ref is not new_room or c1.pending_target is not None:
        errs.append("Companion room transition failed to update room_ref/clear pending_target")

    # Guard against reversed args / bad kwargs on FloorHazard.update and CombatTotem.update
    main_src = open(os.path.join(GAME_DIR, "main.py"), encoding="utf-8").read()
    if "hz.update(alive_players" in main_src or "room=self.current_room" in re.findall(r"hz\.update\([^)]*\)", main_src).__repr__():
        errs.append("GAME/main.py has invalid hz.update(...) call signature")
    if "tt.update(live_units" in main_src:
        errs.append("GAME/main.py has reversed args in tt.update(...)")
    from combat_core import CombatTotem, FloorHazard
    hz = FloorHazard("mortar_zone", 400.0, 300.0, radius=48.0, ttl=24.0, active_delay=1.0)
    hz.update(2.0, [SimpleNamespace(x=400.0, y=300.0, radius=14.0, air_z=0.0, noclip=False, is_dead=lambda: False, take_damage=lambda *_: True)])
    tt = CombatTotem("shield_link", 420.0, 300.0)
    tt.update(1.0, [SimpleNamespace(x=430.0, y=300.0, alive=True, shield_linked_timer=0.0)])

    return errs


def _check_packaging_and_workflows() -> list[str]:
    errs: list[str] = []
    spec = open(os.path.join(ROOT, "buildozer.spec"), encoding="utf-8").read()
    for ext in ("py", "json", "png", "jpg", "ttf"):
        if ext not in spec:
            errs.append(f"buildozer.spec missing extension '{ext}'")
    if "version = 2.7.0" not in spec:
        errs.append("buildozer.spec version is not 2.7.0")

    wf = open(os.path.join(ROOT, ".github", "workflows", "build-installers.yml"), encoding="utf-8").read()
    for expected in ("DarkVault.exe", "DarkVault.apk", "DarkVault-x86_64.AppImage", "preflight_bundle_check", "verify_packaged_artifact"):
        if expected not in wf:
            errs.append(f"build-installers.yml missing '{expected}'")

    index_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    if index_html.count('id="btn-smart-download"') != 1:
        errs.append("index.html must contain exactly one primary #btn-smart-download CTA")
    return errs


def main() -> int:
    checks = [
        ("bundle_and_syntax", _check_bundle_and_syntax),
        ("json_schemas", _check_json_schemas),
        ("sound_parity", _check_sound_parity),
        ("game_contracts", _check_game_contracts),
        ("packaging_and_workflows", _check_packaging_and_workflows),
    ]
    all_errors: list[str] = []
    for name, fn in checks:
        errs = fn()
        if errs:
            print(f"[FAIL] {name}:")
            for e in errs:
                print(f"  - {e}")
            all_errors.extend(errs)
        else:
            print(f"[PASS] {name}")

    if all_errors:
        print(f"\nSmoke check FAILED ({len(all_errors)} issue(s)).")
        return 1
    print("\nSmoke check PASSED (DARKVAULT Alpha 2.7).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

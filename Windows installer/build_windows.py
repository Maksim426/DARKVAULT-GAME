import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(HERE)
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)

from build_common import (
    BUILD_WORK_DIR,
    DIST_ROOT,
    SPEC_DIR,
    build_game_binary,
    generate_icons,
    generate_windows_version_file,
    preflight_bundle_check,
    run_pyinstaller,
    verify_packaged_artifact,
)

WIN_DIST_DIR = os.path.join(DIST_ROOT, "windows")


def build_windows_setup(game_exe_path: str, icon_path: str) -> str:
    installer_entry = os.path.join(HERE, "installer_windows.py")
    sep = ";" if sys.platform == "win32" else ":"
    args = [
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "DarkVault_Setup",
        "--distpath",
        WIN_DIST_DIR,
        "--workpath",
        os.path.join(BUILD_WORK_DIR, "win_setup"),
        "--specpath",
        SPEC_DIR,
        "--add-data",
        f"{game_exe_path}{sep}.",
    ]
    if icon_path and os.path.exists(icon_path):
        args.extend(["--icon", icon_path, "--add-data", f"{icon_path}{sep}."])
    if sys.platform == "win32":
        setup_ver_file = os.path.join(SPEC_DIR, "darkvault_setup_version_info.txt")
        generate_windows_version_file(
            setup_ver_file,
            original_filename="DarkVault_Setup.exe",
            internal_name="DarkVault_Setup",
            file_description="DarkVault Alpha 2.4 — Windows Installer (WeaveNode Lab)",
        )
        args.extend(["--version-file", setup_ver_file])

    args.append(installer_entry)
    run_pyinstaller(args)

    out_setup = os.path.join(WIN_DIST_DIR, "DarkVault_Setup.exe")
    verify_packaged_artifact(out_setup, "exe", strict_magic=(sys.platform == "win32"))
    print(f"[+] Built & verified Windows installer: {out_setup}")
    return out_setup


def main():
    parser = argparse.ArgumentParser(description="Build DarkVault Windows .exe and DarkVault_Setup.exe")
    parser.add_argument("--icon-only", action="store_true", help="Only generate GAME/darkvault.ico")
    parser.add_argument("--exe-only", action="store_true", help="Build DarkVault.exe only (skip DarkVault_Setup.exe)")
    parser.add_argument("--clean", action="store_true", help="Remove temporary PyInstaller build folders after build")
    args = parser.parse_args()

    ico_path, _ = generate_icons(make_ico=True, make_png=True)
    if args.icon_only:
        return

    preflight_bundle_check()

    if sys.platform != "win32":
        print("[!] Warning: Windows .exe builds must run on Windows (PyInstaller does not cross-compile PE binaries from Linux).")

    game_exe = build_game_binary(WIN_DIST_DIR, "win_game", icon_path=ico_path, windowed=True)
    verify_packaged_artifact(game_exe, "exe", strict_magic=(sys.platform == "win32"))
    if not args.exe_only:
        build_windows_setup(game_exe, ico_path)

    if args.clean:
        for folder in (BUILD_WORK_DIR, SPEC_DIR):
            if os.path.exists(folder):
                shutil.rmtree(folder, ignore_errors=True)
        print("[+] Cleaned temporary build folders.")


if __name__ == "__main__":
    main()

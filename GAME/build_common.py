from __future__ import annotations

import io
import os
import struct
import subprocess
import sys
import tarfile
import zipfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
DIST_ROOT = os.path.join(ROOT_DIR, "dist")
BUILD_WORK_DIR = os.path.join(ROOT_DIR, ".pyinstaller_build")
SPEC_DIR = os.path.join(ROOT_DIR, ".pyinstaller_spec")
ICON_ICO_PATH = os.path.join(GAME_DIR, "darkvault.ico")
ICON_PNG_PATH = os.path.join(GAME_DIR, "darkvault.png")

APP_PUBLISHER = "WeaveNode Lab"
APP_PRODUCT_NAME = "DarkVault"
APP_VERSION_DISPLAY = "Alpha 2.7"
APP_VERSION_SEMVER = "2.7.0"
APP_VERSION_TAG = "2.7.0-alpha"
APP_VERSION_TUPLE = (2, 7, 0, 0)
APP_COPYRIGHT = "© 2026 WeaveNode Lab. All rights reserved."

GAME_MODULES = [
    "accounts",
    "achievements",
    "ai_mod_agent",
    "boss_profiles",
    "boss_visuals",
    "bosses",
    "bullet",
    "codex",
    "combat_core",
    "companion_ai",
    "console",
    "cutscene",
    "dungeon",
    "enemy",
    "enemy_visuals",
    "features_alpha27",
    "game_modes",
    "hero_showcase",
    "hero_visuals",
    "heroes",
    "i18n",
    "items",
    "lan_coop",
    "lighting",
    "mods",
    "npc_visuals",
    "oaths",
    "player",
    "portal_client",
    "quests",
    "relic_overhaul",
    "room",
    "saves",
    "settings",
    "social_systems",
    "sound",
    "touch_controls",
    "ui",
]

REQUIRED_BUNDLE_FILES = (
    "main.py",
    "settings.py",
    "i18n.py",
    "portal_client.py",
    "npc_dialogues.json",
    "shared_seeds.json",
)

REQUIRED_BUNDLE_DIRS = (
    "fonts",
    "community_mods",
    "mods",
)


def preflight_bundle_check(require_portal_client: bool = True) -> dict[str, list[str]]:
    missing: list[str] = []
    present: list[str] = []
    for mod in GAME_MODULES:
        if mod == "portal_client" and not require_portal_client:
            continue
        p = os.path.join(GAME_DIR, f"{mod}.py")
        if os.path.isfile(p):
            present.append(f"GAME/{mod}.py")
        else:
            missing.append(f"GAME/{mod}.py")
    for fn in REQUIRED_BUNDLE_FILES:
        if fn == "portal_client.py" and not require_portal_client:
            continue
        p = os.path.join(GAME_DIR, fn)
        if os.path.isfile(p):
            present.append(f"GAME/{fn}")
        else:
            missing.append(f"GAME/{fn}")
    for dn in REQUIRED_BUNDLE_DIRS:
        p = os.path.join(GAME_DIR, dn)
        if os.path.isdir(p) and os.listdir(p):
            present.append(f"GAME/{dn}/")
        else:
            missing.append(f"GAME/{dn}/")
    if missing:
        raise FileNotFoundError(
            "Preflight bundle check failed; missing required modules/assets: " + ", ".join(missing)
        )
    return {"present": present, "missing": missing}


def verify_packaged_artifact(
    path: str,
    kind: str,
    min_bytes: int | None = None,
    strict_magic: bool = True,
) -> dict[str, object]:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Release artifact not found ({kind}): {path}")
    size = int(os.path.getsize(path))
    default_min = 2_097_152 if strict_magic else 16
    threshold = default_min if min_bytes is None else int(min_bytes)
    if size < threshold:
        raise RuntimeError(
            f"Release artifact '{path}' ({kind}) is unexpectedly small: {size} bytes < {threshold} bytes"
        )

    info: dict[str, object] = {"path": path, "kind": kind, "size": size}
    with open(path, "rb") as fh:
        head = fh.read(min(4096, size))

    if kind == "exe":
        if strict_magic:
            if head[:2] != b"MZ" or len(head) < 64:
                raise RuntimeError(f"Invalid Windows PE binary (missing MZ header): {path}")
            pe_off = struct.unpack_from("<I", head, 0x3C)[0]
            with open(path, "rb") as fh:
                fh.seek(pe_off)
                pe_sig = fh.read(4)
            if pe_sig != b"PE\x00\x00":
                raise RuntimeError(f"Invalid Windows PE binary (missing PE\\0\\0 signature): {path}")
    elif kind == "elf":
        if strict_magic and head[:4] != b"\x7fELF":
            raise RuntimeError(f"Invalid Linux ELF binary (missing \\x7fELF header): {path}")
    elif kind == "appimage":
        if strict_magic and head[:4] != b"\x7fELF":
            raise RuntimeError(f"Invalid Linux AppImage binary (missing ELF runtime header): {path}")
    elif kind == "deb":
        if head[:8] != b"!<arch>\n":
            raise RuntimeError(f"Invalid Debian package (.deb ar header missing): {path}")
        import shutil

        dpkg_deb = shutil.which("dpkg-deb")
        if dpkg_deb:
            res_info = subprocess.run([dpkg_deb, "--info", path], capture_output=True, text=True)
            if res_info.returncode != 0:
                raise RuntimeError(f"dpkg-deb --info failed for {path}: {res_info.stderr}")
            res_cnt = subprocess.run([dpkg_deb, "--contents", path], capture_output=True, text=True)
            if res_cnt.returncode != 0:
                raise RuntimeError(f"dpkg-deb --contents failed for {path}: {res_cnt.stderr}")
            if "DarkVault" not in res_cnt.stdout:
                raise RuntimeError(f"Debian package missing DarkVault binary payload: {path}")
    elif kind == "tar_gz":
        try:
            with tarfile.open(path, "r:gz") as tar:
                names = tar.getnames()
        except Exception as exc:
            raise RuntimeError(f"Corrupt tar.gz archive ({path}): {exc}") from exc
        if not any(n.endswith("DarkVault") for n in names):
            raise RuntimeError(f"tar.gz archive missing DarkVault binary ({path}): {names[:10]}")
        info["entries"] = len(names)
    elif kind == "setup_sh":
        if not head.startswith(b"#!/usr/bin/env bash"):
            raise RuntimeError(f"Installer script missing bash shebang: {path}")
        marker = b"\n__ARCHIVE_BELOW__\n"
        with open(path, "rb") as fh:
            raw = fh.read()
        idx = raw.find(marker)
        if idx < 0:
            raise RuntimeError(f"Self-extracting installer missing __ARCHIVE_BELOW__ marker: {path}")
        payload = raw[idx + len(marker) :]
        try:
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tar:
                names = tar.getnames()
        except Exception as exc:
            raise RuntimeError(f"Corrupt gzip payload in {path}: {exc}") from exc
        if "DarkVault" not in names:
            raise RuntimeError(f"Self-extracting installer missing DarkVault binary payload: {path}")
        info["entries"] = len(names)
    elif kind == "apk":
        try:
            with zipfile.ZipFile(path, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise RuntimeError(f"Corrupt zip entry '{bad}' in APK: {path}")
                names = set(zf.namelist())
        except zipfile.BadZipFile as exc:
            raise RuntimeError(f"Invalid APK zip container ({path}): {exc}") from exc
        if "AndroidManifest.xml" not in names:
            raise RuntimeError(f"APK missing AndroidManifest.xml: {path}")
        if not any(n.endswith(".dex") for n in names):
            raise RuntimeError(f"APK missing compiled classes.dex: {path}")
        if not any(n.startswith("assets/") for n in names):
            raise RuntimeError(f"APK missing bundled assets/ directory: {path}")
        info["entries"] = len(names)
    else:
        raise ValueError(f"Unsupported artifact kind: {kind}")

    return info


def _render_emblem_image(size: int = 256):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), (10, 10, 10, 255))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [8, 8, size - 9, size - 9],
        radius=28,
        fill=(14, 14, 14, 255),
        outline=(230, 230, 230, 255),
        width=7,
    )
    draw.rounded_rectangle(
        [22, 22, size - 23, size - 23],
        radius=18,
        fill=(10, 10, 10, 255),
        outline=(95, 95, 95, 255),
        width=3,
    )

    draw.arc([52, 36, size - 52, 180], start=180, end=360, fill=(135, 135, 135, 255), width=5)

    cx = size // 2
    draw.ellipse([cx - 34, 62, cx + 34, 130], fill=(242, 242, 242, 255))
    draw.polygon(
        [
            (cx - 18, 118),
            (cx + 18, 118),
            (cx + 34, 206),
            (cx - 34, 206),
        ],
        fill=(242, 242, 242, 255),
    )

    draw.ellipse([cx - 14, 82, cx + 14, 110], fill=(14, 14, 14, 255))
    draw.polygon(
        [
            (cx - 6, 110),
            (cx + 6, 110),
            (cx + 12, 186),
            (cx - 12, 186),
        ],
        fill=(14, 14, 14, 255),
    )
    return img


def generate_icons(make_ico: bool = True, make_png: bool = True) -> tuple[str, str]:
    try:
        img = _render_emblem_image(256)
    except ImportError:
        print("[!] Pillow is not installed, skipping icon generation.")
        return "", ""

    ico_out = ""
    png_out = ""
    if make_ico:
        sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
        img.save(ICON_ICO_PATH, format="ICO", sizes=sizes)
        ico_out = ICON_ICO_PATH
        print(f"[+] Generated Windows icon: {ico_out}")

    if make_png:
        img.save(ICON_PNG_PATH, format="PNG")
        png_out = ICON_PNG_PATH
        print(f"[+] Generated Linux PNG icon: {png_out}")

    return ico_out, png_out


def generate_windows_version_file(
    output_path: str,
    original_filename: str = "DarkVault.exe",
    internal_name: str = "DarkVault",
    file_description: str = "DarkVault — Подземелье Тьмы (Alpha 2.7)",
) -> str:
    """Create a PyInstaller VSVersionInfo resource embedding WeaveNode Lab publisher metadata."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    v = APP_VERSION_TUPLE
    file_ver_str = ".".join(str(x) for x in v)
    esc = lambda s: str(s).replace("\\", "\\\\").replace("'", "\\'")
    content = (
        "# UTF-8\n"
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers={v},\n"
        f"    prodvers={v},\n"
        "    mask=0x3f,\n"
        "    flags=0x2,\n"
        "    OS=0x40004,\n"
        "    fileType=0x1,\n"
        "    subtype=0x0,\n"
        "    date=(0, 0)\n"
        "  ),\n"
        "  kids=[\n"
        "    StringFileInfo([\n"
        "      StringTable(\n"
        "        '040904B0',\n"
        "        [\n"
        f"          StringStruct('CompanyName', '{esc(APP_PUBLISHER)}'),\n"
        f"          StringStruct('FileDescription', '{esc(file_description)}'),\n"
        f"          StringStruct('FileVersion', '{esc(file_ver_str)}'),\n"
        f"          StringStruct('InternalName', '{esc(internal_name)}'),\n"
        f"          StringStruct('LegalCopyright', '{esc(APP_COPYRIGHT)}'),\n"
        f"          StringStruct('OriginalFilename', '{esc(original_filename)}'),\n"
        f"          StringStruct('ProductName', '{esc(APP_PRODUCT_NAME)}'),\n"
        f"          StringStruct('ProductVersion', '{esc(APP_VERSION_TAG)}'),\n"
        f"          StringStruct('Publisher', '{esc(APP_PUBLISHER)}'),\n"
        "        ]\n"
        "      )\n"
        "    ]),\n"
        "    VarFileInfo([VarStruct('Translation', [1033, 1200])])\n"
        "  ]\n"
        ")\n"
    )
    with open(output_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    print(f"[+] Generated Windows version info ({APP_PUBLISHER} {APP_VERSION_DISPLAY}): {output_path}")
    return output_path


def run_pyinstaller(args: list[str]):
    cmd = [sys.executable, "-m", "PyInstaller"] + args
    print("[>] Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def build_game_binary(dist_dir: str, work_tag: str, icon_path: str = "", windowed: bool = True) -> str:
    preflight_bundle_check()
    os.makedirs(dist_dir, exist_ok=True)
    os.makedirs(BUILD_WORK_DIR, exist_ok=True)
    os.makedirs(SPEC_DIR, exist_ok=True)

    entry = os.path.join(GAME_DIR, "main.py")
    args = [
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        "DarkVault",
        "--distpath",
        dist_dir,
        "--workpath",
        os.path.join(BUILD_WORK_DIR, work_tag),
        "--specpath",
        SPEC_DIR,
        "--paths",
        GAME_DIR,
        "--hidden-import",
        "PIL",
        "--hidden-import",
        "PIL.Image",
        "--hidden-import",
        "PIL.ImageFilter",
        "--hidden-import",
        "pygame",
        "--hidden-import",
        "urllib.request",
        "--hidden-import",
        "urllib.error",
        "--hidden-import",
        "ssl",
        "--collect-data",
        "pygame",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        "--exclude-module",
        "pydoc",
        "--exclude-module",
        "doctest",
        "--exclude-module",
        "xmlrpc",
    ]
    if windowed:
        args.append("--windowed")
    for mod in GAME_MODULES:
        args.extend(["--hidden-import", mod])
    if icon_path and os.path.exists(icon_path):
        args.extend(["--icon", icon_path])
    if sys.platform == "win32":
        ver_file = os.path.join(SPEC_DIR, "darkvault_version_info.txt")
        generate_windows_version_file(ver_file)
        args.extend(["--version-file", ver_file])
    sep = ";" if sys.platform == "win32" else ":"
    if os.path.exists(ICON_PNG_PATH):
        args.extend(["--add-data", f"{ICON_PNG_PATH}{sep}."])
    preview_jpg = os.path.join(ROOT_DIR, "preview.jpg")
    if os.path.exists(preview_jpg):
        args.extend(["--add-data", f"{preview_jpg}{sep}."])
    shared_seeds = os.path.join(GAME_DIR, "shared_seeds.json")
    if os.path.exists(shared_seeds):
        args.extend(["--add-data", f"{shared_seeds}{sep}."])
    npc_dialogues_json = os.path.join(GAME_DIR, "npc_dialogues.json")
    if os.path.exists(npc_dialogues_json):
        args.extend(["--add-data", f"{npc_dialogues_json}{sep}."])
    mods_cfg_json = os.path.join(GAME_DIR, "mods_config.json")
    if os.path.exists(mods_cfg_json):
        args.extend(["--add-data", f"{mods_cfg_json}{sep}."])
    community_mods = os.path.join(GAME_DIR, "community_mods")
    if os.path.isdir(community_mods):
        args.extend(["--add-data", f"{community_mods}{sep}community_mods"])
    mods_dir = os.path.join(GAME_DIR, "mods")
    if os.path.isdir(mods_dir):
        args.extend(["--add-data", f"{mods_dir}{sep}mods"])
    fonts_dir = os.path.join(GAME_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        args.extend(["--add-data", f"{fonts_dir}{sep}fonts"])
    audio_dir = os.path.join(GAME_DIR, "audio")
    if os.path.isdir(audio_dir):
        args.extend(["--add-data", f"{audio_dir}{sep}audio"])
    # Include readable .py source files for the in-game Mod & Source Browser
    for fname in sorted(os.listdir(GAME_DIR)):
        if fname.endswith(".py") and not fname.startswith("build_"):
            src_py = os.path.join(GAME_DIR, fname)
            if os.path.isfile(src_py):
                args.extend(["--add-data", f"{src_py}{sep}."])

    args.append(entry)
    run_pyinstaller(args)

    ext = ".exe" if sys.platform == "win32" else ""
    out_bin = os.path.join(dist_dir, f"DarkVault{ext}")
    verify_packaged_artifact(out_bin, "exe" if sys.platform == "win32" else "elf", strict_magic=True)
    print(f"[+] Built & verified standalone game: {out_bin}")
    return out_bin

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile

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
    preflight_bundle_check,
    verify_packaged_artifact,
)

LINUX_DIST_DIR = os.path.join(DIST_ROOT, "linux")
PACKAGE_VERSION = "2.7.0~alpha"

INSTALLER_HEADER = r"""#!/usr/bin/env bash
set -euo pipefail

APP_NAME="DarkVault"
APP_TITLE="Подземелье Тьмы · DarkVault"
DEFAULT_DIR="${HOME}/.local/share/DarkVault"
BIN_LINK="${HOME}/.local/bin/darkvault"
APPLICATIONS_DIR="${HOME}/.local/share/applications"
DESKTOP_ENTRY="${APPLICATIONS_DIR}/darkvault.desktop"
HICOLOR_DIR="${HOME}/.local/share/icons/hicolor"
ICON_TARGET="${HICOLOR_DIR}/256x256/apps/darkvault.png"
PIXMAP_TARGET="${HOME}/.local/share/pixmaps/darkvault.png"

INSTALL_DIR="$DEFAULT_DIR"
CREATE_DESKTOP=1
AUTO_YES=0
LAUNCH_AFTER=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dir)
      INSTALL_DIR="$2"
      shift 2
      ;;
    --yes|-y)
      AUTO_YES=1
      shift
      ;;
    --no-desktop)
      CREATE_DESKTOP=0
      shift
      ;;
    --launch)
      LAUNCH_AFTER=1
      shift
      ;;
    --help|-h)
      echo "Usage: $0 [--dir PATH] [--yes] [--no-desktop] [--launch]"
      exit 0
      ;;
    *)
      shift
      ;;
  esac
done

HAS_GUI=0
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v zenity >/dev/null 2>&1 && [ "$AUTO_YES" -eq 0 ]; then
  HAS_GUI=1
fi

if [ "$HAS_GUI" -eq 1 ]; then
  zenity --question \
    --title="$APP_TITLE — Установщик Linux" \
    --width=460 \
    --text="Установить игру «$APP_TITLE» на компьютер?\n\nБудет добавлен ярлык с иконкой в меню приложений.\n\nПапка по умолчанию:\n$DEFAULT_DIR" \
    --ok-label="Выбрать папку / Далее" \
    --cancel-label="Отмена" || exit 0

  CHOSEN_DIR="$(zenity --file-selection --directory --title="Выберите папку установки DarkVault" --filename="$DEFAULT_DIR/" || true)"
  if [ -n "$CHOSEN_DIR" ]; then
    case "$(basename "$CHOSEN_DIR")" in
      DarkVault|darkvault) INSTALL_DIR="$CHOSEN_DIR" ;;
      *) INSTALL_DIR="${CHOSEN_DIR}/DarkVault" ;;
    esac
  fi

  if ! zenity --question \
    --title="$APP_TITLE" \
    --width=420 \
    --text="Создать ярлык на Рабочем столе (помимо меню приложений)?" \
    --ok-label="Да" --cancel-label="Нет"; then
    CREATE_DESKTOP=0
  fi
elif [ "$AUTO_YES" -eq 0 ]; then
  echo "================================================================"
  echo "  $APP_TITLE — Установщик Linux"
  echo "================================================================"
  read -r -p "Папка установки [$DEFAULT_DIR]: " USER_DIR || true
  if [ -n "${USER_DIR:-}" ]; then
    INSTALL_DIR="$USER_DIR"
  fi
  read -r -p "Создать ярлык на Рабочем столе? [Y/n]: " DESK_ANS || true
  case "${DESK_ANS:-Y}" in
    n|N|н|Н) CREATE_DESKTOP=0 ;;
  esac
fi

ARCHIVE_LINE="$(awk '/^__ARCHIVE_BELOW__$/{print NR + 1; exit 0;}' "$0")"
TMP_EXTRACT="$(mktemp -d)"
trap 'rm -rf "$TMP_EXTRACT"' EXIT

tail -n +"$ARCHIVE_LINE" "$0" | tar -xz -C "$TMP_EXTRACT"

mkdir -p "$INSTALL_DIR" "${HOME}/.local/bin" "$APPLICATIONS_DIR" "$(dirname "$ICON_TARGET")" "$(dirname "$PIXMAP_TARGET")"

cp -f "$TMP_EXTRACT/DarkVault" "$INSTALL_DIR/DarkVault"
chmod +x "$INSTALL_DIR/DarkVault"

if [ -f "$TMP_EXTRACT/darkvault.png" ]; then
  cp -f "$TMP_EXTRACT/darkvault.png" "$ICON_TARGET"
  cp -f "$TMP_EXTRACT/darkvault.png" "$PIXMAP_TARGET"
  cp -f "$TMP_EXTRACT/darkvault.png" "$INSTALL_DIR/darkvault.png"
fi

if [ ! -f "${HICOLOR_DIR}/index.theme" ]; then
  cat > "${HICOLOR_DIR}/index.theme" <<'THEME_EOF'
[Icon Theme]
Name=Hicolor
Comment=Fallback icon theme
Directories=256x256/apps

[256x256/apps]
Size=256
Context=Applications
Type=Threshold
THEME_EOF
fi

ln -sf "$INSTALL_DIR/DarkVault" "$BIN_LINK"

ICON_VALUE="$ICON_TARGET"
if [ ! -f "$ICON_VALUE" ]; then
  ICON_VALUE="darkvault"
fi

cat > "$DESKTOP_ENTRY" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=DarkVault
Name[ru]=Подземелье Тьмы · DarkVault
GenericName=Roguelike Game
GenericName[ru]=Нуар-рогалик
Comment=Monochrome noir roguelike dungeon crawler
Comment[ru]=Процедурный монохромный нуар-рогалик
Exec="$INSTALL_DIR/DarkVault"
Path=$INSTALL_DIR
Icon=$ICON_VALUE
Terminal=false
Categories=Game;ActionGame;AdventureGame;
StartupNotify=true
StartupWMClass=DarkVault
EOF
chmod +x "$DESKTOP_ENTRY"

if [ "$CREATE_DESKTOP" -eq 1 ]; then
  if command -v xdg-user-dir >/dev/null 2>&1; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "${HOME}/Desktop")"
  else
    DESKTOP_DIR="${HOME}/Desktop"
  fi
  if [ -d "$DESKTOP_DIR" ]; then
    cp -f "$DESKTOP_ENTRY" "$DESKTOP_DIR/DarkVault.desktop"
    chmod +x "$DESKTOP_DIR/DarkVault.desktop"
    if command -v gio >/dev/null 2>&1; then
      gio set "$DESKTOP_DIR/DarkVault.desktop" metadata::trusted true >/dev/null 2>&1 || true
    fi
  fi
fi

cat > "$INSTALL_DIR/uninstall.sh" <<EOF
#!/usr/bin/env bash
set -e
rm -f "$BIN_LINK" "$DESKTOP_ENTRY" "$ICON_TARGET" "$PIXMAP_TARGET"
if command -v xdg-user-dir >/dev/null 2>&1; then
  DESKTOP_DIR="\$(xdg-user-dir DESKTOP 2>/dev/null || echo "\${HOME}/Desktop")"
else
  DESKTOP_DIR="\${HOME}/Desktop"
fi
rm -f "\$DESKTOP_DIR/DarkVault.desktop"
rm -rf "$INSTALL_DIR"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HICOLOR_DIR" >/dev/null 2>&1 || true
echo "DarkVault удалён."
EOF
chmod +x "$INSTALL_DIR/uninstall.sh"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HICOLOR_DIR" >/dev/null 2>&1 || true
command -v xdg-desktop-menu >/dev/null 2>&1 && xdg-desktop-menu forceupdate >/dev/null 2>&1 || true

if [ "$HAS_GUI" -eq 1 ]; then
  if zenity --question \
    --title="$APP_TITLE" \
    --width=460 \
    --text="Установка завершена!\n\nИконка добавлена в меню приложений.\nПапка: $INSTALL_DIR\nУдаление: $INSTALL_DIR/uninstall.sh\n\nЗапустить игру сейчас?" \
    --ok-label="Играть!" --cancel-label="Закрыть"; then
    nohup "$INSTALL_DIR/DarkVault" >/dev/null 2>&1 &
  fi
else
  echo ""
  echo "[+] Установка завершена! Игра добавлена в меню приложений."
  echo "    Папка игры  : $INSTALL_DIR"
  echo "    Запуск      : $INSTALL_DIR/DarkVault (или darkvault)"
  echo "    Удаление    : $INSTALL_DIR/uninstall.sh"
  if [ "$LAUNCH_AFTER" -eq 1 ]; then
    nohup "$INSTALL_DIR/DarkVault" >/dev/null 2>&1 &
  elif [ "$AUTO_YES" -eq 0 ]; then
    read -r -p "Запустить игру сейчас? [Y/n]: " RUN_NOW || true
    case "${RUN_NOW:-Y}" in
      n|N|н|Н) ;;
      *) nohup "$INSTALL_DIR/DarkVault" >/dev/null 2>&1 & ;;
    esac
  fi
fi

exit 0
__ARCHIVE_BELOW__
"""


def _make_executable(path: str):
    st = os.stat(path)
    os.chmod(path, st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def normalize_appimage_arch(machine: str | None = None) -> str:
    m = (machine or platform.machine() or "x86_64").strip().lower()
    mapping = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "x64": "x86_64",
        "arm64": "aarch64",
        "aarch64": "aarch64",
        "i386": "i686",
        "i686": "i686",
        "armv7l": "armhf",
    }
    return mapping.get(m, m or "x86_64")


def normalize_deb_arch(machine: str | None = None) -> str:
    if machine is None and shutil.which("dpkg"):
        try:
            out = subprocess.check_output(["dpkg", "--print-architecture"], text=True, stderr=subprocess.DEVNULL).strip()
            if out:
                return out
        except Exception:
            pass
    m = (machine or platform.machine() or "x86_64").strip().lower()
    mapping = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "x64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "i686": "i386",
        "i386": "i386",
        "armv7l": "armhf",
    }
    return mapping.get(m, "amd64")


def render_desktop_entry(exec_cmd: str = "DarkVault", icon_name: str = "darkvault", path_dir: str | None = None) -> str:
    lines = [
        "[Desktop Entry]",
        "Version=1.0",
        "Type=Application",
        "Name=DarkVault",
        "Name[ru]=Подземелье Тьмы · DarkVault",
        "GenericName=Roguelike Game",
        "GenericName[ru]=Нуар-рогалик",
        "Comment=Monochrome noir roguelike dungeon crawler",
        "Comment[ru]=Процедурный монохромный нуар-рогалик",
        f"Exec={exec_cmd}",
    ]
    if path_dir:
        lines.append(f"Path={path_dir}")
    lines.extend([
        f"Icon={icon_name}",
        "Terminal=false",
        "Categories=Game;ActionGame;AdventureGame;",
        "StartupNotify=true",
        "StartupWMClass=DarkVault",
        "X-Publisher=WeaveNode Lab",
        "X-AppImage-Version=2.7.0-alpha",
    ])
    return "\n".join(lines) + "\n"


def stage_appdir(game_bin_path: str, icon_png_path: str | None, appdir_path: str) -> str:
    if os.path.exists(appdir_path):
        shutil.rmtree(appdir_path)
    usr_bin = os.path.join(appdir_path, "usr", "bin")
    apps_dir = os.path.join(appdir_path, "usr", "share", "applications")
    icon_dir = os.path.join(appdir_path, "usr", "share", "icons", "hicolor", "256x256", "apps")
    pixmaps_dir = os.path.join(appdir_path, "usr", "share", "pixmaps")
    for d in (usr_bin, apps_dir, icon_dir, pixmaps_dir):
        os.makedirs(d, exist_ok=True)

    dst_bin = os.path.join(usr_bin, "DarkVault")
    shutil.copy2(game_bin_path, dst_bin)
    _make_executable(dst_bin)

    apprun_path = os.path.join(appdir_path, "AppRun")
    with open(apprun_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "#!/bin/sh\n"
            "set -eu\n"
            'SELF="$(readlink -f "$0" 2>/dev/null || printf \'%s\' "$0")"\n'
            'HERE="$(dirname "$SELF")"\n'
            "export DARKVAULT_APPIMAGE=1\n"
            'exec "${HERE}/usr/bin/DarkVault" "$@"\n'
        )
    _make_executable(apprun_path)

    desktop_txt = render_desktop_entry(exec_cmd="DarkVault", icon_name="darkvault")
    for d_path in (
        os.path.join(appdir_path, "darkvault.desktop"),
        os.path.join(apps_dir, "darkvault.desktop"),
    ):
        with open(d_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(desktop_txt)

    if icon_png_path and os.path.isfile(icon_png_path):
        for i_path in (
            os.path.join(appdir_path, "darkvault.png"),
            os.path.join(appdir_path, ".DirIcon"),
            os.path.join(icon_dir, "darkvault.png"),
            os.path.join(pixmaps_dir, "darkvault.png"),
        ):
            shutil.copy2(icon_png_path, i_path)

    return appdir_path


def find_appimagetool() -> str | None:
    env_tool = os.environ.get("APPIMAGETOOL", "").strip()
    if env_tool and os.path.isfile(env_tool):
        return env_tool
    arch = normalize_appimage_arch()
    for name in (
        "appimagetool",
        f"appimagetool-{arch}.AppImage",
        "appimagetool-x86_64.AppImage",
        "appimagetool-aarch64.AppImage",
    ):
        found = shutil.which(name)
        if found:
            return found
        local_cand = os.path.join(HERE, name)
        if os.path.isfile(local_cand):
            return local_cand
    return None


def build_linux_appimage(
    game_bin_path: str,
    icon_png_path: str | None,
    out_dir: str = LINUX_DIST_DIR,
    work_dir: str = BUILD_WORK_DIR,
    appimagetool_bin: str | None = None,
    require_tool: bool = False,
) -> str | None:
    arch = normalize_appimage_arch()
    appdir = os.path.join(work_dir, f"DarkVault-{arch}.AppDir")
    stage_appdir(game_bin_path, icon_png_path, appdir)

    tool = appimagetool_bin or find_appimagetool()
    if not tool:
        msg = (
            "[!] appimagetool not found in PATH or APPIMAGETOOL; skipping AppImage creation. "
            "Install appimagetool-x86_64.AppImage to build .AppImage."
        )
        if require_tool:
            raise FileNotFoundError(msg)
        print(msg)
        return None

    os.makedirs(out_dir, exist_ok=True)
    out_appimage = os.path.join(out_dir, f"DarkVault-{arch}.AppImage")
    if os.path.exists(out_appimage):
        os.remove(out_appimage)

    env = os.environ.copy()
    env["ARCH"] = arch
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    cmd = [tool, "--no-appstream", appdir, out_appimage]
    print("[>] Running AppImage build:", " ".join(cmd))
    subprocess.run(cmd, env=env, check=True)
    _make_executable(out_appimage)
    print(f"[+] Built Linux AppImage: {out_appimage}")
    return out_appimage


def stage_deb_root(
    game_bin_path: str,
    icon_png_path: str | None,
    deb_root: str,
    version: str = PACKAGE_VERSION,
    arch: str | None = None,
) -> str:
    if os.path.exists(deb_root):
        shutil.rmtree(deb_root)

    debian_dir = os.path.join(deb_root, "DEBIAN")
    opt_dir = os.path.join(deb_root, "opt", "darkvault")
    usr_bin = os.path.join(deb_root, "usr", "bin")
    apps_dir = os.path.join(deb_root, "usr", "share", "applications")
    icon_dir = os.path.join(deb_root, "usr", "share", "icons", "hicolor", "256x256", "apps")
    pixmaps_dir = os.path.join(deb_root, "usr", "share", "pixmaps")
    for d in (debian_dir, opt_dir, usr_bin, apps_dir, icon_dir, pixmaps_dir):
        os.makedirs(d, exist_ok=True)
    os.chmod(debian_dir, 0o755)

    dst_bin = os.path.join(opt_dir, "DarkVault")
    shutil.copy2(game_bin_path, dst_bin)
    _make_executable(dst_bin)

    launcher = os.path.join(usr_bin, "darkvault")
    with open(launcher, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('#!/bin/sh\nexec /opt/darkvault/DarkVault "$@"\n')
    _make_executable(launcher)

    desktop_path = os.path.join(apps_dir, "darkvault.desktop")
    with open(desktop_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_desktop_entry(exec_cmd="/usr/bin/darkvault", icon_name="darkvault"))
    os.chmod(desktop_path, 0o644)

    total_bytes = os.path.getsize(dst_bin) + os.path.getsize(launcher) + os.path.getsize(desktop_path)
    if icon_png_path and os.path.isfile(icon_png_path):
        for i_path in (
            os.path.join(opt_dir, "darkvault.png"),
            os.path.join(icon_dir, "darkvault.png"),
            os.path.join(pixmaps_dir, "darkvault.png"),
        ):
            shutil.copy2(icon_png_path, i_path)
            os.chmod(i_path, 0o644)
            total_bytes += os.path.getsize(i_path)

    installed_kb = max(1, (total_bytes + 1023) // 1024)
    deb_arch = normalize_deb_arch(arch)
    control_txt = (
        "Package: darkvault\n"
        f"Version: {version}\n"
        "Section: games\n"
        "Priority: optional\n"
        f"Architecture: {deb_arch}\n"
        f"Installed-Size: {installed_kb}\n"
        "Maintainer: WeaveNode Lab <noreply@weavenodelab.dev>\n"
        "Description: DarkVault Alpha 2.7 - monochrome noir roguelike dungeon crawler\n"
        " Procedural monochrome noir roguelike with dynamic 2D lighting,\n"
        " 22 heroes, 123 artifacts, 66 bosses, LAN co-op, and mod editor.\n"
    )
    control_path = os.path.join(debian_dir, "control")
    with open(control_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(control_txt)
    os.chmod(control_path, 0o644)
    return deb_root


def build_linux_deb(
    game_bin_path: str,
    icon_png_path: str | None,
    out_dir: str = LINUX_DIST_DIR,
    work_dir: str = BUILD_WORK_DIR,
    version: str = PACKAGE_VERSION,
    require_tool: bool = False,
) -> str | None:
    dpkg_deb = shutil.which("dpkg-deb")
    if not dpkg_deb:
        msg = "[!] dpkg-deb not found; skipping .deb package creation."
        if require_tool:
            raise FileNotFoundError(msg)
        print(msg)
        return None

    deb_root = os.path.join(work_dir, "deb_pkg")
    stage_deb_root(game_bin_path, icon_png_path, deb_root, version=version)

    os.makedirs(out_dir, exist_ok=True)
    out_deb = os.path.join(out_dir, "DarkVault.deb")
    if os.path.exists(out_deb):
        os.remove(out_deb)

    cmd = [dpkg_deb, "--build", "--root-owner-group", deb_root, out_deb]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        subprocess.run([dpkg_deb, "--build", deb_root, out_deb], check=True)
    print(f"[+] Built Linux .deb package: {out_deb}")
    return out_deb


def build_linux_tarball(
    game_bin_path: str,
    icon_png_path: str | None,
    out_dir: str = LINUX_DIST_DIR,
    work_dir: str = BUILD_WORK_DIR,
) -> str:
    stage_dir = os.path.join(work_dir, "tar_stage", "DarkVault")
    if os.path.exists(stage_dir):
        shutil.rmtree(stage_dir)
    os.makedirs(stage_dir, exist_ok=True)

    dst_bin = os.path.join(stage_dir, "DarkVault")
    shutil.copy2(game_bin_path, dst_bin)
    _make_executable(dst_bin)

    if icon_png_path and os.path.isfile(icon_png_path):
        shutil.copy2(icon_png_path, os.path.join(stage_dir, "darkvault.png"))

    desktop_path = os.path.join(stage_dir, "darkvault.desktop")
    with open(desktop_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_desktop_entry(exec_cmd="DarkVault", icon_name="darkvault"))

    helper_path = os.path.join(stage_dir, "install_desktop.sh")
    with open(helper_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'HERE="$(cd "$(dirname "$0")" && pwd)"\n'
            'INSTALL_DIR="${HOME}/.local/share/DarkVault"\n'
            'mkdir -p "$INSTALL_DIR" "${HOME}/.local/bin" "${HOME}/.local/share/applications" "${HOME}/.local/share/icons/hicolor/256x256/apps"\n'
            'cp -f "$HERE/DarkVault" "$INSTALL_DIR/DarkVault"\n'
            'chmod +x "$INSTALL_DIR/DarkVault"\n'
            'ln -sf "$INSTALL_DIR/DarkVault" "${HOME}/.local/bin/darkvault"\n'
            'if [ -f "$HERE/darkvault.png" ]; then\n'
            '  cp -f "$HERE/darkvault.png" "${HOME}/.local/share/icons/hicolor/256x256/apps/darkvault.png"\n'
            "fi\n"
            'cat > "${HOME}/.local/share/applications/darkvault.desktop" <<EOF\n'
            "[Desktop Entry]\n"
            "Version=1.0\n"
            "Type=Application\n"
            "Name=DarkVault\n"
            "Name[ru]=Подземелье Тьмы · DarkVault\n"
            "Exec=\"$INSTALL_DIR/DarkVault\"\n"
            "Path=$INSTALL_DIR\n"
            "Icon=darkvault\n"
            "Terminal=false\n"
            "Categories=Game;ActionGame;AdventureGame;\n"
            "StartupWMClass=DarkVault\n"
            "EOF\n"
            'echo "[+] DarkVault installed to $INSTALL_DIR"\n'
        )
    _make_executable(helper_path)

    readme_path = os.path.join(stage_dir, "README.txt")
    with open(readme_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "DarkVault (Linux Portable Archive)\n"
            "==================================\n\n"
            "Quick launch:\n"
            "  chmod +x DarkVault\n"
            "  ./DarkVault\n\n"
            "Optional desktop shortcut & menu icon install:\n"
            "  chmod +x install_desktop.sh\n"
            "  ./install_desktop.sh\n"
        )

    os.makedirs(out_dir, exist_ok=True)
    tar_path = os.path.join(out_dir, "DarkVault-Linux.tar.gz")
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(stage_dir, arcname="DarkVault")
    print(f"[+] Built Linux portable tarball: {tar_path}")
    return tar_path


def build_linux_self_extracting_installer(
    game_bin_path: str,
    icon_png_path: str | None,
    out_dir: str = LINUX_DIST_DIR,
    work_dir: str = BUILD_WORK_DIR,
) -> str:
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(work_dir, exist_ok=True)
    payload_tgz = os.path.join(work_dir, "linux_payload.tar.gz")

    with tarfile.open(payload_tgz, "w:gz") as tar:
        tar.add(game_bin_path, arcname="DarkVault")
        if icon_png_path and os.path.exists(icon_png_path):
            tar.add(icon_png_path, arcname="darkvault.png")

    installer_path = os.path.join(out_dir, "DarkVault_Setup.sh")
    with open(installer_path, "wb") as out_f:
        out_f.write(INSTALLER_HEADER.lstrip("\n").encode("utf-8"))
        with open(payload_tgz, "rb") as tar_f:
            shutil.copyfileobj(tar_f, out_f)

    _make_executable(installer_path)
    print(f"[+] Built Linux self-extracting installer: {installer_path}")
    return installer_path


def build_linux_packages(
    game_bin_path: str,
    icon_png_path: str | None,
    out_dir: str = LINUX_DIST_DIR,
    work_dir: str = BUILD_WORK_DIR,
    with_installer: bool = True,
    with_appimage: bool = True,
    with_deb: bool = True,
    with_tarball: bool = True,
    require_all: bool = False,
    verify: bool = True,
) -> dict[str, str]:
    results = {"binary": game_bin_path}
    is_real_bin = os.path.isfile(game_bin_path) and os.path.getsize(game_bin_path) >= 1_048_576
    min_sz = 1_048_576 if is_real_bin else 16
    if with_installer:
        inst = build_linux_self_extracting_installer(
            game_bin_path, icon_png_path, out_dir=out_dir, work_dir=work_dir
        )
        if verify:
            verify_packaged_artifact(inst, "setup_sh", min_bytes=min_sz, strict_magic=is_real_bin)
        results["installer"] = inst
    if with_appimage:
        appimage = build_linux_appimage(
            game_bin_path,
            icon_png_path,
            out_dir=out_dir,
            work_dir=work_dir,
            require_tool=require_all,
        )
        if appimage:
            if verify:
                verify_packaged_artifact(appimage, "appimage", min_bytes=min_sz, strict_magic=is_real_bin)
            results["appimage"] = appimage
    if with_deb:
        deb = build_linux_deb(
            game_bin_path,
            icon_png_path,
            out_dir=out_dir,
            work_dir=work_dir,
            require_tool=require_all,
        )
        if deb:
            if verify:
                verify_packaged_artifact(deb, "deb", min_bytes=min_sz, strict_magic=is_real_bin)
            results["deb"] = deb
    if with_tarball:
        tarball = build_linux_tarball(
            game_bin_path, icon_png_path, out_dir=out_dir, work_dir=work_dir
        )
        if verify:
            verify_packaged_artifact(tarball, "tar_gz", min_bytes=min_sz, strict_magic=is_real_bin)
        results["tarball"] = tarball
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Build DarkVault Linux binary, AppImage, .deb, portable .tar.gz, and DarkVault_Setup.sh"
    )
    parser.add_argument("--icon-only", action="store_true", help="Only generate GAME/darkvault.png")
    parser.add_argument("--bin-only", action="store_true", help="Build DarkVault binary only (skip installers/packages)")
    parser.add_argument("--skip-installer", action="store_true", help="Skip DarkVault_Setup.sh")
    parser.add_argument("--skip-appimage", action="store_true", help="Skip .AppImage generation")
    parser.add_argument("--skip-deb", action="store_true", help="Skip .deb package generation")
    parser.add_argument("--skip-tar", action="store_true", help="Skip portable .tar.gz archive")
    parser.add_argument("--require-all", action="store_true", help="Fail if optional Linux packagers (appimagetool/dpkg-deb) are unavailable")
    parser.add_argument("--clean", action="store_true", help="Remove temporary PyInstaller/staging folders after build")
    args = parser.parse_args()

    _, png_path = generate_icons(make_ico=False, make_png=True)
    if args.icon_only:
        return

    preflight_bundle_check()

    if sys.platform.startswith("win"):
        print("[!] Warning: Linux ELF binaries must be built on Linux (or WSL/GitHub Actions).")

    game_bin = build_game_binary(LINUX_DIST_DIR, "linux_game", icon_path=png_path, windowed=True)
    verify_packaged_artifact(game_bin, "elf", strict_magic=True)
    if not args.bin_only:
        build_linux_packages(
            game_bin,
            png_path,
            out_dir=LINUX_DIST_DIR,
            work_dir=BUILD_WORK_DIR,
            with_installer=not args.skip_installer,
            with_appimage=not args.skip_appimage,
            with_deb=not args.skip_deb,
            with_tarball=not args.skip_tar,
            require_all=args.require_all,
            verify=True,
        )

    if args.clean:
        for folder in (BUILD_WORK_DIR, SPEC_DIR):
            if os.path.exists(folder):
                shutil.rmtree(folder, ignore_errors=True)
        print("[+] Cleaned temporary build folders.")


if __name__ == "__main__":
    main()

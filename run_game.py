#!/usr/bin/env python3
"""
DarkVault («Подземелье Тьмы») — Convenient Python Source Launcher
Automatically checks/installs dependencies (pygame, Pillow) and launches GAME/main.py.
"""

import os
import subprocess
import sys

def main():
    root = os.path.dirname(os.path.abspath(__file__))
    game_dir = os.path.join(root, "GAME")
    main_py = os.path.join(game_dir, "main.py")

    if not os.path.isfile(main_py):
        print(f"[!] Error: Could not find game entry point at {main_py}")
        sys.exit(1)

    print("[>] Checking Python dependencies (pygame, Pillow)...")
    missing = []
    try:
        import pygame
    except ImportError:
        missing.append("pygame>=2.5.0")

    try:
        import PIL
    except ImportError:
        missing.append("Pillow>=10.0.0")

    if missing:
        print(f"[+] Installing missing packages: {', '.join(missing)}")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install"] + missing, check=True)
        except Exception as exc:
            print(f"[!] Failed to install dependencies automatically: {exc}")
            print("[!] Please run: pip install -r GAME/requirements.txt")
            sys.exit(1)

    print("[+] Launching DarkVault Alpha 2.4...")
    os.chdir(game_dir)
    sys.path.insert(0, game_dir)
    os.execv(sys.executable, [sys.executable, "main.py"] + sys.argv[1:])

if __name__ == "__main__":
    main()

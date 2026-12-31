#!/usr/bin/env python3
"""Pre-seed the Ghosts Launcher settings.json with the synchronized game folders.

The launcher stores the install folder and executable per version in
%APPDATA%/Ghosts Launcher/settings.json inside the Wine prefix. Seeding it
lets the launcher find the Pre-CU, Test Center, CU and NGE files that
``sync-game.py`` placed in C:\\Ghosts without a manual scan.
"""

import argparse
import json
from pathlib import Path

VERSIONS = (
    # version id, install dir under C:\Ghosts, setting keys, executable
    ("precu", "PreCU", "precuInstallDir", "precuExecutable", "SWGEmu.exe"),
    ("precu-testcenter", "TestCenter", "precuTestCenterInstallDir", "precuTestCenterExecutable", "SWGEmu.exe"),
    ("cu", "CU", "cuInstallDir", "cuExecutable", "SwgClient_r.exe"),
    ("nge", "NGE", "ngeInstallDir", "ngeExecutable", "SwgClient_r.exe"),
)


def user_data_dirs(prefix: Path) -> list[Path]:
    users = prefix / "drive_c" / "users"
    result = []
    if users.is_dir():
        for user in sorted(users.iterdir()):
            if not user.is_dir() or user.name.lower() == "public":
                continue
            if (user / "AppData").is_dir() or (user / "AppData" / "Roaming").is_dir():
                result.append(user / "AppData" / "Roaming" / "Ghosts Launcher")
    if not result:
        # Prefix not initialized yet: use the current user's name.
        name = Path.home().name or "user"
        result.append(users / name / "AppData" / "Roaming" / "Ghosts Launcher")
    return result


def windows_path(prefix: Path, path: Path) -> str:
    relative = path.relative_to(prefix / "drive_c")
    return "C:\\" + "\\".join(relative.parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("prefix", type=Path)
    parser.add_argument("game_root", type=Path)
    args = parser.parse_args()

    for data_dir in user_data_dirs(args.prefix):
        data_dir.mkdir(parents=True, exist_ok=True)
        settings_path = data_dir / "settings.json"
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            settings = {}
        settings.setdefault("gameVersion", "precu")
        for _, folder, dir_key, exe_key, exe_name in VERSIONS:
            install_dir = args.game_root / folder
            if not install_dir.is_dir():
                continue
            win_dir = windows_path(args.prefix, install_dir)
            settings[dir_key] = win_dir
            settings[exe_key] = win_dir + "\\" + exe_name
        settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
        print(f"Seeded Ghosts Launcher settings: {settings_path}")


if __name__ == "__main__":
    main()

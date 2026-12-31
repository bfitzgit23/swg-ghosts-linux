#!/usr/bin/env python3
"""Synchronize SWG Ghosts game files for one or all launcher versions.

The Ghosts Launcher offers four versions (channels): Pre-CU, Pre-CU Test
Center, CU (Holocore) and NGE. Each version has its own install folder and
manifest. Existing local copies (for example in /mnt/games) are reused when
their MD5 matches, so only missing or changed files are downloaded.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_VERSIONS = {
    "precu": {
        "label": "Pre-CU",
        "dir": "PreCU",
        "manifest_url": "https://swg-ghosts.online/tre/required-files.json",
        "locations": ["/mnt/games/Ghosts"],
    },
    "tc": {
        "label": "Pre-CU Test Center",
        "dir": "TestCenter",
        "manifest_url": "https://swg-ghosts.online/tre/required-files.json",
        "locations": ["/mnt/games/Ghosts-TC"],
    },
    "cu": {
        "label": "CU (Holocore)",
        "dir": "CU",
        "manifest_url": "https://swg-ghosts.online/tre/cu/required-files.json",
        "locations": ["/mnt/games/Ghosts_CU/CU", "/mnt/games/Ghosts_CU"],
    },
    "nge": {
        "label": "NGE",
        "dir": "NGE",
        "manifest_url": "https://swg-ghosts.online/tre/nge/required-files.json",
        "locations": ["/mnt/games/nge.v1 x64", "/mnt/games/nge.v1"],
    },
}

# Environment variable with the manifest URL per version (see config/default.env).
MANIFEST_ENV = {
    "precu": "SWG_PRECU_MANIFEST_URL",
    "tc": "SWG_TC_MANIFEST_URL",
    "cu": "SWG_CU_MANIFEST_URL",
    "nge": "SWG_NGE_MANIFEST_URL",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument(
        "--version",
        default="all",
        choices=["all", *DEFAULT_VERSIONS],
        help="Game version to synchronize (default: all)",
    )
    parser.add_argument("--manifest-url", default="", help="Override the manifest URL (single version or tests)")
    parser.add_argument("--target-root", required=True, type=Path, help="Directory that contains PreCU, TestCenter, CU and NGE")
    parser.add_argument("--cache", required=True, type=Path)
    return parser.parse_args()


def manifest_url(version: str) -> str:
    return os.environ.get(MANIFEST_ENV[version]) or DEFAULT_VERSIONS[version]["manifest_url"]


def download(url: str, destination: Path, resume: bool = True) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f"{destination.name}.part")

    def run(resume_transfer: bool) -> None:
        command = [
            "curl",
            "--fail",
            "--location",
            "--retry",
            "5",
            "--retry-all-errors",
            "--connect-timeout",
            "20",
            "--output",
            str(temporary),
        ]
        if resume_transfer:
            command += ["--continue-at", "-"]
        subprocess.run(command + [url], check=True)

    try:
        run(resume)
    except subprocess.CalledProcessError:
        if not resume:
            raise
        # A stale or already complete .part file makes curl fail with a range
        # error on every later run: start over once, without resuming.
        temporary.unlink(missing_ok=True)
        try:
            run(False)
        except subprocess.CalledProcessError:
            temporary.unlink(missing_ok=True)
            raise
    temporary.replace(destination)


def megabytes(size: int) -> str:
    return f"{size / 1_000_000:.1f} MB"


def md5sum(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def candidate_roots(target: Path, target_root: Path, cache: Path) -> list[Path]:
    """Directories that may already hold a copy of a game file.

    Uses SWG_LOCATE_DIRS, the known /mnt/games installs of the Ghosts
    versions, the other version folders and the shared cache.
    """
    roots: list[Path] = []
    env = os.environ.get("SWG_LOCATE_DIRS", "")
    for part in env.split(os.pathsep):
        part = part.strip()
        if part:
            roots.append(Path(part).expanduser())
    home = Path.home()
    roots.extend(
        [
            home / "Games" / "swg-ghosts" / "drive_c" / "Ghosts",
            home / ".wine" / "drive_c" / "Ghosts",
        ]
    )
    for version in DEFAULT_VERSIONS.values():
        roots.append(target_root / version["dir"])
        for location in version["locations"]:
            roots.append(Path(location))
    roots.append(target)
    roots.append(cache / "files")

    seen: set[Path] = set()
    unique: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            resolved = root.resolve()
        except (OSError, RuntimeError):
            resolved = root
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(root)
    return unique


def locate_local_copy(name: str, expected_md5: str, roots: list[Path]) -> Path | None:
    """Return a path to an existing copy of *name* with matching md5, or None."""
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    for root in roots:
        candidate = root / relative
        try:
            if candidate.is_file() and md5sum(candidate) == expected_md5:
                return candidate
        except (OSError, ValueError):
            continue
    return None


def safe_destination(root: Path, name: str) -> Path:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise SystemExit(f"Unsafe manifest path: {name}")
    destination = root / relative
    if root.resolve() not in destination.resolve().parents:
        raise SystemExit(f"Unsafe manifest path: {name}")
    return destination


def load_manifest(version: str, url: str, cache_dir: Path) -> list[dict]:
    manifest_path = cache_dir / version / "required-files.json"
    try:
        download(url, manifest_path, resume=False)
    except subprocess.CalledProcessError:
        if not manifest_path.is_file():
            raise
        print(
            "Warning: could not refresh the manifest; using the cached copy.",
            file=sys.stderr,
        )

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = data["required"] if isinstance(data, dict) else data
        if not isinstance(entries, list):
            raise ValueError("manifest is not a list")
    except (KeyError, json.JSONDecodeError, ValueError) as error:
        raise SystemExit(f"Invalid SWG Ghosts manifest ({version}): {error}") from error
    return entries


def sync_version(version: str, target_root: Path, cache: Path, check_only: bool, override_url: str) -> bool:
    label = DEFAULT_VERSIONS[version]["label"]
    target = target_root / DEFAULT_VERSIONS[version]["dir"]
    url = override_url or manifest_url(version)
    entries = load_manifest(version, url, cache)

    args_target = (target_root / "PreCU") if version == "precu" else target
    target.mkdir(parents=True, exist_ok=True)
    total = sum(int(entry.get("size", 0)) for entry in entries)
    downloaded = 0
    roots = candidate_roots(args_target, target_root, cache) if not check_only else []

    for index, entry in enumerate(entries, 1):
        name = entry["name"]
        expected_md5 = entry["md5"].lower()
        file_url = entry.get("url", "")
        if not file_url:
            raise SystemExit(f"Manifest entry has no URL: {name}")
        if urlparse(file_url).scheme not in {"http", "https"}:
            raise SystemExit(f"Invalid download URL: {file_url}")

        destination = safe_destination(target, name)
        if destination.is_file() and md5sum(destination) == expected_md5:
            print(f"[{version} {index}/{len(entries)}] Already up to date: {name}")
            downloaded += int(entry.get("size", 0))
            continue

        if check_only:
            raise SystemExit(f"SWG Ghosts {version} is out of date: {name}")

        local_copy = locate_local_copy(name, expected_md5, roots)
        if local_copy is not None:
            print(f"[{version} {index}/{len(entries)}] Reusing local copy: {name} ({local_copy})")
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(local_copy, destination)
            except OSError:
                shutil.copyfile(local_copy, destination)
            if md5sum(destination) != expected_md5:
                destination.unlink(missing_ok=True)
                raise SystemExit(f"MD5 verification failed for {name}")
            downloaded += int(entry.get("size", 0))
            percent = round(100 * downloaded / total) if total else 100
            print(f"  verified – Total {percent} % ({megabytes(downloaded)} of {megabytes(total)})")
            continue

        print(f"[{version} {index}/{len(entries)}] Downloading: {name}")
        download(file_url, destination)
        actual_md5 = md5sum(destination)
        if actual_md5 != expected_md5:
            destination.unlink(missing_ok=True)
            raise SystemExit(
                f"MD5 verification failed for {name}: "
                f"expected {expected_md5}, got {actual_md5}"
            )
        downloaded += int(entry.get("size", 0))
        percent = round(100 * downloaded / total) if total else 100
        print(f"  verified – Total {percent} % ({megabytes(downloaded)} of {megabytes(total)})")

    files = "file" if len(entries) == 1 else "files"
    if check_only:
        print(f"SWG Ghosts {version} ({label}) fully verified: {len(entries)} {files}.")
    else:
        print(f"SWG Ghosts {version} ({label}) fully synchronized: {len(entries)} {files}.")
    return True


def main() -> None:
    args = parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    versions = list(DEFAULT_VERSIONS) if args.version == "all" else [args.version]
    failed = 0
    for version in versions:
        try:
            sync_version(version, args.target_root, args.cache, args.check_only, args.manifest_url)
        except (SystemExit, subprocess.CalledProcessError) as error:
            failed += 1
            print(str(error), file=sys.stderr)
            if args.version != "all":
                if isinstance(error, SystemExit) and error.code not in (None, 0):
                    raise
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(f"Download failed (exit code {error.returncode}).", file=sys.stderr)
        raise SystemExit(error.returncode) from error

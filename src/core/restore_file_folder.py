#!/usr/local/bin/sealed_src/.venv/bin/python
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from typing import Any  # noqa: E402
import argparse  # noqa: E402
import json  # noqa: E402

from src.core.defaults import FILE_FOLDERS_TO_BLOCK, PERMISSIONS_BACKUP_DIR  # noqa: E402
from src.core.flatpak_apps import restore_flatpak_directory  # noqa: E402
from src.core.utils import run_cmd, log  # noqa: E402


def _remove_immutability() -> None:
    try:
        data: Any = json.loads(FILE_FOLDERS_TO_BLOCK.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Apps-only sessions have ACL backups but no file/folder configuration.
        return
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Invalid JSON in {FILE_FOLDERS_TO_BLOCK}: {e}") from e

    if not isinstance(data, list):
        raise RuntimeError(f"Config must be a JSON list, got {type(data).__name__}")

    for i, entry in enumerate(data, start=1):
        try:
            raw_path = entry.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                raise RuntimeError(f"Entry #{i} missing/invalid 'path'")

            p = Path(raw_path).expanduser().resolve()
            if not p.is_absolute():
                raise RuntimeError(f"Entry #{i} path must be absolute: {p}")
            if not p.exists():
                raise RuntimeError(f"Entry #{i} path does not exist: {p}")

            run_cmd(["/usr/bin/chattr", "-R", "-i", str(p)], skip_check = True)

        except Exception as e:
            log(f"[WARN] Skipping entry #{i}: {e}")
            continue

def _restore_acl_backups() -> None:

    if not PERMISSIONS_BACKUP_DIR.is_dir():
        # No backup permission folder -> no permissions to restore
        return 
        # raise RuntimeError(f"Backup directory not found: {PERMISSIONS_BACKUP_DIR}")

    for bak in PERMISSIONS_BACKUP_DIR.iterdir():
        try:
            if not bak.exists():
                continue
            if not bak.is_file():
                continue
            if bak.stat().st_size == 0:
                continue

            if bak.match("flatpak-*.json"):
                restore_flatpak_directory(bak)
            elif not bak.match("flatpak-*.pending"):
                run_cmd(["/usr/bin/setfacl", f"--restore={bak}"])
                bak.unlink(missing_ok=True)

        except Exception as e:
            log(f"[WARN] Failed to restore ACL from {bak}: {e}")
            continue


def main() -> None:
    p = argparse.ArgumentParser(
        prog="sealed-unblock",
        description="Restore permissions and/or remove immutability for paths managed by Sealed",
    )

    p.add_argument(
        "--restore-immutability",
        action="store_true",
        help="Remove immutable flag (-i) recursively from all paths in FILE_FOLDERS_TO_BLOCK",
    )

    p.add_argument(
        "--restore-permissions",
        action="store_true",
        help="Restore ACLs from PERMISSIONS_BACKUP_DIR and delete backups if successful",
    )

    args = p.parse_args()

    if not args.restore_immutability and not args.restore_permissions:
        p.error("At least one of --restore-immutability or --restore-permissions must be specified")

    if args.restore_immutability:
        _remove_immutability()

    if args.restore_permissions:
        _restore_acl_backups()


if __name__ == "__main__":
    try:
        # First we restore immutability
        _remove_immutability()
    finally:
        # Then we restore permissions
        _restore_acl_backups()

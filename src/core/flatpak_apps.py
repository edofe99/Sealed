import json
import os
import pwd
import stat
from contextlib import contextmanager
from fcntl import flock, LOCK_EX
from pathlib import Path

from src.core.defaults import PERMISSIONS_BACKUP_DIR
from src.core.utils import get_current_user, log, run_cmd


def flatpak_installations(home: Path) -> list[Path]:
    """Include the desktop user's installation and any system installations on other disks."""
    roots = [home.resolve() / ".local/share/flatpak"]
    if os.access("/usr/bin/flatpak", os.X_OK):
        result = run_cmd(["/usr/bin/flatpak", "--installations"], print_log=False)
        roots.extend(Path(line) for line in result.stdout.splitlines() if line)
    return roots


def flatpak_folders(app_id: str, installations: list[Path]) -> list[Path]:
    # Desktop files can come from the user's home. Accept a single app ID here,
    # never a path that could point Sealed outside this installation's app directory.
    if not app_id or Path(app_id).name != app_id or app_id.startswith((".", "-")):
        return []
    folders = [root / "app" / app_id for root in installations]
    return [folder for folder in folders if folder.is_dir() and folder == folder.resolve()]


@contextmanager
def _open_app_directory(folder: Path):
    # A user can move files in their own Flatpak installation. Hold the directory
    # open so a replacement or symlink cannot redirect a root permission change.
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if Path(f"/proc/self/fd/{fd}").readlink() != folder:
            raise RuntimeError(f"Refusing redirected Flatpak directory: {folder}")
        flock(fd, LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def _restrict_directory(folder: Path) -> None:
    with _open_app_directory(folder) as fd:
        info = os.fstat(fd)
        PERMISSIONS_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        backup = PERMISSIONS_BACKUP_DIR / f"flatpak-{info.st_dev}-{info.st_ino}.json"
        if not backup.exists():
            # Save the original permissions only once, even if the app is blocked again.
            original = {
                "path": str(folder), "owner": info.st_uid, "mode": stat.S_IMODE(info.st_mode),
                "device": info.st_dev, "inode": info.st_ino,
            }
            # Finish writing the backup before the restore job can see it.
            pending = backup.with_suffix(".pending")
            pending.write_text(json.dumps(original), encoding="utf-8")
            pending.replace(backup)

        # Restrict traversal of this single directory. Nothing inside the game,
        # its shared runtime or /usr/bin/flatpak needs to change.
        log(f"Restricting Flatpak app directory: {folder}")
        os.fchown(fd, 0, -1)
        os.fchmod(fd, 0o700)


def block_flatpak(app_id: str) -> None:
    user = get_current_user()
    account = pwd.getpwnam(user)
    folders = flatpak_folders(app_id, flatpak_installations(Path(account.pw_dir)))
    if not folders:
        raise RuntimeError(f"No installed Flatpak directory found for {app_id}")
    # The same app can be installed both for the user and system-wide.
    for folder in folders:
        _restrict_directory(folder)

    # Close all instances by app ID in the desktop user's session. An already
    # closed app is fine; report an error if the kill failed and it is still running.
    flatpak = ["runuser", "-u", user, "--", "env",
               f"XDG_RUNTIME_DIR=/run/user/{account.pw_uid}", "/usr/bin/flatpak"]
    result = run_cmd([*flatpak, "kill", app_id], skip_check=True)
    if result.returncode and app_id in run_cmd([*flatpak, "ps", "--columns=application"]).stdout.split():
        raise RuntimeError(f"Could not close {app_id}: {result.stderr.strip()}")


def restore_flatpak_directory(backup: Path) -> None:
    original = json.loads(backup.read_text(encoding="utf-8"))
    folder = Path(original["path"])
    with _open_app_directory(folder) as fd:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != (original["device"], original["inode"]):
            raise RuntimeError(f"The original Flatpak directory has been replaced: {folder}")
        # Restore the owner before the mode since chown can clear the set-group-ID bit.
        os.fchown(fd, original["owner"], -1)
        os.fchmod(fd, original["mode"])
        backup.unlink(missing_ok=True)
        log(f"Restored Flatpak directory permissions: {folder}")

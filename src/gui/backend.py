"""UI boundary for Sealed's existing blocking engine.

Reading session state is deliberately side-effect free. System operations only
run from explicit user actions.
"""
import json
import pwd
from datetime import datetime
from pathlib import Path

from src.core.defaults import APPS_TO_BLOCK, BLOCK_FILE, FILE_FOLDERS_TO_BLOCK, SETTINGS_FILE
from src.core.utils import get_current_user, load_json

DEFAULT_SETTINGS = {
    "leechblock_policy": True,
    "block_duration": 60,
    "block_time_mode": "minutes",
    "lock_access": False,
    "lock_access_in_minutes": 30,
    "lock_access_mode": "standard",
    "logout_when_lock_access_starts": True,
}


class Backend:
    def load_settings(self) -> dict:
        try:
            loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = {}
        settings = DEFAULT_SETTINGS | (loaded if isinstance(loaded, dict) else {})
        for key in ("block_duration", "lock_access_in_minutes"):
            try:
                settings[key] = min(1440, max(1, int(settings[key])))
            except (TypeError, ValueError, OverflowError):
                settings[key] = DEFAULT_SETTINGS[key]
        return settings

    def save_settings(self, settings: dict) -> None:
        SETTINGS_FILE.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

    def session_end(self) -> datetime | None:
        try:
            end = datetime.strptime(BLOCK_FILE.read_text().strip(), "%Y-%m-%d %H:%M")
        except (FileNotFoundError, ValueError):
            return None
        return end if end > datetime.now() else None

    def applications(self) -> list[dict]:
        return [entry for entry in load_json(APPS_TO_BLOCK) if isinstance(entry, dict)]

    def files(self) -> list[dict]:
        return [entry for entry in load_json(FILE_FOLDERS_TO_BLOCK) if isinstance(entry, dict)]

    def schedules(self) -> list[dict]:
        from src.core.lock_access import get_lock_access_schedules
        return get_lock_access_schedules() if self.session_end() else []

    def home(self) -> str:
        try:
            return pwd.getpwnam(get_current_user()).pw_dir
        except (KeyError, RuntimeError):
            return str(Path.home())

    def add_application(self, path: str, name: str = "", icon: str = "") -> None:
        from src.core.block_apps import add_app
        add_app(path, name or None, icon or None)

    def set_application_block(self, path: str, blocked: bool) -> None:
        if self.session_end():
            if not blocked:
                raise RuntimeError("Apps cannot be unblocked during a session.")
            entry = next((entry for entry in self.applications() if entry.get("path") == path), {})
            self.add_application(path, entry.get("name", ""), entry.get("icon", ""))
            return
        data = self.applications()
        for entry in data:
            if entry.get("path") == path:
                entry["block"] = blocked
        self._write(APPS_TO_BLOCK, data)

    def remove_application(self, path: str) -> None:
        self._require_idle()
        from src.core.block_apps import remove_app
        remove_app(path)

    def add_file(self, path: str) -> None:
        from src.core.block_file_folder import add_file_folder
        add_file_folder(Path(path))

    def remove_file(self, path: str) -> None:
        self._require_idle()
        self._write(FILE_FOLDERS_TO_BLOCK, [entry for entry in self.files() if entry.get("path") != path])

    def edit_file(self, old_path: str, new_path: str) -> None:
        self._require_idle()
        resolved = Path(new_path).expanduser().resolve()
        if not resolved.exists():
            raise RuntimeError(f"Path does not exist: {resolved}")
        data = self.files()
        if str(resolved) != old_path and any(entry.get("path") == str(resolved) for entry in data):
            raise RuntimeError("This path is already in the list.")
        for entry in data:
            if entry.get("path") == old_path:
                entry["path"] = str(resolved)
        self._write(FILE_FOLDERS_TO_BLOCK, data)

    def start_session(self, minutes: int, policy: bool, ranges: list[tuple[int, int]], logout: bool) -> None:
        self._require_idle()
        from src.core.block_root import system_block
        from src.core.lock_access import clear_lock_access_schedules
        clear_lock_access_schedules()
        system_block(minutes=minutes, leechblock_blocker=policy, lock_access_minutes=None)
        self.schedule_access(ranges, logout)

    def schedule_access(self, ranges: list[tuple[int, int]], logout: bool) -> None:
        from src.core.lock_access import lock_access
        for start, end in ranges:
            lock_access(start, end, logout_when_lock_starts=logout)

    def uninstall(self) -> None:
        self._require_idle()
        from src.core.utils import uninstall
        try:
            uninstall()
        except RuntimeError as error:
            if str(error) != "Sealed has been uninstalled.":
                raise

    def _require_idle(self) -> None:
        if self.session_end():
            raise RuntimeError("This action is unavailable while a session is active.")

    @staticmethod
    def _write(path: Path, data: list) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

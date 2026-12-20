from pathlib import Path
from typing import NamedTuple, Sequence, Union, Tuple

SEALED_DIR = Path("/usr/local/bin/sealed_src")
SEALED_BIN = Path("/usr/local/bin/sealed")
ICON_PATH = SEALED_DIR / "assets" / "sealed.png"
RESTORE_SCRIPT = SEALED_DIR / 'src/core/restore_file_folder.py'
# SEALED_BIN = SEALED_DIR / "sealed"
BLOCK_FILE = SEALED_DIR / "block.txt"
FILE_FOLDERS_TO_BLOCK = SEALED_DIR / "file_folders.json"
APPS_TO_BLOCK = SEALED_DIR / "apps.json"
SETTINGS_FILE = SEALED_DIR / "settings.json"
LOG_FILE = SEALED_DIR / "log.txt"

PERMISSIONS_BACKUP_DIR = SEALED_DIR / 'permissions_backup'

# Leechblock
POLICIES_PATH = Path('/etc/firefox/policies/')
POLICIES_FILE = POLICIES_PATH / 'policies.json'

# Miminum amount of minutes before the block end that --lock-access must be set
MINIMUM_MINUTES_TO_LOCK = 1
LOCK_ACCESS_SCHEDULES_FILE = SEALED_DIR / "lock_access_schedules.json"

class PkexecAction(NamedTuple):
    action_id: str
    program: str


ExceptionType = Union[Path, Tuple[Path, str]]
DEFAULT_EXCEPTIONS: list[ExceptionType | PkexecAction] = [
    # Named GUI actions keep their installed polkit authentication prompts.
    PkexecAction("in.teejeetech.pkexec.timeshift-gtk", "/usr/bin/timeshift-gtk"),
    PkexecAction("com.sealed.gui", "/usr/local/bin/sealed-qt"),
    PkexecAction("com.sealed.gui.resolved", "/usr/local/bin/sealed_src/sealed-qt"),
    # Plain paths apply to sudo and pkexec. Argument patterns apply only to sudo.
    SEALED_BIN,
    Path('/usr/bin/atq'),
    # (Path('/usr/bin/dnf'),'remove *'),
    (Path('/usr/bin/pacman'),'-Rns *'),
    (Path('/usr/bin/pacman'),'-R -n -s --config /etc/pacman.conf -- *'), # used for yay -Rns
]

SubprocessCommand = Sequence[str]

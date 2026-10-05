import configparser
import os
import pwd
import shlex
import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.block_apps import is_sealed_executable
from src.core.utils import get_current_user
from src.gui.icons import icon
from src.gui.rules import RulesPage
from src.gui.widgets import PathDialog, ToggleSwitch, button, label

def _executable_from_command(command_line: str) -> str | None:
    """Return the program launched by a desktop-entry command line."""
    try:
        arguments = shlex.split(command_line)
    except ValueError:
        return None

    if not arguments:
        return None

    if Path(arguments[0]).name != "env":
        return arguments[0]

    index = 1
    while index < len(arguments):
        argument = arguments[index]

        if argument == "--":
            index += 1
            break
        if argument in {"-u", "--unset", "-C", "--chdir"}:
            index += 2
            continue
        if argument in {"-S", "--split-string"}:
            if index + 1 >= len(arguments):
                return None
            split_arguments = shlex.split(arguments[index + 1])
            arguments = arguments[:index] + split_arguments + arguments[index + 2:]
            continue
        if argument.startswith(("--unset=", "--chdir=")):
            index += 1
            continue
        if argument.startswith("-") and argument != "-":
            index += 1
            continue
        if "=" in argument and not argument.startswith("="):
            index += 1
            continue
        break

    return arguments[index] if index < len(arguments) else None


def installed_applications() -> list[tuple[str, str, str, QIcon]]:
    try:
        home = Path(pwd.getpwnam(get_current_user()).pw_dir)
    except Exception:
        home = Path.home()

    data_dirs = [home / ".local/share"]
    data_dirs.extend(
        Path(path)
        for path in os.environ.get(
            "XDG_DATA_DIRS", "/usr/local/share:/usr/share"
        ).split(":")
        if path
    )
    data_dirs.extend(
        [
            home / ".local/share/flatpak/exports/share",
            Path("/var/lib/flatpak/exports/share"),
            Path("/var/lib/snapd/desktop"),
        ]
    )

    icon_paths = {}
    for data_dir in dict.fromkeys(data_dirs):
        for icon_dir in (data_dir / "icons", data_dir / "pixmaps"):
            for icon_file in icon_dir.rglob("*"):
                if icon_file.suffix.lower() not in {".png", ".svg", ".xpm"}:
                    continue
                icon_paths.setdefault(icon_file.name, str(icon_file))
                icon_paths.setdefault(icon_file.stem, str(icon_file))

    applications = []
    seen = set()
    for data_dir in data_dirs:
        for desktop_file in (data_dir / "applications").glob("*.desktop"):
            if "sealed" in desktop_file.stem.lower():
                continue

            config = configparser.ConfigParser(interpolation=None, strict=False)
            config.optionxform = str
            try:
                config.read(desktop_file, encoding="utf-8")
                entry = config["Desktop Entry"]
            except (OSError, UnicodeError, configparser.Error, KeyError):
                continue

            if (
                entry.get("Type") != "Application"
                or entry.get("Hidden", "").lower() == "true"
                or entry.get("NoDisplay", "").lower() == "true"
            ):
                continue

            try:
                command = _executable_from_command(
                    entry.get("TryExec") or entry["Exec"]
                )
            except KeyError:
                continue
            if not command:
                continue

            executable = (
                str(Path(command).expanduser().resolve())
                if Path(command).is_absolute()
                else shutil.which(command)
            )
            if not executable or not Path(executable).is_file():
                continue
            if is_sealed_executable(executable):
                continue

            name = entry.get("Name", desktop_file.stem)
            if (name, executable) in seen:
                continue
            seen.add((name, executable))

            icon_name = entry.get("Icon", "")
            icon_path = (
                icon_name
                if Path(icon_name).is_absolute() and Path(icon_name).is_file()
                else icon_paths.get(icon_name, "")
            )
            icon = (
                QIcon(icon_path)
                if icon_path
                else QIcon.fromTheme(icon_name)
            )
            applications.append((name, executable, icon_path, icon))

    return sorted(applications, key=lambda application: application[0].casefold())


class ApplicationPicker(QDialog):
    def __init__(self, parent, runner, backend) -> None:
        super().__init__(parent)
        self.runner = runner
        self.backend = backend
        self.setWindowTitle("Choose applications")
        self.resize(580, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(label("Choose applications", "heading"))
        explanation = "Selected apps will be blocked immediately in the active session." if backend.session_end() else "Selected apps will be blocked in your next session."
        layout.addWidget(label(explanation, "muted", True))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search installed applications…")
        self.search.setAccessibleName("Search installed applications")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.status = label("Finding installed applications…", "muted", True)
        layout.addWidget(self.status)
        self.app_list = QListWidget()
        self.app_list.setIconSize(QSize(28, 28))
        self.app_list.itemChanged.connect(self._selection_changed)
        layout.addWidget(self.app_list, 1)
        row = QHBoxLayout()
        self.cancel = button("Cancel")
        self.cancel.clicked.connect(self.reject)
        row.addWidget(self.cancel)
        row.addStretch()
        self.submit = button("Add selected", "primary")
        self.submit.setEnabled(False)
        self.submit.clicked.connect(self.accept)
        row.addWidget(self.submit)
        layout.addLayout(row)
        self.runner.failed.connect(self._discovery_failed)
        self.runner.start(installed_applications, self._loaded)

    def _discovery_failed(self, error: str) -> None:
        self.status.setText(f"Could not find installed applications: {error}. You can add an executable by path instead.")

    def _loaded(self, applications) -> None:
        existing = {entry.get("path") for entry in self.backend.applications()}
        for name, executable, icon_path, app_icon in applications:
            if executable in existing:
                continue
            item = QListWidgetItem(app_icon if not app_icon.isNull() else icon("apps"), name)
            item.setCheckState(Qt.Unchecked)
            item.setData(Qt.UserRole, (executable, name, icon_path))
            item.setToolTip(executable)
            self.app_list.addItem(item)
        self.status.setText("Select the apps you want to keep out of reach." if self.app_list.count() else "No additional apps found. You can add an executable by path instead.")
        self._filter(self.search.text())

    def _selection_changed(self) -> None:
        count = len(self.selected())
        self.submit.setText(f"Add {count} selected" if count else "Add selected")
        self.submit.setEnabled(count > 0)

    def _filter(self, text: str) -> None:
        for row in range(self.app_list.count()):
            item = self.app_list.item(row)
            item.setHidden(text.casefold() not in item.text().casefold())

    def selected(self) -> list[tuple[str, str, str]]:
        return [self.app_list.item(row).data(Qt.UserRole) for row in range(self.app_list.count())
                if self.app_list.item(row).checkState() == Qt.Checked]

    def reject(self) -> None:
        # Discovery owns a callback into this dialog until its worker finishes.
        if self.runner.busy:
            self.status.setText("Finishing application discovery…")
            return
        super().reject()


class ApplicationsTab(RulesPage):
    def __init__(self, backend, runner) -> None:
        super().__init__(backend, runner, "Applications", "Keep distracting apps out of reach while your session is active.",
                         ["Application", "Executable", "Block", ""], "No apps added yet", "Choose installed applications or add an executable by path.")
        self.add_application_button = button("Add applications", "primary")
        self.add_application_button.setIcon(icon("plus", "#ffffff"))
        self.add_application_button.clicked.connect(self._add_applications)
        self.add_custom_path_button = button("Add executable…")
        self.add_custom_path_button.clicked.connect(self._add_custom_path)
        self.toolbar.addWidget(self.add_custom_path_button)
        self.toolbar.addWidget(self.add_application_button)
        self._switches = []
        self.load_entries()

    def load_entries(self, _value=None) -> None:
        self._entries = sorted(self.backend.applications(), key=lambda entry: str(entry.get("name") or entry.get("path", "")).casefold())
        self.table.setRowCount(len(self._entries))
        self._remove_buttons = []
        self._switches = []
        for row, entry in enumerate(self._entries):
            path = str(entry.get("path", ""))
            name = str(entry.get("name") or Path(path).name)
            item = QTableWidgetItem(name)
            app_icon = QIcon(str(entry.get("icon", "")))
            item.setIcon(app_icon if not app_icon.isNull() else icon("apps"))
            self.table.setItem(row, 0, item)
            path_item = QTableWidgetItem(path)
            path_item.setToolTip(path)
            self.table.setItem(row, 1, path_item)
            switch = ToggleSwitch()
            switch.setAccessibleName(f"Block {name}")
            switch.setChecked(bool(entry.get("block")))
            switch.toggled.connect(lambda checked, p=path: self._toggle(p, checked))
            self.table.setCellWidget(row, 2, self.centered(switch))
            self._switches.append(switch)
            self.add_remove(row, name, lambda _checked=False, p=path: self.runner.start(lambda: self.backend.remove_application(p), self.load_entries))
        self._filter()
        self.update_state()
        self.changed.emit()

    def _toggle(self, path: str, checked: bool) -> None:
        self.runner.start(lambda: self.backend.set_application_block(path, checked), self.load_entries)

    def _add_custom_path(self) -> None:
        dialog = PathDialog(self, "Add executable", self.backend.home())
        if dialog.exec() == QDialog.Accepted:
            path = dialog.path()
            self.runner.start(lambda: self.backend.add_application(path), self.load_entries)

    def _add_applications(self) -> None:
        dialog = ApplicationPicker(self, self.runner, self.backend)
        if dialog.exec() == QDialog.Accepted:
            selected = dialog.selected()
            def add():
                errors = []
                for path, name, app_icon in selected:
                    try:
                        self.backend.add_application(path, name, app_icon)
                    except Exception as error:
                        errors.append(f"{name}: {error}")
                if errors:
                    raise RuntimeError("\n".join(errors))
            self.runner.start(add, self.load_entries)

    def update_state(self) -> None:
        super().update_state()
        active = bool(self.backend.session_end())
        for entry, switch in zip(self._entries, self._switches):
            switch.setEnabled(not self.runner.busy and (not active or not entry.get("block")))
        self.add_application_button.setEnabled(not self.runner.busy)
        self.add_custom_path_button.setEnabled(not self.runner.busy)

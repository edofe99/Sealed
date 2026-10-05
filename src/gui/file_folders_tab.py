from pathlib import Path
from PySide6.QtWidgets import QDialog, QFileDialog, QTableWidgetItem
from src.gui.icons import icon
from src.gui.rules import RulesPage
from src.gui.widgets import PathDialog, button, label


class FileFoldersTab(RulesPage):
    def __init__(self, backend, runner) -> None:
        super().__init__(backend, runner, "Files & folders", "Protect selected files and folders from changes during a session. They remain readable.",
                         ["Name", "Location", "Protection", ""], "No paths protected yet", "Add a file or folder you want to prevent yourself from changing.")
        self.edit_path_button = button("Edit selected…")
        self.edit_path_button.clicked.connect(self._edit_selected)
        self.add_file_button = button("Add file")
        self.add_folder_button = button("Add folder", "primary")
        self.add_custom_path_button = button("Enter path…")
        self.add_file_button.clicked.connect(self._add_file)
        self.add_folder_button.clicked.connect(self._add_folder)
        self.add_custom_path_button.clicked.connect(self._add_custom_path)
        for item in (self.edit_path_button, self.add_custom_path_button, self.add_file_button, self.add_folder_button):
            self.toolbar.addWidget(item)
        self.layout().addWidget(label("Double-click an item to change its path before a session starts.", "muted", True))
        self.layout().addWidget(label("Keep parent folders in place. Moving or renaming a parent of a protected path can prevent Sealed from restoring it when the session ends.", "notice", True))
        self.table.cellDoubleClicked.connect(self._edit_path)
        self.table.itemSelectionChanged.connect(self.update_state)
        self.load_entries()

    def load_entries(self, _value=None) -> None:
        self._entries = sorted(self.backend.files(), key=lambda entry: str(entry.get("path", "")).casefold())
        self.table.setRowCount(len(self._entries))
        self._remove_buttons = []
        for row, entry in enumerate(self._entries):
            path = str(entry.get("path", ""))
            name = Path(path).name or path
            # Display the full path separately; a tooltip preserves long paths.
            item = QTableWidgetItem(name)
            item.setIcon(icon("folder" if Path(path).is_dir() else "file"))
            self.table.setItem(row, 0, item)
            location = QTableWidgetItem(path)
            location.setToolTip(path)
            self.table.setItem(row, 1, location)
            self.table.setItem(row, 2, QTableWidgetItem("Prevent changes"))
            self.add_remove(row, name, lambda _checked=False, p=path: self.runner.start(lambda: self.backend.remove_file(p), self.load_entries))
        self._filter()
        self.update_state()
        self.changed.emit()

    def _edit_selected(self) -> None:
        if self.table.currentRow() >= 0:
            self._edit_path(self.table.currentRow(), 1)

    def _edit_path(self, row: int, column: int) -> None:
        if self.backend.session_end() or self.runner.busy or column > 1:
            return
        path = self._entries[row]["path"]
        dialog = PathDialog(self, "Change protected path", self.backend.home(), path, Path(path).is_dir())
        if dialog.exec() == QDialog.Accepted:
            new_path = dialog.path()
            self.runner.start(lambda: self.backend.edit_file(path, new_path), self.load_entries)

    def _add(self, path: str) -> None:
        if path:
            self.runner.start(lambda: self.backend.add_file(path), self.load_entries)

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose file to protect", self.backend.home())
        self._add(path)

    def _add_folder(self) -> None:
        self._add(QFileDialog.getExistingDirectory(self, "Choose folder to protect", self.backend.home()))

    def _add_custom_path(self) -> None:
        dialog = PathDialog(self, "Add protected path", self.backend.home())
        if dialog.exec() == QDialog.Accepted:
            self._add(dialog.path())

    def update_state(self, _busy=None) -> None:
        super().update_state()
        self.edit_path_button.setEnabled(not self.backend.session_end() and not self.runner.busy and bool(self.table.selectedItems()))
        for item in (self.add_file_button, self.add_folder_button, self.add_custom_path_button):
            item.setEnabled(not self.runner.busy)

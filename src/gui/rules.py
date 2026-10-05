from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QHBoxLayout, QLineEdit,
    QStackedWidget, QTableWidget, QVBoxLayout, QWidget,
)
from src.gui.icons import icon
from src.gui.widgets import button, card, label, page_header


class RulesPage(QWidget):
    changed = Signal()

    def __init__(self, backend, runner, title, description, columns, empty_title, empty_description):
        super().__init__()
        self.backend = backend
        self.runner = runner
        self._entries = []
        self._remove_buttons = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(14)
        page_header(layout, title, description)
        self.notice = label("", "notice", True)
        self.notice.hide()
        layout.addWidget(self.notice)
        self.toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name or path…")
        self.search.setAccessibleName(f"Search {title.lower()}")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(320)
        self.search.textChanged.connect(self._filter)
        self.toolbar.addWidget(self.search, 1)
        self.toolbar.addStretch()
        layout.addLayout(self.toolbar)
        self.count = label("", "muted")
        layout.addWidget(self.count)
        self.stack = QStackedWidget()
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 180)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for column in range(2, len(columns)):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.Fixed)
            self.table.setColumnWidth(column, 90 if columns[column] == "Block" else 160)
        self.table.setColumnWidth(len(columns) - 1, 66)
        self.table.horizontalHeader().setSectionsClickable(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(64)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setIconSize(QSize(22, 22))
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.stack.addWidget(self.table)
        empty, content = card()
        content.addStretch()
        heading = label(empty_title, "heading")
        heading.setAlignment(Qt.AlignCenter)
        content.addWidget(heading)
        detail = label(empty_description, "muted", True)
        detail.setAlignment(Qt.AlignCenter)
        content.addWidget(detail)
        content.addStretch()
        self.stack.addWidget(empty)
        layout.addWidget(self.stack, 1)
        self.no_matches = label("No matching items. Try another search.", "muted")
        layout.addWidget(self.no_matches)
        runner.busy_changed.connect(self.update_state)

    @staticmethod
    def centered(widget) -> QWidget:
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.addWidget(widget, alignment=Qt.AlignCenter)
        return cell

    def add_remove(self, row: int, name: str, callback) -> None:
        remove = button("")
        remove.setIcon(icon("trash", "#a53b49"))
        remove.setToolTip(f"Remove {name}")
        remove.setAccessibleName(f"Remove {name}")
        remove.clicked.connect(callback)
        self.table.setCellWidget(row, self.table.columnCount() - 1, self.centered(remove))
        self._remove_buttons.append(remove)

    def _filter(self, _text=None) -> None:
        query = self.search.text().casefold()
        visible = 0
        for row in range(self.table.rowCount()):
            matches = any(query in self.table.item(row, column).text().casefold()
                          for column in (0, 1) if self.table.item(row, column))
            self.table.setRowHidden(row, not matches)
            visible += matches
        self.stack.setCurrentIndex(0 if self._entries else 1)
        self.count.setText(f"{visible} of {len(self._entries)} items" if query else f"{len(self._entries)} items configured")
        self.no_matches.setVisible(bool(self._entries) and visible == 0)

    def update_state(self, _busy=None) -> None:
        active = bool(self.backend.session_end())
        self.notice.setText("Session active. You can add restrictions; existing restrictions stay in place until it ends.")
        self.notice.setVisible(active)
        for remove in self._remove_buttons:
            remove.setEnabled(not active and not self.runner.busy)

from collections.abc import Callable

from PySide6.QtCore import QThread, Qt, Signal, QObject
from PySide6.QtGui import QColor, QPainter
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import (
    QAbstractSpinBox, QButtonGroup, QCalendarWidget, QCheckBox,
    QDateTimeEdit, QDialog, QDialogButtonBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.PlainText)
    return widget


def button(text: str, variant: str = "") -> QPushButton:
    widget = QPushButton(text.replace("&", "&&"))
    widget.setProperty("variant", variant)
    widget.setCursor(Qt.PointingHandCursor)
    return widget


def card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setProperty("card", True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 22, 24, 22)
    layout.setSpacing(14)
    return frame, layout


def page_header(layout: QVBoxLayout, title: str, description: str) -> None:
    layout.addWidget(label(title, "title"))
    layout.addWidget(label(description, "muted", True))
    layout.addSpacing(10)


class SegmentedControl(QWidget):
    changed = Signal(int)

    def __init__(self, titles: list[str]) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.group = QButtonGroup(self)
        self.buttons = []
        for index, title in enumerate(titles):
            item = button(title)
            item.setCheckable(True)
            item.setProperty("segment", True)
            self.group.addButton(item, index)
            self.buttons.append(item)
            layout.addWidget(item)
        layout.addStretch()
        self.buttons[0].setChecked(True)
        self.group.idClicked.connect(self.changed)

    def index(self) -> int:
        return self.group.checkedId()

    def set_index(self, index: int) -> None:
        self.buttons[index].setChecked(True)


class ToggleSwitch(QCheckBox):
    """Keyboard-accessible switch used for per-application blocking."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(46, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def hitButton(self, position) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        color = "#176b58" if self.isChecked() else "#abb8c4"
        painter.setBrush(QColor(color if self.isEnabled() else "#ccd7d1"))
        painter.drawRoundedRect(QRectF(2, 5, 42, 22), 11, 11)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(26 if self.isChecked() else 5, 8, 16, 16))
        if self.hasFocus():
            painter.setPen(QColor("#176b58"))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(0.5, 1.5, 45, 28), 12, 12)


class NoWheelSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class NoWheelDateTimeEdit(QDateTimeEdit):
    def wheelEvent(self, event) -> None:
        event.ignore()


def configure_date_time_input(widget: QDateTimeEdit) -> None:
    widget.setDisplayFormat("dd MMM yyyy, HH:mm")
    widget.setCalendarPopup(True)
    widget.setMinimumWidth(230)
    widget.setButtonSymbols(QAbstractSpinBox.NoButtons)
    calendar = widget.calendarWidget()
    calendar.setMinimumSize(300, 230)
    calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    calendar.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)


class PathDialog(QDialog):
    """Explicit path entry replaces editing an unexplained blank table row."""

    def __init__(self, parent: QWidget, title: str, home: str, path: str = "", folder: bool = False) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(560)
        self._home = home
        self._folder = folder
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(label(title, "heading"))
        layout.addWidget(label("Enter a path or browse to choose it.", "muted"))
        layout.addWidget(label("Path"))
        row = QHBoxLayout()
        self.path_input = QLineEdit(path)
        self.path_input.setPlaceholderText("/home/you/…")
        self.path_input.setAccessibleName("Path")
        row.addWidget(self.path_input, 1)
        browse = button("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        layout.addLayout(row)
        self.error = label("", "error", True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Save path")
        buttons.accepted.connect(self._accept_path)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        if self._folder:
            path = QFileDialog.getExistingDirectory(self, "Choose folder", self._home)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Choose file", self._home)
        if path:
            self.path_input.setText(path)

    def _accept_path(self) -> None:
        from pathlib import Path
        text = self.path_input.text().strip()
        if not text or not Path(text).expanduser().is_absolute():
            self.error.setText("Enter an absolute path, such as /home/you/Documents.")
            self.error.show()
            return
        if not Path(text).expanduser().exists():
            self.error.setText("This path does not exist. Choose an existing file or folder.")
            self.error.show()
            return
        self.accept()

    def path(self) -> str:
        return self.path_input.text().strip()


class _Task(QThread):
    result = Signal(object, str)

    def __init__(self, action: Callable, parent: QObject) -> None:
        super().__init__(parent)
        self.action = action

    def run(self) -> None:
        try:
            value = self.action()
        except Exception as error:
            self.result.emit(None, str(error))
        else:
            self.result.emit(value, "")


class TaskRunner(QObject):
    """Serialize system changes and deliver results on the GUI thread."""
    busy_changed = Signal(bool)
    failed = Signal(str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.busy = False
        self._task = None
        self._success = None
        self._result = (None, "")

    def start(self, action: Callable, success: Callable | None = None) -> bool:
        if self.busy:
            return False
        self.busy = True
        self._success = success
        self._task = _Task(action, self)
        self._task.result.connect(self._receive)
        self._task.finished.connect(self._finish)
        self.busy_changed.emit(True)
        self._task.start()
        return True

    def _receive(self, value, error: str) -> None:
        self._result = (value, error)

    def _finish(self) -> None:
        self._task.deleteLater()
        self._task = None
        self.busy = False
        value, error = self._result
        callback = self._success
        self._success = None
        self.busy_changed.emit(False)
        if error:
            self.failed.emit(error)
        elif callback:
            callback(value)

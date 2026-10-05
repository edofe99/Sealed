#!/usr/local/bin/sealed_src/.venv/bin/python
"""Sealed's Qt application: session setup, status, and blocking rules."""
from datetime import datetime, timedelta
from pathlib import Path
import math
import sys

# Support both the installed launcher and running the source file directly.
if __package__ in (None, ""):
    source_root = Path(__file__).resolve().parents[2]
    if (source_root / "src").is_dir():
        sys.path.insert(0, str(source_root))

from PySide6.QtCore import QCoreApplication, QDateTime, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication, QAbstractSpinBox, QBoxLayout, QButtonGroup, QFrame, QHBoxLayout, QMainWindow,
    QMessageBox, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from src.core.defaults import SEALED_DIR
from src.core.utils import startup_checks, time_string_to_minutes
from src.gui.apps import ApplicationsTab
from src.gui.backend import Backend
from src.gui.check_root import ensure_running_as_root
from src.gui.file_folders_tab import FileFoldersTab
from src.gui.icons import icon
from src.gui.lock_acces_tab import LockAccessTab
from src.gui.settings_tab import SettingsTab
from src.gui.theme import apply_theme
from src.gui.widgets import (
    NoWheelDateTimeEdit, NoWheelSpinBox, SegmentedControl, TaskRunner,
    button, card, configure_date_time_input, label, page_header,
)

APP_ICON_PATHS = (
    SEALED_DIR / "assets" / "sealed.png",
    Path(__file__).resolve().parents[2] / "assets" / "sealed.png",
    Path("/usr/share/icons/hicolor/512x512/apps/sealed.png"),
)


def app_icon() -> QIcon:
    for path in APP_ICON_PATHS:
        if path.is_file():
            return QIcon(str(path))
    return QIcon.fromTheme("sealed")


def load_settings() -> dict:
    return Backend().load_settings()


def save_settings(settings: dict) -> None:
    Backend().save_settings(settings)


def remaining_text(end: datetime) -> str:
    seconds = max(0, math.ceil((end - datetime.now()).total_seconds()))
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class SessionPage(QWidget):
    navigate = Signal(int)
    timing_changed = Signal()
    start_requested = Signal()

    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(18)
        page_header(layout, "Make room for focus.", "Set your time, choose what stays out of reach, and commit.")
        hero = QFrame()
        hero.setObjectName("hero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(24, 20, 24, 20)
        shield = label()
        shield.setPixmap(icon("shield", "#176b58", 40).pixmap(40, 40))
        hero_layout.addWidget(shield)
        text = QVBoxLayout()
        self.hero_state = label("READY WHEN YOU ARE", "eyebrow")
        self.hero_title = label("A little commitment. A lot more focus.", "heading", True)
        text.addWidget(self.hero_state)
        text.addWidget(self.hero_title)
        hero_layout.addLayout(text, 1)
        layout.addWidget(hero)
        columns = QBoxLayout(QBoxLayout.LeftToRight)
        self.columns = columns
        columns.setSpacing(18)
        self.session_card, content = card()
        content.addWidget(label("Session length", "heading"))
        self.mode = SegmentedControl(["Duration", "End date & time"])
        self.mode.set_index(1 if settings.get("block_time_mode") == "date" else 0)
        content.addWidget(self.mode)
        self.setup_view = QWidget()
        setup = QVBoxLayout(self.setup_view)
        setup.setContentsMargins(0, 0, 0, 0)
        setup.setSpacing(14)
        self.time_inputs = QStackedWidget()
        duration = QWidget()
        duration_layout = QVBoxLayout(duration)
        duration_layout.setContentsMargins(0, 0, 0, 0)
        duration_layout.setSpacing(12)
        duration_layout.addWidget(label("Block for", "muted"))
        self.minutes_input = NoWheelSpinBox()
        self.minutes_input.setRange(1, 1440)
        self.minutes_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.minutes_input.setValue(settings["block_duration"])
        self.minutes_input.setSuffix(" minutes")
        self.minutes_input.setAccessibleName("Focus session duration")
        self.minutes_input.setStyleSheet("QSpinBox { font-size: 26px; padding: 12px; }")
        duration_layout.addWidget(self.minutes_input)
        presets = QHBoxLayout()
        self.preset_buttons = []
        for minutes in (25, 60, 90, 120):
            preset = button(f"{minutes} min")
            preset.setCheckable(True)
            preset.setProperty("segment", True)
            preset.setAccessibleName(f"Set duration to {minutes} minutes")
            preset.clicked.connect(lambda _checked=False, value=minutes: self._choose_duration(value))
            self.preset_buttons.append((minutes, preset))
            presets.addWidget(preset)
        duration_layout.addLayout(presets)
        duration_layout.addStretch()
        self.time_inputs.addWidget(duration)
        date_view = QWidget()
        date_layout = QVBoxLayout(date_view)
        date_layout.setContentsMargins(0, 0, 0, 0)
        date_layout.setSpacing(12)
        date_layout.addWidget(label("End the block at", "muted"))
        self.date_input = NoWheelDateTimeEdit()
        configure_date_time_input(self.date_input)
        self.date_input.setAccessibleName("Focus session end date and time")
        self.date_input.setDateTime(QDateTime.currentDateTime().addSecs(settings["block_duration"] * 60))
        date_layout.addWidget(self.date_input)
        date_layout.addWidget(label("Choose a future date and time. Sealed schedules blocks with minute precision.", "muted", True))
        date_layout.addStretch()
        self.time_inputs.addWidget(date_view)
        setup.addWidget(self.time_inputs)
        self.end_label = label("", "muted", True)
        setup.addWidget(self.end_label)
        self.time_error = label("", "error", True)
        setup.addWidget(self.time_error)
        self.start_button = button("Start focus session", "primary")
        self.start_button.setIcon(icon("lock", "#ffffff"))
        self.start_button.clicked.connect(self.start_requested)
        setup.addWidget(self.start_button)
        self.active_view = QWidget()
        active = QVBoxLayout(self.active_view)
        active.setContentsMargins(0, 12, 0, 12)
        active.setSpacing(12)
        active.addWidget(label("TIME REMAINING", "eyebrow"))
        self.countdown = label("", "timer")
        self.countdown.setAccessibleName("Time remaining in focus session")
        active.addWidget(self.countdown)
        self.active_end = label("", "muted", True)
        active.addWidget(self.active_end)
        active.addStretch()
        active.addWidget(label("Your session is sealed", "heading"))
        active.addWidget(label("Restrictions lift automatically at the end. You can close this window and keep working.", "muted", True))
        self.session_views = QStackedWidget()
        self.session_views.addWidget(self.setup_view)
        self.session_views.addWidget(self.active_view)
        content.addWidget(self.session_views, 1)
        columns.addWidget(self.session_card, 3)
        summary, content = card()
        content.addWidget(label("Your protection", "heading"))
        content.addWidget(label("Applied to every focus session", "muted"))
        self.summaries = {}
        for name, title, destination in (
            ("shield", "Administrator access", None),
            ("apps", "Applications", 1),
            ("folder", "Files & folders", 2),
            ("lock", "Account locks", 3),
            ("browser", "Firefox / LeechBlock", 4),
        ):
            row = QHBoxLayout()
            mark = label()
            mark.setPixmap(icon(name, "#176b58").pixmap(24, 24))
            row.addWidget(mark)
            column = QVBoxLayout()
            column.setSpacing(3)
            if destination is None:
                column.addWidget(label(title))
            else:
                link = button(title)
                link.setProperty("nav", True)
                link.setStyleSheet("padding: 2px 0px;")
                link.clicked.connect(lambda _checked=False, target=destination: self.navigate.emit(target))
                column.addWidget(link)
            value = label("", "muted", True)
            column.addWidget(value)
            self.summaries[name] = value
            row.addLayout(column, 1)
            content.addLayout(row)
            content.addSpacing(6)
        content.addStretch()
        columns.addWidget(summary, 2)
        layout.addLayout(columns, 1)
        layout.addWidget(label("Starting a session blocks sudo and root password access until it ends. Selected apps may be closed. A session cannot be stopped early from Sealed.", "notice", True))
        self.minutes_input.valueChanged.connect(self.timing_changed)
        self.date_input.dateTimeChanged.connect(self.timing_changed)
        self.mode.changed.connect(self.timing_changed)

    def _choose_duration(self, minutes: int) -> None:
        if self.minutes_input.value() == minutes:
            self.timing_changed.emit()
        else:
            self.minutes_input.setValue(minutes)

    def resizeEvent(self, event) -> None:
        self.columns.setDirection(QBoxLayout.TopToBottom if self.width() < 860 else QBoxLayout.LeftToRight)
        super().resizeEvent(event)

    def selected_minutes(self) -> int:
        if self.mode.index() == 0:
            return self.minutes_input.value()
        return time_string_to_minutes(self.date_input.dateTime().toString("yyyy-MM-dd HH:mm"))

    def update_state(self, end: datetime | None, busy: bool) -> None:
        active = end is not None
        self.hero_state.setText("FOCUS SESSION ACTIVE" if active else "READY WHEN YOU ARE")
        self.hero_title.setText("Your time is protected. Keep going." if active else "A little commitment. A lot more focus.")
        self.session_views.setCurrentIndex(1 if active else 0)
        self.mode.setVisible(not active)
        self.mode.setEnabled(not busy)
        self.time_inputs.setCurrentIndex(self.mode.index())
        self.time_inputs.setEnabled(not busy)
        self.session_card.layout().itemAt(0).widget().setText("Session in progress" if active else "Session length")
        for minutes, preset in self.preset_buttons:
            preset.setChecked(self.minutes_input.value() == minutes)
        error = ""
        if active:
            self.countdown.setText(remaining_text(end))
            self.active_end.setText(f"Ends {end.strftime('%A, %d %b at %H:%M')}")
        else:
            try:
                minutes = self.selected_minutes()
                projected = (datetime.now() + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
                self.end_label.setText(f"Ends {projected.strftime('%a, %d %b at %H:%M')}")
            except (RuntimeError, ValueError) as problem:
                error = str(problem)
            self.time_error.setText(error)
            self.time_error.setVisible(bool(error))
        self.start_button.setText("Starting session…" if busy else "Start focus session")
        self.start_button.setEnabled(not active and not busy and not error)


class SealedWindow(QMainWindow):
    def __init__(self, backend: Backend | None = None) -> None:
        super().__init__()
        self.backend = backend or Backend()
        self.settings = self.backend.load_settings()
        self.runner = TaskRunner(self)
        self.setWindowTitle("Sealed — Focus, protected")
        self.setWindowIcon(app_icon())
        self.resize(1160, 800)
        self.setMinimumSize(1000, 720)
        canvas = QWidget()
        canvas.setObjectName("canvas")
        outer = QHBoxLayout(canvas)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        navigation = QVBoxLayout(sidebar)
        navigation.setContentsMargins(18, 30, 18, 24)
        navigation.setSpacing(8)
        brand = QHBoxLayout()
        brand_icon = label()
        brand_icon.setPixmap(icon("shield", "#176b58", 32).pixmap(32, 32))
        brand.addWidget(brand_icon)
        brand.addWidget(label("Sealed", "heading"), 1)
        navigation.addLayout(brand)
        navigation.addWidget(label("Focus, protected.", "muted"))
        navigation.addSpacing(32)
        navigation.addWidget(label("WORKSPACE", "eyebrow"))
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []
        for index, (title, symbol) in enumerate((("Focus session", "focus"), ("Applications", "apps"), ("Files & folders", "folder"), ("Account locks", "lock"), ("Settings", "settings"))):
            item = button(title)
            item.setIcon(icon(symbol))
            item.setIconSize(QSize(20, 20))
            item.setProperty("nav", True)
            item.setCheckable(True)
            self.nav_group.addButton(item, index)
            navigation.addWidget(item)
            self.nav_buttons.append(item)
        navigation.addStretch()
        self.sidebar_status = label("Ready to focus", "badge")
        navigation.addWidget(self.sidebar_status)
        self.sidebar_detail = label("Choose your time.\nMake it count.", "muted", True)
        navigation.addWidget(self.sidebar_detail)
        outer.addWidget(sidebar)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self.feedback = label("", "error", True)
        self.feedback.setContentsMargins(24, 12, 24, 4)
        self.feedback.hide()
        body_layout.addWidget(self.feedback)
        self.pages = QStackedWidget()
        body_layout.addWidget(self.pages, 1)
        outer.addWidget(body, 1)
        self.setCentralWidget(canvas)
        self.session_page = SessionPage(self.settings)
        self.applications_page = ApplicationsTab(self.backend, self.runner)
        self.files_page = FileFoldersTab(self.backend, self.runner)
        self.access_page = LockAccessTab(self.backend, self.runner, self.settings, self._save_settings, self.session_page.selected_minutes)
        self.settings_page = SettingsTab(self.backend, self.runner, self.settings, self._save_settings)
        self.page_widgets = [self.session_page, self.applications_page, self.files_page, self.access_page, self.settings_page]
        for page in self.page_widgets:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        self.nav_group.idClicked.connect(self.navigate)
        self.session_page.navigate.connect(self.navigate)
        self.session_page.timing_changed.connect(self._timing_changed)
        self.session_page.start_requested.connect(self._start_session)
        self.access_page.schedule_changed.connect(self.refresh)
        self.applications_page.changed.connect(self.refresh)
        self.files_page.changed.connect(self.refresh)
        self.runner.busy_changed.connect(self._busy_changed)
        self.runner.failed.connect(self._operation_failed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.navigate(0)
        self.refresh()

    def navigate(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.nav_buttons[index].setChecked(True)
        if index == 1:
            self.applications_page.load_entries()
        elif index == 2:
            self.files_page.load_entries()
        self.refresh()

    def _save_settings(self, settings: dict) -> None:
        try:
            self.backend.save_settings(settings)
        except OSError as error:
            self.feedback.setText(f"Could not save settings: {error}")
            self.feedback.show()

    def _timing_changed(self) -> None:
        self.settings["block_duration"] = self.session_page.minutes_input.value()
        self.settings["block_time_mode"] = "date" if self.session_page.mode.index() else "minutes"
        self._save_settings(self.settings)
        self.refresh()

    def refresh(self, _value=None) -> None:
        end = self.backend.session_end()
        self.session_page.update_state(end, self.runner.busy)
        try:
            minutes = max(1, math.ceil((end - datetime.now()).total_seconds() / 60)) if end else self.session_page.selected_minutes()
        except (RuntimeError, ValueError):
            minutes = 1
        self.access_page.set_block_minutes(minutes)
        self.settings_page.update_state()
        self.applications_page.update_state()
        self.files_page.update_state()
        summary = self.session_page.summaries
        summary["shield"].setText("sudo & root password blocked")
        count = sum(bool(entry.get("block")) for entry in self.backend.applications())
        summary["apps"].setText(f"{count} app{'s' if count != 1 else ''} selected")
        count = len(self.backend.files())
        summary["folder"].setText(f"{count} path{'s' if count != 1 else ''} protected from changes")
        confirmed = len(self.backend.schedules())
        if confirmed:
            summary["lock"].setText(f"{confirmed} confirmed lock{'s' if confirmed != 1 else ''}")
        elif self.access_page.has_pending_schedules():
            summary["lock"].setText("Planned · review before starting")
        else:
            summary["lock"].setText("No account lock planned")
        summary["browser"].setText("Extension protection enabled" if self.settings["leechblock_policy"] else "Extension protection off")
        self.sidebar_status.setText("Session active" if end else "Ready to focus")
        self.sidebar_detail.setText(f"Ends at {end.strftime('%H:%M')}\n{remaining_text(end)} remaining" if end else "Choose your time.\nMake it count.")
        if not end and self.access_page.has_pending_schedules():
            try:
                self.access_page.pending_ranges(minutes)
            except (RuntimeError, ValueError):
                self.session_page.start_button.setEnabled(False)
                self.session_page.time_error.setText("Review your account lock settings before starting.")
                self.session_page.time_error.show()

    def _busy_changed(self, busy: bool) -> None:
        if busy:
            self.feedback.hide()
        self.refresh()

    def _operation_failed(self, error: str) -> None:
        self.feedback.setText(error)
        self.feedback.show()
        self.applications_page.load_entries()
        self.files_page.load_entries()
        self.refresh()

    def _start_session(self) -> None:
        if self.runner.busy or self.backend.session_end():
            return
        try:
            minutes = self.session_page.selected_minutes()
            ranges = self.access_page.pending_ranges(minutes)
        except (RuntimeError, ValueError) as error:
            self._operation_failed(str(error))
            return
        end = (datetime.now() + timedelta(minutes=minutes)).strftime("%a, %d %b at %H:%M")
        apps = sum(bool(entry.get("block")) for entry in self.backend.applications())
        files = len(self.backend.files())
        answer = QMessageBox.question(self, "Start focus session?",
            f"Your session will end {end}.\n\n"
            f"• sudo and root password access will be blocked.\n"
            f"• {apps} selected apps will be blocked and may be closed.\n"
            f"• Changes to {files} selected paths will be prevented.\n"
            f"• {len(ranges)} account locks will be scheduled.\n\n"
            "You cannot stop this session early from Sealed.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        # Revalidate after the confirmation: date-based times can expire while it is open.
        try:
            minutes = self.session_page.selected_minutes()
            ranges = self.access_page.pending_ranges(minutes)
        except (RuntimeError, ValueError) as error:
            self._operation_failed(str(error))
            return
        policy = bool(self.settings["leechblock_policy"])
        logout = bool(self.settings["logout_when_lock_access_starts"])
        self.runner.start(lambda: self.backend.start_session(minutes, policy, ranges, logout), self.access_page.mark_confirmed)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.runner.busy:
            self.feedback.setText("Please wait for the current operation to finish before closing Sealed.")
            self.feedback.show()
            event.ignore()
        else:
            event.accept()


def main() -> int:
    ensure_running_as_root()
    QCoreApplication.setApplicationName("Sealed")
    QCoreApplication.setOrganizationName("Sealed")
    QGuiApplication.setDesktopFileName("sealed")
    app = QApplication(sys.argv)
    apply_theme(app)
    app.setWindowIcon(app_icon())
    try:
        startup_checks()
    except Exception as error:
        QMessageBox.critical(None, "Sealed", str(error))
        return 1
    window = SealedWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

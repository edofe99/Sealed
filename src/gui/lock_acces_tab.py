from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QFrame, QHBoxLayout, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from src.core.defaults import MINIMUM_MINUTES_TO_LOCK
from src.core.lock_access import TIME_FORMAT, validate_lock_access_range
from src.core.utils import time_string_to_minutes
from src.gui.icons import icon
from src.gui.widgets import (
    NoWheelDateTimeEdit, NoWheelSpinBox, SegmentedControl, button,
    card, configure_date_time_input, label, page_header,
)


class ScheduleRow(QFrame):
    remove_requested = Signal(object)
    changed = Signal()

    def __init__(self, start: datetime, end: datetime) -> None:
        super().__init__()
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        self.start_input = NoWheelDateTimeEdit()
        self.end_input = NoWheelDateTimeEdit()
        for title, field, value in (("Lock at", self.start_input, start), ("Unlock at", self.end_input, end)):
            column = QVBoxLayout()
            column.addWidget(label(title, "muted"))
            configure_date_time_input(field)
            field.setDateTime(QDateTime(value))
            field.setAccessibleName(title)
            field.dateTimeChanged.connect(self.changed)
            column.addWidget(field)
            layout.addLayout(column, 1)
        self.remove_button = button("")
        self.remove_button.setIcon(icon("trash", "#a53b49"))
        self.remove_button.setToolTip("Remove this time window")
        self.remove_button.setAccessibleName("Remove this time window")
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(self))
        layout.addWidget(self.remove_button, alignment=Qt.AlignBottom)

    def times(self) -> tuple[datetime, datetime]:
        return tuple(datetime.strptime(field.dateTime().toString("yyyy-MM-dd HH:mm"), TIME_FORMAT)
                     for field in (self.start_input, self.end_input))


class LockAccessTab(QWidget):
    schedule_changed = Signal()

    def __init__(self, backend, runner, settings, save_settings, get_block_minutes) -> None:
        super().__init__()
        self.backend = backend
        self.runner = runner
        self.settings = settings
        self.save_settings = save_settings
        self.get_block_minutes = get_block_minutes
        self._block_minutes = settings["block_duration"]
        self._draft_rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(14)
        page_header(layout, "Account locks", "Plan time away from your computer within a Sealed session.")
        layout.addWidget(label("An account lock prevents password login until its end time. Your session will be logged out or the screen will be locked, based on Settings.", "notice", True))
        self.confirmed_card, confirmed = card()
        confirmed.addWidget(label("Confirmed account locks", "heading"))
        self.confirmed_label = label("", "muted", True)
        confirmed.addWidget(self.confirmed_label)
        layout.addWidget(self.confirmed_card)
        panel, content = card()
        self.lock_access_checkbox = QCheckBox("Include an account lock")
        self.lock_access_checkbox.setChecked(bool(settings["lock_access"]))
        content.addWidget(self.lock_access_checkbox)
        self.mode = SegmentedControl(["After a delay", "Time windows"])
        self.mode.set_index(1 if settings.get("lock_access_mode") == "scheduled" else 0)
        content.addWidget(self.mode)
        self.views = QStackedWidget()
        standard = QWidget()
        standard_layout = QVBoxLayout(standard)
        standard_layout.setContentsMargins(0, 6, 0, 0)
        standard_layout.setSpacing(12)
        standard_layout.addWidget(label("Start locking after"))
        self.minutes_input = NoWheelSpinBox()
        self.minutes_input.setRange(1, 1440)
        self.minutes_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.minutes_input.setValue(settings["lock_access_in_minutes"])
        self.minutes_input.setSuffix(" minutes")
        self.minutes_input.setAccessibleName("Delay before account lock")
        self.minutes_input.setMaximumWidth(250)
        standard_layout.addWidget(self.minutes_input)
        self.standard_label = label("", "muted", True)
        standard_layout.addWidget(self.standard_label)
        standard_layout.addStretch()
        self.views.addWidget(standard)
        scheduled = QWidget()
        scheduled_layout = QVBoxLayout(scheduled)
        scheduled_layout.setContentsMargins(0, 6, 0, 0)
        scheduled_layout.setSpacing(12)
        self.rows_widget = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(10)
        self.rows_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.rows_widget)
        scroll.setMinimumHeight(190)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scheduled_layout.addWidget(scroll, 1)
        self.add_button = button("Add time window")
        self.add_button.setIcon(icon("plus"))
        self.add_button.clicked.connect(self._add_draft_row)
        scheduled_layout.addWidget(self.add_button, alignment=Qt.AlignLeft)
        self.cutoff_label = label("", "muted", True)
        scheduled_layout.addWidget(self.cutoff_label)
        self.views.addWidget(scheduled)
        content.addWidget(self.views, 1)
        self.validation_label = label("", "error", True)
        content.addWidget(self.validation_label)
        self.lock_button = button("Confirm account lock", "primary")
        self.lock_button.clicked.connect(self._schedule_lock)
        content.addWidget(self.lock_button, alignment=Qt.AlignLeft)
        self.help_label = label("Account locks will be confirmed when you start your focus session.", "muted", True)
        content.addWidget(self.help_label)
        layout.addWidget(panel, 1)
        self.lock_access_checkbox.toggled.connect(self._settings_changed)
        self.minutes_input.valueChanged.connect(self._settings_changed)
        self.mode.changed.connect(self._settings_changed)
        runner.busy_changed.connect(self.update_ui_state)
        self.update_ui_state()

    def _settings_changed(self, _value=None) -> None:
        self.settings["lock_access"] = self.lock_access_checkbox.isChecked()
        self.settings["lock_access_in_minutes"] = self.minutes_input.value()
        self.settings["lock_access_mode"] = "scheduled" if self.mode.index() else "standard"
        self.save_settings(self.settings)
        self.update_ui_state()
        self.schedule_changed.emit()

    def _block_end(self, minutes=None) -> datetime:
        return self.backend.session_end() or (datetime.now() + timedelta(minutes=minutes or self._block_minutes)).replace(second=0, microsecond=0)

    def _add_draft_row(self) -> None:
        now = datetime.now().replace(second=0, microsecond=0)
        start = now + timedelta(minutes=10)
        existing = self.backend.schedules()
        intervals = [row.times() for row in self._draft_rows]
        intervals += [(datetime.strptime(item["start"], TIME_FORMAT), datetime.strptime(item["end"], TIME_FORMAT)) for item in existing]
        for _start, end in sorted(intervals):
            start = max(start, end + timedelta(minutes=1))
        cutoff = self._block_end() - timedelta(minutes=MINIMUM_MINUTES_TO_LOCK)
        if start >= cutoff:
            start = now + timedelta(minutes=1)
        end = min(start + timedelta(minutes=10), cutoff)
        if end <= start:
            end = start + timedelta(minutes=1)
        row = ScheduleRow(start, end)
        row.remove_requested.connect(self._remove_row)
        row.changed.connect(self._draft_changed)
        self._draft_rows.append(row)
        self.rows_layout.insertWidget(self.rows_layout.count() - 1, row)
        self._draft_changed()

    def _remove_row(self, row) -> None:
        self._draft_rows.remove(row)
        self.rows_layout.removeWidget(row)
        row.deleteLater()
        self._draft_changed()

    def _draft_changed(self) -> None:
        self.update_ui_state()
        self.schedule_changed.emit()

    def set_block_minutes(self, minutes: int) -> None:
        self._block_minutes = max(1, minutes)
        self.update_ui_state()

    def has_pending_schedules(self) -> bool:
        return self.lock_access_checkbox.isChecked()

    def pending_ranges(self, block_minutes=None) -> list[tuple[int, int]]:
        if not self.has_pending_schedules():
            return []
        now = datetime.now()
        block_end = self._block_end(block_minutes)
        existing = list(self.backend.schedules())
        if self.mode.index() == 0:
            start_minutes = self.minutes_input.value()
            start = (now + timedelta(minutes=start_minutes)).replace(second=0, microsecond=0)
            if start > block_end - timedelta(minutes=MINIMUM_MINUTES_TO_LOCK):
                raise RuntimeError("The account lock must start at least one minute before the focus session ends.")
            validate_lock_access_range(start, block_end, existing)
            return [(start_minutes, time_string_to_minutes(block_end.strftime(TIME_FORMAT)))]
        if not self._draft_rows:
            raise RuntimeError("Add a time window, or turn off the account lock.")
        cutoff = block_end - timedelta(minutes=MINIMUM_MINUTES_TO_LOCK)
        pending = []
        for row in self._draft_rows:
            start, end = row.times()
            if end > cutoff:
                raise RuntimeError(f"Time windows must end by {cutoff.strftime('%d %b, %H:%M')} (one minute before the session ends).")
            validate_lock_access_range(start, end, existing)
            pending.append((time_string_to_minutes(start.strftime(TIME_FORMAT)), time_string_to_minutes(end.strftime(TIME_FORMAT))))
            existing.append({"start": start.strftime(TIME_FORMAT), "end": end.strftime(TIME_FORMAT)})
        return pending

    def mark_confirmed(self, _value=None) -> None:
        for row in self._draft_rows:
            self.rows_layout.removeWidget(row)
            row.deleteLater()
        self._draft_rows.clear()
        self.lock_access_checkbox.setChecked(False)
        self.update_ui_state()
        self.schedule_changed.emit()

    def update_ui_state(self, _busy=None) -> None:
        end = self._block_end()
        active = bool(self.backend.session_end())
        enabled = self.lock_access_checkbox.isChecked()
        schedules = self.backend.schedules()
        self.confirmed_card.setVisible(bool(schedules))
        action = "Log out" if self.settings.get("logout_when_lock_access_starts", True) else "Lock screen"
        self.confirmed_label.setText("\n".join(f"{datetime.strptime(item['start'], TIME_FORMAT).strftime('%d %b, %H:%M')} → {datetime.strptime(item['end'], TIME_FORMAT).strftime('%d %b, %H:%M')}" for item in schedules))
        self.views.setCurrentIndex(self.mode.index())
        self.views.setEnabled(enabled and not self.runner.busy)
        self.mode.setEnabled(enabled and not self.runner.busy)
        self.lock_access_checkbox.setEnabled(not self.runner.busy)
        start = datetime.now() + timedelta(minutes=self.minutes_input.value())
        self.standard_label.setText(f"{action} at {start.strftime('%H:%M')}. Password login becomes available again at {end.strftime('%d %b, %H:%M')}.")
        self.cutoff_label.setText(f"Windows must end by {(end - timedelta(minutes=MINIMUM_MINUTES_TO_LOCK)).strftime('%d %b, %H:%M')}. Windows cannot overlap or touch.")
        self.help_label.setVisible(not active)
        self.lock_button.setVisible(active)
        error = ""
        try:
            self.pending_ranges()
        except (RuntimeError, ValueError) as problem:
            error = str(problem)
        self.validation_label.setText(error)
        self.validation_label.setVisible(bool(error))
        self.lock_button.setEnabled(active and enabled and not error and not self.runner.busy)

    def _schedule_lock(self) -> None:
        if not self.backend.session_end():
            return
        try:
            ranges = self.pending_ranges()
        except (RuntimeError, ValueError) as error:
            self.runner.failed.emit(str(error))
            return
        logout = bool(self.settings["logout_when_lock_access_starts"])
        self.runner.start(lambda: self.backend.schedule_access(ranges, logout), self.mark_confirmed)

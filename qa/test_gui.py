"""Run with QT_QPA_PLATFORM=offscreen python -m unittest discover -s qa.

All filesystem tests use temporary paths. UI tests use an in-memory backend;
no test invokes system_block, pkexec, sudo, usermod, or permission changes.
"""
import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from src.gui.apps import _executable_from_command
from src.gui.backend import Backend, DEFAULT_SETTINGS
from src.gui.gui import SealedWindow
from src.gui.theme import apply_theme


class MemoryBackend(Backend):
    def __init__(self):
        self.end = None
        self.settings = DEFAULT_SETTINGS.copy()
        self.app_data = []
        self.file_data = []
        self.schedule_data = []
        self.calls = []
        self.failure = ""

    def load_settings(self):
        return self.settings.copy()

    def save_settings(self, settings):
        self.settings = settings.copy()

    def session_end(self):
        return self.end if self.end and self.end > datetime.now() else None

    def applications(self):
        return self.app_data

    def files(self):
        return self.file_data

    def schedules(self):
        return self.schedule_data if self.session_end() else []

    def start_session(self, minutes, policy, ranges, logout):
        self.calls.append(("start", minutes, policy, ranges, logout))
        if self.failure:
            raise RuntimeError(self.failure)
        self.end = (datetime.now() + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
        self.schedule_access(ranges, logout)

    def schedule_access(self, ranges, logout):
        self.calls.append(("schedule", ranges, logout))
        for start, end in ranges:
            now = datetime.now()
            self.schedule_data.append({
                "start": (now + timedelta(minutes=start)).strftime("%Y-%m-%d %H:%M"),
                "end": (now + timedelta(minutes=end)).strftime("%Y-%m-%d %H:%M"),
            })

    def set_application_block(self, path, blocked):
        self.calls.append(("app", path, blocked))
        for entry in self.app_data:
            if entry["path"] == path:
                entry["block"] = blocked


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("SETTINGS_FILE", "BLOCK_FILE", "APPS_TO_BLOCK", "FILE_FOLDERS_TO_BLOCK"):
            patcher = patch(f"src.gui.backend.{name}", self.root / name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.backend = Backend()

    def test_loading_settings_does_not_write_and_preserves_unknown_values(self):
        self.assertEqual(self.backend.load_settings(), DEFAULT_SETTINGS)
        self.assertFalse((self.root / "SETTINGS_FILE").exists())
        (self.root / "SETTINGS_FILE").write_text(json.dumps({"block_duration": "bad", "block_time_mode": "date", "other": 10}))
        settings = self.backend.load_settings()
        self.assertEqual(settings["block_duration"], 60)
        self.assertEqual(settings["block_time_mode"], "date")
        self.assertEqual(settings["other"], 10)
        self.backend.save_settings(settings)
        self.assertEqual(json.loads((self.root / "SETTINGS_FILE").read_text()), settings)

    def test_corrupt_settings_fall_back_to_defaults(self):
        for value in ("[1, 2]", "{broken", '{"block_duration": null, "lock_access_in_minutes": -5}'):
            (self.root / "SETTINGS_FILE").write_text(value)
            settings = self.backend.load_settings()
            self.assertEqual(settings["block_duration"], 60)
            self.assertGreaterEqual(settings["lock_access_in_minutes"], 1)

    def test_session_reads_never_delete_expired_state(self):
        path = self.root / "BLOCK_FILE"
        for value in ("bad", (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")):
            path.write_text(value)
            self.assertIsNone(self.backend.session_end())
            self.assertEqual(path.read_text(), value)
        end = (datetime.now() + timedelta(minutes=60)).replace(second=0, microsecond=0)
        path.write_text(end.strftime("%Y-%m-%d %H:%M"))
        self.assertEqual(self.backend.session_end(), end)

    def test_active_session_guards_removal_edit_uninstall_and_restart(self):
        (self.root / "BLOCK_FILE").write_text((datetime.now() + timedelta(minutes=60)).strftime("%Y-%m-%d %H:%M"))
        for action in (lambda: self.backend.remove_file("/tmp/a"), lambda: self.backend.edit_file("/tmp/a", "/tmp/b"),
                       lambda: self.backend.remove_application("/tmp/app"), lambda: self.backend.set_application_block("/tmp/app", False),
                       lambda: self.backend.start_session(60, False, [], True), self.backend.uninstall):
            with self.assertRaises(RuntimeError):
                action()

    def test_file_edits_preserve_metadata_and_reject_duplicates(self):
        first, second = self.root / "first", self.root / "second"
        first.touch()
        second.touch()
        config = self.root / "FILE_FOLDERS_TO_BLOCK"
        config.write_text(json.dumps([{"path": str(first), "block_execution": True, "other": 8}]))
        self.backend.edit_file(str(first), str(second))
        self.assertEqual(self.backend.files(), [{"path": str(second), "block_execution": True, "other": 8}])
        config.write_text(json.dumps([{"path": str(first)}, {"path": str(second)}]))
        with self.assertRaises(RuntimeError):
            self.backend.edit_file(str(first), str(second))
        self.backend.remove_file(str(first))
        self.assertEqual(self.backend.files(), [{"path": str(second)}])

    def test_app_toggle_preserves_metadata(self):
        path = self.root / "APPS_TO_BLOCK"
        path.write_text(json.dumps([{"path": "/tmp/app", "name": "App", "icon": "icon.png", "block": True}]))
        self.backend.set_application_block("/tmp/app", False)
        self.assertEqual(self.backend.applications()[0], {"path": "/tmp/app", "name": "App", "icon": "icon.png", "block": False})

    def test_desktop_exec_parser(self):
        for command, expected in (("/usr/bin/firefox %u", "/usr/bin/firefox"),
                                  ("env A=b /usr/bin/app %F", "/usr/bin/app"),
                                  ("env --unset=FOO -- /usr/bin/app", "/usr/bin/app"),
                                  ("env -S 'A=b /usr/bin/app'", "/usr/bin/app"), ("'bad", None)):
            self.assertEqual(_executable_from_command(command), expected)


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        self.backend = MemoryBackend()
        self.window = SealedWindow(self.backend)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.wait_for_idle()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait_for_idle(self):
        for _ in range(200):
            self.app.processEvents()
            if not self.window.runner.busy:
                return
            QTest.qWait(5)
        self.fail("Background operation did not finish")

    def test_navigation_presets_and_saved_duration(self):
        for index, nav in enumerate(self.window.nav_buttons):
            QTest.mouseClick(nav, Qt.LeftButton)
            self.assertEqual(self.window.pages.currentIndex(), index)
            self.assertTrue(nav.isChecked())
        self.window.navigate(0)
        QTest.mouseClick(self.window.session_page.preset_buttons[2][1], Qt.LeftButton)
        self.assertEqual(self.backend.settings["block_duration"], 90)
        QTest.mouseClick(self.window.session_page.preset_buttons[2][1], Qt.LeftButton)
        self.assertTrue(self.window.session_page.preset_buttons[2][1].isChecked())

    def test_expired_end_date_disables_start(self):
        page = self.window.session_page
        QTest.mouseClick(page.mode.buttons[1], Qt.LeftButton)
        page.date_input.setDateTime(page.date_input.dateTime().addDays(-1))
        self.window.refresh()
        self.assertFalse(page.start_button.isEnabled())
        self.assertFalse(page.time_error.isHidden())
        self.assertEqual(self.backend.calls, [])

    def test_session_requires_confirmation_and_uses_selected_policy(self):
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.window._start_session()
        self.assertEqual(self.backend.calls, [])
        self.window.settings_page.leechblock_policy_checkbox.setChecked(False)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.window._start_session()
        self.wait_for_idle()
        self.assertEqual(self.backend.calls[0], ("start", 60, False, [], True))
        self.assertEqual(self.window.session_page.session_views.currentIndex(), 1)
        self.assertFalse(self.window.session_page.start_button.isEnabled())
        self.assertFalse(self.window.settings_page.uninstall_button.isEnabled())

    def test_active_rule_controls_only_allow_adding_restrictions(self):
        self.backend.app_data = [{"path": "/tmp/a", "name": "A", "block": True}, {"path": "/tmp/b", "name": "B", "block": False}]
        self.backend.file_data = [{"path": "/tmp/file"}]
        self.backend.end = datetime.now() + timedelta(minutes=60)
        self.window.navigate(1)
        page = self.window.applications_page
        self.assertFalse(page._switches[0].isEnabled())
        self.assertTrue(page._switches[1].isEnabled())
        self.assertTrue(page.add_application_button.isEnabled())
        self.assertTrue(all(not item.isEnabled() for item in page._remove_buttons))
        self.window.navigate(2)
        self.assertTrue(self.window.files_page.add_file_button.isEnabled())
        self.assertTrue(all(not item.isEnabled() for item in self.window.files_page._remove_buttons))
        self.backend.end = None
        self.window.refresh()
        self.assertTrue(self.window.settings_page.uninstall_button.isEnabled())

    def test_search_works_with_path_and_empty_results(self):
        self.backend.app_data = [{"path": "/tmp/firefox", "name": "Browser", "block": False}, {"path": "/tmp/steam", "name": "Steam", "block": True}]
        self.window.navigate(1)
        page = self.window.applications_page
        page.search.setText("firefox")
        self.assertFalse(page.table.isRowHidden(0))
        self.assertTrue(page.table.isRowHidden(1))
        page.search.setText("missing")
        self.assertFalse(page.no_matches.isHidden())
        page.search.clear()
        self.assertFalse(page.table.isRowHidden(1))

    def test_delay_validation_and_account_schedule_payload(self):
        access = self.window.access_page
        access.lock_access_checkbox.setChecked(True)
        access.minutes_input.setValue(60)
        self.window.refresh()
        self.assertFalse(self.window.session_page.start_button.isEnabled())
        access.minutes_input.setValue(15)
        self.window.settings_page.logout_on_lock_access_checkbox.setChecked(False)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.window._start_session()
        self.wait_for_idle()
        self.assertEqual(self.backend.calls[0], ("start", 60, True, [(15, 60)], False))
        self.assertFalse(access.lock_access_checkbox.isChecked())
        self.assertFalse(access.confirmed_card.isHidden())

    def test_time_windows_reject_overlap_touching_and_past_times(self):
        access = self.window.access_page
        access.lock_access_checkbox.setChecked(True)
        access.mode.set_index(1)
        access._settings_changed()
        self.assertRaises(RuntimeError, access.pending_ranges)
        access._add_draft_row()
        access._add_draft_row()
        self.assertEqual(len(access.pending_ranges()), 2)
        first, second = access._draft_rows
        second.start_input.setDateTime(first.end_input.dateTime())
        self.assertRaises(RuntimeError, access.pending_ranges)
        second.start_input.setDateTime(first.start_input.dateTime())
        self.assertRaises(RuntimeError, access.pending_ranges)
        access._remove_row(second)
        first.start_input.setDateTime(first.start_input.dateTime().addDays(-1))
        self.assertRaises(RuntimeError, access.pending_ranges)

    def test_worker_serializes_actions_keeps_events_running_and_reports_errors(self):
        events = []
        timer = QTimer(self.window)
        timer.timeout.connect(lambda: events.append("tick"))
        timer.start(5)
        self.assertTrue(self.window.runner.start(lambda: time.sleep(0.05)))
        self.assertFalse(self.window.runner.start(lambda: self.backend.calls.append("unexpected")))
        self.window.close()
        self.assertTrue(self.window.isVisible())
        self.wait_for_idle()
        self.assertTrue(events)
        self.assertFalse(self.backend.calls)
        self.backend.failure = "Simulated failure"
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.window._start_session()
        self.wait_for_idle()
        self.assertEqual(self.window.feedback.text(), "Simulated failure")
        self.assertTrue(self.window.session_page.start_button.isEnabled())

    def test_small_window_can_scroll_all_pages(self):
        self.window.resize(1000, 720)
        for index in range(5):
            self.window.navigate(index)
            self.app.processEvents()
            scroll = self.window.pages.currentWidget()
            self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())


if __name__ == "__main__":
    unittest.main()

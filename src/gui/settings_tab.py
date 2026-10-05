from PySide6.QtWidgets import QApplication, QCheckBox, QMessageBox, QVBoxLayout, QWidget
from src.gui.widgets import button, card, label, page_header


class SettingsTab(QWidget):
    def __init__(self, backend, runner, settings, save_settings) -> None:
        super().__init__()
        self.backend = backend
        self.runner = runner
        self.settings = settings
        self.save_settings = save_settings
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(16)
        page_header(layout, "Settings", "Choose how Sealed protects your focus sessions.")
        browser, content = card()
        content.addWidget(label("Firefox website blocking", "heading"))
        self.leechblock_policy_checkbox = QCheckBox("Protect the LeechBlock extension")
        self.leechblock_policy_checkbox.setChecked(bool(settings["leechblock_policy"]))
        self.leechblock_policy_checkbox.toggled.connect(self._save)
        content.addWidget(self.leechblock_policy_checkbox)
        content.addWidget(label("Sealed installs Firefox’s LeechBlock NG extension and prevents its removal. Configure websites and block times inside LeechBlock. Firefox may need a restart.", "muted", True))
        content.addWidget(label("The Firefox policy stays installed after your session ends.", "muted", True))
        self.policy_notice = label("Firefox protection cannot be changed during an active session.", "notice", True)
        content.addWidget(self.policy_notice)
        layout.addWidget(browser)
        access, content = card()
        content.addWidget(label("When an account lock starts", "heading"))
        self.logout_on_lock_access_checkbox = QCheckBox("Log out of the desktop session")
        self.logout_on_lock_access_checkbox.setChecked(bool(settings["logout_when_lock_access_starts"]))
        self.logout_on_lock_access_checkbox.toggled.connect(self._save)
        content.addWidget(self.logout_on_lock_access_checkbox)
        content.addWidget(label("When enabled, Sealed uses KDE’s logout command. When disabled, it locks the screen with loginctl. Save your work before a scheduled logout. This choice applies to newly confirmed account locks.", "muted", True))
        layout.addWidget(access)
        removal, content = card()
        content.addWidget(label("Remove Sealed", "heading"))
        content.addWidget(label("Uninstall the application, launchers, icons, and Sealed policy rules. Available when no session is active.", "muted", True))
        self.uninstall_button = button("Uninstall Sealed…", "danger")
        self.uninstall_button.clicked.connect(self._confirm_uninstall)
        content.addWidget(self.uninstall_button)
        layout.addWidget(removal)
        layout.addStretch()
        runner.busy_changed.connect(self.update_state)
        self.update_state()

    def _save(self, _checked=None) -> None:
        self.settings["leechblock_policy"] = self.leechblock_policy_checkbox.isChecked()
        self.settings["logout_when_lock_access_starts"] = self.logout_on_lock_access_checkbox.isChecked()
        self.save_settings(self.settings)

    def leechblock_policy_enabled(self) -> bool:
        return self.leechblock_policy_checkbox.isChecked()

    def update_state(self, _busy=None) -> None:
        active = bool(self.backend.session_end())
        self.leechblock_policy_checkbox.setEnabled(not active and not self.runner.busy)
        self.logout_on_lock_access_checkbox.setEnabled(not self.runner.busy)
        self.uninstall_button.setEnabled(not active and not self.runner.busy)
        self.policy_notice.setVisible(active)

    def _confirm_uninstall(self) -> None:
        if self.backend.session_end() or self.runner.busy:
            return
        answer = QMessageBox.question(self, "Uninstall Sealed?", "This removes the installed application, launchers, icons, policy rules, and sudoers entries.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.runner.start(self.backend.uninstall, lambda _value: QApplication.quit())

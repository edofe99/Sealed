"""A small, consistent visual system for the Qt Widgets interface."""
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    families = QFontDatabase.families()
    family = next((name for name in ("Inter", "Noto Sans", "DejaVu Sans") if name in families), "Sans Serif")
    app.setFont(QFont(family, 10))
    palette = QPalette()
    for role, color in {
        QPalette.Window: "#f5f7fa", QPalette.WindowText: "#202d3b",
        QPalette.Base: "#ffffff", QPalette.AlternateBase: "#f8fafc",
        QPalette.Text: "#202d3b", QPalette.Button: "#ffffff",
        QPalette.ButtonText: "#202d3b", QPalette.Highlight: "#176b58",
        QPalette.HighlightedText: "#ffffff", QPalette.ToolTipBase: "#202d3b",
        QPalette.ToolTipText: "#ffffff", QPalette.PlaceholderText: "#788595",
    }.items():
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor("#8995a3"))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#8995a3"))
    app.setPalette(palette)
    app.setStyleSheet("""
        QWidget { color: #202d3b; }
        QMainWindow, QWidget#canvas { background: #f5f7fa; }
        QFrame#sidebar { background: #ffffff; border-right: 1px solid #e3e9ee; }
        QFrame[card="true"] { background: #ffffff; border: 1px solid #e0e7ed; border-radius: 14px; }
        QFrame#hero { background: #eaf4ef; border: 1px solid #d2e7dc; border-radius: 16px; }
        QLabel { background: transparent; }
        QLabel[role="title"] { font-size: 28px; font-weight: 700; color: #172b29; }
        QLabel[role="heading"] { font-size: 17px; font-weight: 600; }
        QLabel[role="muted"] { color: #647486; }
        QLabel[role="eyebrow"] { color: #176b58; font-size: 11px; font-weight: 700; }
        QLabel[role="timer"] { color: #176b58; font-size: 56px; font-weight: 600; }
        QLabel[role="badge"] { color: #176b58; background: #eaf4ef; border-radius: 10px; padding: 5px 10px; font-size: 11px; font-weight: 600; }
        QLabel[role="notice"] { color: #755427; background: #fbf4e8; border: 1px solid #ecdfc7; border-radius: 10px; padding: 12px; }
        QLabel[role="error"] { color: #9e3846; background: #fff0f1; border: 1px solid #efcbd0; border-radius: 10px; padding: 12px; }
        QPushButton, QToolButton { background: #ffffff; border: 1px solid #d9e2e8; border-radius: 8px; padding: 9px 14px; font-weight: 600; }
        QPushButton:hover, QToolButton:hover { background: #f0f5f3; border-color: #98b9aa; }
        QPushButton:pressed { background: #ddece4; }
        QPushButton:focus, QToolButton:focus { border: 2px solid #176b58; }
        QPushButton:disabled, QToolButton:disabled { color: #8995a3; background: #f1f4f6; border-color: #e5eaee; }
        QPushButton[variant="primary"] { background: #176b58; color: #ffffff; border: 1px solid #176b58; padding: 12px 20px; }
        QPushButton[variant="primary"]:hover { background: #105542; }
        QPushButton[variant="primary"]:disabled { background: #dae5df; color: #71867b; border-color: #dae5df; }
        QPushButton[variant="danger"] { color: #a53b49; border-color: #e8cbd0; }
        QPushButton[variant="danger"]:hover { background: #fff0f1; }
        QPushButton[nav="true"] { text-align: left; background: transparent; border: 1px solid transparent; padding: 12px 14px; font-weight: 500; color: #647486; }
        QPushButton[nav="true"]:hover { background: #f3f6f7; }
        QPushButton[nav="true"]:checked { background: #eaf4ef; color: #176b58; font-weight: 600; }
        QPushButton[nav="true"]:focus { border-color: #176b58; }
        QPushButton[segment="true"] { padding: 8px 16px; }
        QPushButton[segment="true"]:checked { background: #eaf4ef; color: #176b58; border-color: #a6c9b7; }
        QLineEdit, QSpinBox, QDateTimeEdit, QComboBox { background: #ffffff; border: 1px solid #d9e2e8; border-radius: 8px; padding: 9px 12px; min-height: 22px; selection-background-color: #176b58; }
        QLineEdit:focus, QSpinBox:focus, QDateTimeEdit:focus, QComboBox:focus { border: 1px solid #176b58; }
        QLineEdit:disabled, QSpinBox:disabled, QDateTimeEdit:disabled { background: #f1f4f6; color: #8995a3; }
        QDateTimeEdit::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 28px; border: none; border-left: 1px solid #e0e7ed; border-top-right-radius: 8px; border-bottom-right-radius: 8px; }
        QDateTimeEdit::down-arrow { image: url("__CHEVRON__"); width: 14px; height: 14px; }
        QCheckBox { spacing: 9px; }
        QCheckBox::indicator { width: 18px; height: 18px; }
        QTableWidget, QListWidget { background: white; border: 1px solid #e0e7ed; border-radius: 10px; outline: 0; selection-background-color: #eaf4ef; selection-color: #176b58; }
        QTableWidget::item { border-bottom: 1px solid #edf1f4; padding: 8px; }
        QTableWidget::item:selected { background: #eaf4ef; color: #176b58; }
        QHeaderView::section { background: #f8fafc; color: #647486; border: none; border-bottom: 1px solid #e0e7ed; padding: 12px 8px; font-size: 11px; font-weight: 600; }
        QHeaderView { background: #f8fafc; }
        QListWidget::item { padding: 12px; border-bottom: 1px solid #edf1f4; }
        QScrollArea { background: transparent; border: none; }
        QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
        QScrollBar::handle:vertical { background: #cdd7de; border-radius: 4px; min-height: 28px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        QProgressBar { border: none; background: #d5e7dc; border-radius: 3px; max-height: 6px; }
        QProgressBar::chunk { background: #176b58; border-radius: 3px; }
        QToolTip { color: white; background: #202d3b; border: none; padding: 6px; }
        QDialog { background: #f5f7fa; }
        QCalendarWidget QWidget { background: #ffffff; color: #202d3b; }
        QCalendarWidget QToolButton { padding: 5px; }
    """.replace("__CHEVRON__", Path(__file__).with_name("chevron.svg").as_posix()))

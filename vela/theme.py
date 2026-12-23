"""Vela's colors and stylesheet.

Neutrals are white or black at low alpha, so every control takes the light of
the scene behind its glass (light.py, panels.py). One blue marks what is primary,
switched on or selected; nothing else is colored except warnings.
"""

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import QApplication

SHADE = "#05070b"  # darkens a surface without coloring it
RIM = "#b8cdec"  # lit glass edge outside a window with scene light
ACCENT = "#2871dc"  # white text on it stays above 4.5:1
FOCUS = "#8ab8ff"
DANGER = "#b8383d"
SURFACE = "#171b24"  # opaque popups and lists
TOKENS = {
    "TEXT": "#eef1f6",
    "BODY": "#dfe4ec",
    "QUIET": "#b9c1cd",
    "KNOB": "#c9d0db",
    "OFF": "#7f8997",
    "ACCENT": ACCENT,
    "DANGER": DANGER,
    "ACCENT_EDGE": "#5b97ee",
    "ACCENT_DOWN": "#1c58b4",
    "FOCUS": FOCUS,
    "LINK": "#a9cbff",
    "SURFACE": SURFACE,
    "WELL": "rgba(3, 5, 9, 118)",
    "WELL_HOVER": "rgba(3, 5, 9, 78)",
    "RAISED": "rgba(255, 255, 255, 24)",
    "RAISED_DOWN": "rgba(255, 255, 255, 12)",
    "FAINT": "rgba(255, 255, 255, 12)",
    "LINE": "rgba(255, 255, 255, 26)",
    "EDGE": "rgba(255, 255, 255, 34)",
    "EDGE_HOVER": "rgba(255, 255, 255, 70)",
    "CHEVRON": str(Path(__file__).parent / "assets/chevron-down.svg"),
    "CHECK": str(Path(__file__).parent / "assets/check.svg"),
}


UI_FONT = "Noto Sans"  # named by WINDOW_STYLE


def style(text):
    """Fill in @TOKEN@ names; longer names first, so prefixes stay intact."""
    for name in sorted(TOKENS, key=len, reverse=True):
        text = text.replace(f"@{name}@", TOKENS[name])
    return text


WINDOW_STYLE = style("""
    QWidget { font-family: 'Noto Sans'; font-size: 13px; color: @BODY@; }
    QWidget#velaWindow, QWidget#settingsContent { background: transparent; }
    QWidget#sidebar { background: transparent; border: none; }
    QLabel { background: transparent; }
    QToolTip { background: @SURFACE@; color: @TEXT@; border: 1px solid #3a4351; padding: 6px 8px; }

    QLabel#panelTitle { color: @TEXT@; font-size: 16px; font-weight: 600; }
    QLabel#sectionTitle { color: @QUIET@; font-size: 12px; font-weight: 600; }
    QLabel#fontMeta, QLabel#colorCode { color: @QUIET@; font-size: 12px; }
    QLabel#pageNotice { color: @QUIET@; }
    QLabel#stageCaption { color: @TEXT@; font-size: 13px; font-weight: 600; }
    QLabel#valueText { color: @TEXT@; font-size: 15px; font-weight: 600; }
    QLabel:disabled { color: @OFF@; }
    QFrame#sectionDivider { background: @LINE@; border: none; max-height: 1px; }

    QPushButton { min-height: 32px; padding: 0 12px; border-radius: 9px;
        background: @RAISED@; border: 1px solid @EDGE@; color: @TEXT@; outline: none; }
    QPushButton:pressed { background: @RAISED_DOWN@; }
    QPushButton:disabled { background: @FAINT@; border-color: transparent; color: @OFF@; }
    QPushButton#apply, QPushButton[primary="true"] { background: @ACCENT@; border-color: @ACCENT_EDGE@; color: #ffffff; font-weight: 600; }
    QPushButton#apply:pressed { background: @ACCENT_DOWN@; border-color: @ACCENT_DOWN@; }
    QPushButton#apply:disabled { background: @FAINT@; border-color: transparent; color: @OFF@; }
    QPushButton#quiet, QPushButton#helpIcon, QPushButton#panelLock, QPushButton#dockTool {
        min-height: 0; padding: 0; background: transparent; border: 1px solid transparent; }
    QPushButton#helpIcon, QPushButton#panelLock { border-radius: 8px; }
    QPushButton#dockTool { border-radius: 20px; }
    QPushButton#dockTool:checked { background: @RAISED@; }
    QPushButton#quiet { min-height: 32px; }
    QPushButton#apply[pill="true"] { min-height: 0; border-radius: 20px; }
    QPushButton#apply[attention="true"] { background: @DANGER@; border-color: #e0777b; }
    QPushButton#apply[attention="true"]:pressed { background: #912a2f; }
    QPushButton#apply[awaitingChoice="true"] { background: rgba(40, 113, 220, 105); border-color: rgba(91, 151, 238, 110); }
    QPushButton#panelLock:checked { background: rgba(138, 184, 255, 36); border-color: rgba(138, 184, 255, 90); }
    QPushButton#helpIcon:pressed, QPushButton#dockTool:pressed, QPushButton#quiet:pressed { background: @FAINT@; }
    QPushButton#toolRow { min-height: 52px; max-height: 52px; padding: 0; background: transparent; border: 1px solid transparent; border-radius: 10px; }
    QPushButton#toolRow:pressed { background: @FAINT@; }
    QPushButton#effectLink, QPushButton#fontSource { min-height: 0; padding: 0; border: none;
        background: transparent; color: @LINK@; font-size: 12px; }
    QPushButton#effectLink:hover, QPushButton#fontSource:hover { color: #ffffff; text-decoration: underline; }
    QPushButton#effectLink:disabled { color: @OFF@; }
    QPushButton#sceneTile { min-height: 68px; max-height: 68px; padding: 0; border: none; background: transparent; }
    QPushButton#fold { min-height: 34px; max-height: 34px; padding: 0; background: transparent; border: 1px solid transparent; border-radius: 9px; }
    QPushButton#colorSwatch { min-height: 36px; padding: 0; }
    QFrame#customizationTabs { background: transparent; border: none; }
    QPushButton#tab { min-height: 34px; padding: 0; border: none; border-radius: 9px; background: transparent; }

    QLineEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit { background: @WELL@; color: @TEXT@;
        border: 1px solid @EDGE@; border-radius: 9px; padding: 0 11px;
        selection-background-color: @ACCENT@; selection-color: #ffffff; }
    QLineEdit, QComboBox, QDoubleSpinBox { min-height: 32px; }
    QLineEdit { placeholder-text-color: @QUIET@; }
    QLineEdit:hover, QComboBox:hover { background: @WELL_HOVER@; border-color: @EDGE_HOVER@; }
    QLineEdit:focus, QPlainTextEdit:focus { border-color: @FOCUS@; }
    QLineEdit:disabled, QComboBox:disabled { background: @FAINT@; border-color: transparent; color: @OFF@; }
    QPlainTextEdit { padding: 10px 12px; color: @BODY@; }
    QPlainTextEdit#code { font-family: monospace; font-size: 12px; }
    QComboBox { padding-right: 2px; }
    QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right;
        width: 30px; border: none; background: transparent; }
    QComboBox::down-arrow { image: url(@CHEVRON@); width: 12px; height: 8px; }
    QFrame#fpsControl { background: transparent; border: none; }
    QFrame#fpsControl QDoubleSpinBox, QFrame#fpsControl QLineEdit { border: none; background: transparent;
        border-radius: 0; padding: 0; min-height: 0; }
    QFrame#fpsControl QDoubleSpinBox:disabled { color: @OFF@; }
    QFrame#fpsControl QDoubleSpinBox#largeValue { font-size: 20px; font-weight: 600; }
    QPushButton#fpsStep { min-height: 0; padding: 0; background: transparent; border: none; border-radius: 8px; }
    QFrame#comboPopup { border: none; background: transparent; }
    QComboBox QAbstractItemView { background: @SURFACE@; color: @TEXT@; border: 1px solid #39424f;
        border-radius: 10px; outline: none; padding: 5px; }
    QComboBox QAbstractItemView::item { min-height: 32px; padding: 0 8px; border: none; border-radius: 6px; }
    QComboBox QAbstractItemView::item:selected { background: #2b3444; color: #ffffff; }
    QMenu { background: transparent; border: none; padding: 0; }

    QCheckBox { spacing: 12px; outline: none; }
    QCheckBox:disabled { color: @OFF@; }
    QCheckBox::indicator { width: 18px; height: 18px; background: @WELL@;
        border: 1px solid @EDGE_HOVER@; border-radius: 6px; }
    QCheckBox::indicator:checked { background: @ACCENT@; border-color: @ACCENT_EDGE@; image: url(@CHECK@); }

    QSplitter::handle { background: transparent; }
    QScrollArea { border: none; background: transparent; }
    QSlider { min-height: 20px; }
    QSlider::groove:horizontal { height: 4px; background: @RAISED@; border-radius: 2px; }
    QSlider::sub-page:horizontal { background: @ACCENT_EDGE@; border-radius: 2px; }
    QSlider::handle:horizontal { width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: #ffffff; }
    QProgressBar { background: @RAISED@; border: none; border-radius: 3px; }
    QProgressBar::chunk { background: @ACCENT_EDGE@; border-radius: 3px; }
    QScrollBar:vertical { background: transparent; width: 10px; }
    QScrollBar::handle:vertical { background: rgba(255, 255, 255, 60); min-height: 32px; border-radius: 3px; margin: 0 2px; }
    QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 105); }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""")

# Modals add their own surfaces; controls inside inherit the window stylesheet.
MODAL_STYLE = style("""
    QFrame#fontCatalog, QFrame#fontBrowser, QFrame#fontCatalogContent, QScrollArea#fontCatalogScroll {
        background: transparent; border: none; }
    QFrame#fontCard { background: rgba(255, 255, 255, 14); border: 1px solid @LINE@; border-radius: 12px; }
    QFrame#railMarker { background: rgba(255, 255, 255, 34); border: 1px solid @EDGE@; border-radius: 9px; }
    QFrame#fontSidebar { background: transparent; border: none; }
    QLabel#panelTitle { font-size: 18px; }
    QLabel#cardTitle { color: @TEXT@; font-size: 14px; font-weight: 600; }
    QLabel#sectionTitle { color: @TEXT@; font-size: 13px; }
    QLabel#entryTitle { color: @TEXT@; font-size: 16px; font-weight: 600; }
    QLabel#summaryValue { color: @TEXT@; font-weight: 600; }
    QLabel#modalError { color: #ffb4a8; padding: 0 12px; }
    QLabel#modalError[question="true"] { color: @TEXT@; font-weight: 600; }
    QLabel#reviewSummary, QFrame#reshadeGameCard { background: rgba(255, 255, 255, 14);
        border: 1px solid @LINE@; border-radius: 12px; }
    QLabel#reviewSummary { padding: 14px 18px; }
    QFrame#reshadeGameCard { background: rgba(40, 113, 220, 74); border-color: rgba(91, 151, 238, 190); }
    QFrame#settingRow { background: transparent; border: none; }
    QCheckBox[locked="true"]:disabled { color: @BODY@; }
    QPushButton#entryTile { min-height: 148px; padding: 0; border-radius: 14px; background: rgba(255, 255, 255, 16); }
    QPlainTextEdit#launchOptions { font-family: monospace; font-size: 12px; padding: 7px 8px; }
    QCheckBox[confirmation="true"] { background: rgba(255, 255, 255, 20); border: 1px solid @EDGE_HOVER@;
        border-radius: 12px; padding: 12px 16px; color: @TEXT@; font-weight: 600; }
    QCheckBox[confirmation="true"]:checked { background: rgba(40, 113, 220, 74); border-color: rgba(91, 151, 238, 190); }
    QCheckBox[confirmation="true"]:hover { border-color: rgba(255, 255, 255, 110); }
    QPushButton#fontCategory { background: transparent; border: 1px solid transparent; text-align: left;
        padding: 0 12px; min-height: 34px; color: @QUIET@; }
    QPushButton#fontCategory:checked { color: #ffffff; font-weight: 600; }
""")


def apply_theme(window):
    """Install Vela's palette and stylesheet on the main window."""
    # One base style on every desktop. Breeze, for one, paints a black track
    # behind the transparent scroll bars that glass surfaces need.
    if QApplication.style().name() != "fusion":
        QApplication.setStyle("Fusion")
    palette = window.palette()
    for role, color in (
        (QPalette.Window, "#0c0f15"),
        (QPalette.Base, SURFACE),
        (QPalette.Button, SURFACE),
        (QPalette.Text, TOKENS["TEXT"]),
        (QPalette.WindowText, TOKENS["TEXT"]),
        (QPalette.ButtonText, TOKENS["TEXT"]),
        (QPalette.PlaceholderText, TOKENS["QUIET"]),
        (QPalette.Highlight, ACCENT),
        (QPalette.HighlightedText, "#ffffff"),
        (QPalette.Light, "#4a5464"),
        (QPalette.Mid, "#303846"),
        (QPalette.Dark, "#07090d"),
    ):
        palette.setColor(role, QColor(color))
    window.setPalette(palette)
    # Colored glyph fringes would fight the scene's light, and differ between
    # live widgets and the transparent images used while something moves.
    font = QApplication.font()
    font.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialias)
    QApplication.setFont(font)
    window.setObjectName("velaWindow")
    window.setStyleSheet(WINDOW_STYLE)


def paint_window_background(window):
    window.light.paint(QPainter(window))

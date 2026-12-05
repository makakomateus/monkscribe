"""Retro pixel theme: a limited 16-color-style palette, square edges, chunky pressable buttons."""

from __future__ import annotations

from string import Template

BODY_FONT = "VT323"
DISPLAY_FONT = "Silkscreen"
BODY_PX = 22

BG = "#1a1c2c"
PANEL = "#232640"
EDGE = "#333c57"
EDGE_LIGHT = "#566c86"
SHADOW = "#10111c"
TEXT = "#f4f4f4"
MUTED = "#94b0c2"
FAINT = "#566c86"
YELLOW = "#ffcd75"
YELLOW_DARK = "#c98a3a"
BLUE = "#41a6f6"
GREEN = "#a7f070"
RED = "#ef7d57"

STATE_COLORS = {
    "idle": MUTED,
    "queued": MUTED,
    "running": BLUE,
    "done": GREEN,
    "failed": RED,
    "skipped": FAINT,
}

_STYLE = Template(
    """
QWidget { color: $TEXT; font-family: "$BODY_FONT"; font-size: ${BODY_PX}px; }
#root { background: $BG; }
#panel { background: $PANEL; border: 2px solid $EDGE; border-bottom: 4px solid $SHADOW; }
#appTitle { font-family: "$DISPLAY_FONT"; font-size: 24px; color: $YELLOW; }
#sectionTitle { font-family: "$DISPLAY_FONT"; font-size: 16px; color: $MUTED; }
#muted { color: $MUTED; }
#rowIndex { color: $FAINT; }
#rowTitle { color: $MUTED; }
QLineEdit {
    background: $BG; border: 2px solid $EDGE; border-radius: 0; padding: 6px 8px;
    selection-background-color: $BLUE; selection-color: $BG;
}
QLineEdit:focus { border: 2px solid $YELLOW; }
QLineEdit[readOnly="true"] { color: $MUTED; }
QLineEdit#lang { padding: 2px 6px; }
QPushButton {
    background: $EDGE; color: $TEXT; border-radius: 0; padding: 6px 14px;
    border-style: solid; border-color: $SHADOW; border-width: 2px 4px 4px 2px;
}
QPushButton:hover { background: $EDGE_LIGHT; }
QPushButton:pressed { border-width: 4px 2px 2px 4px; }
QPushButton:disabled { color: $FAINT; background: $PANEL; border-color: $EDGE; }
QPushButton#primary {
    font-family: "$DISPLAY_FONT"; font-size: 16px; background: $YELLOW; color: $BG;
    border-color: $YELLOW_DARK; padding: 10px 18px;
}
QPushButton#primary:hover { background: #ffdc9c; }
QPushButton#primary:disabled { background: $EDGE; color: $FAINT; border-color: $SHADOW; }
QPushButton#link { background: transparent; border: none; color: $BLUE; padding: 2px 4px; }
QPushButton#link:hover { color: $TEXT; }
QPushButton#link:pressed { border: none; }
QPushButton#remove { background: transparent; border: none; color: $FAINT; padding: 2px 6px; }
QPushButton#remove:hover { color: $RED; }
QPushButton#remove:pressed { border: none; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 14px; height: 14px; border: 2px solid $EDGE_LIGHT; background: $BG; }
QCheckBox::indicator:checked { background: $YELLOW; border-color: $YELLOW; image: url("$CHECK"); }
QProgressBar { background: $BG; border: 2px solid $EDGE; padding: 2px; min-height: 12px; max-height: 12px; }
QProgressBar::chunk { background: $GREEN; width: 10px; margin-right: 2px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: $BG; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $EDGE; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: $PANEL; color: $TEXT; border: 2px solid $EDGE; padding: 4px; }
"""
)


def build_stylesheet(check_icon_path: str) -> str:
    values = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, (str, int))}
    return _STYLE.substitute(values, CHECK=check_icon_path)

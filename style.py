"""Colors and the Qt stylesheet for TubeScribe's game-style look."""

from __future__ import annotations

from string import Template

BG_TOP = "#1d1238"
BG_BOTTOM = "#0d0820"
CARD = "#22183f"
CARD_BORDER = "#33275a"
FIELD = "#150e2b"
TEXT = "#f3eefe"
MUTED = "#a89cc8"
BANANA = "#ffd23f"
BANANA_DARK = "#c99a00"
GREEN = "#3ee08f"
PINK = "#ff5c8a"
CYAN = "#4cc9f0"
PURPLE = "#8b5cf6"

CONFETTI_COLORS = (BANANA, GREEN, PINK, CYAN, PURPLE, "#ffffff")

STATE_COLORS = {
    "idle": (MUTED, "#2a2048"),
    "queued": (CYAN, "#173049"),
    "running": (BANANA, "#3d3214"),
    "done": (GREEN, "#123a2a"),
    "failed": (PINK, "#45162a"),
    "skipped": (MUTED, "#2a2048"),
}

_STYLE = Template(
    """
* { font-size: 10.5pt; color: $TEXT; }
#root {
    background: qlineargradient(x1:0, y1:0, x2:0.6, y2:1, stop:0 $BG_TOP, stop:1 $BG_BOTTOM);
}
#card { background: $CARD; border: 1px solid $CARD_BORDER; border-radius: 18px; }
#appTitle { font-size: 24pt; font-weight: 900; color: $BANANA; }
#levelBadge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $PURPLE, stop:1 $CYAN);
    border-radius: 14px; color: #ffffff; font-size: 15pt; font-weight: 900; padding: 4px 14px;
}
#levelTitle { font-size: 13pt; font-weight: 800; color: #ffffff; }
#bubble {
    background: #ffffff; color: #2b2140; border-radius: 14px; padding: 10px 14px;
    font-weight: 700; font-size: 10.5pt;
}
#chip {
    background: $FIELD; border: 1px solid $CARD_BORDER; border-radius: 11px;
    padding: 5px 11px; font-weight: 700; color: $TEXT;
}
#sectionTitle { font-size: 11pt; font-weight: 900; color: $BANANA; letter-spacing: 2px; }
#muted { color: $MUTED; }
#rowBadge {
    background: $PURPLE; border-radius: 13px; color: #fff; font-weight: 900; font-size: 9.5pt;
    min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; qproperty-alignment: AlignCenter;
}
#rowTitle { color: $MUTED; font-size: 9pt; }
#pill { border-radius: 10px; padding: 4px 10px; font-weight: 800; font-size: 9pt; }
QLineEdit {
    background: $FIELD; border: 2px solid $CARD_BORDER; border-radius: 12px;
    padding: 8px 12px; selection-background-color: $PURPLE;
}
QLineEdit:focus { border: 2px solid $BANANA; }
QLineEdit:disabled { color: $MUTED; }
QLineEdit#lang { padding: 5px 10px; border-radius: 10px; }
QPushButton {
    background: #2e2352; border: none; border-bottom: 4px solid #1a1236; border-radius: 12px;
    padding: 8px 16px; font-weight: 800;
}
QPushButton:hover { background: #3a2d66; }
QPushButton:pressed { border-bottom: 1px solid #1a1236; margin-top: 3px; }
QPushButton:disabled { color: #6f6590; background: #251c44; }
QPushButton#start {
    background: $BANANA; color: #2b1d00; border-bottom: 6px solid $BANANA_DARK;
    border-radius: 16px; font-size: 14pt; font-weight: 900; padding: 12px 28px; letter-spacing: 1px;
}
QPushButton#start:hover { background: #ffdc66; }
QPushButton#start:pressed { border-bottom: 2px solid $BANANA_DARK; margin-top: 4px; }
QPushButton#start:disabled { background: #6b5a1f; color: #2b1d00; border-bottom-color: #4d4116; }
QPushButton#stop { background: $PINK; border-bottom: 6px solid #b8335a; border-radius: 16px;
    font-size: 12pt; font-weight: 900; padding: 12px 20px; }
QPushButton#stop:disabled { background: #4a2235; color: #8a5a6e; border-bottom-color: #36192a; }
QPushButton#add {
    background: transparent; border: 2px dashed #4a3c7a; border-radius: 12px; color: $BANANA;
    padding: 9px; font-weight: 900;
}
QPushButton#add:hover { border-color: $BANANA; background: #2a1f4a; }
QPushButton#add:pressed { margin-top: 0; }
QPushButton#ghost { background: transparent; border: none; color: $CYAN; padding: 4px 6px; }
QPushButton#ghost:hover { color: #8fe0ff; }
QPushButton#ghost:pressed { margin-top: 0; }
QPushButton#remove {
    background: transparent; border: none; color: $MUTED; font-size: 12pt; padding: 2px 6px;
}
QPushButton#remove:hover { color: $PINK; }
QPushButton#remove:pressed { margin-top: 0; }
QPushButton#open { background: #123a2a; color: $GREEN; border-bottom: 3px solid #0b2a1e; padding: 5px 12px; }
QCheckBox { spacing: 8px; font-weight: 700; }
QCheckBox::indicator {
    width: 20px; height: 20px; border-radius: 6px; border: 2px solid #4a3c7a; background: $FIELD;
}
QCheckBox::indicator:checked { background: $GREEN; border-color: $GREEN; image: url("$CHECK"); }
QProgressBar {
    background: $FIELD; border: 2px solid $CARD_BORDER; border-radius: 10px;
    min-height: 18px; max-height: 18px; text-align: center; font-weight: 800; font-size: 9pt; color: #ffffff;
}
QProgressBar::chunk {
    border-radius: 8px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $CYAN, stop:1 $PURPLE);
}
QProgressBar#mission::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $BANANA, stop:1 $GREEN);
}
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #3a2d66; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
#toast {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2f2163, stop:1 #1a1240);
    border: 2px solid $BANANA; border-radius: 16px;
}
#toastEmoji { font-size: 26pt; }
#toastTitle { font-size: 13pt; font-weight: 900; color: $BANANA; }
#achCard { background: $FIELD; border: 2px solid $CARD_BORDER; border-radius: 14px; }
#achCard[unlocked="true"] { border-color: $BANANA; }
#achEmoji { font-size: 22pt; }
#achTitle { font-weight: 900; }
QDialog { background: $BG_BOTTOM; }
QToolTip { background: #2b2140; color: #ffffff; border: 1px solid $PURPLE; padding: 4px; }
"""
)


def build_stylesheet(check_icon_path: str) -> str:
    colors = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, str)}
    return _STYLE.substitute(colors, CHECK=check_icon_path)

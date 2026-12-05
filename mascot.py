"""Momo, the TubeScribe mascot: a monkey with glasses and a pencil behind his ear."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QByteArray, QRectF, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

FUR = "#8a5a3b"
FUR_DARK = "#6b4229"
SKIN = "#f4cfa6"
INK = "#2b2140"
BLUSH = "#ff7aa2"

MOODS = ("idle", "working", "happy", "sad")

QUIPS = {
    "idle": (
        "Feed me YouTube links! 🍌",
        "I read faster than you. It's the glasses.",
        "Paste a pile of links and hit START.",
        "Pro tip: paste many links at once.",
    ),
    "working": (
        "Reading… reading… 📖",
        "Ooh, this one's juicy.",
        "Scribbling as fast as I can!",
        "Don't touch my bananas while I work.",
    ),
    "happy": (
        "Nailed it! 🎉",
        "Another one for the library!",
        "Banana break? Banana break.",
        "That's some quality text right there.",
    ),
    "sad": (
        "Hmm, that one didn't work. 🙈",
        "YouTube said no. Rude.",
        "I need at least one good link!",
    ),
}

_EYES = {
    "idle": f"""
        <circle cx="80" cy="96" r="7" fill="{INK}"/><circle cx="124" cy="96" r="7" fill="{INK}"/>
        <circle cx="82.5" cy="93.5" r="2.5" fill="#fff"/><circle cx="126.5" cy="93.5" r="2.5" fill="#fff"/>""",
    "working": f"""
        <circle cx="78" cy="101" r="6.5" fill="{INK}"/><circle cx="120" cy="101" r="6.5" fill="{INK}"/>
        <circle cx="80" cy="99" r="2" fill="#fff"/><circle cx="122" cy="99" r="2" fill="#fff"/>
        <path d="M64 74 L90 78 M136 74 L110 78" stroke="{FUR_DARK}" stroke-width="5" stroke-linecap="round"/>""",
    "happy": f"""
        <path d="M69 99 Q78 87 87 99 M113 99 Q122 87 131 99" stroke="{INK}" stroke-width="5"
              fill="none" stroke-linecap="round"/>""",
    "sad": f"""
        <circle cx="78" cy="100" r="6" fill="{INK}"/><circle cx="122" cy="100" r="6" fill="{INK}"/>
        <path d="M62 70 L88 78 M138 70 L112 78" stroke="{FUR_DARK}" stroke-width="5" stroke-linecap="round"/>""",
}

_MOUTHS = {
    "idle": f'<path d="M84 136 Q100 148 116 136" stroke="{INK}" stroke-width="5" fill="none" stroke-linecap="round"/>',
    "working": f"""
        <path d="M90 140 Q100 136 110 140" stroke="{INK}" stroke-width="5" fill="none" stroke-linecap="round"/>
        <path d="M44 62 Q50 50 56 62 A6 6 0 1 1 44 62 Z" fill="#7cd3ff"/>""",
    "happy": f"""
        <path d="M78 132 Q100 166 122 132 Z" fill="{INK}"/>
        <ellipse cx="100" cy="148" rx="11" ry="6" fill="{BLUSH}"/>
        <ellipse cx="62" cy="122" rx="10" ry="6" fill="{BLUSH}" opacity="0.55"/>
        <ellipse cx="138" cy="122" rx="10" ry="6" fill="{BLUSH}" opacity="0.55"/>""",
    "sad": f'<path d="M86 147 Q100 134 114 147" stroke="{INK}" stroke-width="5" fill="none" stroke-linecap="round"/>',
}


def mascot_svg(mood: str = "idle") -> str:
    mood = mood if mood in MOODS else "idle"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
  <g transform="rotate(45 165 55)">
    <rect x="158" y="30" width="14" height="60" rx="2" fill="#ffd23f"/>
    <rect x="158" y="24" width="14" height="7" fill="#c9c9d6"/>
    <rect x="158" y="13" width="14" height="12" rx="4" fill="#ff7aa2"/>
  </g>
  <circle cx="38" cy="102" r="25" fill="{FUR}"/><circle cx="38" cy="102" r="14" fill="{SKIN}"/>
  <circle cx="162" cy="102" r="25" fill="{FUR}"/><circle cx="162" cy="102" r="14" fill="{SKIN}"/>
  <path d="M84 46 C84 26 100 22 102 38 C106 22 122 26 117 47 Z" fill="{FUR}"/>
  <circle cx="100" cy="102" r="64" fill="{FUR}"/>
  <circle cx="78" cy="94" r="30" fill="{SKIN}"/><circle cx="122" cy="94" r="30" fill="{SKIN}"/>
  <ellipse cx="100" cy="132" rx="46" ry="33" fill="{SKIN}"/>
  <g stroke="{INK}" stroke-width="6" fill="#ffffff" fill-opacity="0.22">
    <circle cx="79" cy="96" r="19"/><circle cx="121" cy="96" r="19"/>
  </g>
  <path d="M97 93 Q100 88 103 93" stroke="{INK}" stroke-width="5" fill="none"/>
  <path d="M60 93 L42 88 M140 93 L158 88" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
  <path d="M68 86 Q72 80 79 79 M110 86 Q114 80 121 79" stroke="#fff" stroke-width="3"
        fill="none" stroke-linecap="round" opacity="0.8"/>
  {_EYES[mood]}
  <ellipse cx="93" cy="119" rx="3.5" ry="2.6" fill="{INK}"/><ellipse cx="107" cy="119" rx="3.5" ry="2.6" fill="{INK}"/>
  {_MOUTHS[mood]}
</svg>"""


def random_quip(mood: str) -> str:
    return random.choice(QUIPS.get(mood, QUIPS["idle"]))


class MascotWidget(QWidget):
    """Draws Momo with a gentle idle bob; bounces harder when happy."""

    FRAME_MS = 33
    BOB_PIXELS = 3.0
    BOUNCE_PIXELS = 12.0
    BOUNCE_FRAMES = 30

    def __init__(self, size: int = 128, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size + int(self.BOUNCE_PIXELS))
        self._renderers = {m: QSvgRenderer(QByteArray(mascot_svg(m).encode())) for m in MOODS}
        self._mood = "idle"
        self._tick = 0
        self._bounce_left = 0
        self._timer = QTimer(self, interval=self.FRAME_MS, timeout=self._advance)
        self._timer.start()

    @property
    def mood(self) -> str:
        return self._mood

    def set_mood(self, mood: str) -> None:
        self._mood = mood if mood in MOODS else "idle"
        if self._mood == "happy":
            self._bounce_left = self.BOUNCE_FRAMES
        self.update()

    def _advance(self) -> None:
        self._tick += 1
        self._bounce_left = max(self._bounce_left - 1, 0)
        self.update()

    def _offset(self) -> float:
        speed = 0.35 if self._mood == "working" else 0.12
        offset = math.sin(self._tick * speed) * self.BOB_PIXELS
        if self._bounce_left:
            progress = self._bounce_left / self.BOUNCE_FRAMES
            offset -= abs(math.sin(self._bounce_left * 0.45)) * self.BOUNCE_PIXELS * progress
        return offset

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = float(self.width())
        top = self.BOUNCE_PIXELS + self._offset()
        self._renderers[self._mood].render(painter, QRectF(0, top, side, side))
        painter.end()

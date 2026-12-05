"""Queue row widgets and small helpers."""

from __future__ import annotations

import random
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QKeySequence, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

import mascot
import smoke
from monkscribe_core import extract_links
from style import BG, STATE_COLORS

ROW_THUMB_SIZE = (56, 32)


def rounded_pixmap(data: bytes | None, width: int, height: int, radius: int) -> QPixmap:
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.transparent)
    source = QPixmap()
    if data:
        source.loadFromData(data)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, width, height, radius, radius)
    painter.setClipPath(path)
    if source.isNull():
        painter.fillRect(0, 0, width, height, QColor(BG))
    else:
        scaled = source.scaled(
            width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
        )
        painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result


class SmokingMomo(QWidget):
    """Momo on a pixel grid: a constant wisp from the joint, and a hit plus exhale every few seconds."""

    TOP_ROOM = 6  # extra pixel rows above his head for the smoke to rise into
    RIGHT_ROOM = 8  # extra pixel columns on the right for the exhaled cloud to drift into

    def __init__(self, scale: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scale = scale
        self._rows = mascot.sprite_rows(with_smoke=False)
        self._cols = len(self._rows[0]) + self.RIGHT_ROOM
        self._colors = {key: QColor(value) for key, value in mascot.PALETTE.items()}
        self._rng = random.Random()
        self._frame = 0
        self._puffs: list[smoke.Puff] = []
        self.setFixedSize(QSize(self._cols * scale, (len(self._rows) + self.TOP_ROOM) * scale))
        self._timer = QTimer(self, interval=smoke.FRAME_MS, timeout=self._advance)
        self._timer.start()

    def _advance(self) -> None:
        self._puffs = smoke.step(self._puffs, self._frame, self._rng)
        self._frame += 1
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        size, top = self._scale, self.TOP_ROOM
        for y, row in enumerate(self._rows):
            for x, key in enumerate(row):
                if key != ".":
                    painter.fillRect(x * size, (y + top) * size, size, size, self._colors[key])
        for (x, y), color in smoke.ember_pixels(self._frame).items():
            painter.fillRect(x * size, (y + top) * size, size, size, QColor(color))
        for (x, y), color in smoke.pixels(self._puffs, self._cols, len(self._rows), top=top).items():
            painter.fillRect(x * size, (y + top) * size, size, size, QColor(color))
        painter.end()


def open_path(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class ElidedLabel(QLabel):
    """A one-line label that shortens long text with "…" instead of stretching its parent."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def setText(self, text: str) -> None:
        self._full_text = text
        self._elide()

    def text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        shown = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(self.width(), 10))
        super().setText(shown)


class LinkEdit(QLineEdit):
    """A link field that hands multi-link pastes to its owner instead of mashing them together."""

    many_pasted = Signal(list)

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            links = extract_links(QGuiApplication.clipboard().text())
            if len(links) > 1:
                self.many_pasted.emit(links)
                return
        super().keyPressEvent(event)


class QueueRow(QFrame):
    remove_requested = Signal(object)
    many_pasted = Signal(object, list)
    enter_pressed = Signal(object)

    def __init__(self, row_id: int, url: str = "") -> None:
        super().__init__()
        self.row_id = row_id
        self.state = "idle"
        self.saved_path: Path | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)

        self.index = QLabel(objectName="rowIndex")
        self.index.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.thumb = QLabel()
        self.thumb.setFixedSize(*ROW_THUMB_SIZE)
        self.thumb.hide()

        column = QVBoxLayout()
        column.setSpacing(3)
        self.edit = LinkEdit(url)
        self.edit.setPlaceholderText("Paste a YouTube link")
        self.edit.many_pasted.connect(lambda links: self.many_pasted.emit(self, links))
        self.edit.returnPressed.connect(lambda: self.enter_pressed.emit(self))
        self.title = ElidedLabel(objectName="rowTitle")
        self.title.hide()
        column.addWidget(self.edit)
        column.addWidget(self.title)

        self.status = QLabel()
        self.open_button = QPushButton("Open", objectName="small")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(lambda: self.saved_path and open_path(self.saved_path))
        self.open_button.hide()
        self.remove_button = QPushButton("x", objectName="remove")
        self.remove_button.setToolTip("Remove")
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(self))

        center = Qt.AlignmentFlag.AlignVCenter
        layout.addWidget(self.index, alignment=center)
        layout.addWidget(self.thumb, alignment=center)
        layout.addLayout(column, 1)
        layout.addWidget(self.status, alignment=center)
        layout.addWidget(self.open_button, alignment=center)
        layout.addWidget(self.remove_button, alignment=center)
        self.set_state("idle", "")

    def url(self) -> str:
        return self.edit.text().strip()

    def set_index(self, index: int) -> None:
        self.index.setText(f"{index:02d}")

    def set_state(self, state: str, text: str) -> None:
        self.state = state
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {STATE_COLORS.get(state, STATE_COLORS['idle'])};")
        self.status.setVisible(bool(text))
        self.edit.setReadOnly(state in ("queued", "running", "done"))
        self.remove_button.setEnabled(state not in ("queued", "running"))

    def set_info(self, title: str, thumbnail: bytes | None) -> None:
        self.title.setText(title)
        self.title.setToolTip(title)
        self.title.show()
        self.thumb.setPixmap(rounded_pixmap(thumbnail, *ROW_THUMB_SIZE, radius=0))
        self.thumb.show()

    def set_done(self, path: Path, text: str) -> None:
        self.saved_path = path
        self.set_state("done", text)
        self.open_button.show()

    def reset(self) -> None:
        self.saved_path = None
        self.open_button.hide()
        self.set_state("idle", "")

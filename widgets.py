"""Reusable widgets: queue rows, confetti, toasts and the achievements dialog."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QKeySequence, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gamification import ACHIEVEMENTS
from style import CONFETTI_COLORS, STATE_COLORS
from tubescribe_core import extract_links

ROW_THUMB_SIZE = (64, 36)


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
        painter.fillRect(0, 0, width, height, QColor("#150e2b"))
    else:
        scaled = source.scaled(
            width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
        )
        painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result


def open_path(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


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

        self.badge = QLabel(objectName="rowBadge")
        self.thumb = QLabel()
        self.thumb.setFixedSize(*ROW_THUMB_SIZE)
        self.thumb.hide()

        column = QVBoxLayout()
        column.setSpacing(2)
        self.edit = LinkEdit(url)
        self.edit.setPlaceholderText("Paste a YouTube link…")
        self.edit.many_pasted.connect(lambda links: self.many_pasted.emit(self, links))
        self.edit.returnPressed.connect(lambda: self.enter_pressed.emit(self))
        self.title = QLabel(objectName="rowTitle")
        self.title.hide()
        column.addWidget(self.edit)
        column.addWidget(self.title)

        self.pill = QLabel(objectName="pill")
        self.open_button = QPushButton("Open", objectName="open")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(lambda: self.saved_path and open_path(self.saved_path))
        self.open_button.hide()
        self.remove_button = QPushButton("✕", objectName="remove")
        self.remove_button.setToolTip("Remove from queue")
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(self))

        layout.addWidget(self.badge)
        layout.addWidget(self.thumb)
        layout.addLayout(column, 1)
        layout.addWidget(self.pill, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.open_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.remove_button)
        self.set_state("idle", "Ready")

    def url(self) -> str:
        return self.edit.text().strip()

    def set_index(self, index: int) -> None:
        self.badge.setText(str(index))

    def set_state(self, state: str, text: str) -> None:
        self.state = state
        fg, bg = STATE_COLORS.get(state, STATE_COLORS["idle"])
        self.pill.setText(text)
        self.pill.setStyleSheet(f"color: {fg}; background: {bg};")
        self.pill.setVisible(state != "idle")
        locked = state in ("queued", "running", "done")
        self.edit.setReadOnly(locked)
        self.remove_button.setEnabled(state not in ("queued", "running"))

    def set_info(self, title: str, thumbnail: bytes | None) -> None:
        self.title.setText(title)
        self.title.setToolTip(title)
        self.title.show()
        self.thumb.setPixmap(rounded_pixmap(thumbnail, *ROW_THUMB_SIZE, radius=6))
        self.thumb.show()

    def set_done(self, path: Path, text: str) -> None:
        self.saved_path = path
        self.set_state("done", text)
        self.open_button.show()

    def reset(self) -> None:
        self.saved_path = None
        self.open_button.hide()
        self.set_state("idle", "Ready")


@dataclass
class _Particle:
    pos: QPointF
    vel: QPointF
    color: QColor
    angle: float
    spin: float
    size: float


class ConfettiOverlay(QWidget):
    """Full-window confetti burst. Ignores the mouse so the UI stays usable underneath."""

    FRAME_MS = 16
    GRAVITY = 0.32
    DRAG = 0.992

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._particles: list[_Particle] = []
        self._timer = QTimer(self, interval=self.FRAME_MS, timeout=self._step)
        self.hide()

    def burst(self, count: int = 140) -> None:
        self.setGeometry(self.parentWidget().rect())
        origin_y = self.height() * 0.25
        for _ in range(count):
            angle = random.uniform(-math.pi * 0.95, -math.pi * 0.05)
            speed = random.uniform(7, 17)
            self._particles.append(
                _Particle(
                    pos=QPointF(random.uniform(0.3, 0.7) * self.width(), origin_y),
                    vel=QPointF(math.cos(angle) * speed, math.sin(angle) * speed),
                    color=QColor(random.choice(CONFETTI_COLORS)),
                    angle=random.uniform(0, 360),
                    spin=random.uniform(-14, 14),
                    size=random.uniform(6, 11),
                )
            )
        self.raise_()
        self.show()
        self._timer.start()

    def _step(self) -> None:
        alive = []
        for p in self._particles:
            vel = QPointF(p.vel.x() * self.DRAG, p.vel.y() * self.DRAG + self.GRAVITY)
            pos = p.pos + vel
            if pos.y() < self.height() + 20:
                alive.append(_Particle(pos, vel, p.color, p.angle + p.spin, p.spin, p.size))
        self._particles = alive
        if not alive:
            self._timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            painter.save()
            painter.translate(p.pos)
            painter.rotate(p.angle)
            painter.setBrush(p.color)
            painter.drawRoundedRect(-p.size / 2, -p.size / 4, p.size, p.size / 2, 1.5, 1.5)
            painter.restore()
        painter.end()


class ToastManager:
    """Shows achievement / level-up cards one after another, sliding in from the top."""

    SHOW_MS = 2800
    SLIDE_MS = 350
    TOP_MARGIN = 18
    MIN_WIDTH = 360

    def __init__(self, parent: QWidget) -> None:
        self._parent = parent
        self._pending: list[tuple[str, str, str]] = []
        self._busy = False
        self._card = QFrame(parent, objectName="toast")
        layout = QHBoxLayout(self._card)
        layout.setContentsMargins(18, 12, 22, 12)
        layout.setSpacing(14)
        self._emoji = QLabel(objectName="toastEmoji")
        text = QVBoxLayout()
        text.setSpacing(0)
        self._title = QLabel(objectName="toastTitle")
        self._body = QLabel()
        text.addWidget(self._title)
        text.addWidget(self._body)
        layout.addWidget(self._emoji)
        layout.addLayout(text, 1)
        self._card.hide()
        self._anim = QPropertyAnimation(self._card, b"pos", parent)
        self._anim.setDuration(self.SLIDE_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack)

    def push(self, emoji: str, title: str, body: str) -> None:
        self._pending.append((emoji, title, body))
        if not self._busy:
            self._next()

    def _next(self) -> None:
        if not self._pending:
            self._busy = False
            self._card.hide()
            return
        self._busy = True
        emoji, title, body = self._pending.pop(0)
        self._emoji.setText(emoji)
        self._title.setText(title)
        self._body.setText(body)
        self._card.ensurePolished()
        for label in (self._emoji, self._title, self._body):
            label.ensurePolished()
        self._card.layout().activate()
        self._card.resize(max(self._card.sizeHint().width(), self.MIN_WIDTH), self._card.sizeHint().height())
        x = (self._parent.width() - self._card.width()) // 2
        self._card.move(x, -self._card.height())
        self._card.show()
        self._card.raise_()
        self._slide(QPoint(x, -self._card.height()), QPoint(x, self.TOP_MARGIN))
        QTimer.singleShot(self.SHOW_MS, self._hide)

    def _hide(self) -> None:
        start = self._card.pos()
        self._slide(start, QPoint(start.x(), -self._card.height() - 10))
        QTimer.singleShot(self.SLIDE_MS + 50, self._next)

    def _slide(self, start: QPoint, end: QPoint) -> None:
        self._anim.stop()
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.start()


class AchievementsDialog(QDialog):
    COLUMNS = 3

    def __init__(self, unlocked: tuple[str, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Achievements")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        header = QLabel(f"ACHIEVEMENTS  {len(unlocked)}/{len(ACHIEVEMENTS)}", objectName="sectionTitle")
        layout.addWidget(header)
        grid = QGridLayout()
        grid.setSpacing(12)
        for index, achievement in enumerate(ACHIEVEMENTS):
            got = achievement.key in unlocked
            card = QFrame(objectName="achCard")
            card.setProperty("unlocked", "true" if got else "false")
            card.setFixedWidth(210)
            inner = QVBoxLayout(card)
            inner.setContentsMargins(14, 12, 14, 12)
            emoji = QLabel(achievement.emoji if got else "🔒", objectName="achEmoji")
            title = QLabel(achievement.title, objectName="achTitle")
            body = QLabel(achievement.description, objectName="muted")
            body.setWordWrap(True)
            for widget in (emoji, title, body):
                inner.addWidget(widget)
            if not got:
                card.setStyleSheet("QLabel { color: #6f6590; }")
            grid.addWidget(card, index // self.COLUMNS, index % self.COLUMNS)
        layout.addLayout(grid)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)

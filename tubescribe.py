#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "PySide6>=6.7",
#     "youtube-transcript-api>=1.2,<2",
# ]
# ///
"""TubeScribe — queue up YouTube links, get every transcript as its own Markdown file."""

from __future__ import annotations

import datetime as dt
import itertools
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import gamification as game
from mascot import MascotWidget, random_quip
from style import build_stylesheet
from tubescribe_core import (
    TubeScribeError,
    build_markdown,
    extract_links,
    extract_video_id,
    fetch_thumbnail,
    fetch_transcript,
    fetch_video_info,
    format_timestamp,
    save_markdown,
)
from widgets import AchievementsDialog, ConfettiOverlay, QueueRow, ToastManager, open_path

APP_NAME = "TubeScribe"
# PyInstaller unpacks bundled files to sys._MEIPASS; otherwise use the script folder.
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ICON_PATH = APP_DIR / "assets" / "icon.svg"
CHECK_PATH = APP_DIR / "assets" / "check.svg"
DEFAULT_LANGUAGES = "en"
FOLDER_LABEL_WIDTH = 240
SECONDS_BETWEEN_VIDEOS = 1.0
HAPPY_MOOD_MS = 2200
MAX_QUEUE_ROWS = 200


def compact_number(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return f"{int(value)}"


@dataclass(frozen=True)
class Job:
    row_id: int
    url: str


class BatchWorker(QThread):
    """Transcribes queued videos one by one, pausing briefly between them to stay polite to YouTube."""

    item_started = Signal(int)
    item_info = Signal(int, object, object)  # row id, VideoInfo, thumbnail bytes
    item_done = Signal(int, object, object)  # row id, Transcript, saved Path
    item_failed = Signal(int, str)

    def __init__(self, jobs: list[Job], folder: Path, languages: list[str], timestamps: bool) -> None:
        super().__init__()
        self._jobs = jobs
        self._folder = folder
        self._languages = languages
        self._timestamps = timestamps
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        for index, job in enumerate(self._jobs):
            if self._stop.is_set() or (index and self._stop.wait(SECONDS_BETWEEN_VIDEOS)):
                return
            self.item_started.emit(job.row_id)
            try:
                video_id = extract_video_id(job.url)
                info = fetch_video_info(video_id)
                self.item_info.emit(job.row_id, info, fetch_thumbnail(video_id))
                transcript = fetch_transcript(video_id, self._languages)
                path = save_markdown(self._folder, info, build_markdown(info, transcript, self._timestamps))
                self.item_done.emit(job.row_id, transcript, path)
            except TubeScribeError as exc:
                self.item_failed.emit(job.row_id, str(exc))
            except OSError as exc:
                self.item_failed.emit(job.row_id, f"Couldn't save or download: {exc.strerror or exc}")
            except Exception as exc:  # noqa: BLE001 - one bad video must not kill the whole mission
                self.item_failed.emit(job.row_id, f"Unexpected error: {exc}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.stats = game.stats_from_json(self.settings.value("stats", "", type=str))
        self.rows: list[QueueRow] = []
        self._ids = itertools.count(1)
        self.worker: BatchWorker | None = None
        self.mission_total = 0
        self.mission_finished = 0
        self.mission_successes = 0
        self.mission_xp = 0

        self.setWindowTitle(APP_NAME)
        self.resize(980, 820)
        self.setMinimumSize(760, 640)

        root = QWidget(objectName="root")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(16)
        self.setCentralWidget(root)

        layout.addWidget(self._build_hud())
        layout.addWidget(self._build_queue_card(), 1)
        layout.addWidget(self._build_options_card())
        layout.addLayout(self._build_action_bar())

        self.confetti = ConfettiOverlay(root)
        self.toasts = ToastManager(root)
        self._mood_timer = QTimer(self, singleShot=True, timeout=self._mood_after_happy)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start_mission)

        self.add_row()
        self._refresh_hud()
        self._say("idle")
        self._prefill_from_clipboard()

    # ---------------------------------------------------------------- layout

    def _card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame(objectName="card")
        shadow = QGraphicsDropShadowEffect(blurRadius=30, xOffset=0, yOffset=8)
        shadow.setColor(Qt.GlobalColor.black)
        card.setGraphicsEffect(shadow)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(20, 16, 20, 16)
        inner.setSpacing(10)
        return card, inner

    def _build_hud(self) -> QFrame:
        card, inner = self._card()
        row = QHBoxLayout()
        row.setSpacing(16)

        self.mascot = MascotWidget(118)
        bubble_column = QVBoxLayout()
        bubble_column.setSpacing(6)
        bubble_column.addWidget(QLabel(APP_NAME, objectName="appTitle"))
        self.bubble = QLabel(objectName="bubble")
        self.bubble.setWordWrap(True)
        self.bubble.setMinimumWidth(260)
        bubble_column.addWidget(self.bubble)
        bubble_column.addStretch(1)

        player = QVBoxLayout()
        player.setSpacing(8)
        level_row = QHBoxLayout()
        level_row.setSpacing(10)
        self.level_badge = QLabel(objectName="levelBadge")
        self.level_title = QLabel(objectName="levelTitle")
        level_row.addWidget(self.level_badge)
        level_row.addWidget(self.level_title, 1)
        self.xp_bar = QProgressBar()
        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.chip_videos = QLabel(objectName="chip")
        self.chip_words = QLabel(objectName="chip")
        self.chip_streak = QLabel(objectName="chip")
        self.trophy_button = QPushButton()
        self.trophy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trophy_button.setToolTip("See your achievements")
        self.trophy_button.clicked.connect(self._show_achievements)
        for widget in (self.chip_videos, self.chip_words, self.chip_streak, self.trophy_button):
            chips.addWidget(widget)
        chips.addStretch(1)
        player.addStretch(1)
        player.addLayout(level_row)
        player.addWidget(self.xp_bar)
        player.addLayout(chips)
        player.addStretch(1)

        row.addWidget(self.mascot, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(bubble_column, 4)
        row.addLayout(player, 5)
        inner.addLayout(row)
        return card

    def _build_queue_card(self) -> QFrame:
        card, inner = self._card()
        head = QHBoxLayout()
        head.addWidget(QLabel("MISSION QUEUE", objectName="sectionTitle"))
        self.queue_count = QLabel(objectName="muted")
        head.addWidget(self.queue_count)
        head.addStretch(1)
        paste_many = QPushButton("📋 Paste links", objectName="ghost")
        paste_many.setToolTip("Add every YouTube link on your clipboard")
        clear_done = QPushButton("🧹 Clear finished", objectName="ghost")
        for button in (paste_many, clear_done):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            head.addWidget(button)
        paste_many.clicked.connect(self._paste_many)
        clear_done.clicked.connect(self._clear_finished)
        inner.addLayout(head)

        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(6)
        self.rows_box.addStretch(1)
        holder = QWidget()
        holder.setLayout(self.rows_box)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(holder)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner.addWidget(self.scroll, 1)

        self.add_button = QPushButton("＋  Add another video", objectName="add")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(lambda: self.add_row(focus=True))
        inner.addWidget(self.add_button)
        return card

    def _build_options_card(self) -> QFrame:
        card, inner = self._card()
        row = QHBoxLayout()
        row.setSpacing(14)
        self.timestamps = QCheckBox("Timestamps")
        self.timestamps.setChecked(self.settings.value("timestamps_v2", False, type=bool))
        self.timestamps.setToolTip("Start each paragraph with a plain [mm:ss] marker")
        self.lang_edit = QLineEdit(self.settings.value("languages", DEFAULT_LANGUAGES, type=str), objectName="lang")
        self.lang_edit.setFixedWidth(100)
        self.lang_edit.setToolTip('Preferred caption languages, e.g. "en" or "pt, en". Falls back to what the video has.')
        self.folder_label = QLabel(objectName="muted")
        self.folder_label.setFixedWidth(FOLDER_LABEL_WIDTH + 8)
        change = QPushButton("Change", objectName="ghost")
        open_folder = QPushButton("📂 Open", objectName="ghost")
        for button in (change, open_folder):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(self._choose_folder)
        open_folder.clicked.connect(self._open_folder)
        self._set_folder(Path(self.settings.value("folder", self._default_folder(), type=str)))

        row.addWidget(self.timestamps)
        row.addWidget(QLabel("Language", objectName="muted"))
        row.addWidget(self.lang_edit)
        row.addStretch(1)
        row.addWidget(QLabel("Save to", objectName="muted"))
        row.addWidget(self.folder_label)
        row.addWidget(change)
        row.addWidget(open_folder)
        inner.addLayout(row)
        return card

    def _build_action_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)
        column = QVBoxLayout()
        column.setSpacing(6)
        self.mission_label = QLabel(objectName="muted")
        self.mission_bar = QProgressBar(objectName="mission")
        self.mission_bar.setRange(0, 1)
        self.mission_bar.setValue(0)
        self.mission_bar.setFormat("Ready for launch")
        column.addWidget(self.mission_label)
        column.addWidget(self.mission_bar)
        self.stop_button = QPushButton("■ STOP", objectName="stop")
        self.stop_button.setEnabled(False)
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self._stop_mission)
        self.start_button = QPushButton("▶  START MISSION", objectName="start")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.setToolTip("Transcribe every video in the queue (Ctrl+Enter)")
        self.start_button.clicked.connect(self.start_mission)
        row.addLayout(column, 1)
        row.addWidget(self.stop_button)
        row.addWidget(self.start_button)
        return row

    # ----------------------------------------------------------- queue rows

    def add_row(self, url: str = "", focus: bool = False) -> QueueRow | None:
        if len(self.rows) >= MAX_QUEUE_ROWS:
            self._say("sad", f"Whoa, {MAX_QUEUE_ROWS} videos is my limit per queue!")
            return None
        row = QueueRow(next(self._ids), url)
        row.remove_requested.connect(self._remove_row)
        row.many_pasted.connect(self._spread_links)
        row.enter_pressed.connect(self._on_row_enter)
        row.edit.textChanged.connect(self._refresh_queue_count)
        self.rows_box.insertWidget(self.rows_box.count() - 1, row)
        self.rows.append(row)
        self._renumber()
        if focus:
            row.edit.setFocus()
            QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(row))
        return row

    def _remove_row(self, row: QueueRow) -> None:
        if row.state in ("queued", "running"):
            return
        if len(self.rows) == 1:
            row.edit.clear()
            row.reset()
            return
        self.rows.remove(row)
        row.deleteLater()
        self._renumber()

    def _renumber(self) -> None:
        for index, row in enumerate(self.rows, start=1):
            row.set_index(index)
        self._refresh_queue_count()

    def _refresh_queue_count(self) -> None:
        filled = sum(1 for r in self.rows if r.url())
        self.queue_count.setText(f"· {filled} video{'s' if filled != 1 else ''}")

    def _empty_rows(self) -> list[QueueRow]:
        return [r for r in self.rows if not r.url() and r.state == "idle"]

    def _spread_links(self, origin: QueueRow | None, links: list[str]) -> None:
        targets = self._empty_rows()
        if origin is not None and origin in targets:
            targets.remove(origin)
            targets.insert(0, origin)
        added = 0
        for link in links:
            if targets:
                targets.pop(0).edit.setText(link)
            elif self.add_row(link) is None:
                break
            added += 1
        if not self._empty_rows():
            self.add_row()
        self._say("happy", f"Added {added} video{'s' if added != 1 else ''} to the queue! 🍌")
        self._mood_timer.start(HAPPY_MOOD_MS)

    def _paste_many(self) -> None:
        links = extract_links(QGuiApplication.clipboard().text())
        if not links:
            self._say("sad", "I couldn't find any YouTube links on your clipboard.")
            return
        self._spread_links(None, links)

    def _on_row_enter(self, row: QueueRow) -> None:
        if row is self.rows[-1] and row.url():
            self.add_row(focus=True)
            return
        index = self.rows.index(row)
        if index + 1 < len(self.rows):
            self.rows[index + 1].edit.setFocus()

    def _clear_finished(self) -> None:
        for row in [r for r in self.rows if r.state in ("done", "skipped")]:
            self._remove_row(row)

    def _prefill_from_clipboard(self) -> None:
        links = extract_links(QGuiApplication.clipboard().text())
        if links and all("/" in link for link in links):
            self._spread_links(self.rows[0], links)

    # -------------------------------------------------------------- mission

    def start_mission(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        jobs: list[Job] = []
        seen: set[str] = set()
        for row in self.rows:
            if row.state == "done" or not row.url():
                continue
            try:
                video_id = extract_video_id(row.url())
            except TubeScribeError:
                row.set_state("failed", "Not a YouTube link")
                continue
            if video_id in seen:
                row.set_state("skipped", "Duplicate")
                continue
            seen.add(video_id)
            row.set_state("queued", "Queued")
            jobs.append(Job(row.row_id, row.url()))
        if not jobs:
            self._say("sad", "Give me at least one YouTube link first!")
            return

        languages = [code.strip() for code in self.lang_edit.text().split(",") if code.strip()]
        self.settings.setValue("languages", ", ".join(languages))
        self.settings.setValue("timestamps_v2", self.timestamps.isChecked())

        self.mission_total, self.mission_finished = len(jobs), 0
        self.mission_successes, self.mission_xp = 0, 0
        self.mission_bar.setRange(0, self.mission_total)
        self._update_mission_bar()
        self._set_running(True)
        self._say("working")

        self.worker = BatchWorker(jobs, self.folder, languages, self.timestamps.isChecked())
        self.worker.item_started.connect(self._on_item_started)
        self.worker.item_info.connect(self._on_item_info)
        self.worker.item_done.connect(self._on_item_done)
        self.worker.item_failed.connect(self._on_item_failed)
        self.worker.finished.connect(self._on_mission_finished)
        self.worker.start()

    def _stop_mission(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.stop_button.setEnabled(False)
            self._say("idle", "Okay, stopping after this video…")

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.start_button.setText("⏳  WORKING…" if running else "▶  START MISSION")
        self.stop_button.setEnabled(running)

    def _row(self, row_id: int) -> QueueRow | None:
        return next((r for r in self.rows if r.row_id == row_id), None)

    def _update_mission_bar(self) -> None:
        self.mission_bar.setValue(self.mission_finished)
        self.mission_bar.setFormat(f"{self.mission_finished} / {self.mission_total} videos")
        self.mission_label.setText(
            f"Mission progress · {self.mission_successes} saved · +{self.mission_xp} XP this mission"
        )

    def _on_item_started(self, row_id: int) -> None:
        row = self._row(row_id)
        if row:
            row.set_state("running", "Transcribing…")
            self.scroll.ensureWidgetVisible(row)

    def _on_item_info(self, row_id: int, info, thumbnail: bytes | None) -> None:
        row = self._row(row_id)
        if row:
            row.set_info(info.title, thumbnail)

    def _on_item_done(self, row_id: int, transcript, path: Path) -> None:
        self.mission_finished += 1
        self.mission_successes += 1
        words = sum(len(s.text.split()) for s in transcript.snippets)
        last = transcript.snippets[-1]
        seconds = last.start + last.duration
        reward = game.record_video(
            self.stats, words, seconds, transcript.language_code, self.mission_successes, dt.date.today()
        )
        self.stats = reward.stats
        self.settings.setValue("stats", game.stats_to_json(self.stats))
        self.mission_xp += reward.xp_gained

        row = self._row(row_id)
        if row:
            row.set_done(path, f"✓ {compact_number(words)} words · {format_timestamp(seconds)} · +{reward.xp_gained} XP")
        self._update_mission_bar()
        self._refresh_hud()
        self._celebrate(reward)

    def _on_item_failed(self, row_id: int, message: str) -> None:
        self.mission_finished += 1
        row = self._row(row_id)
        if row:
            row.set_state("failed", "Failed")
            row.pill.setToolTip(message)
            row.title.setText(message)
            row.title.show()
        self._update_mission_bar()
        self._say("sad", message)
        self._mood_timer.start(HAPPY_MOOD_MS)

    def _on_mission_finished(self) -> None:
        self._set_running(False)
        self._mood_timer.stop()
        for row in self.rows:
            if row.state == "queued":
                row.set_state("idle", "Ready")
        failed = self.mission_finished - self.mission_successes
        if self.mission_successes:
            extra = f", {failed} failed" if failed else ""
            self._say("happy", f"Mission complete! {self.mission_successes} saved{extra}, +{self.mission_xp} XP 🎉")
            if self.mission_successes >= 2:
                self.confetti.burst(90)
        else:
            self._say("sad", "No transcripts this time. Hover a red tag to see why.")
        self.mission_bar.setFormat(f"Done · {self.mission_successes} / {self.mission_total} saved")
        if not self._empty_rows():
            self.add_row()

    # -------------------------------------------------------- game feedback

    def _celebrate(self, reward: game.Reward) -> None:
        self._say("happy")
        self._mood_timer.start(HAPPY_MOOD_MS)
        if reward.new_level:
            self.confetti.burst()
            self.toasts.push("⭐", f"LEVEL UP! Level {reward.new_level}", game.level_title(reward.new_level))
        for achievement in reward.unlocked:
            self.toasts.push(achievement.emoji, f"Achievement: {achievement.title}", achievement.description)

    def _mood_after_happy(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self._say("working")
        else:
            self._say("idle")

    def _say(self, mood: str, text: str | None = None) -> None:
        self.mascot.set_mood(mood)
        self.bubble.setText(text or random_quip(mood))

    def _refresh_hud(self) -> None:
        level, into, needed = game.level_progress(self.stats.xp)
        self.level_badge.setText(f"LV {level}")
        self.level_title.setText(game.level_title(level))
        self.xp_bar.setRange(0, needed)
        self.xp_bar.setValue(into)
        self.xp_bar.setFormat(f"{into} / {needed} XP")
        self.chip_videos.setText(f"🎬 {compact_number(self.stats.videos)} videos")
        self.chip_words.setText(f"📝 {compact_number(self.stats.words)} words")
        self.chip_streak.setText(f"🔥 {self.stats.streak}-day streak")
        self.trophy_button.setText(f"🏅 {len(self.stats.achievements)}/{len(game.ACHIEVEMENTS)}")

    def _show_achievements(self) -> None:
        AchievementsDialog(self.stats.achievements, self).exec()

    # --------------------------------------------------------------- folder

    @staticmethod
    def _default_folder() -> str:
        documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return str(Path(documents or Path.home()) / "YouTube Transcripts")

    def _set_folder(self, folder: Path) -> None:
        self.folder = folder
        shown = str(folder).replace(str(Path.home()), "~", 1)
        metrics = self.folder_label.fontMetrics()
        self.folder_label.setText(metrics.elidedText(shown, Qt.TextElideMode.ElideMiddle, FOLDER_LABEL_WIDTH))
        self.folder_label.setToolTip(str(folder))

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Save transcripts to", str(self.folder))
        if chosen:
            self._set_folder(Path(chosen))
            self.settings.setValue("folder", chosen)

    def _open_folder(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        open_path(self.folder)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "confetti"):
            self.confetti.setGeometry(self.centralWidget().rect())

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(5000)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("tubescribe")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    app.setStyleSheet(build_stylesheet(CHECK_PATH.as_posix()))

    window = MainWindow()
    if "--smoke-test" in sys.argv:
        # Used by the release build: proves the bundle starts and finds its assets.
        import youtube_transcript_api  # noqa: F401 - imported lazily elsewhere, verify it was bundled

        return 0 if not app.windowIcon().isNull() and CHECK_PATH.is_file() else 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

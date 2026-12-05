#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "PySide6>=6.7",
#     "youtube-transcript-api>=1.2,<2",
# ]
# ///
"""MonkScribe — queue up YouTube links, get every transcript as its own Markdown file."""

from __future__ import annotations

import itertools
import random
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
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

from monkscribe_core import (
    MonkScribeError,
    YouTubeBlockedError,
    block_cooldown_left,
    build_markdown,
    extract_links,
    extract_video_id,
    fetch_thumbnail,
    fetch_transcript,
    fetch_video_info,
    format_timestamp,
    new_transcript_client,
    save_markdown,
)
from style import BODY_FONT, BODY_PX, MUTED, YELLOW, build_stylesheet
from style import GREEN as SUCCESS
from style import RED as ERROR
from widgets import QueueRow, SmokingMomo, open_path

APP_NAME = "MonkScribe"
# PyInstaller unpacks bundled files to sys._MEIPASS; otherwise use the script folder.
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ICON_PATH = APP_DIR / "assets" / "icon.svg"
CHECK_PATH = APP_DIR / "assets" / "check.svg"
DEFAULT_LANGUAGES = "en"
FOLDER_LABEL_WIDTH = 260
LOGO_SCALE = 4
FONTS_DIR = APP_DIR / "assets" / "fonts"
# Pacing: YouTube rate-limits fast bursts of transcript requests, so space them out
# and back off (instead of failing the whole list) when it starts refusing.
SECONDS_BETWEEN_VIDEOS = 4.0
EXTRA_RANDOM_SECONDS = 2.0
BLOCK_RETRY_SECONDS = (30, 90, 180)
INSIST_WINDOW_SECONDS = 15
MAX_QUEUE_ROWS = 200


def count_label(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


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
    cooling_down = Signal(int, int)  # row id, seconds until the retry
    gave_up = Signal(int, str)  # row id, message: YouTube kept blocking, so the batch stopped here

    def __init__(
        self,
        jobs: list[Job],
        folder: Path,
        languages: list[str],
        timestamps: bool,
        between: float = SECONDS_BETWEEN_VIDEOS,
        jitter: float = EXTRA_RANDOM_SECONDS,
        retry_delays: tuple[int, ...] = BLOCK_RETRY_SECONDS,
        tick: float = 1.0,
    ) -> None:
        super().__init__()
        self._jobs = jobs
        self._folder = folder
        self._languages = languages
        self._timestamps = timestamps
        self._between = between
        self._jitter = jitter
        self._retry_delays = retry_delays
        self._tick = tick
        self._stop = threading.Event()
        self._client = None

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        for index, job in enumerate(self._jobs):
            if self._stop.is_set():
                return
            if index and self._stop.wait(self._between + random.uniform(0, self._jitter)):
                return
            if not self._process(job):
                return

    def _process(self, job: Job) -> bool:
        """Transcribe one video, backing off while YouTube blocks us. False means stop the batch."""
        self.item_started.emit(job.row_id)
        for delay in (*self._retry_delays, None):
            try:
                self._transcribe(job)
                return True
            except YouTubeBlockedError as exc:
                if delay is None:
                    self.gave_up.emit(job.row_id, str(exc))
                    return False
                if not self._count_down(job.row_id, delay):
                    return False
            except MonkScribeError as exc:
                self.item_failed.emit(job.row_id, str(exc))
                return True
            except OSError as exc:
                self.item_failed.emit(job.row_id, f"Couldn't save or download: {exc.strerror or exc}")
                return True
            except Exception as exc:  # noqa: BLE001 - one bad video must not stop the rest
                self.item_failed.emit(job.row_id, f"Unexpected error: {exc}")
                return True
        return True

    def _count_down(self, row_id: int, seconds: int) -> bool:
        for left in range(seconds, 0, -1):
            self.cooling_down.emit(row_id, left)
            if self._stop.wait(self._tick):
                return False
        self.item_started.emit(row_id)
        return True

    def _transcribe(self, job: Job) -> None:
        video_id = extract_video_id(job.url)
        info = fetch_video_info(video_id)
        self.item_info.emit(job.row_id, info, fetch_thumbnail(video_id))
        if self._client is None:
            self._client = new_transcript_client()
        transcript = fetch_transcript(video_id, self._languages, self._client)
        path = save_markdown(self._folder, info, build_markdown(info, transcript, self._timestamps))
        self.item_done.emit(job.row_id, transcript, path)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.rows: list[QueueRow] = []
        self._ids = itertools.count(1)
        self.worker: BatchWorker | None = None
        self.run_total = 0
        self.run_finished = 0
        self.run_saved = 0
        self.run_blocked = False
        self._insist_until = 0.0

        self.setWindowTitle(APP_NAME)
        self.resize(1000, 700)
        self.setMinimumSize(640, 460)

        root = QWidget(objectName="root")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        self.setCentralWidget(root)

        layout.addLayout(self._build_header())
        layout.addWidget(self._build_queue_card(), 1)
        layout.addLayout(self._build_options_row())
        layout.addLayout(self._build_footer())

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start)
        self.add_row()
        self._set_status("Add one or more links, then press Transcribe.", MUTED)
        self._prefill_from_clipboard()

    # ---------------------------------------------------------------- layout

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        logo = SmokingMomo(LOGO_SCALE)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.setSpacing(6)
        text.addStretch(1)
        text.addWidget(QLabel(APP_NAME.upper(), objectName="appTitle"))
        text.addWidget(QLabel("Save YouTube transcripts as Markdown files.", objectName="muted"))
        text.addStretch(1)
        row.addWidget(logo, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addLayout(text, 1)
        return row

    def _build_queue_card(self) -> QFrame:
        card = QFrame(objectName="panel")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(16, 14, 16, 12)
        inner.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(QLabel("VIDEOS", objectName="sectionTitle"))
        self.queue_count = QLabel(objectName="muted")
        head.addWidget(self.queue_count)
        head.addStretch(1)
        head.setSpacing(10)
        clear = QPushButton("Clear finished")
        clear.setToolTip("Remove finished and skipped videos from the list")
        paste = QPushButton("Paste links")
        paste.setToolTip("Add every YouTube link on your clipboard")
        add = QPushButton("+ Add video", objectName="add")
        add.setToolTip("Add another link row (or press Enter in the last row)")
        for button in (clear, paste, add):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            head.addWidget(button)
        clear.clicked.connect(self._clear_finished)
        paste.clicked.connect(self._paste_many)
        add.clicked.connect(lambda: self.add_row(focus=True))
        inner.addLayout(head)

        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(4)
        self.rows_box.addStretch(1)
        holder = QWidget()
        holder.setLayout(self.rows_box)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(holder)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner.addWidget(self.scroll, 1)
        return card

    def _build_options_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.timestamps = QCheckBox("Timestamps")
        self.timestamps.setChecked(self.settings.value("timestamps_v2", False, type=bool))
        self.timestamps.setToolTip("Start each paragraph with a plain [mm:ss] marker")
        self.lang_edit = QLineEdit(self.settings.value("languages", DEFAULT_LANGUAGES, type=str), objectName="lang")
        self.lang_edit.setFixedWidth(90)
        self.lang_edit.setToolTip('Preferred caption languages, e.g. "en" or "pt, en". Falls back to what the video has.')
        self.folder_label = QLabel(objectName="muted")
        self.folder_label.setFixedWidth(FOLDER_LABEL_WIDTH + 8)
        change = QPushButton("Change", objectName="small")
        open_folder = QPushButton("Open folder", objectName="small")
        for button in (change, open_folder):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(self._choose_folder)
        open_folder.clicked.connect(self._open_folder)
        self._set_folder(Path(self.settings.value("folder", self._default_folder(), type=str)))

        row.addWidget(self.timestamps)
        row.addSpacing(8)
        row.addWidget(QLabel("Language", objectName="muted"))
        row.addWidget(self.lang_edit)
        row.addStretch(1)
        row.addWidget(QLabel("Save to", objectName="muted"))
        row.addWidget(self.folder_label)
        row.addWidget(change)
        row.addWidget(open_folder)
        return row

    def _build_footer(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(10)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.hide()
        column.addWidget(self.progress)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop)
        self.start_button = QPushButton("TRANSCRIBE", objectName="primary")
        self.start_button.setToolTip("Ctrl+Enter")
        self.start_button.clicked.connect(self.start)
        for button in (self.stop_button, self.start_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.status, 1)
        row.addWidget(self.stop_button)
        row.addWidget(self.start_button)
        column.addLayout(row)
        return column

    # ----------------------------------------------------------- queue rows

    def add_row(self, url: str = "", focus: bool = False) -> QueueRow | None:
        if len(self.rows) >= MAX_QUEUE_ROWS:
            self._set_status(f"The queue holds at most {MAX_QUEUE_ROWS} videos.", ERROR)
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
        self.queue_count.setText(count_label(sum(1 for r in self.rows if r.url()), "link"))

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
        self._set_status(f"Added {count_label(added, 'link')}.", MUTED)

    def _paste_many(self) -> None:
        links = extract_links(QGuiApplication.clipboard().text())
        if not links:
            self._set_status("No YouTube links found on the clipboard.", ERROR)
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

    # ------------------------------------------------------------------ run

    def start(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        jobs: list[Job] = []
        seen: set[str] = set()
        for row in self.rows:
            if row.state == "done" or not row.url():
                continue
            try:
                video_id = extract_video_id(row.url())
            except MonkScribeError:
                row.set_state("failed", "Not a YouTube link")
                continue
            if video_id in seen:
                row.set_state("skipped", "Duplicate")
                continue
            seen.add(video_id)
            row.set_state("queued", "Waiting")
            jobs.append(Job(row.row_id, row.url()))
        if not jobs:
            self._set_status("Add at least one YouTube link.", ERROR)
            return
        if not self._cooldown_allows_start(jobs):
            return

        languages = [code.strip() for code in self.lang_edit.text().split(",") if code.strip()]
        self.settings.setValue("languages", ", ".join(languages))
        self.settings.setValue("timestamps_v2", self.timestamps.isChecked())

        self.run_total, self.run_finished, self.run_saved = len(jobs), 0, 0
        self.run_blocked = False
        self.progress.setRange(0, self.run_total)
        self.progress.setValue(0)
        self.progress.show()
        self._set_running(True)
        self._update_progress()

        self.worker = BatchWorker(jobs, self.folder, languages, self.timestamps.isChecked())
        self.worker.item_started.connect(self._on_item_started)
        self.worker.item_info.connect(self._on_item_info)
        self.worker.item_done.connect(self._on_item_done)
        self.worker.item_failed.connect(self._on_item_failed)
        self.worker.cooling_down.connect(self._on_cooling_down)
        self.worker.gave_up.connect(self._on_gave_up)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

    def _cooldown_allows_start(self, jobs: list[Job]) -> bool:
        """After a recent block, ask for a second press instead of hitting YouTube again right away."""
        left = block_cooldown_left(self.settings.value("blocked_at", 0.0, type=float), time.time())
        if left <= 0 or self._insist_until > time.time():
            self._insist_until = 0.0
            return True
        for row in self.rows:
            if row.state == "queued":
                row.set_state("idle", "")
        self._insist_until = time.time() + INSIST_WINDOW_SECONDS
        minutes = max(1, round(left / 60))
        self._set_status(
            f"YouTube blocked your network recently. Waiting about {minutes} more min avoids a longer block. "
            "Press Transcribe again to try anyway.",
            YELLOW,
        )
        return False

    def _stop(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.stop_button.setEnabled(False)
            self._set_status("Stopping after the current video…", MUTED)

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def _row(self, row_id: int) -> QueueRow | None:
        return next((r for r in self.rows if r.row_id == row_id), None)

    def _update_progress(self) -> None:
        self.progress.setValue(self.run_finished)
        self._set_status(f"Transcribing {min(self.run_finished + 1, self.run_total)} of {self.run_total}…", MUTED)

    def _on_item_started(self, row_id: int) -> None:
        row = self._row(row_id)
        if row:
            row.set_state("running", "Working…")
            self.scroll.ensureWidgetVisible(row)

    def _on_item_info(self, row_id: int, info, thumbnail: bytes | None) -> None:
        row = self._row(row_id)
        if row:
            row.set_info(info.title, thumbnail)

    def _on_item_done(self, row_id: int, transcript, path: Path) -> None:
        self.settings.setValue("blocked_at", 0.0)
        self.run_finished += 1
        self.run_saved += 1
        words = sum(len(s.text.split()) for s in transcript.snippets)
        last = transcript.snippets[-1]
        row = self._row(row_id)
        if row:
            row.set_done(path, f"{words:,} words · {format_timestamp(last.start + last.duration)}")
        self._update_progress()

    def _on_item_failed(self, row_id: int, message: str) -> None:
        self.run_finished += 1
        row = self._row(row_id)
        if row:
            row.set_state("failed", "Failed")
            row.thumb.hide()
            row.status.setToolTip(message)
            row.title.setText(message)
            row.title.show()
        self._update_progress()

    def _on_cooling_down(self, row_id: int, seconds_left: int) -> None:
        row = self._row(row_id)
        if row:
            row.set_state("running", f"Retry in {seconds_left}s")
        self._set_status(f"YouTube is rate-limiting your network. Waiting {seconds_left}s before retrying…", YELLOW)

    def _on_gave_up(self, row_id: int, message: str) -> None:
        self.run_blocked = True
        self.settings.setValue("blocked_at", time.time())
        row = self._row(row_id)
        if row:
            row.set_state("failed", "Blocked")
            row.status.setToolTip(message)

    def _on_finished(self) -> None:
        self._set_running(False)
        self.progress.setValue(self.run_finished)
        for row in self.rows:
            if row.state == "queued":
                row.set_state("idle", "")
        if self.run_blocked:
            self._set_status(
                f"Saved {self.run_saved}. YouTube is still blocking your network, so I stopped. "
                "Your list is kept: press Transcribe again later.",
                ERROR,
            )
            return
        failed = self.run_finished - self.run_saved
        summary = f"Saved {self.run_saved} of {self.run_total}."
        if failed:
            summary += f" {failed} failed."
        self._set_status(summary, SUCCESS if self.run_saved else ERROR)
        if not self._empty_rows():
            self.add_row()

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

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(5000)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("monkscribe")
    app.setStyle("Fusion")
    for font_file in sorted(FONTS_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(font_file))
    font = QFont(BODY_FONT)
    font.setPixelSize(BODY_PX)
    font.setStyleStrategy(QFont.StyleStrategy.NoAntialias)
    font.setFeature(QFont.Tag("liga"), 0)
    app.setFont(font)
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

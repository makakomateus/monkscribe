#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "PySide6>=6.7",
#     "youtube-transcript-api>=1.2,<2",
# ]
# ///
"""TubeScribe — paste a YouTube link, get the full transcript as a Markdown file."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QIcon, QPainter, QPainterPath, QPixmap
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
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from tubescribe_core import (
    Transcript,
    TubeScribeError,
    VideoInfo,
    build_markdown,
    extract_video_id,
    fetch_thumbnail,
    fetch_transcript,
    fetch_video_info,
    format_timestamp,
    save_markdown,
)

APP_NAME = "TubeScribe"
# PyInstaller unpacks bundled files to sys._MEIPASS; otherwise use the script folder.
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ICON_PATH = APP_DIR / "assets" / "icon.svg"
THUMB_SIZE = (208, 117)
THUMB_RADIUS = 10
DEFAULT_LANGUAGES = "en"
FOLDER_LABEL_WIDTH = 230
CHECK_PATH = APP_DIR / "assets" / "check.svg"

STYLE = """
* { font-size: 10.5pt; color: #e6e8ee; }
QMainWindow, #root { background: #0e1014; }
#title { font-size: 22pt; font-weight: 700; color: #ffffff; }
#subtitle { color: #8b93a7; }
#card { background: #161920; border: 1px solid #242832; border-radius: 14px; }
#videoTitle { font-size: 13pt; font-weight: 600; color: #ffffff; }
#chip { background: #222632; border-radius: 9px; padding: 3px 9px; color: #b9c0d0; font-size: 9pt; }
#sectionLabel { color: #8b93a7; font-size: 9pt; font-weight: 600; letter-spacing: 1px; }
QLineEdit {
    background: #0e1014; border: 1px solid #2a2f3b; border-radius: 10px;
    padding: 10px 12px; selection-background-color: #ff4d5e;
}
QLineEdit:focus { border: 1px solid #ff4d5e; }
QLineEdit#url { font-size: 11.5pt; padding: 12px 14px; }
QLineEdit#lang { padding: 5px 10px; border-radius: 8px; }
QPushButton {
    background: #222632; border: 1px solid #2c313d; border-radius: 10px; padding: 9px 16px;
}
QPushButton:hover { background: #2a2f3c; }
QPushButton:pressed { background: #1c1f28; }
QPushButton:disabled { color: #5b6273; background: #1a1d25; border-color: #20242d; }
QPushButton#primary {
    background: #ff4d5e; border: none; color: #ffffff; font-weight: 700; padding: 11px 22px;
}
QPushButton#primary:hover { background: #ff6676; }
QPushButton#primary:pressed { background: #e0354a; }
QPushButton#primary:disabled { background: #5a2a31; color: #c9a3a9; }
QPushButton#ghost { background: transparent; border: none; color: #ff7887; padding: 4px 6px; }
QPushButton#ghost:hover { color: #ffa0aa; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator {
    width: 18px; height: 18px; border-radius: 5px; border: 1px solid #3a404e; background: #0e1014;
}
QCheckBox::indicator:checked { background: #ff4d5e; border-color: #ff4d5e; image: url("@CHECK@"); }
QPlainTextEdit {
    background: #0e1014; border: 1px solid #242832; border-radius: 10px; padding: 10px;
    font-family: "JetBrainsMono Nerd Font", "JetBrains Mono", monospace; font-size: 10pt;
    color: #c9cfdc; selection-background-color: #ff4d5e;
}
QProgressBar { background: #1c1f28; border: none; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: #ff4d5e; border-radius: 2px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px; }
QScrollBar::handle:vertical { background: #2c313d; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def rounded_pixmap(data: bytes | None) -> QPixmap:
    width, height = THUMB_SIZE
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.transparent)
    source = QPixmap()
    if data:
        source.loadFromData(data)

    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, width, height, THUMB_RADIUS, THUMB_RADIUS)
    painter.setClipPath(path)
    if source.isNull():
        painter.fillRect(0, 0, width, height, Qt.GlobalColor.black)
    else:
        scaled = source.scaled(
            width,
            height,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result


class FetchWorker(QThread):
    progress = Signal(str)
    info_ready = Signal(object, object)  # VideoInfo, thumbnail bytes | None
    done = Signal(object, object, str)  # Transcript, saved Path, markdown
    failed = Signal(str)

    def __init__(self, url: str, folder: Path, languages: list[str], timestamps: bool) -> None:
        super().__init__()
        self._url = url
        self._folder = folder
        self._languages = languages
        self._timestamps = timestamps

    def run(self) -> None:
        try:
            video_id = extract_video_id(self._url)
            self.progress.emit("Looking up the video…")
            info = fetch_video_info(video_id)
            self.info_ready.emit(info, fetch_thumbnail(video_id))
            self.progress.emit("Downloading the transcript…")
            transcript = fetch_transcript(video_id, self._languages)
            markdown = build_markdown(info, transcript, self._timestamps)
            path = save_markdown(self._folder, info, markdown)
            self.done.emit(transcript, path, markdown)
        except TubeScribeError as exc:
            self.failed.emit(str(exc))
        except OSError as exc:
            self.failed.emit(f"Couldn't save or download: {exc.strerror or exc}")
        except Exception as exc:  # noqa: BLE001 - last-resort guard so the UI never hangs
            self.failed.emit(f"Something unexpected went wrong: {exc}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.worker: FetchWorker | None = None
        self.saved_path: Path | None = None

        self.setWindowTitle(APP_NAME)
        self.resize(860, 760)
        self.setMinimumSize(640, 560)

        root = QWidget(objectName="root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(18)
        self.setCentralWidget(root)

        layout.addLayout(self._build_header())
        layout.addWidget(self._build_input_card())
        layout.addWidget(self._build_video_card())
        layout.addWidget(self._build_preview_card(), 1)
        layout.addLayout(self._build_footer())

        self._show_empty_state()
        self._prefill_from_clipboard()

    # ----------------------------------------------------------------- layout

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)
        icon = QLabel()
        icon.setPixmap(QIcon(str(ICON_PATH)).pixmap(44, 44))
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(QLabel(APP_NAME, objectName="title"))
        text.addWidget(QLabel("Paste a YouTube link. Get the whole transcript as a Markdown file.", objectName="subtitle"))
        row.addWidget(icon)
        row.addLayout(text, 1)
        return row

    def _card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame(objectName="card")
        shadow = QGraphicsDropShadowEffect(blurRadius=28, xOffset=0, yOffset=6)
        shadow.setColor(Qt.GlobalColor.black)
        card.setGraphicsEffect(shadow)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(20, 18, 20, 18)
        inner.setSpacing(12)
        return card, inner

    def _build_input_card(self) -> QFrame:
        card, inner = self._card()

        url_row = QHBoxLayout()
        url_row.setSpacing(10)
        self.url_edit = QLineEdit(objectName="url")
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=…")
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self.start_fetch)
        paste = QPushButton("Paste")
        paste.setCursor(Qt.CursorShape.PointingHandCursor)
        paste.clicked.connect(self._paste)
        self.go_button = QPushButton("Get transcript", objectName="primary")
        self.go_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go_button.clicked.connect(self.start_fetch)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(paste)
        url_row.addWidget(self.go_button)
        inner.addLayout(url_row)

        options = QHBoxLayout()
        options.setSpacing(16)
        self.timestamps = QCheckBox("Timestamps")
        self.timestamps.setChecked(self.settings.value("timestamps", True, type=bool))
        self.timestamps.setToolTip("Start each paragraph with a clickable [mm:ss] link to that moment in the video")

        lang_label = self._muted("Language")
        self.lang_edit = QLineEdit(self.settings.value("languages", DEFAULT_LANGUAGES, type=str), objectName="lang")
        self.lang_edit.setFixedWidth(110)
        self.lang_edit.setToolTip("Preferred caption languages, e.g. \"en\" or \"pt, en\". Falls back to whatever the video has.")

        self.folder_label = self._muted("")
        self.folder_label.setFixedWidth(FOLDER_LABEL_WIDTH + 8)
        self.folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        change = QPushButton("Change folder", objectName="ghost")
        change.setCursor(Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(self._choose_folder)
        self._set_folder(Path(self.settings.value("folder", self._default_folder(), type=str)))

        options.addWidget(self.timestamps)
        options.addSpacing(6)
        options.addWidget(lang_label)
        options.addWidget(self.lang_edit)
        options.addStretch(1)
        options.addWidget(self._muted("Save to"))
        options.addWidget(self.folder_label)
        options.addWidget(change)
        inner.addLayout(options)
        return card

    def _build_video_card(self) -> QFrame:
        card, inner = self._card()
        row = QHBoxLayout()
        row.setSpacing(18)
        self.thumb = QLabel()
        self.thumb.setFixedSize(*THUMB_SIZE)
        details = QVBoxLayout()
        details.setSpacing(6)
        self.video_title = QLabel(objectName="videoTitle")
        self.video_title.setWordWrap(True)
        self.video_channel = self._muted("")
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_lang = QLabel(objectName="chip")
        self.chip_words = QLabel(objectName="chip")
        self.chip_length = QLabel(objectName="chip")
        for chip in (self.chip_lang, self.chip_words, self.chip_length):
            chips.addWidget(chip)
        chips.addStretch(1)
        details.addStretch(1)
        details.addWidget(self.video_title)
        details.addWidget(self.video_channel)
        details.addSpacing(4)
        details.addLayout(chips)
        details.addStretch(1)
        row.addWidget(self.thumb)
        row.addLayout(details, 1)
        inner.addLayout(row)
        return card

    def _build_preview_card(self) -> QFrame:
        card, inner = self._card()
        head = QHBoxLayout()
        head.addWidget(QLabel("PREVIEW", objectName="sectionLabel"))
        head.addStretch(1)
        self.copy_button = QPushButton("Copy Markdown", objectName="ghost")
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.clicked.connect(self._copy)
        head.addWidget(self.copy_button)
        inner.addLayout(head)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        inner.addWidget(self.preview, 1)
        return card

    def _build_footer(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(10)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        column.addWidget(self.progress)

        row = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.open_file = QPushButton("Open file")
        self.open_folder = QPushButton("Open folder")
        for button in (self.open_file, self.open_folder):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_file.clicked.connect(lambda: self._open(self.saved_path))
        self.open_folder.clicked.connect(lambda: self._open(self.saved_path.parent if self.saved_path else self.folder))
        row.addWidget(self.status, 1)
        row.addWidget(self.open_folder)
        row.addWidget(self.open_file)
        column.addLayout(row)
        return column

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("color: #8b93a7;")
        return label

    # ------------------------------------------------------------------ state

    def _show_empty_state(self) -> None:
        self.thumb.setPixmap(rounded_pixmap(None))
        self.video_title.setText("No video yet")
        self.video_channel.setText("Paste a link above and hit Enter.")
        for chip in (self.chip_lang, self.chip_words, self.chip_length):
            chip.hide()
        self.preview.setPlaceholderText("The Markdown transcript will show up here.")
        self.copy_button.setEnabled(False)
        self.open_file.setEnabled(False)
        self._set_status("Ready.", "#8b93a7")

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(f'<span style="color:{color}">●</span>&nbsp;&nbsp;{text}')

    def _set_busy(self, busy: bool) -> None:
        self.go_button.setEnabled(not busy)
        self.url_edit.setEnabled(not busy)
        self.go_button.setText("Working…" if busy else "Get transcript")
        self.progress.setVisible(busy)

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

    def _prefill_from_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text().strip()
        try:
            extract_video_id(text)
        except TubeScribeError:
            return
        if "/" in text:
            self.url_edit.setText(text)

    # --------------------------------------------------------------- actions

    def _paste(self) -> None:
        self.url_edit.setText(QGuiApplication.clipboard().text().strip())
        self.url_edit.setFocus()

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Save transcripts to", str(self.folder))
        if chosen:
            self._set_folder(Path(chosen))
            self.settings.setValue("folder", chosen)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.preview.toPlainText())
        self._set_status("Markdown copied to clipboard.", "#4ade80")

    def _open(self, path: Path | None) -> None:
        if path is None:
            return
        if path.is_dir():
            path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def start_fetch(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        url = self.url_edit.text().strip()
        try:
            extract_video_id(url)
        except TubeScribeError as exc:
            self._set_status(str(exc), "#f87171")
            self.url_edit.setFocus()
            return

        languages = [code.strip() for code in self.lang_edit.text().split(",") if code.strip()]
        self.settings.setValue("languages", ", ".join(languages))
        self.settings.setValue("timestamps", self.timestamps.isChecked())

        self.saved_path = None
        self.open_file.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.preview.clear()
        self._set_busy(True)

        self.worker = FetchWorker(url, self.folder, languages, self.timestamps.isChecked())
        self.worker.progress.connect(lambda text: self._set_status(text, "#facc15"))
        self.worker.info_ready.connect(self._on_info)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(lambda: self._set_busy(False))
        self.worker.start()

    def _on_info(self, info: VideoInfo, thumbnail: bytes | None) -> None:
        self.thumb.setPixmap(rounded_pixmap(thumbnail))
        self.video_title.setText(info.title)
        self.video_channel.setText(info.channel)

    def _on_done(self, transcript: Transcript, path: Path, markdown: str) -> None:
        self.saved_path = path
        words = sum(len(s.text.split()) for s in transcript.snippets)
        last = transcript.snippets[-1]
        kind = "auto" if transcript.is_generated else "manual"
        self.chip_lang.setText(f"{transcript.language} · {kind}")
        self.chip_words.setText(f"{words:,} words")
        self.chip_length.setText(format_timestamp(last.start + last.duration))
        for chip in (self.chip_lang, self.chip_words, self.chip_length):
            chip.show()
        self.preview.setPlainText(markdown)
        self.copy_button.setEnabled(True)
        self.open_file.setEnabled(True)
        self._set_status(f"Saved <b>{path.name}</b>", "#4ade80")

    def _on_failed(self, message: str) -> None:
        self._set_status(message, "#f87171")

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(3000)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("tubescribe")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    app.setStyleSheet(STYLE.replace("@CHECK@", CHECK_PATH.as_posix()))
    font = QFont(app.font())
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)

    window = MainWindow()
    if "--smoke-test" in sys.argv:
        # Used by the release build: proves the bundle starts and finds its assets.
        import youtube_transcript_api  # noqa: F401 - imported lazily elsewhere, verify it was bundled

        return 0 if not app.windowIcon().isNull() and CHECK_PATH.is_file() else 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

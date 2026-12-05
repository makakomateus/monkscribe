"""Blocking / back-off behaviour, tested with a fake YouTube (no network)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QCoreApplication
from youtube_transcript_api import IpBlocked

import monkscribe
import monkscribe_core as core

APP = QCoreApplication.instance() or QCoreApplication([])


class FakeClient:
    def list(self, video_id):
        raise IpBlocked(video_id)


def test_ip_block_becomes_youtube_blocked_error():
    with pytest.raises(core.YouTubeBlockedError):
        core.fetch_transcript("jNQXAC9IVRw", ["en"], client=FakeClient())


def test_block_cooldown_left():
    assert core.block_cooldown_left(0, 1_000) == 0
    assert core.block_cooldown_left(1_000, 1_000 + 60) == core.BLOCK_COOLDOWN_SECONDS - 60
    assert core.block_cooldown_left(1_000, 1_000 + core.BLOCK_COOLDOWN_SECONDS + 1) == 0
    assert core.block_cooldown_left(5_000, 1_000) == 0  # clock went backwards: don't lock the user out


class Recorder:
    def __init__(self, worker: monkscribe.BatchWorker) -> None:
        self.events: list[tuple] = []
        worker.item_started.connect(lambda row: self.events.append(("started", row)))
        worker.item_done.connect(lambda row, transcript, path: self.events.append(("done", row)))
        worker.item_failed.connect(lambda row, msg: self.events.append(("failed", row)))
        worker.cooling_down.connect(lambda row, left: self.events.append(("cooldown", row, left)))
        worker.gave_up.connect(lambda row, msg: self.events.append(("gave_up", row)))

    def kinds(self) -> list[str]:
        return [e[0] for e in self.events]


@pytest.fixture
def fake_youtube(monkeypatch, tmp_path):
    """Patch the network calls; `outcomes` is a list of exceptions (or None for success) per transcript call."""
    state = {"outcomes": [], "clients": 0, "calls": 0}
    info = core.VideoInfo("jNQXAC9IVRw", "Video", "Channel", "https://www.youtube.com/watch?v=jNQXAC9IVRw")
    transcript = core.Transcript("English", "en", False, (core.Snippet("hi", 0, 1),))

    def fake_client():
        state["clients"] += 1
        return object()

    def fake_fetch(video_id, languages, client=None):
        state["calls"] += 1
        outcome = state["outcomes"].pop(0) if state["outcomes"] else None
        if outcome is not None:
            raise outcome
        return transcript

    monkeypatch.setattr(monkscribe, "new_transcript_client", fake_client)
    monkeypatch.setattr(monkscribe, "fetch_video_info", lambda video_id: info)
    monkeypatch.setattr(monkscribe, "fetch_thumbnail", lambda video_id: None)
    monkeypatch.setattr(monkscribe, "fetch_transcript", fake_fetch)
    monkeypatch.setattr(monkscribe, "save_markdown", lambda folder, info, md: tmp_path / "out.md")
    return state


def make_worker(tmp_path, count: int) -> monkscribe.BatchWorker:
    jobs = [monkscribe.Job(i, "https://youtu.be/jNQXAC9IVRw") for i in range(1, count + 1)]
    return monkscribe.BatchWorker(jobs, tmp_path, ["en"], False, between=0, jitter=0, retry_delays=(2, 2), tick=0.001)


def test_backs_off_then_succeeds(fake_youtube, tmp_path):
    blocked = core.YouTubeBlockedError("blocked")
    fake_youtube["outcomes"] = [blocked, blocked]
    worker = make_worker(tmp_path, 1)
    recorder = Recorder(worker)
    worker.run()
    assert ("cooldown", 1, 2) in recorder.events
    assert recorder.kinds()[-1] == "done"
    assert fake_youtube["calls"] == 3


def test_stops_whole_batch_when_still_blocked(fake_youtube, tmp_path):
    fake_youtube["outcomes"] = [core.YouTubeBlockedError("blocked")] * 10
    worker = make_worker(tmp_path, 3)
    recorder = Recorder(worker)
    worker.run()
    assert ("gave_up", 1) in recorder.events
    assert ("started", 2) not in recorder.events  # the rest of the list is left alone
    assert fake_youtube["calls"] == 3  # first try + two retries, then stop


def test_other_errors_do_not_stop_the_batch(fake_youtube, tmp_path):
    fake_youtube["outcomes"] = [core.MonkScribeError("no captions"), None]
    worker = make_worker(tmp_path, 2)
    recorder = Recorder(worker)
    worker.run()
    assert recorder.kinds() == ["started", "failed", "started", "done"]


def test_one_client_for_the_whole_batch(fake_youtube, tmp_path):
    worker = make_worker(tmp_path, 3)
    worker.run()
    assert fake_youtube["clients"] == 1


def test_stop_during_cooldown_ends_quickly(fake_youtube, tmp_path):
    fake_youtube["outcomes"] = [core.YouTubeBlockedError("blocked")] * 10
    worker = make_worker(tmp_path, 2)
    worker.stop()
    worker.run()
    assert fake_youtube["calls"] == 0

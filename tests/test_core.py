import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tubescribe_core import (
    Snippet,
    Transcript,
    TubeScribeError,
    VideoInfo,
    build_markdown,
    clean_language_name,
    extract_links,
    extract_video_id,
    format_timestamp,
    group_paragraphs,
    pick_transcript,
    sanitize_filename,
    unique_path,
)

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        VID,
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?v={VID}&t=42s&list=abc",
        f"youtube.com/watch?v={VID}",
        f"https://m.youtube.com/watch?v={VID}",
        f"https://music.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}",
        f"https://youtu.be/{VID}?si=xyz",
        f"https://www.youtube.com/shorts/{VID}",
        f"https://www.youtube.com/embed/{VID}",
        f"https://www.youtube.com/live/{VID}?feature=share",
        f"  https://youtu.be/{VID}  ",
    ],
)
def test_extract_video_id_accepts_common_url_shapes(url):
    assert extract_video_id(url) == VID


@pytest.mark.parametrize(
    "bad",
    ["", "hello", "https://vimeo.com/123", "https://www.youtube.com/watch?v=short", "https://evil.com/watch?v=" + VID],
)
def test_extract_video_id_rejects_non_youtube(bad):
    with pytest.raises(TubeScribeError):
        extract_video_id(bad)


def test_sanitize_filename_strips_illegal_characters():
    assert sanitize_filename('What/is "this"?: a <test>|') == "What is this a test"


def test_sanitize_filename_falls_back_and_truncates():
    assert sanitize_filename("///") == "transcript"
    assert len(sanitize_filename("a" * 500)) == 150


def test_unique_path_adds_counter(tmp_path):
    (tmp_path / "Video.md").write_text("x")
    (tmp_path / "Video (2).md").write_text("x")
    assert unique_path(tmp_path, "Video").name == "Video (3).md"


def test_format_timestamp():
    assert format_timestamp(5.9) == "00:05"
    assert format_timestamp(754) == "12:34"
    assert format_timestamp(3725) == "1:02:05"


def test_group_paragraphs_merges_and_unescapes():
    snippets = [Snippet("Hello &amp; welcome\nto the show.", 0, 2), Snippet("Today we talk.", 2, 2)]
    assert group_paragraphs(snippets) == [(0, "Hello & welcome to the show. Today we talk.")]


def test_group_paragraphs_splits_long_text():
    snippets = [Snippet("word " * 20 + "end.", i * 5, 5) for i in range(10)]
    paragraphs = group_paragraphs(snippets)
    assert len(paragraphs) > 1
    assert all(len(text) <= 1000 for _, text in paragraphs)


def test_build_markdown_with_timestamps():
    info = VideoInfo(VID, "My Video", "Chan", f"https://www.youtube.com/watch?v={VID}")
    transcript = Transcript("English", "en", True, (Snippet("Hi there.", 65, 2),))
    md = build_markdown(info, transcript, with_timestamps=True)
    assert md.startswith("# My Video\n")
    assert "English (auto-generated)" in md
    assert "**[01:05]** Hi there." in md
    assert md.count("youtu") == 1  # the video link appears once, in the header


def test_build_markdown_without_timestamps_is_plain_text():
    info = VideoInfo(VID, "My Video", "Chan", f"https://www.youtube.com/watch?v={VID}")
    transcript = Transcript("English", "en", False, (Snippet("Hi there.", 65, 2),))
    md = build_markdown(info, transcript, with_timestamps=False)
    assert md.endswith("## Transcript\n\nHi there.\n")


@dataclass
class FakeTranscript:
    language_code: str
    is_generated: bool


def test_pick_transcript_prefers_language_then_manual():
    options = [FakeTranscript("de", False), FakeTranscript("en", True), FakeTranscript("en-US", False)]
    assert pick_transcript(options, ["en"]) == options[2]
    assert pick_transcript(options, ["fr"]) == options[0]
    assert pick_transcript([], ["en"]) is None


def test_clean_language_name_drops_auto_generated_suffix():
    assert clean_language_name("English (auto-generated)") == "English"
    assert clean_language_name("Portuguese (Brazil)") == "Portuguese (Brazil)"


def test_extract_links_finds_many_links_in_messy_text():
    text = (
        f"watch this https://youtu.be/{VID}, and https://www.youtube.com/watch?v=jNQXAC9IVRw\n"
        f"dupe: youtube.com/watch?v={VID} (shorts: https://youtube.com/shorts/abcdefghijk)."
    )
    assert extract_links(text) == [
        f"https://youtu.be/{VID}",
        "https://www.youtube.com/watch?v=jNQXAC9IVRw",
        "https://youtube.com/shorts/abcdefghijk",
    ]


def test_extract_links_bare_id_and_garbage():
    assert extract_links(VID) == [VID]
    assert extract_links("transcripts and other words") == []
    assert extract_links("https://vimeo.com/123 https://youtube.com/watch?v=bad") == []

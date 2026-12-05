"""Core logic for MonkScribe: URL parsing, transcript fetching and Markdown output.

Kept free of any GUI code so it can be tested and reused from the command line.
"""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
PATH_PREFIXES = ("/shorts/", "/embed/", "/live/", "/v/", "/e/")
HTTP_TIMEOUT_SECONDS = 15
USER_AGENT = "MonkScribe/1.1"

MAX_FILENAME_LENGTH = 150
INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

PARAGRAPH_MIN_CHARS = 350
PARAGRAPH_MAX_CHARS = 900
PARAGRAPH_PAUSE_SECONDS = 2.5
SENTENCE_END = (".", "!", "?", "…")

# After YouTube blocks the network, wait this long before asking again (unless the user insists).
BLOCK_COOLDOWN_SECONDS = 30 * 60


class MonkScribeError(Exception):
    """An error with a message that is safe to show to the user."""


class YouTubeBlockedError(MonkScribeError):
    """YouTube is temporarily refusing transcript requests from this network (rate limit / IP block)."""


@dataclass(frozen=True)
class Snippet:
    text: str
    start: float
    duration: float


@dataclass(frozen=True)
class VideoInfo:
    video_id: str
    title: str
    channel: str
    url: str


@dataclass(frozen=True)
class Transcript:
    language: str
    language_code: str
    is_generated: bool
    snippets: tuple[Snippet, ...]


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def extract_video_id(text: str) -> str:
    """Return the 11-character video id from a YouTube URL or a bare id."""
    candidate = text.strip()
    if VIDEO_ID_RE.match(candidate):
        return candidate

    if "://" not in candidate:
        candidate = "https://" + candidate
    parsed = urllib.parse.urlparse(candidate)
    host = (parsed.hostname or "").lower()

    video_id = ""
    if host in ("youtu.be", "www.youtu.be"):
        video_id = parsed.path.lstrip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        query_id = urllib.parse.parse_qs(parsed.query).get("v", [""])[0]
        if query_id:
            video_id = query_id
        else:
            for prefix in PATH_PREFIXES:
                if parsed.path.startswith(prefix):
                    video_id = parsed.path[len(prefix):].split("/")[0]
                    break

    if not VIDEO_ID_RE.match(video_id):
        raise MonkScribeError("That doesn't look like a YouTube video link.")
    return video_id


LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.|m\.|music\.)?(?:youtube(?:-nocookie)?\.com|youtu\.be)/[^\s<>\"']+",
    re.IGNORECASE,
)


def extract_links(text: str) -> list[str]:
    """Find every YouTube video link in a block of text, in order, without duplicates."""
    links: list[str] = []
    seen: set[str] = set()
    for match in LINK_RE.finditer(text):
        url = match.group(0).rstrip(".,;:)]}")
        try:
            video_id = extract_video_id(url)
        except MonkScribeError:
            continue
        if video_id not in seen:
            seen.add(video_id)
            links.append(url)
    stripped = text.strip()
    if not links and VIDEO_ID_RE.match(stripped):
        links.append(stripped)
    return links


def sanitize_filename(title: str) -> str:
    """Turn a video title into a safe file name (without extension)."""
    cleaned = INVALID_FILENAME_CHARS.sub(" ", title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip(".")
    if len(cleaned) > MAX_FILENAME_LENGTH:
        cleaned = cleaned[:MAX_FILENAME_LENGTH].rstrip()
    return cleaned or "transcript"


def unique_path(folder: Path, stem: str, suffix: str = ".md") -> Path:
    """Return folder/stem.suffix, adding ' (2)', ' (3)'... if it already exists."""
    path = folder / f"{stem}{suffix}"
    counter = 2
    while path.exists():
        path = folder / f"{stem} ({counter}){suffix}"
        counter += 1
    return path


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def group_paragraphs(snippets: tuple[Snippet, ...] | list[Snippet]) -> list[tuple[float, str]]:
    """Merge caption snippets into readable paragraphs.

    A paragraph ends at a sentence boundary once it is long enough, at a long
    pause in speech, or when it gets too long regardless of punctuation.
    """
    paragraphs: list[tuple[float, str]] = []
    parts: list[str] = []
    start = 0.0
    prev_end = None

    for snippet in snippets:
        text = clean_text(snippet.text)
        if not text:
            continue
        pause = prev_end is not None and snippet.start - prev_end > PARAGRAPH_PAUSE_SECONDS
        if parts and pause and len(" ".join(parts)) >= PARAGRAPH_MIN_CHARS // 2:
            paragraphs.append((start, " ".join(parts)))
            parts = []
        if not parts:
            start = snippet.start
        parts.append(text)
        prev_end = snippet.start + snippet.duration

        current = " ".join(parts)
        if (len(current) >= PARAGRAPH_MIN_CHARS and current.endswith(SENTENCE_END)) or len(
            current
        ) >= PARAGRAPH_MAX_CHARS:
            paragraphs.append((start, current))
            parts = []

    if parts:
        paragraphs.append((start, " ".join(parts)))
    return paragraphs


def clean_language_name(name: str) -> str:
    """youtube-transcript-api appends ' (auto-generated)'; we show that separately."""
    return re.sub(r"\s*\(auto-generated\)\s*$", "", name, flags=re.IGNORECASE).strip() or name


def build_markdown(info: VideoInfo, transcript: Transcript, with_timestamps: bool) -> str:
    kind = "auto-generated" if transcript.is_generated else "manual"
    lines = [
        f"# {info.title}",
        "",
        f"- **Channel:** {info.channel}",
        f"- **Video:** <{info.url}>",
        f"- **Transcript:** {transcript.language} ({kind})",
        "",
        "## Transcript",
        "",
    ]
    for start, text in group_paragraphs(transcript.snippets):
        if with_timestamps:
            lines.append(f"**[{format_timestamp(start)}]** {text}")
        else:
            lines.append(text)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def pick_transcript(transcripts: list, preferred: list[str]):
    """Choose the best transcript: preferred language first, manual before auto."""
    preferred = [code.lower() for code in preferred if code]

    def lang_rank(code: str) -> int:
        code = code.lower()
        for index, wanted in enumerate(preferred):
            if code == wanted or code.split("-")[0] == wanted.split("-")[0]:
                return index
        return len(preferred)

    if not transcripts:
        return None
    return min(transcripts, key=lambda t: (lang_rank(t.language_code), t.is_generated))


# --------------------------------------------------------------------------- #
# Network
# --------------------------------------------------------------------------- #


def _http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return response.read()


def fetch_video_info(video_id: str) -> VideoInfo:
    url = f"https://www.youtube.com/watch?v={video_id}"
    oembed = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe="")
    try:
        data = json.loads(_http_get(oembed))
        title = clean_text(data.get("title", "")) or video_id
        channel = clean_text(data.get("author_name", "")) or "Unknown"
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        title, channel = video_id, "Unknown"
    return VideoInfo(video_id=video_id, title=title, channel=channel, url=url)


def fetch_thumbnail(video_id: str) -> bytes | None:
    try:
        return _http_get(f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg")
    except (urllib.error.URLError, TimeoutError):
        return None


def new_transcript_client():
    """One client per batch, so a whole batch shares one connection instead of opening one per video."""
    from youtube_transcript_api import YouTubeTranscriptApi

    return YouTubeTranscriptApi()


def block_cooldown_left(blocked_at: float, now: float) -> float:
    """Seconds left before it's sensible to ask YouTube again after a block (0 when clear)."""
    if blocked_at <= 0 or now < blocked_at:
        return 0.0
    return max(0.0, BLOCK_COOLDOWN_SECONDS - (now - blocked_at))


def fetch_transcript(video_id: str, preferred: list[str], client=None) -> Transcript:
    from youtube_transcript_api import (
        IpBlocked,
        NoTranscriptFound,
        RequestBlocked,
        TranscriptsDisabled,
        VideoUnavailable,
        YouTubeTranscriptApi,
        YouTubeTranscriptApiException,
    )

    try:
        available = list((client or YouTubeTranscriptApi()).list(video_id))
        chosen = pick_transcript(available, preferred)
        if chosen is None:
            raise MonkScribeError("This video has no captions, so there is no transcript to grab.")
        fetched = chosen.fetch()
    except TranscriptsDisabled:
        raise MonkScribeError("Captions are turned off for this video.") from None
    except NoTranscriptFound:
        raise MonkScribeError("No transcript was found for this video.") from None
    except VideoUnavailable:
        raise MonkScribeError("This video is unavailable (private, removed or region-locked).") from None
    except (IpBlocked, RequestBlocked):
        raise YouTubeBlockedError(
            "YouTube is temporarily blocking transcript requests from your network. Try again later."
        ) from None
    except YouTubeTranscriptApiException as exc:
        raise MonkScribeError(f"YouTube refused the request: {type(exc).__name__}") from None

    snippets = tuple(Snippet(s.text, float(s.start), float(s.duration)) for s in fetched.snippets)
    if not snippets:
        raise MonkScribeError("The transcript for this video is empty.")
    return Transcript(
        language=clean_language_name(chosen.language),
        language_code=chosen.language_code,
        is_generated=chosen.is_generated,
        snippets=snippets,
    )


def save_markdown(folder: Path, info: VideoInfo, markdown: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = unique_path(folder, sanitize_filename(info.title))
    path.write_text(markdown, encoding="utf-8")
    return path

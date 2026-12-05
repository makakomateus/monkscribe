"""XP, levels, streaks and achievements. Pure logic: no GUI, no disk access."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field, replace

XP_PER_VIDEO = 50
WORDS_PER_BONUS_XP = 100
WORD_BONUS_CAP = 150
COMBO_BONUS_XP = 15
LEVEL_XP_STEP = 50
LONG_VIDEO_SECONDS = 3600

LEVEL_TITLES = (
    "Banana Rookie",
    "Caption Chimp",
    "Subtitle Spider Monkey",
    "Transcript Tamarin",
    "Library Lemur",
    "Scholar Baboon",
    "Professor Orangutan",
    "Silverback Scribe",
    "Grand Archive Ape",
    "Legendary Monkey Sage",
)


@dataclass(frozen=True)
class Achievement:
    key: str
    emoji: str
    title: str
    description: str


ACHIEVEMENTS = (
    Achievement("first", "🍌", "First Banana", "Transcribe your first video"),
    Achievement("combo3", "🔥", "Combo x3", "Finish 3 videos in one mission"),
    Achievement("combo10", "🏃", "Monkey Marathon", "Finish 10 videos in one mission"),
    Achievement("videos25", "📚", "Bookworm Ape", "Transcribe 25 videos in total"),
    Achievement("words10k", "✍️", "10K Club", "Collect 10,000 words"),
    Achievement("words100k", "🏆", "Word Hoarder", "Collect 100,000 words"),
    Achievement("hour", "⏰", "Hour Power", "Transcribe a video over an hour long"),
    Achievement("polyglot", "🌍", "Polyglot Primate", "Get transcripts in 2 languages"),
    Achievement("streak3", "📅", "On a Roll", "Transcribe on 3 days in a row"),
)
ACHIEVEMENTS_BY_KEY = {a.key: a for a in ACHIEVEMENTS}


@dataclass(frozen=True)
class Stats:
    xp: int = 0
    videos: int = 0
    words: int = 0
    seconds: float = 0.0
    streak: int = 0
    last_day: str = ""
    languages: tuple[str, ...] = ()
    achievements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Reward:
    stats: Stats
    xp_gained: int
    new_level: int | None
    unlocked: tuple[Achievement, ...] = field(default_factory=tuple)


def xp_to_reach(level: int) -> int:
    """Total XP needed to reach a level: 0, 100, 300, 600, 1000, ..."""
    return LEVEL_XP_STEP * (level - 1) * level


def level_for_xp(xp: int) -> int:
    level = 1
    while xp >= xp_to_reach(level + 1):
        level += 1
    return level


def level_progress(xp: int) -> tuple[int, int, int]:
    """Return (level, xp earned inside this level, xp this level needs in total)."""
    level = level_for_xp(xp)
    floor = xp_to_reach(level)
    return level, xp - floor, xp_to_reach(level + 1) - floor


def level_title(level: int) -> str:
    return LEVEL_TITLES[min(level, len(LEVEL_TITLES)) - 1]


def xp_for_video(words: int, mission_count: int) -> int:
    """XP for one finished video. mission_count is 1 for the first success in a mission."""
    word_bonus = min(max(words, 0) // WORDS_PER_BONUS_XP, WORD_BONUS_CAP)
    return XP_PER_VIDEO + word_bonus + COMBO_BONUS_XP * max(mission_count - 1, 0)


def _next_streak(stats: Stats, today: dt.date) -> int:
    if stats.last_day == today.isoformat():
        return max(stats.streak, 1)
    if stats.last_day == (today - dt.timedelta(days=1)).isoformat():
        return stats.streak + 1
    return 1


def _earned(stats: Stats, video_seconds: float, mission_count: int) -> set[str]:
    checks = {
        "first": stats.videos >= 1,
        "combo3": mission_count >= 3,
        "combo10": mission_count >= 10,
        "videos25": stats.videos >= 25,
        "words10k": stats.words >= 10_000,
        "words100k": stats.words >= 100_000,
        "hour": video_seconds >= LONG_VIDEO_SECONDS,
        "polyglot": len(stats.languages) >= 2,
        "streak3": stats.streak >= 3,
    }
    return {key for key, ok in checks.items() if ok}


def record_video(
    stats: Stats,
    words: int,
    seconds: float,
    language_code: str,
    mission_count: int,
    today: dt.date,
) -> Reward:
    """Return the new stats after one transcript was saved, plus what was earned."""
    gained = xp_for_video(words, mission_count)
    language = language_code.split("-")[0].lower()
    languages = stats.languages if language in stats.languages else (*stats.languages, language)
    updated = replace(
        stats,
        xp=stats.xp + gained,
        videos=stats.videos + 1,
        words=stats.words + max(words, 0),
        seconds=stats.seconds + max(seconds, 0.0),
        streak=_next_streak(stats, today),
        last_day=today.isoformat(),
        languages=languages,
    )
    new_keys = [
        a.key for a in ACHIEVEMENTS if a.key in _earned(updated, seconds, mission_count) and a.key not in stats.achievements
    ]
    updated = replace(updated, achievements=(*stats.achievements, *new_keys))
    old_level, new_level = level_for_xp(stats.xp), level_for_xp(updated.xp)
    return Reward(
        stats=updated,
        xp_gained=gained,
        new_level=new_level if new_level > old_level else None,
        unlocked=tuple(ACHIEVEMENTS_BY_KEY[k] for k in new_keys),
    )


def stats_to_json(stats: Stats) -> str:
    return json.dumps(asdict(stats))


def stats_from_json(text: str) -> Stats:
    """Parse saved stats; anything missing or malformed falls back to a fresh start."""
    try:
        data = json.loads(text)
        return Stats(
            xp=max(int(data.get("xp", 0)), 0),
            videos=max(int(data.get("videos", 0)), 0),
            words=max(int(data.get("words", 0)), 0),
            seconds=max(float(data.get("seconds", 0.0)), 0.0),
            streak=max(int(data.get("streak", 0)), 0),
            last_day=str(data.get("last_day", "")),
            languages=tuple(str(x) for x in data.get("languages", ())),
            achievements=tuple(str(x) for x in data.get("achievements", ()) if x in ACHIEVEMENTS_BY_KEY),
        )
    except (ValueError, TypeError, AttributeError):
        return Stats()

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gamification import (
    Stats,
    level_for_xp,
    level_progress,
    level_title,
    record_video,
    stats_from_json,
    stats_to_json,
    xp_for_video,
    xp_to_reach,
)

DAY = dt.date(2026, 12, 5)


def test_level_curve():
    assert [xp_to_reach(n) for n in range(1, 6)] == [0, 100, 300, 600, 1000]
    assert level_for_xp(0) == 1
    assert level_for_xp(99) == 1
    assert level_for_xp(100) == 2
    assert level_for_xp(1000) == 5
    assert level_progress(150) == (2, 50, 200)


def test_level_title_caps_at_last():
    assert level_title(1) == "Banana Rookie"
    assert level_title(999) == "Legendary Monkey Sage"


def test_xp_for_video_includes_word_bonus_and_combo():
    assert xp_for_video(0, 1) == 50
    assert xp_for_video(6765, 1) == 50 + 67
    assert xp_for_video(10**9, 1) == 50 + 150
    assert xp_for_video(0, 3) == 50 + 30


def test_first_video_unlocks_first_banana_and_does_not_mutate():
    start = Stats()
    reward = record_video(start, 6765, 1876, "en", 1, DAY)
    assert start == Stats()
    assert reward.xp_gained == 117
    assert reward.new_level == 2
    assert [a.key for a in reward.unlocked] == ["first"]
    assert reward.stats.videos == 1 and reward.stats.streak == 1


def test_combo_hour_and_polyglot():
    stats = Stats()
    keys = []
    for n, lang in enumerate(["en", "en-US", "pt"], start=1):
        reward = record_video(stats, 100, 4000 if n == 2 else 60, lang, n, DAY)
        stats = reward.stats
        keys += [a.key for a in reward.unlocked]
    assert keys == ["first", "hour", "combo3", "polyglot"]
    assert stats.languages == ("en", "pt")


def test_achievement_unlocks_only_once():
    stats = record_video(Stats(), 10, 10, "en", 1, DAY).stats
    assert record_video(stats, 10, 10, "en", 1, DAY).unlocked == ()


def test_streak_counts_consecutive_days_and_resets():
    stats = Stats()
    for offset in range(3):
        stats = record_video(stats, 10, 10, "en", 1, DAY + dt.timedelta(days=offset)).stats
    assert stats.streak == 3
    assert "streak3" in stats.achievements
    stats = record_video(stats, 10, 10, "en", 1, DAY + dt.timedelta(days=10)).stats
    assert stats.streak == 1


def test_stats_json_round_trip_and_garbage():
    stats = record_video(Stats(), 500, 100, "en", 1, DAY).stats
    assert stats_from_json(stats_to_json(stats)) == stats
    assert stats_from_json("not json") == Stats()
    assert stats_from_json('{"xp": -5, "achievements": ["first", "bogus"]}') == Stats(achievements=("first",))

import random

from nostalgiabox.channel import (
    BroadcastSchedule,
    Channel,
    ChannelLineup,
    build_lineup,
    detect_season,
    scan_episodes,
)
from nostalgiabox.config import config_from_dict
from tests.helpers import make_show


def _channel(tmp_path, name="arthur", episodes=4, **kw):
    folder = make_show(tmp_path, name, episodes)
    from nostalgiabox.config import ChannelConfig

    cfg = ChannelConfig(number=kw.pop("number", 3), name=name, path=folder)
    eps = scan_episodes(folder, [".mp4"])
    return Channel(cfg, eps, rng=random.Random(0), **kw)


def test_scan_episodes_sorted_and_filtered(tmp_path):
    folder = make_show(tmp_path, "arthur", 3)
    (folder / "notes.txt").write_text("nope")
    (folder / ".DS_Store").write_bytes(b"")
    eps = scan_episodes(folder, [".mp4"])
    assert [p.name for p in eps] == [
        "arthur_ep01.mp4",
        "arthur_ep02.mp4",
        "arthur_ep03.mp4",
    ]


def test_detect_season():
    assert detect_season("Arthur S06E01.mp4") == 6
    assert detect_season("arthur.s6e12.mkv") == 6
    assert detect_season("Season 12/ep03.mp4") == 12
    assert detect_season("Arthur 6x05.mp4") == 6
    assert detect_season("Arthurs Perfect Christmas.mp4") is None


def test_scan_exclude_globs(tmp_path):
    folder = tmp_path / "arthur"
    (folder / "Season 1").mkdir(parents=True)
    (folder / "Specials").mkdir(parents=True)
    (folder / "Season 1" / "S01E01.mp4").write_bytes(b"")
    (folder / "Specials" / "Arthur Special.mp4").write_bytes(b"")
    eps = scan_episodes(folder, [".mp4"], exclude=["*special*"])
    names = [p.name for p in eps]
    assert names == ["S01E01.mp4"]


def test_scan_exclude_seasons(tmp_path):
    folder = tmp_path / "arthur"
    folder.mkdir()
    for s in (1, 5, 6, 7, 25):
        (folder / f"Arthur S{s:02d}E01.mp4").write_bytes(b"")
    eps = scan_episodes(folder, [".mp4"], exclude_seasons=set(range(6, 26)))
    seasons = sorted(detect_season(p.name) for p in eps)
    assert seasons == [1, 5]  # 6..25 removed


def test_build_lineup_applies_channel_excludes(tmp_path):
    folder = tmp_path / "arthur"
    folder.mkdir()
    (folder / "Arthur S01E01.mp4").write_bytes(b"")
    (folder / "Arthur S06E01.mp4").write_bytes(b"")
    (folder / "Arthur Special.mp4").write_bytes(b"")
    cfg = config_from_dict(
        {
            "channels": [
                {
                    "number": 3,
                    "name": "Arthur",
                    "path": str(folder),
                    "exclude": ["*special*"],
                    "exclude_seasons": ["6-25"],
                }
            ]
        }
    )
    lineup = build_lineup(cfg)
    eps = list(lineup)[0].episodes
    assert [p.name for p in eps] == ["Arthur S01E01.mp4"]


def test_scan_recursive(tmp_path):
    base = tmp_path / "show"
    (base / "season1").mkdir(parents=True)
    (base / "season2").mkdir(parents=True)
    (base / "season1" / "a.mp4").write_bytes(b"")
    (base / "season2" / "b.mp4").write_bytes(b"")
    assert len(scan_episodes(base, [".mp4"], recursive=True)) == 2
    assert len(scan_episodes(base, [".mp4"], recursive=False)) == 0


def test_tune_in_random_plays_from_start(tmp_path):
    ch = _channel(tmp_path, tune_in="random")
    req = ch.tune_in()
    assert req is not None
    assert req.start == 0.0
    assert req.path in ch.episodes


def test_advance_continues_shuffle(tmp_path):
    ch = _channel(tmp_path, episodes=4, tune_in="random")
    seen = {ch.tune_in().path}
    for _ in range(3):
        seen.add(ch.advance().path)
    assert len(seen) == 4  # every episode shown before repeats


def test_start_offset_fixed(tmp_path):
    ch = _channel(tmp_path, tune_in="random", start_offset_min=5.0, start_offset_max=5.0)
    assert ch.tune_in().start == 5.0
    assert ch.advance().start == 5.0


def test_start_offset_range(tmp_path):
    ch = _channel(tmp_path, tune_in="random", start_offset_min=6.0, start_offset_max=10.0)
    starts = [ch.tune_in().start for _ in range(20)] + [ch.advance().start for _ in range(20)]
    assert all(6.0 <= s <= 10.0 for s in starts)
    assert len(set(round(s, 3) for s in starts)) > 1  # actually varies


def test_resume_mode_remembers_position(tmp_path):
    ch = _channel(tmp_path, tune_in="resume")
    first = ch.tune_in()
    ch.remember(first.path, 123.5)
    again = ch.tune_in()
    assert again.path == first.path
    assert again.start == 123.5


def test_empty_channel_returns_none(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    from nostalgiabox.config import ChannelConfig

    ch = Channel(ChannelConfig(number=9, name="Empty", path=folder), [])
    assert ch.is_empty
    assert ch.tune_in() is None
    assert ch.advance() is None


def test_broadcast_schedule_positions():
    from pathlib import Path

    eps = [Path("a.mp4"), Path("b.mp4"), Path("c.mp4")]
    durs = [100.0, 200.0, 300.0]
    sched = BroadcastSchedule(eps, durs, epoch=0.0, rng=random.Random(0))
    # At t=0 we are at the start of the first item in the (shuffled) order.
    first = sched.at(0.0)
    assert first.start == 0.0
    # The schedule is a loop of total length 600s; t=600 == t=0.
    assert sched.at(600.0).path == first.path
    # 50s into the cycle we should still be within the first item, offset 50.
    assert sched.at(50.0).start == 50.0


def test_broadcast_tune_in_uses_real_time(tmp_path, monkeypatch):
    # Force probe_duration to a known value so we don't need ffprobe/real media.
    import nostalgiabox.channel as channel_mod

    monkeypatch.setattr(channel_mod, "probe_duration", lambda p: 60.0)
    ch = _channel(tmp_path, episodes=3, tune_in="broadcast")
    # Thirty seconds of wall clock is thirty seconds further into the schedule.
    r1 = ch.tune_in(now=0.0)
    r2 = ch.tune_in(now=30.0)
    assert r2.start - r1.start == 30.0


def test_a_channel_has_been_broadcasting_before_you_ever_tune_in(tmp_path, monkeypatch):
    """The illusion the whole mode exists for, and it used to be broken.

    The schedule was built lazily with ``epoch=now``, so a channel started its
    running order the instant you first landed on it - every channel opened at
    the top of a programme, once each, in the order you happened to visit them.
    Brian caught it on the television: "when i go to a new channel, it starts
    its episode anew".

    What has to be true instead is that the position depends on the WALL CLOCK
    and nothing else - so a channel built only now reports exactly what a
    channel built an hour ago would.
    """
    import nostalgiabox.channel as channel_mod

    monkeypatch.setattr(channel_mod, "probe_duration", lambda p: 60.0)

    watched_early = _channel(tmp_path, episodes=3, tune_in="broadcast")
    watched_early.tune_in(now=1000.0)          # schedule built here

    never_watched = _channel(tmp_path, episodes=3, tune_in="broadcast")

    # Built at completely different moments; they must agree about NOW.
    assert (
        never_watched.tune_in(now=5000.0).start
        == watched_early.tune_in(now=5000.0).start
    )


def test_lineup_navigation(tmp_path):
    for n in ("a", "b", "c"):
        make_show(tmp_path, n, 1)
    cfg = config_from_dict(
        {
            "shuffle_seed": 1,
            "channels": [
                {"number": 2, "name": "A", "path": str(tmp_path / "a")},
                {"number": 4, "name": "B", "path": str(tmp_path / "b")},
                {"number": 7, "name": "C", "path": str(tmp_path / "c")},
            ],
        }
    )
    lineup = build_lineup(cfg)
    assert lineup.numbers == [2, 4, 7]
    assert lineup.current.number == 2
    assert lineup.up().number == 4
    assert lineup.up().number == 7
    assert lineup.up().number == 2  # wraps
    assert lineup.down().number == 7  # wraps back
    assert lineup.select_number(4).number == 4
    assert lineup.select_number(99) is None
    assert lineup.has_number(7)


def test_lineup_sorted_by_number(tmp_path):
    for n in ("a", "b"):
        make_show(tmp_path, n, 1)
    cfg = config_from_dict(
        {
            "channels": [
                {"number": 9, "name": "Nine", "path": str(tmp_path / "a")},
                {"number": 3, "name": "Three", "path": str(tmp_path / "b")},
            ]
        }
    )
    lineup = build_lineup(cfg)
    assert lineup.numbers == [3, 9]


# -- per-channel tune_in ------------------------------------------------------


def test_channel_inherits_the_global_tune_in(tmp_path):
    from nostalgiabox.channel import build_lineup
    from nostalgiabox.config import config_from_dict
    from tests.helpers import make_show

    make_show(tmp_path, "dragon", 3)
    cfg = config_from_dict({
        "tune_in": "broadcast",
        "channels": [{"number": 2, "path": str(tmp_path / "dragon")}],
    })
    assert build_lineup(cfg).current.tune_in_mode == "broadcast"


def test_a_channel_can_override_the_global_tune_in(tmp_path):
    from nostalgiabox.channel import build_lineup
    from nostalgiabox.config import config_from_dict
    from tests.helpers import make_show

    make_show(tmp_path, "dragon", 3)
    make_show(tmp_path, "films", 3)
    cfg = config_from_dict({
        "tune_in": "broadcast",
        "channels": [
            {"number": 2, "path": str(tmp_path / "dragon")},
            {"number": 10, "name": "Movies", "path": str(tmp_path / "films"),
             "tune_in": "resume"},
        ],
    })
    lineup = build_lineup(cfg)
    modes = {ch.number: ch.tune_in_mode for ch in lineup}
    assert modes == {2: "broadcast", 10: "resume"}


def test_bad_per_channel_tune_in_is_rejected(tmp_path):
    import pytest as _pytest
    from nostalgiabox.config import ConfigError, config_from_dict
    from tests.helpers import make_show

    make_show(tmp_path, "dragon", 2)
    with _pytest.raises(ConfigError, match="tune_in"):
        config_from_dict({
            "channels": [{"number": 2, "path": str(tmp_path / "dragon"),
                          "tune_in": "sideways"}],
        })


# --------------------------------------------------------------------------
# Asking a channel what it would play, without playing it
# --------------------------------------------------------------------------
# The guide asks every channel this so a tile can show the programme you would
# actually GET. It must disturb nothing: no episode drawn from the bag, no
# resume position spent, no broadcast schedule built.


def test_peek_next_names_what_tuning_in_would_play(tmp_path):
    channel = _channel(tmp_path, tune_in="random")
    assert channel.peek_next() == channel.tune_in().path


def test_peek_next_does_not_consume_the_episode(tmp_path):
    channel = _channel(tmp_path, tune_in="random")
    channel.peek_next()
    channel.peek_next()
    assert channel.peek_next() == channel.tune_in().path


def test_peek_next_on_a_resume_channel_names_where_you_left_off(tmp_path):
    channel = _channel(tmp_path, tune_in="resume")
    episode = channel.episodes[2]
    channel.remember(episode, 90.0)
    assert channel.peek_next() == episode


def test_peek_next_on_a_resume_channel_with_nothing_remembered_falls_back(tmp_path):
    channel = _channel(tmp_path, tune_in="resume")
    assert channel.peek_next() in channel.episodes


def test_peek_next_on_an_empty_channel_is_none(tmp_path):
    from nostalgiabox.config import ChannelConfig

    folder = tmp_path / "empty"
    folder.mkdir()
    channel = Channel(ChannelConfig(number=9, name="Empty", path=folder), [])
    assert channel.peek_next() is None


def test_peek_next_on_a_broadcast_channel_names_what_is_airing(tmp_path, monkeypatch):
    # It used to refuse to build the schedule (too slow before durations were
    # cached), so the guide showed one show and tuning in played another.
    # Since 2026-09-04 (2a76474) it builds it, and the two must agree.
    import nostalgiabox.channel as channel_mod

    monkeypatch.setattr(channel_mod.time, "time", lambda: 1_000_000.0)
    channel = _channel(tmp_path, tune_in="broadcast")
    assert channel.peek_next() == channel.tune_in().path


# --- weighted_replay (flat "shuffle" mode) ------------------------------


def _multi_show_channel(tmp_path, sizes: dict, **kw):
    """A channel folder holding one subfolder per show, given {name: episode_count}."""
    from nostalgiabox.config import ChannelConfig

    root = tmp_path / "chan"
    root.mkdir()
    for name, n in sizes.items():
        make_show(root, name, n)
    cfg = ChannelConfig(number=3, name="chan", path=root)
    eps = scan_episodes(root, [".mp4"])
    return Channel(cfg, eps, rng=random.Random(0), **kw)


def test_weighted_replay_off_by_default_leaves_the_pool_1to1(tmp_path):
    ch = _multi_show_channel(tmp_path, {"big": 30, "small": 5})
    assert ch._bag.peek_remaining() == len(ch.episodes)


def test_weighted_replay_duplicates_small_shows_in_the_flat_pool(tmp_path):
    # "small" (5 eps, under 20) gets weight 3; "mid" (30 eps, 20-59) gets 2.
    ch = _multi_show_channel(tmp_path, {"mid": 30, "small": 5}, weighted_replay=True)
    assert ch._bag.peek_remaining() == 30 * 2 + 5 * 3


def test_weighted_replay_reaches_broadcast_mode_too(tmp_path, monkeypatch):
    """The box's actual tune_in mode - broadcast builds its OWN schedule from
    self.episodes rather than going through ShuffleBag/ShowOrder, so this is
    the case that matters for what Brian actually sees on the television."""
    import nostalgiabox.channel as channel_mod

    monkeypatch.setattr(channel_mod, "probe_duration", lambda p: 60.0)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    plain = _multi_show_channel(tmp_path / "a", {"mid": 30, "small": 5}, tune_in="broadcast")
    weighted = _multi_show_channel(
        tmp_path / "b", {"mid": 30, "small": 5}, tune_in="broadcast", weighted_replay=True
    )
    plain.tune_in(now=0.0)
    weighted.tune_in(now=0.0)
    # Plain: 35 episodes once each. Weighted: mid x2 + small x3 = 75.
    assert len(plain._broadcast._episodes) == 35
    assert len(weighted._broadcast._episodes) == 75

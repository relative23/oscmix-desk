"""One reported state each, and the line of config, or the omission, it has to become.

test_dump_limits.py holds what may not be exported at all and test_dump_sections.py the round
trip of whole files. Here are the rules in between: aliases of a linked pair, what the journal
may add, and that everything which is no setting stays a comment of the file.
"""

import pytest

from oscmix_desk import dump
from oscmix_desk.config import load_config
from oscmix_desk.devices import UCX2
from oscmix_desk.model import ChannelSetting, Config, GlobalSetting

AT = "2026-12-23T10:00:00Z"


def linked(*paths):
    return {"/%s/stereo" % path: (1,) for path in paths}


def shape(routes):
    return [(*route.source, route.output, route.level, route.pan) for route in routes]


@pytest.mark.parametrize("kind", ["input", "playback"])
def test_a_balance_reported_under_either_channel_is_the_pair_s_one_route(kind):
    seen = {**linked("output/5", "output/7", kind + "/3"),
            "/mix/7/%s/3" % kind: (-9.0, 0),              # a plain pair before it in the matrix
            "/mix/5/%s/3" % kind: (-6.0, 20), "/mix/6/%s/4" % kind: (-6.0, 20)}
    warnings = []
    routes = dump.routes_from_observed(seen, UCX2, warnings, kind)
    assert shape(routes) == [(kind, (3, 4), (5, 6), -6.0, 20), (kind, (3, 4), (7, 8), -9.0, 0)]
    assert warnings == []


def test_a_balance_known_from_the_even_channel_alone_is_still_the_pair_s():
    seen = {**linked("output/5", "input/3"), "/mix/6/input/4": (-6.0, -35)}
    assert shape(dump.routes_from_observed(seen, UCX2)) == [("input", (3, 4), (5, 6), -6.0, -35)]


def test_two_balances_for_one_pair_name_the_pair_and_leave_the_next_one():
    seen = {**linked("output/5", "output/7", "input/3"),
            "/mix/5/input/3": (-6.0, 20), "/mix/6/input/4": (-6.0, 30),
            "/mix/8/input/4": (-9.0, 10)}
    warnings = []
    assert shape(dump.routes_from_observed(seen, UCX2, warnings)) == [
        ("input", (3, 4), (7, 8), -9.0, 10)]
    (warning,) = warnings
    assert warning.startswith("/mix/5/input/3: ")


def test_a_pan_one_step_outside_its_range_is_no_pan():
    seen = {**linked("output/5", "input/1"), "/mix/5/input/1": (-6.0, -101)}
    warnings = []
    assert dump.routes_from_observed(seen, UCX2, warnings) == ()
    assert len(warnings) == 1


def test_a_balance_near_silence_is_kept_until_its_level_would_round_to_mute():
    seen = {**linked("output/5", "output/7", "input/1"),
            "/mix/5/input/1": (-64.97, 20), "/mix/7/input/1": (-64.6, 20)}
    warnings = []
    assert shape(dump.routes_from_observed(seen, UCX2, warnings)) == [
        ("input", (1, 2), (7, 8), -64.6, 20)]
    (warning,) = warnings
    assert warning.startswith("/mix/5/input/1: ")


def test_a_mono_route_carries_a_level_the_config_spells_in_tenths():
    seen = {"/output/5/stereo": (0,), "/input/1/stereo": (0,), "/mix/5/input/1": (-12.34, 0)}
    assert shape(dump.routes_from_observed(seen, UCX2)) == [("input", (1,), (5,), -12.3, 0)]


def test_a_panned_mono_cell_is_named_as_what_no_route_can_say():
    seen = {"/output/5/stereo": (0,), "/input/1/stereo": (0,), "/mix/5/input/1": (-6.0, 40)}
    warnings = []
    assert dump.routes_from_observed(seen, UCX2, warnings) == ()
    (warning,) = warnings
    path, reason = warning.split(": ", 1)
    assert path == "/mix/5/input/1"
    assert reason != "None; omitted"


def journal(cells):
    return {path: ("fi" if len(args) > 1 else "i", args, AT) for path, args in cells.items()}


def test_a_journal_s_output_link_is_not_the_device_s_word():
    """The device did not report the link of output 3/4: the route on it is named, not guessed."""
    cells = {**linked("playback/1", "output/3"), "/mix/3/playback/1": (-6.0, 0)}
    warnings = []
    state = dump.written_state(journal(cells), {}, UCX2, "j", warnings)
    assert state.routes == ()
    (warning,) = warnings
    assert warning.startswith("/mix/3/playback/1: ")


def test_a_playback_link_is_taken_from_the_journal_whatever_a_report_says():
    """The backend answers a read with its own view of the playback links; no device said it."""
    cells = {**linked("playback/1"), "/mix/3/playback/1": (-6.0, 25)}
    reported = {"/output/3/stereo": (1,), "/playback/1/stereo": (0,)}
    state = dump.written_state(journal(cells), reported, UCX2, "j")
    assert shape(state.routes) == [("playback", (1, 2), (3, 4), -6.0, 25)]


SPLIT = {**linked("playback/3"), "/mix/3/playback/3": (6.0206, -100),
         "/mix/4/playback/3": (6.0206, 100), "/playback/7/mute": (1,), "/playback/8/mute": (0,)}


def test_the_written_part_is_config_and_comments_and_nothing_else(tmp_path):
    state = dump.written_state(journal(SPLIT), {"/output/3/stereo": (0,)}, UCX2, "j")
    text = dump.render_config(Config(device_name=UCX2.name), UCX2, (), state)
    assert ("[route:pb3-4-out3-4-split]\nplayback = 3/4\noutput = 3/4\nlevel = 0.0\n"
            "stereo = false\n") in text
    assert "# [playback:7]\n# mute = true   # written %s\n" % AT in text
    assert text.endswith("# [playback:8]\n# mute = false   # written %s\n" % AT)
    path = tmp_path / "routing.conf"
    path.write_text(text)
    config = load_config(path, strict=True)
    assert [(route.source, route.stereo) for route in config.routes] == [
        (("playback", (3, 4)), False)]
    assert config.channels == (), "a mute stays a comment"


def test_a_mute_without_a_time_says_that_its_time_is_unknown():
    text = dump.render_config(Config(device_name=UCX2.name), UCX2, (),
                              dump.WrittenState("j", (), {5: 1}, {}))
    assert text.endswith("# mute = true   # written ?\n")


def test_each_omission_gives_its_own_reason_on_one_line():
    """An empty report and a wrong one are two different faults, for a channel's setting, a
    global one and a journal's mute."""
    channel, common, written = [], [], []
    dump.channels_from_observed({"/input/1/gain": (), "/input/2/gain": (999.0,)}, UCX2, channel)
    dump.globals_from_observed({"/reverb/type": (), "/echo/type": (99, "Nothing")}, UCX2, common)
    dump.written_state({"/playback/1/mute": ("i", (), AT), "/playback/2/mute": ("s", ("x",), AT)},
                       {}, UCX2, "j", written)
    for found, named in ((channel, {"/input/1/gain", "/input/2/gain"}),
                         (common, {"/reverb/type", "/echo/type"}),
                         (written, {"/playback/1/mute", "/playback/2/mute"})):
        reasons = dict(line.split(": ", 1) for line in found)
        assert set(reasons) == named
        assert len(set(reasons.values())) == 2
        assert "None; omitted" not in reasons.values()


def test_a_reason_of_several_lines_stays_one_comment():
    warnings = []
    dump._omitted(warnings, "/input/1/gain", "first\n[route:x]\nplayback = 1/2")
    assert warnings == ["/input/1/gain: first [route:x] playback = 1/2; omitted"]


def test_a_value_that_cannot_be_spelled_becomes_a_comment():
    config = Config(device_name=UCX2.name,
                    channels=(ChannelSetting("input", 1, "gain", float("nan")),))
    text = dump.render_config(config, UCX2)
    assert text == text.rstrip() + "\n", "one line end closes the file"
    (line,) = [line for line in text.splitlines() if "gain" in line]
    assert line.startswith("# gain omitted")


@pytest.mark.parametrize(("value", "spelled"), [
    (True, "true"), (False, "false"), (0.1 + 0.2, "0.3"), (-12.5, "-12.5"), (3, "3"),
    ("Hall", "Hall")])
def test_a_value_no_register_describes_is_spelled_by_its_kind(value, spelled):
    assert dump.render_value(value) == spelled


def test_a_capture_declares_the_remembered_globals_a_dump_only_shows():
    config = Config(device_name=UCX2.name, globals=(GlobalSetting("echo", "volume", -12.5),
                                                    GlobalSetting("echo", "enabled", 1)))
    lines = dump.render_config(config, UCX2).splitlines()
    assert [line for line in lines if line.startswith("# volume = -12.5")]
    assert "volume = -12.5" not in lines
    captured = dump.render_config(config, UCX2, capture=True).splitlines()
    assert "volume = -12.5" in captured
    assert "enabled = true" in captured

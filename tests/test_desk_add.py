"""What the interface holds and a desk file does not say yet: listed as the
file would say it, added without touching what stands there, and a route
that takes the level its sends were moved to."""

from pathlib import Path

import pytest

from oscmix_desk.config import load_config
from oscmix_desk.deskadd import Extra, add_live, save_route, undeclared
from oscmix_desk.deskedit import Place, Saved
from oscmix_desk.errors import ConfigError

ROUTING = """\
# The desk of the studio.
[device]
name = Fireface UCX II

[route:main]
playback = 1/2   ; the computer
output = 1/2
level = 0.0      ; full
volume = -12.0

[route:in3-out5]
input = 7
output = 7
level = -3.0

[eq:input: 3]
enabled = true
band1freq = 80   # low

# The end.
"""

LINKS = {"/input/3/stereo": (0,), "/output/5/stereo": (0,), "/input/9/stereo": (1,),
         "/output/1/stereo": (1,), "/output/9/stereo": (1,), "/output/11/stereo": (0,)}
HELD = {
    **LINKS,
    "/input/1/gain": (40.0,), "/input/1/48v": (1,),
    "/input/3/eq": (1,), "/input/3/eq/band1freq": (80,), "/input/3/eq/band1gain": (-2.5,),
    "/output/3/reflevel": (1, "+13dBu"),
    "/echo/type": (2, "Pong Echo"),
    "/hardware/dspload": (27,),
    "/mix/5/input/3": (-9.0, 0), "/mix/1/input/9": (-6.04, 20), "/mix/1/input/10": (-65.0, 0),
    # Two sides of an unlinked pair at two levels: no route says that.
    "/mix/11/input/9": (0.0, -100), "/mix/12/input/9": (-4.0, 100),
}
WRITTEN = {
    "/playback/9/stereo": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/playback/10/stereo": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/mix/9/playback/9": ("fi", (-7.5, 0), "2026-12-23T18:00:00+01:00"),
    "/mix/1/playback/1": ("fi", (-7.5, 0), "2026-12-23T18:00:00+01:00"),
    "/playback/5/mute": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/playback/6/mute": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/playback/7/mute": ("i", (0,), "2026-12-23T18:00:00+01:00"),
    "/playback/8/mute": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/playback/9/mute": ("i", (1,), "2026-12-23T18:00:00+01:00"),
    "/playback/10/mute": ("i", (0,), "2026-12-23T18:00:00+01:00"),
    # The interface reports it: what was written says nothing of it.
    "/output/4/reflevel": ("i", (1,), "2026-12-23T18:00:00+01:00"),
}
GAIN = Extra(("input:1",), (("gain", "40.0"),), ("/input/1/gain",))
BAND = Extra(("eq:input:3",), (("band1gain", "-2.5"),), ("/input/3/eq/band1gain",))
SEND = Extra(("route:in9-10-out1-2",),
             (("input", "9/10"), ("output", "1/2"), ("level", "-6.0"), ("pan", "20")),
             # The odd channel of a pair says the link for both.
             ("/input/9/stereo", "/output/1/stereo", "/mix/1/input/9"))
MUTE = Extra(("playback:5", "playback:6"), (("mute", "true"),),
             ("/playback/5/mute", "/playback/6/mute"))


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    return path


def test_what_the_desk_does_not_say_is_listed_as_its_file_would_say_it(desk):
    found, left = undeclared(load_config(desk), HELD, WRITTEN)
    assert found == (
        SEND,
        # The name stands in the file for another route already.
        Extra(("route:in3-out5-2",), (("input", "3"), ("output", "5"), ("level", "-9.0")),
              ("/input/3/stereo", "/output/5/stereo", "/mix/5/input/3")),
        Extra(("route:pb9-10-out9-10",),
              (("playback", "9/10"), ("output", "9/10"), ("level", "-7.5")),
              ("/playback/9/stereo", "/output/9/stereo", "/mix/9/playback/9")),
        MUTE, BAND, GAIN,
        Extra(("output:3",), (("reflevel", "+13dBu"),), ("/output/3/reflevel",)),
        Extra(("echo",), (("type", "Pong Echo"),), ("/echo/type",)),
    )
    assert left == (
        "/mix/11/input/9: pan, balance or channel pairing is not expressible as a route; omitted",
        "/mix/12/input/9: pan, balance or channel pairing is not expressible as a route; omitted")


def test_a_name_a_mark_and_loopback_are_added_as_they_were_written_last(desk):
    at = "2026-12-23T18:00:00.000000Z"
    written = {"/input/7/name": ("s", ("Bass Amp",), at), "/output/9/loopback": ("i", (1,), at),
               # Not one the file could hold: it would read "Room".
               "/output/3/name": ("s", ("Room #2",), at)}
    found, left = undeclared(load_config(desk), {"/input/3/record": (1,)}, written)
    assert found == (
        Extra(("input:7",), (("name", "Bass Amp"),), ("/input/7/name",)),
        Extra(("input:3",), (("record", "true"),), ("/input/3/record",)),
        Extra(("output:9",), (("loopback", "true"),), ("/output/9/loopback",)))
    assert left == ()
    add_live(found, None, desk)
    assert desk.read_text().endswith(
        "\n[input:7]\nname = Bass Amp\n\n[input:3]\nrecord = true\n"
        "\n[output:9]\nloopback = true\n")
    assert undeclared(load_config(desk), {"/input/3/record": (1,)}, written) == ((), ())


def test_a_route_gets_the_first_name_no_route_has(desk):
    text = ROUTING + "\n[route:in3-out5-2]\ninput = 5\noutput = 11\nlevel = -3.0\n"
    desk.write_text(text)
    held = {**LINKS, "/mix/5/input/3": (-9.0, 0)}
    (extra,), _left = undeclared(load_config(desk), held, {})
    assert extra.sections == ("route:in3-out5-3",)


def test_a_written_send_no_route_can_say_is_named(desk):
    written = {"/mix/5/playback/9": ("f", (-6.0,), "2026-12-23T18:00:00.000000Z")}
    assert undeclared(load_config(desk), {}, written) == (
        (), ("/mix/5/playback/9: missing pan; omitted",))


def test_a_send_across_a_pair_the_desk_links_otherwise_is_left_out(desk):
    held = {"/input/7/stereo": (1,), "/output/9/stereo": (1,), "/mix/9/input/7": (-3.0, 0)}
    assert undeclared(load_config(desk), held, {}) == (
        (), ("/mix/9/input/7: a route of the desk has the pair linked otherwise; omitted",))
    held |= {"/input/7/stereo": (0,), "/input/8/stereo": (0,)}
    found, left = undeclared(load_config(desk), held, {})
    assert ([extra.sections for extra in found], left) == ([("route:in7-out9-10",)], ())


def test_a_send_the_base_silences_can_become_a_route(desk):
    desk.write_text(ROUTING + "\n[desk]\nbase = clear-inputs\n")
    assert SEND in undeclared(load_config(desk), HELD, {})[0]
    add_live([SEND], None, desk)
    assert SEND not in undeclared(load_config(desk), HELD, {})[0]


def test_what_is_added_follows_what_stands_there(desk):
    added = add_live([GAIN, SEND, BAND, MUTE], None, desk)
    assert (added.file, added.extras) == (desk, (GAIN, SEND, BAND, MUTE))
    assert desk.read_text() == ROUTING.replace(
        "band1freq = 80   # low\n", "band1freq = 80   # low\nband1gain = -2.5\n") + """
[input:1]
gain = 40.0

[route:in9-10-out1-2]
input = 9/10
output = 1/2
level = -6.0
pan = 20

[playback:5]
mute = true

[playback:6]
mute = true
"""
    assert undeclared(load_config(desk), HELD, WRITTEN)[0] == tuple(
        extra for extra in undeclared_before() if extra not in (GAIN, SEND, BAND, MUTE))


def undeclared_before():
    """What the first test spells out, but for what is added here."""
    return (
        Extra(("route:in3-out5-2",), (("input", "3"), ("output", "5"), ("level", "-9.0")),
              ("/input/3/stereo", "/output/5/stereo", "/mix/5/input/3")),
        Extra(("route:pb9-10-out9-10",),
              (("playback", "9/10"), ("output", "9/10"), ("level", "-7.5")),
              ("/playback/9/stereo", "/output/9/stereo", "/mix/9/playback/9")),
        Extra(("output:3",), (("reflevel", "+13dBu"),), ("/output/3/reflevel",)),
        Extra(("echo",), (("type", "Pong Echo"),), ("/echo/type",)),
    )


def test_a_profile_gets_it_and_routing_conf_stays(desk):
    (desk.parent / "profiles").mkdir()
    late = desk.parent / "profiles" / "late.conf"
    late.write_text("[input:2]\ngain = 1.0\n")
    assert add_live([GAIN], "late", desk).file == late
    assert late.read_text() == "[input:2]\ngain = 1.0\n\n[input:1]\ngain = 40.0\n"
    assert desk.read_text() == ROUTING


@pytest.mark.parametrize(("extras", "words"), [
    ([], "there is nothing to add"),
    ([Extra(("eq:input:3",), (("band1freq", "90"),), ("/input/3/eq/band1freq",))],
     "[eq:input:3] says it already"),
    # The desk links the outputs 1/2, and one route cannot part them.
    ([Extra(("route:a",), (("input", "3"), ("output", "1"), ("level", "0.0")),
            ("/input/3/stereo", "/output/1/stereo", "/mix/1/input/3"))], "disagree on 'stereo'"),
    # A key that sets something else than it is said to.
    ([Extra(("input:1",), (("gain", "40.0"),), ("/input/2/gain",))],
     "the edited desk would not set /input/2/gain"),
    ([Extra(("input:1",), (("gain", "40.0"), ("mute", "true")), ("/input/1/gain",))],
     "the edit would change more of the desk: /input/1/mute"),
    ([Extra(("desk",), (("base", "clear-inputs"),), ())],
     "the edit would change more of the desk: /mix/"),
    ([Extra(("desk",), (("enforce", "watch"),), ())], "the edit would change more of the desk"),
])
def test_an_edit_that_would_not_stand_leaves_the_file(desk, extras, words):
    with pytest.raises(ConfigError) as refusal:
        add_live(extras, None, desk)
    assert words in str(refusal.value)
    assert desk.read_text() == ROUTING
    assert [path.name for path in desk.parent.iterdir()] == ["routing.conf"]


def test_a_silent_cell_of_the_base_is_not_taken_for_what_was_added(desk):
    desk.write_text(ROUTING + "\n[desk]\nbase = clear-inputs\n")
    with pytest.raises(ConfigError, match="the edited desk would not set /mix/1/input/3"):
        add_live([Extra(("input:1",), (("gain", "40.0"),), ("/input/1/gain", "/mix/1/input/3"))],
                 None, desk)


def test_an_output_that_mirrors_another_follows_it(desk):
    desk.write_text(ROUTING + "\n[output:13]\nmirror = 1/2\n")
    add_live([SEND], None, desk)
    made = {route.name: route.output for route in load_config(desk).routes if route.input}
    assert made["in9-10-out1-2"] == (1, 2)
    assert (13, 14) in made.values()


@pytest.mark.parametrize(("path", "held", "line", "now", "saved"), [
    ("/mix/1/playback/1", {"/mix/1/playback/1": (-7.46, 0)}, "level = 0.0      ; full",
     "level = -7.5      ; full", [("level", "0.0", "-7.5")]),
    ("/mix/1/playback/1", {"/mix/1/playback/1": (float("-inf"), 0)}, "level = 0.0      ; full",
     "level = -65.0      ; full", [("level", "0.0", "-65.0")]),
    ("/mix/1/playback/1", {"/mix/1/playback/1": (0.0, -30)}, "volume = -12.0\n",
     "volume = -12.0\npan = -30\n", [("pan", "", "-30")]),
    ("/output/2/volume", {"/output/1/volume": (-20.0,), "/output/2/volume": (-20.0,)},
     "volume = -12.0", "volume = -20.0", [("volume", "-12.0", "-20.0")]),
    ("/output/1/volume", {"/output/1/volume": (-20.32,), "/output/2/volume": (-20.32,)},
     "volume = -12.0", "volume = -20.3", [("volume", "-12.0", "-20.3")]),
    ("/mix/7/input/7", {"/mix/7/input/7": (6.0, 0)}, "level = -3.0", "level = 6.0",
     [("level", "-3.0", "6.0")]),
    ("/mix/7/input/7", {"/mix/7/input/7": (-65.0, 0)}, "level = -3.0", "level = -65.0",
     [("level", "-3.0", "-65.0")]),
])
def test_a_route_takes_what_its_sends_were_moved_to(desk, path, held, line, now, saved):
    assert save_route(path, held, None, desk) == tuple(
        Saved(desk, Place("route:in3-out5" if "input" in path else "route:main", option), *values)
        for option, *values in saved)
    assert ROUTING.count(line) == 1
    assert desk.read_text() == ROUTING.replace(line, now)


def test_the_two_sides_of_an_unlinked_pair_move_a_route_together(desk):
    split = "[route:split]\nplayback = 3/4\noutput = 3/4\nlevel = -10.0\nstereo = false\n"
    desk.write_text(split)
    # The backend halves an unlinked pair's gain, so the sends stand 6.02 dB higher.
    held = {"/mix/3/playback/3": (2.02, -100), "/mix/4/playback/3": (2.02, 100)}
    save_route("/mix/4/playback/3", held, None, desk)
    assert desk.read_text() == split.replace("-10.0", "-4.0")
    with pytest.raises(ConfigError, match="say no one level and pan"):
        save_route("/mix/3/playback/3", held | {"/mix/4/playback/3": (-1.0, 100)}, None, desk)
    silent = {"/mix/3/playback/3": (float("-inf"), -100), "/mix/4/playback/3": (-65.0, 0)}
    save_route("/mix/3/playback/3", silent, None, desk)
    assert desk.read_text() == split.replace("-10.0", "-65.0")


def test_a_route_moved_by_less_than_the_file_can_say_stays(desk):
    """A level and a volume stand in a file to a tenth of a decibel."""
    for path, held in (("/mix/7/input/7", (-3.04, 0)), ("/output/1/volume", (-12.04,))):
        everywhere = {path: held, "/output/2/volume": held}
        with pytest.raises(ConfigError, match="says it already"):
            save_route(path, everywhere, None, desk)
    assert desk.read_text() == ROUTING


@pytest.mark.parametrize("silence", [float("-inf"), -65.0])
def test_a_route_that_was_silenced_has_no_side(desk, silence):
    panned = "[route:side]\ninput = 7\noutput = 7/8\nlevel = -3.0\npan = -30\n"
    desk.write_text(panned)
    save_route("/mix/7/input/7", {"/mix/7/input/7": (silence, -30)}, None, desk)
    assert desk.read_text() == panned.replace("-3.0", "-65.0").replace("-30", "0")


def test_a_route_of_a_profile_is_changed_in_the_profile(desk):
    profile = desk.parent / "profiles/late.conf"
    profile.parent.mkdir()
    profile.write_text("[route:main]\nplayback = 1/2\noutput = 1/2\nlevel = -20.0\n")
    held = {"/mix/1/playback/1": (-25.0, 0)}
    assert save_route("/mix/1/playback/1", held, "late", desk) == (
        Saved(profile, Place("route:main", "level"), "-20.0", "-25.0"),)
    assert desk.read_text() == ROUTING


@pytest.mark.parametrize(("path", "held", "words"), [
    ("/input/1/gain", {"/input/1/gain": (1.0,)}, "is not made by a route of the file"),
    ("/mix/1/playback/1", {}, "say no one level and pan"),
    ("/mix/1/playback/1", {"/mix/1/playback/1": (0.0, 0)}, "the route main says it already"),
    ("/output/1/volume", {"/output/1/volume": (-20.0,), "/output/2/volume": (-12.0,)},
     "say no one level and pan"),
    ("/output/1/volume", {"/output/1/volume": (-20.0,), "/output/2/volume": (-20.2,)},
     "say no one level and pan"),
    ("/mix/7/input/7", {"/mix/7/input/7": (0.0, 30)}, "say no one level and pan"),
    # A send whose pan nobody knows.
    ("/mix/7/input/7", {"/mix/7/input/7": (-8.0,)}, "say no one level and pan"),
])
def test_a_route_that_cannot_say_it_stays(desk, path, held, words):
    with pytest.raises(ConfigError) as refusal:
        save_route(path, held, None, desk)
    assert words in str(refusal.value)
    assert desk.read_text() == ROUTING


@pytest.mark.parametrize("level", [-4.0, float("-inf")])
def test_one_side_of_an_unlinked_pair_says_nothing_of_the_other(desk, level):
    split = "[route:split]\nplayback = 3/4\noutput = 3/4\nlevel = -10.0\nstereo = false\n"
    desk.write_text(split)
    with pytest.raises(ConfigError, match="say no one level and pan"):
        save_route("/mix/3/playback/3", {"/mix/3/playback/3": (level, -100)}, None, desk)
    assert desk.read_text() == split


def test_a_mirror_and_the_base_are_no_route_of_the_file(desk):
    desk.write_text("[desk]\nbase = daw\n" + ROUTING + "\n[output:13]\nmirror = 1/2\n")
    for path in ("/mix/13/playback/1", "/mix/3/playback/3"):
        with pytest.raises(ConfigError, match="is not made by a route of the file"):
            save_route(path, {path: (-3.0, 0)}, None, desk)
    save_route("/mix/1/playback/1", {"/mix/1/playback/1": (-3.0, 0)}, None, desk)
    assert "level = -3.0      ; full" in desk.read_text()

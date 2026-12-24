"""What the app keeps of an interface's desk between two runs: the names
given to its channels, the hidden channels and the layouts, the groups'
members and the snapshots. The file, and what a board gets back from it;
no session, no line and no window is involved.
"""

import hashlib
import json

import pytest
from app_session import NAME, dump
from support import short_directory

from oscmix_desk_app import knobs, processing
from oscmix_desk_app.board import Board
from oscmix_desk_app.preferences import Preferences
from oscmix_desk_app.reports import desk

#: The strips of the desk ``dump`` says: four single inputs, pairs elsewhere.
STRIPS = {"input": [[1, 1], [2, 1], [3, 1], [4, 1]] + [[n, 2] for n in range(5, 21, 2)],
          "playback": [[n, 2] for n in range(1, 21, 2)],
          "output": [[n, 2] for n in range(1, 21, 2)]}


@pytest.fixture
def path():
    return short_directory() / "config" / "app" / "preferences.json"


def opened(path, said=None):
    """An app that has read the interface: its look, its places, then its desk."""
    kept, shown = Preferences(path), Board(desk(dump() if said is None else said))
    kept.apply_view(shown)
    kept.apply_names(shown.mixer, NAME)
    kept.apply_room(shown.mixer, NAME)
    kept.apply_desk(shown, NAME)
    return kept, shown


def used(shown):
    """A hand names two strips, hides the fourth microphone in the second
    layout, puts the first two microphones into fader group 1 and the
    outputs 5/6 into mute group 2, and stores two snapshots, the second
    after a knob with whole steps left a whole number in its value."""
    shown.rename("input", 0, "Vocal")
    shown.rename("playback", 1, "DAW 3/4")
    shown.choose("output", 3)
    shown.wear(5)
    shown.press_layout(1)
    shown.choose("input", 3)
    shown.hide_selected()
    shown.store_layout()
    shown.edit_groups()
    shown.choose("input", 0)
    shown.choose("input", 1)
    shown.press_group("mute", 1)
    shown.choose("output", 2)
    shown.edit_groups()
    shown.press_group("fader", 0)
    shown.store_mode()
    shown.press_snapshot(0)
    shown.mixer.move_fader("output", 0, 0.25)
    knobs.write(shown.mixer.channel("input", 0), processing.PARAMETERS["dynamics.expthres"],
                -40.0)
    shown.store_mode()
    shown.press_snapshot(3)


def test_the_desk_is_kept_with_what_differs_from_a_desk_as_it_starts(path):
    kept, shown = opened(path)
    kept.keep(shown, NAME)
    assert path.exists() is False
    used(shown)
    kept.keep(shown, NAME)
    held = json.loads(path.read_text())["interfaces"][NAME]["desk"]
    assert sorted(held) == ["colours", "groups", "hidden", "layout", "layouts", "names",
                            "snapshots"]
    assert held["colours"] == [["output", 7, "green", ""]]
    assert held["names"] == [["input", 1, "Vocal"], ["playback", 3, "DAW 3/4"]]
    assert held["hidden"] == [["input", 4]]
    assert held["layout"] == 1
    assert held["layouts"] == [[], [["input", 4]], [], [], [], []]
    assert held["groups"] == {"mute": [[], [["output", 5]], [], []],
                              "solo": [[], [], [], []],
                              "fader": [[["input", 1], ["input", 2]], [], [], []]}
    snapshots = held["snapshots"]
    assert sorted(snapshots) == ["sha256", "slots", "strips"]
    assert snapshots["strips"] == STRIPS
    assert [slot is None for slot in snapshots["slots"]] == [
        False, True, True, False, True, True, True, True]


def test_the_next_app_gets_the_desk_back_and_writes_nothing_for_it(path):
    kept, shown = opened(path)
    used(shown)
    kept.keep(shown, NAME)
    first, fourth = shown.snapshots[0], shown.snapshots[3]
    kept, again = opened(path)
    mixer = again.mixer
    assert (mixer.channel("input", 0).name, mixer.channel("playback", 1).name) == (
        "Vocal", "DAW 3/4")
    assert again.colour(mixer.channel("output", 3)) == "green"
    assert again.hidden == {("input", 3)}
    assert again.layout_selected == 1
    assert again.layouts == [set(), {("input", 3)}, set(), set(), set(), set()]
    assert again.groups.members["fader"] == [{("input", 0), ("input", 1)}, set(), set(), set()]
    assert again.groups.members["mute"] == [set(), {("output", 2)}, set(), set()]
    assert again.groups.members["solo"] == [set(), set(), set(), set()]
    # Whether a group is on is not kept: every one starts off.
    assert again.groups.on == {kind: [False] * 4 for kind in ("mute", "solo", "fader")}
    assert again.snapshots == [first, None, None, fourth, None, None, None, None]
    assert again.history.undo_label == ""
    assert mixer.channel("input", 0).dynamics.expthres == -60.0
    # A snapshot that came back is a mix like any: recalling it sets the fader.
    level = shown.mixer.channel("output", 0).level
    again.press_snapshot(3)
    assert mixer.channel("output", 0).level == level
    assert mixer.channel("input", 0).dynamics.expthres == -40.0
    again.press_snapshot(0)
    assert mixer.channel("output", 0).level == -12.0
    path.unlink()
    again.press_snapshot(3)
    again.undo()
    kept.keep(again, NAME)
    assert path.exists() is False


def test_a_channel_is_kept_by_where_its_strip_begins(path):
    kept, shown = opened(path)
    used(shown)
    kept.keep(shown, NAME)
    said = dump()
    # The two microphones are one pair now: the strips after them move up.
    said.update({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    _, again = opened(path, said)
    assert again.mixer.channel("input", 0).name == "Vocal"
    assert again.hidden == {("input", 2)}
    # No strip begins at the second microphone any more.
    assert again.groups.members["fader"][0] == {("input", 0)}
    assert again.groups.members["mute"][1] == {("output", 2)}
    # A snapshot is a mix of the desk before: it ends, as at a link.
    assert again.snapshots == [None] * 8


def test_snapshots_come_back_only_as_the_app_wrote_them(path):
    kept, shown = opened(path)
    used(shown)
    kept.keep(shown, NAME)
    fourth = shown.snapshots[3]
    text = json.loads(path.read_text())
    slots = text["interfaces"][NAME]["desk"]["snapshots"]["slots"]
    slots[0]["channels"][0]["level"] = 6.0
    path.write_text(json.dumps(text))
    _, again = opened(path)
    assert again.snapshots == [None] * 8
    assert again.mixer.channel("input", 0).name == "Vocal"
    # With a digest that names the text, a slot of other kinds stays empty alone.
    good = slots[0]["channels"][0]
    bands = good["eq"]["bands"]
    for wrong in ({"mute": 0}, {"level": float("inf")}, {"level": float("nan")},
                  {"gain": 30.0}, {"gain": True}, {"pans": "none"}, {"extra": 1},
                  {"eq": {**good["eq"], "bands": bands[:2]}},
                  {"eq": {**good["eq"], "bands": bands + bands[:1]}}):
        slots[0]["channels"][0] = {**good, **wrong}
        text["interfaces"][NAME]["desk"]["snapshots"]["sha256"] = hashlib.sha256(json.dumps(
            slots, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        path.write_text(json.dumps(text))
        _, again = opened(path)
        assert again.snapshots == [None, None, None, fourth, None, None, None, None], wrong


def test_what_the_app_could_not_have_written_is_passed_over(path):
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 1, "view": {}, "interfaces": {NAME: {"desk": {
        "names": [["input", 1, "Vöcal"], ["input", 2, "Far too long"], ["input", 3, 7],
                  ["input", True, "Mic"], ["nowhere", 1, "Mic"], ["input", 4, " Pad"],
                  ["input", 5.0, "Keys"], ["input", 6, ""]],
        "colours": [["input", 1, "purple", ""], ["input", 1, "red"], ["input", 1.0, "red", ""],
                    ["nowhere", 1, "red", ""], ["input", 2, "red", "beige"], "red",
                    ["input", 3, "red", ""]],
        "hidden": [["input", 1.0], ["input", "1"], ["input", 99], ["input"], "input"],
        "layout": True,
        "layouts": [[["input", 1]]],
        "groups": {"fader": [[["input", 1]]], "mute": "all"},
        "snapshots": {"strips": STRIPS, "slots": [None] * 8, "sha256": "0"}}}}}))
    _, shown = opened(path)
    names = [strip.name for strip in shown.mixer.row("input")]
    assert names == [strip.name for strip in Board(desk(dump())).mixer.row("input")]
    assert shown.chosen == {("input", 3): ("red", "")}
    assert (shown.hidden, shown.layout_selected) == (set(), 0)
    assert shown.layouts == [set()] * 6
    assert shown.groups.members["fader"] == [set()] * 4
    assert shown.snapshots == [None] * 8
    path.write_text(json.dumps({"version": 1, "view": {}, "interfaces": {NAME: {"desk": {
        "layout": 6, "names": "Vocal"}}}}))
    _, shown = opened(path)
    assert shown.layout_selected == 0


def test_what_is_kept_for_another_interface_stays_as_it_was(path):
    theirs = {"phones": 1, "desk": {"names": [["input", 1, "Theirs"]]}}
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 1, "view": {}, "interfaces": {"other": theirs}}))
    kept, shown = opened(path)
    assert shown.mixer.channel("input", 0).name != "Theirs"
    shown.rename("input", 0, "Mine")
    kept.keep(shown, NAME)
    said = json.loads(path.read_text())["interfaces"]
    assert said["other"] == theirs
    assert said[NAME]["desk"] == {"names": [["input", 1, "Mine"]]}

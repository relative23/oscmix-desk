"""Two channels linked to a pair and a pair parted: what a strip's Stereo
key asks, the cells of the mix that mean something else afterwards, where
the strips of a desk stand on the desk after it, the example desk's own
answer, and the board's part. No window and no socket is involved.
"""

from dataclasses import replace

import pytest

from oscmix_desk_app import demo, pairs, wire
from oscmix_desk_app.mixer import Channel, Mixer
from oscmix_desk_app.pairs import Change

INFINITY = float("inf")
SNAPSHOTS = "; the snapshots were of the desk before"
STANDS_IN = "A link is changed with no solo and no key of the control room on"


@pytest.fixture
def mixer():
    return demo.demo_mixer()


@pytest.fixture
def board():
    return demo.demo_board()


def names(mixer, row):
    return [strip.name for strip in mixer.row(row)]


def test_the_key_of_a_pair_asks_to_part_it(mixer):
    words, asked = pairs.change(mixer, "input", 4)
    assert (words, asked) == ("", Change("input", 5, False, "Parting Synth",
                                         "Synth is two channels now"))
    assert asked.path == "/input/5/stereo"
    assert pairs.change(mixer, "output", 3)[1] == Change(
        "output", 7, False, "Parting Phones", "Phones is two channels now")
    assert pairs.change(mixer, "playback", 9)[1].path == "/playback/19/stereo"


def test_the_key_of_a_single_channel_asks_for_the_link_with_the_one_beside_it(mixer):
    # An odd channel links with the one after it, an even one with the one before.
    expected = Change("input", 3, True, "Linking Guitar DI and Inst 4",
                      "Guitar DI and Inst 4 are one pair now")
    assert pairs.change(mixer, "input", 2) == ("", expected)
    assert pairs.change(mixer, "input", 3) == ("", expected)
    assert pairs.change(mixer, "input", 1)[1].path == "/input/1/stereo"


def test_a_channel_with_no_single_channel_beside_it_is_not_linked():
    # Only an odd channel and the one after it can be a pair: the second
    # stands beside a pair's first channel here, the last has none after it.
    desk = Mixer([Channel("input", 0, "Left", "Line", width=1),
                  Channel("input", 1, "Middle", "Line", width=2),
                  Channel("input", 2, "Right", "Line", width=1),
                  Channel("input", 3, "Last", "Line", width=1),
                  Channel("output", 0, "Out", "Analog")])
    assert [strip.first for strip in desk.row("input")] == [1, 2, 4, 5]
    assert pairs.change(desk, "input", 0) == (
        "Left has no single channel beside it to link with", None)
    assert pairs.change(desk, "input", 2) == (
        "Right has no single channel beside it to link with", None)
    assert pairs.change(desk, "input", 3) == (
        "Last has no single channel beside it to link with", None)


CELLS = ["/mix/1/input/5", "/mix/1/input/6", "/mix/5/input/5", "/mix/1/input/7",
         "/mix/1/playback/5", "/mix/5/playback/6", "/mix/6/input/1", "/mix/7/input/5",
         "/input/5/mute", "/output/5/volume", "/mix/5", "/mix/x/input/5", "/mix/5/input/y",
         "/reverb", "/level/5/input/5", "/level/5/playback/6"]


@pytest.mark.parametrize(("row", "expected"), [
    ("input", {"/mix/1/input/5", "/mix/1/input/6", "/mix/5/input/5", "/mix/7/input/5"}),
    ("playback", {"/mix/1/playback/5", "/mix/5/playback/6"}),
    ("output", {"/mix/5/input/5", "/mix/5/playback/6", "/mix/6/input/1"}),
])
def test_the_cells_of_two_channels_mean_something_else_after_a_change(row, expected):
    asked = Change(row, 5, False, "", "")
    assert pairs.stale(asked, CELLS) == expected


def test_forgetting_drops_those_cells_from_what_the_app_wrote(mixer):
    asked = pairs.change(mixer, "input", 5)[1]
    assert asked.channel == 7
    wrote = {"/mix/1/input/7", "/mix/7/input/8", "/mix/1/input/9", "/input/7/mute"}
    # Nothing stands in the place of this pair's sends: nothing is handed on.
    assert pairs.forget(asked, mixer, wrote) == {}
    assert wrote == {"/mix/1/input/9", "/input/7/mute"}


def test_the_kept_mix_under_what_stands_in_its_place_is_handed_on(mixer):
    # The example's second pair of speakers (Analog 5/6) rests while the
    # first plays: the interface holds silence where the synth's send is kept.
    assert mixer.send("input", 4, 2) == (-14.0, 0)
    assert wire.render(mixer)["/mix/5/input/5"] == wire.Value("fi", (-65.0, 0))
    parted = pairs.change(mixer, "input", 4)[1]
    assert pairs.forget(parted, mixer, set()) == {
        "/mix/5/input/5": (-14.0, -100), "/mix/5/input/6": (-14.0, 100)}
    # Two channels' sends become the pair's: the louder, in the middle.
    mixer.set_send("input", 1, 2, level=-20.0)
    mixer.set_send("input", 0, 2, level=-30.0, pan=40)
    linked = pairs.change(mixer, "input", 0)[1]
    assert pairs.forget(linked, mixer, set()) == {"/mix/5/input/1": (-20.0, 0)}


def test_a_resting_output_that_is_linked_leaves_its_kept_mix_to_the_first_channel(mixer):
    # The second pair of speakers as two channels, of which the second rests.
    parted = pairs.answered(mixer, pairs.change(mixer, "output", 2)[1])
    parted.room = replace(parted.room, speakerbout=3)
    assert [strip.first for strip in parted.row("output")][2:4] == [5, 6]
    assert wire.render(parted)["/mix/6/input/5"] != wire.render(parted, plain=True)[
        "/mix/6/input/5"]
    linked = pairs.change(parted, "output", 3)[1]
    # A pair's sends are its first channel's: nothing of the second is handed on.
    assert pairs.forget(linked, parted, set()) == {}


def test_the_strips_of_a_desk_stand_where_their_channels_are_afterwards(mixer):
    parted = pairs.answered(mixer, pairs.change(mixer, "input", 4)[1])
    where = pairs.places(mixer, parted)
    assert [where["input", index] for index in (3, 4, 5, 11)] == [
        [("input", 3)], [("input", 4), ("input", 5)], [("input", 6)], [("input", 12)]]
    assert where["output", 2] == [("output", 2)]
    back = pairs.places(parted, mixer)
    assert [back["input", index] for index in (4, 5, 6)] == [
        [("input", 4)], [("input", 4)], [("input", 5)]]


def test_the_example_parts_a_pair_into_its_two_channels(mixer):
    mixer.press("input", 4, "phase-right")
    mixer.channel("input", 4).gain_offset = 6
    parted = pairs.answered(mixer, pairs.change(mixer, "input", 4)[1])
    assert names(parted, "input")[3:7] == ["Inst 4", "Synth", "Analog 6", "Line 7/8"]
    left, right = parted.channel("input", 4), parted.channel("input", 5)
    assert (left.width, left.first, right.width, right.first) == (1, 5, 1, 6)
    # Each channel has what was its own: the gain and the phase.
    assert (left.gain, right.gain, left.phase, right.phase) == (0, 6, False, True)
    assert (left.phase_right, right.phase_right, left.gain_offset) == (False, False, 0)
    assert right.settings.reflevel == "+19dBu"
    # The pair's send goes to both, hard left and right into a pair.
    assert [parted.send("input", 4, output) for output in range(3)] == [
        (-14.0, -100), (-INFINITY, -100), (-14.0, -100)]
    assert [parted.send("input", 5, output) for output in range(3)] == [
        (-14.0, 100), (-INFINITY, 100), (-14.0, 100)]
    # Into a single output there is no left and right.
    mono = pairs.answered(mixer, pairs.change(mixer, "output", 2)[1])
    twice = pairs.answered(mono, pairs.change(mono, "input", 4)[1])
    assert [twice.send("input", index, output) for index in (4, 5) for output in (2, 3)] == [
        (-14.0, 0)] * 4
    assert twice.send("input", 5, 0) == (-14.0, 100)
    # Every other value of the desk is as it was: only the pair's cells
    # changed, one to each pair of outputs.
    before, after = wire.render(mixer, plain=True), wire.render(parted, plain=True)
    changed = {path for path in before if before[path] != after.get(path)}
    assert changed == {"/mix/%d/input/5" % output for output in range(1, 20, 2)}
    assert set(after) - set(before) == (
        {"/mix/%d/input/6" % output for output in range(1, 20, 2)} | {"/input/6/name"})


def test_the_example_links_two_channels_and_takes_the_louder_send(mixer):
    mixer.set_send("input", 1, 0, level=-2.0, pan=-30)
    linked = pairs.answered(mixer, pairs.change(mixer, "input", 1)[1])
    assert names(linked, "input")[:3] == ["Vocal Mic", "Guitar DI", "Inst 4"]
    pair = linked.channel("input", 0)
    assert (pair.width, pair.first, pair.gain, pair.gain_offset) == (2, 1, 32, -32)
    # The second microphone is the louder to the monitors, the first to the phones.
    assert linked.send("input", 0, 0) == (-2.0, 0)
    assert linked.send("input", 0, 3) == (-3.0, 0)
    assert (pair.phantom, pair.eq.on, pair.dynamics.on) == (True, True, True)


def test_parted_and_linked_again_the_example_is_what_it_was(mixer):
    for row, index in (("input", 4), ("playback", 6), ("output", 4)):
        parted = pairs.answered(mixer, pairs.change(mixer, row, index)[1])
        assert len(parted.row(row)) == len(mixer.row(row)) + 1
        again = pairs.answered(parted, pairs.change(parted, row, index + 1)[1])
        assert wire.render(again, plain=True) == wire.render(mixer, plain=True)
        assert names(again, row) == names(mixer, row)


def test_an_outputs_sends_go_with_its_first_channel(mixer):
    parted = pairs.answered(mixer, pairs.change(mixer, "output", 4)[1])
    assert names(parted, "output")[3:7] == ["Phones", "SPDIF L", "SPDIF R", "AES"]
    mixer.mix_for(4)
    kept = [(strip.level, strip.pan) for strip in mixer.row("input")]
    for half in (4, 5):
        parted.mix_for(half)
        assert [(strip.level, strip.pan) for strip in parted.row("input")] == kept
    # Linked again, the second channel's sends are gone with it.
    parted.set_send("input", 0, 5, level=-1.0)
    again = pairs.answered(parted, pairs.change(parted, "output", 5)[1])
    again.mix_for(4)
    assert [(strip.level, strip.pan) for strip in again.row("input")] == kept


def test_a_playback_pair_is_parted_with_its_mute_and_its_sends(mixer):
    mixer.press("playback", 0, "mute")
    parted = pairs.answered(mixer, pairs.change(mixer, "playback", 0)[1])
    assert names(parted, "playback")[:3] == ["DAW · main-out", "Playback 2", "out-34"]
    assert [parted.channel("playback", index).mute for index in (0, 1, 2)] == [True, True, False]
    assert parted.send("playback", 0, 0) == (0.0, -100)
    assert parted.send("playback", 1, 0) == (0.0, 100)


def test_the_places_of_the_control_room_follow_their_channels(mixer):
    mixer.room = replace(mixer.room, extgain=-6.0, talkdim=-12.0)
    room = mixer.room
    assert (room.phones, room.speakerbout, room.extsource, room.talksource) == (3, 2, 6, 1)
    parted = pairs.answered(mixer, pairs.change(mixer, "input", 4)[1]).room
    assert (parted.phones, parted.speakerbout, parted.extsource, parted.talksource) == (
        3, 2, 7, 1)
    # Its levels are the app's own too: no interface says them.
    assert (parted.talkdim, parted.extgain) == (-12.0, -6.0)
    # The second microphone speaks as talkback: linked, its pair does.
    linked = pairs.answered(mixer, pairs.change(mixer, "input", 0)[1]).room
    assert (linked.extsource, linked.talksource) == (5, 0)
    outputs = pairs.answered(mixer, pairs.change(mixer, "output", 1)[1]).room
    assert (outputs.mainout, outputs.phones, outputs.speakerbout) == (0, 4, 3)


# -- the board's part ---------------------------------------------------


def test_on_the_example_the_key_gives_another_desk_and_says_so(board):
    old = board.mixer
    board.press("input", 4, "link")
    assert board.mixer is not old
    assert names(board.mixer, "input")[4:6] == ["Synth", "Analog 6"]
    assert board.message == "Synth is two channels now" + SNAPSHOTS
    assert (board.relink, board.history.undo_label) == (None, "")
    assert board.snapshots == [None] * 8
    board.press("input", 5, "link")
    assert names(board.mixer, "input")[4:6] == ["Synth", "Line 7/8"]
    assert board.message == "Synth and Analog 6 are one pair now"


def test_what_stood_on_a_strip_goes_with_its_channels(board):
    board.hidden = {("input", 5), ("playback", 0)}
    board.toggle_panel("input", 2, "eq")
    board.toggle_panel("input", 1, "settings")
    board.toggle_panel("input", 0, "settings")
    board.groups.members["mute"][1] = {("input", 1), ("input", 11)}
    board.mixer.select("input", 6)
    board.mix_for(3)
    board.layout_selected = 2
    board.press("input", 0, "link")
    # The two microphones are one strip now: every strip after them moved up.
    assert board.hidden == {("input", 4), ("playback", 0)}
    assert board.open == {("input", 0): {"settings"}, ("input", 1): {"eq"}}
    assert board.groups.members["fader"][0] == {("input", 0), ("input", 1)}
    assert board.groups.members["mute"][1] == {("input", 0), ("input", 10)}
    assert board.groups.members["mute"][0] == {("playback", 0), ("playback", 3)}
    assert board.groups.on["fader"] == [True, True, False, False]
    assert board.layouts[1] == {("input", index) for index in (0, 2, 6, 8, 9, 10)}
    assert (board.layout_selected, board.mixer.selected) == (2, ("input", 5))
    assert (board.mixer.submix, board.mixer.channel("output", 3).name) == (3, "Phones")
    # Parted again, what stood on the pair stands on both of its channels,
    # and its panels stay with the first.
    board.press("input", 0, "link")
    assert board.groups.members["mute"][1] == {("input", 0), ("input", 1), ("input", 11)}
    assert board.open == {("input", 0): {"settings"}, ("input", 2): {"eq"}}


def test_the_output_the_mix_is_made_for_follows_its_channels(board):
    board.mix_for(3)
    board.press("output", 1, "link")
    assert names(board.mixer, "output")[1:5] == ["Out 3/4", "Analog 4", "Speakers B", "Phones"]
    # The strips still show their sends to the phones.
    assert board.mixer.submix == 4
    assert board.mixer.channel("input", 0).level == -3.0


def test_a_link_is_not_changed_under_a_solo_or_a_key_of_the_control_room(board):
    old = board.mixer
    board.press("input", 0, "solo")
    board.press("input", 4, "link")
    assert (board.message, board.mixer is old) == (STANDS_IN, True)
    board.press("input", 0, "solo")
    for key in ("speakerb", "extinput", "mutefx", "talkback"):
        board.press_room(key)
        board.press("input", 4, "link")
        assert (board.message, board.mixer is old) == (STANDS_IN, True), key
        board.press_room(key)
    board.press("input", 4, "link")
    assert board.mixer is not old


@pytest.mark.parametrize(("index", "name"), [(0, "Monitors"), (2, "Speakers B"),
                                             (3, "Phones")])
def test_an_output_the_control_room_works_on_stays_a_pair(board, index, name):
    old = board.mixer
    board.press("output", index, "link")
    assert board.message == "%s stays a pair while the control room works on it" % name
    assert board.mixer is old


def test_before_an_interface_the_key_asks_and_leaves_the_desk_as_it_is(board):
    board.example = False
    old = board.mixer
    for presence, said in (("absent", "No interface that is ready to link channels on"),
                           ("waiting", "No interface that is ready to link channels on")):
        board.presence = presence
        board.press("input", 4, "link")
        assert (board.message, board.relink, board.mixer is old) == (said, None, True)
    board.presence = "ready"
    board.press("input", 0, "solo")
    board.press("input", 0, "solo")
    board.press("input", 4, "link")
    assert board.relink == Change("input", 5, False, "Parting Synth",
                                  "Synth is two channels now")
    assert (board.message, board.mixer is old) == ("Parting Synth", True)
    # The steps before it are the session's to end, once the link goes out.
    assert board.history.undo_label == "Vocal Mic solo"


def test_a_pair_takes_the_name_its_first_channel_was_given(board):
    board.rename("input", 1, "Talk")
    board.press("input", 0, "link")
    assert names(board.mixer, "input")[:2] == ["Vocal Mic", "Guitar DI"]
    # With no name of its own the pair has the interface's word for it.
    board.press("input", 0, "link")
    board.rename("input", 0, "Mic 1")
    board.press("input", 1, "link")
    assert names(board.mixer, "input")[:2] == ["Mic 1/2", "Guitar DI"]

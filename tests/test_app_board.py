"""The board: the mixer with its history, the output mixed for, groups,
snapshots, layouts and options. No window is involved.
"""

import pytest

from oscmix_desk_app import demo, panels
from oscmix_desk_app.board import Board, History
from oscmix_desk_app.mixer import Channel, Mixer
from oscmix_desk_app.values import SILENT


class Clock:
    """Time that moves only when a test says so."""

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def board(clock):
    mixer = Mixer([
        Channel("input", 0, "Vocal", "Mic", level=-6.0, gain=30, gain_max=75),
        Channel("input", 1, "Guitar", "Inst", level=-9.0),
        Channel("playback", 0, "DAW", "Playback", level=0.0),
        Channel("output", 0, "Monitors", "Analog", level=-12.0),
        Channel("output", 1, "Phones", "Phones", level=-18.0),
    ], sends={("input", 0, 1): -3.0, ("playback", 0, 1): -4.0})
    return Board(mixer, clock)


def level(board, row, index):
    return board.mixer.channel(row, index).level


def send(board, row, index, output):
    """The send of a channel to an output, read as the window would show it."""
    shown = board.mixer.submix
    board.mix_for(output)
    found = level(board, row, index)
    board.mix_for(shown)
    return found


def test_the_strips_show_the_sends_to_the_output_the_mix_is_made_for(board):
    assert [c.level for c in board.mixer.row("input")] == [-6.0, -9.0]
    board.mix_for(1)
    assert [c.level for c in board.mixer.row("input")] == [-3.0, SILENT]
    assert level(board, "playback", 0) == -4.0
    assert level(board, "output", 0) == -12.0       # a volume is no send
    board.mix_for(0)
    assert [c.level for c in board.mixer.row("input")] == [-6.0, -9.0]


def test_a_send_set_for_one_output_leaves_the_others_alone(board):
    board.mix_for(1)
    board.step_fader("input", 1, 132)               # from silence, 132 half steps up
    assert level(board, "input", 1) == 0.5
    assert send(board, "input", 1, 0) == -9.0
    assert send(board, "input", 1, 1) == 0.5


def test_a_click_on_an_output_makes_it_the_target_of_the_mix(board):
    board.choose("output", 1)
    assert board.mixer.submix == 1
    assert board.mixer.selected == ("output", 1)
    board.choose("input", 0)
    assert board.mixer.submix == 1
    assert board.mixer.selected == ("input", 0)


def test_every_change_can_be_taken_back_and_done_again(board, clock):
    board.reset_fader("input", 0)
    clock.now += 5
    board.press("input", 1, "mute")
    assert board.history.undo_label == "Guitar mute"
    board.undo()
    assert board.mixer.channel("input", 1).mute is False
    assert board.history.undo_label == "Vocal send to 0 dB"
    assert board.history.redo_label == "Guitar mute"
    board.undo()
    assert level(board, "input", 0) == -6.0
    board.undo()                                    # nothing left: no harm
    assert level(board, "input", 0) == -6.0
    board.redo()
    board.redo()
    assert level(board, "input", 0) == 0.0
    assert board.mixer.channel("input", 1).mute is True
    assert board.history.redo_label == ""


def test_a_new_change_ends_what_could_be_done_again(board):
    board.press("input", 0, "solo")
    board.undo()
    board.press("input", 0, "mute")
    assert board.history.redo_label == ""
    board.redo()
    assert board.mixer.channel("input", 0).solo is False


def test_the_clicks_of_a_wheel_are_one_step_and_a_pause_starts_another(board, clock):
    for _ in range(3):
        board.step_fader("output", 0, 1)
        clock.now += 0.3
    assert level(board, "output", 0) == -10.5
    clock.now += 2.0
    board.step_fader("output", 0, 1)
    assert level(board, "output", 0) == -10.0
    board.undo()
    assert level(board, "output", 0) == -10.5
    board.undo()
    assert level(board, "output", 0) == -12.0


def test_a_held_fader_is_one_step_however_long_the_hand_takes(board, clock):
    board.hold(True)
    for place in (0.55, 0.6, 0.7):
        board.move_fader("output", 1, place)
        clock.now += 3.0
    board.hold(False)
    assert level(board, "output", 1) == -3.5
    board.undo()
    assert level(board, "output", 1) == -18.0


def test_two_gestures_on_one_fader_are_two_steps_even_in_quick_succession(board, clock):
    for place in (0.6, 0.7):
        board.hold(True)
        board.move_fader("output", 1, place)
        board.hold(False)
        clock.now += 0.1
    board.undo()
    assert level(board, "output", 1) == -7.5


def test_a_step_that_ends_where_it_began_leaves_no_trace(board):
    board.hold(True)
    board.move_fader("output", 0, 0.7)
    board.move_fader("output", 0, 0.5008)           # back to -12 dB
    board.hold(False)
    assert board.history.undo_label == ""


def test_the_faders_of_an_active_group_move_by_as_much(board, clock):
    board.groups.members["fader"][0] = {("input", 0), ("input", 1)}
    board.step_fader("input", 0, 4)
    assert level(board, "input", 1) == -9.0          # the group is off
    board.press_group("fader", 0)
    clock.now += 2.0
    board.step_fader("input", 0, 4)
    assert (level(board, "input", 0), level(board, "input", 1)) == (-2.0, -7.0)
    board.undo()
    assert (level(board, "input", 0), level(board, "input", 1)) == (-4.0, -9.0)


def test_a_group_keeps_its_distances_through_one_drag(board):
    board.groups.members["fader"][0] = {("input", 0), ("input", 1)}
    board.groups.on["fader"][0] = True
    board.hold(True)
    board.move_fader("input", 0, 0.0)               # down to silence
    assert level(board, "input", 1) == SILENT
    board.move_fader("input", 0, 0.6305)            # and back to -6 dB
    board.hold(False)
    assert (level(board, "input", 0), level(board, "input", 1)) == (-6.0, -9.0)


def test_a_mute_group_mutes_its_members_and_gives_them_back(board):
    board.groups.members["mute"][1] = {("input", 0), ("playback", 0)}
    board.press_group("mute", 1)
    assert board.groups.on["mute"][1] is True
    assert [c.mute for c in board.mixer.channels()] == [True, False, True, False, False]
    assert board.history.undo_label == "Mute group 2 on"
    board.press_group("mute", 1)
    assert not any(c.mute for c in board.mixer.channels())


def test_members_of_a_group_are_chosen_by_clicking_strips(board):
    board.edit_groups()
    assert board.groups.editing == ("fader", 0)
    board.press_group("solo", 2)                    # choose which group
    assert board.groups.editing == ("solo", 2)
    assert board.groups.on["solo"][2] is False      # choosing switches nothing
    board.choose("input", 1)
    board.choose("output", 0)
    board.choose("input", 1)                        # and out again
    assert board.groups.members["solo"][2] == {("output", 0)}
    assert board.mixer.selected is None
    assert board.mixer.submix == 0
    board.edit_groups()
    assert board.groups.editing is None
    assert board.groups.badges(("output", 0)) == "S3"


def test_clearing_empties_every_group(board):
    board.groups.members["fader"][0] = {("input", 0)}
    board.groups.on["fader"][0] = True
    board.clear_groups()
    assert board.groups.badges(("input", 0)) == ""
    assert board.groups.on["fader"] == [False] * 4


def test_solo_is_counted_and_cleared_in_one_step(board):
    board.press("input", 0, "solo")
    board.press("playback", 0, "solo")
    assert board.solo_count() == 2
    board.clear_solo()
    assert board.solo_count() == 0
    board.undo()
    assert board.solo_count() == 2


def test_a_snapshot_takes_the_mix_and_gives_it_back(board):
    board.press_snapshot(3)                         # empty: nothing happens
    assert board.history.undo_label == ""
    board.store_mode()
    assert board.storing is True
    board.press_snapshot(3)
    assert (board.storing, board.snapshot_selected) == (False, 3)
    board.reset_fader("output", 0)
    board.mix_for(1)
    board.press("input", 0, "mute")
    board.press_snapshot(3)
    assert level(board, "output", 0) == -12.0
    assert board.mixer.channel("input", 0).mute is False
    assert board.mixer.submix == 1                  # the target of the mix stays
    assert board.history.undo_label == "Recall snapshot Snapshot 4"
    board.undo()
    assert level(board, "output", 0) == 0.0


def test_a_layout_hides_channels_and_show_all_brings_them_back(board):
    board.hidden = {("input", 1)}
    board.layout_selected = 2
    board.store_layout()
    board.show_all()
    assert (board.hidden, board.layout_selected) == (set(), 0)
    board.press_layout(2)
    assert board.hidden == {("input", 1)}
    views = panels.strip_views(board, "input")
    assert [(v["shown"], v["slot"]) for v in views] == [(True, 0), (False, 0)]
    board.hidden.add(("input", 0))
    assert board.layouts[2] == {("input", 1)}       # a layout is a copy


def test_the_options_switch_the_rms_bars_and_the_playback_row(board):
    assert (board.show_rms, board.two_rows) == (True, False)
    board.switch_option("rms")
    board.switch_option("two-rows")
    assert (board.show_rms, board.two_rows) == (False, True)
    board.switch_option("two-rows")
    assert board.two_rows is False
    with pytest.raises(ValueError, match="no such option: loud"):
        board.switch_option("loud")


def test_the_record_view_gives_every_input_and_output_its_rec_key(board):
    def keys(row):
        return [(view["record_shown"], view["record"]) for view in panels.strip_views(board, row)]

    board.press("input", 1, "record")
    assert (keys("input"), keys("playback"), keys("output")) == (
        [(False, False), (False, True)], [(False, False)], [(False, False), (False, False)])
    board.switch_option("record-view")
    assert board.record_view is True
    assert (keys("input"), keys("playback"), keys("output")) == (
        [(True, False), (True, True)], [(False, False)], [(True, False), (True, False)])
    board.switch_option("record-view")
    assert board.record_view is False


def test_a_mark_of_the_recorder_is_no_step_to_take_back(board):
    board.step_fader("output", 0, 1)
    board.press("input", 0, "record")
    board.press("output", 1, "record")
    assert board.marked() is True
    assert board.history.undo_label == "Monitors volume"
    board.undo()
    # The fader went back, the marks stayed; and no snapshot moves them.
    assert board.mixer.channel("output", 0).level == -12.0
    assert (board.mixer.channel("input", 0).record, board.mixer.channel("output", 1).record) == (
        True, True)
    assert board.history.undo_label == ""
    board.store_mode()
    board.press_snapshot(3)
    board.press("input", 0, "record")
    board.press("output", 1, "record")
    assert board.marked() is False
    board.press_snapshot(3)
    assert board.marked() is False


def test_a_side_of_a_pairs_phase_is_a_step_with_its_name(board):
    board.press("input", 1, "phase-right")
    assert board.history.undo_label == "Guitar phase R"
    board.press("input", 1, "phase-left")
    assert board.history.undo_label == "Guitar phase L"
    board.undo()
    board.undo()
    guitar = board.mixer.channel("input", 1)
    assert (guitar.phase, guitar.phase_right) == (False, False)
    board.redo()
    assert (guitar.phase, guitar.phase_right) == (False, True)


def test_the_toolbar_says_what_undo_and_redo_would_do(board):
    assert panels.toolbar_view(board) == {
        "can_undo": False, "undo_text": "Nothing to undo", "can_redo": False,
        "redo_text": "Nothing to redo", "mix_for": "Monitors", "solo_count": 0}
    board.press("input", 0, "solo")
    board.choose("output", 1)
    view = panels.toolbar_view(board)
    assert (view["can_undo"], view["undo_text"]) == (True, "Undo Vocal solo")
    assert (view["mix_for"], view["solo_count"]) == ("Phones", 1)
    board.undo()
    assert panels.toolbar_view(board)["redo_text"] == "Redo Vocal solo"
    assert panels.output_names(board) == ["Monitors", "Phones"]


def test_the_strips_carry_their_groups_and_the_target_of_the_mix(board):
    board.groups.members["fader"][1] = {("output", 0)}
    board.groups.members["mute"][0] = {("output", 0)}
    board.choose("output", 0)
    views = panels.strip_views(board, "output")
    assert [(v["badges"], v["target"], v["selected"]) for v in views] == [
        ("F2 M1", True, True), ("", False, False)]


def test_the_side_column_lists_slots_and_group_keys(board):
    board.store_mode()
    board.press_snapshot(1)
    assert [(v["name"], v["filled"], v["selected"]) for v in panels.snapshot_views(board)][:3] == [
        ("Tracking", False, False), ("Mixing", True, True), ("Podcast", False, False)]
    assert [v["name"] for v in panels.layout_views(board)] == [
        "All channels", "Tracking", "Podcast", "Layout 4", "Layout 5", "Layout 6"]
    assert panels.layout_views(board)[0]["selected"] is True
    board.groups.members["solo"][0] = {("input", 0)}
    board.edit_groups()
    keys = panels.group_views(board)
    assert [k["label"] for k in keys] == [
        "M1", "S1", "F1", "M2", "S2", "F2", "M3", "S3", "F3", "M4", "S4", "F4"]
    assert keys[1] == {"kind": "solo", "number": 0, "label": "S1",
                       "name": "Solo group 1, 1 channel", "on": False, "empty": False,
                       "editing": False}
    assert (keys[2]["editing"], keys[2]["empty"], keys[2]["name"]) == (
        True, True, "Fader group 1, 0 channels")


def test_the_history_alone_merges_by_control_and_time():
    clock = Clock()
    history = History(clock)
    a, b, c = ((),), ((1,),), ((2,),)
    history.record("first", "knob", a, b)
    clock.now += 0.2
    history.record("first", "knob", b, c)
    history.record("other", None, c, a)
    assert history.undo() == c
    assert history.undo() == a
    assert history.undo() is None
    assert history.redo() == c
    history.record("same", "knob", c, c)            # no change: no step
    assert history.undo_label == "first"


def test_the_example_board_has_groups_three_snapshots_and_two_layouts():
    board = demo.demo_board()
    assert board.groups.badges(("input", 0)) == "F1"
    assert board.groups.badges(("playback", 3)) == "M1"
    assert board.groups.partners(("output", 0)) == {("output", 2)}
    assert [slot is not None for slot in board.snapshots] == [True] * 3 + [False] * 5
    assert send(board, "input", 0, 3) == -3.0
    assert send(board, "playback", 0, 3) == -4.0
    assert send(board, "input", 4, 2) == -14.0  # Speakers B carries Monitors' mix
    assert board.mixer.channel("output", 0).level == -12.0
    board.press_snapshot(1)
    assert board.mixer.channel("output", 0).level == -9.0
    board.press_snapshot(2)
    assert send(board, "input", 0, 3) == 0.0
    board.press_layout(1)
    assert len(board.hidden) == 6
    assert sum(1 for view in panels.strip_views(board, "input") if view["shown"]) == 6


def test_another_desk_takes_the_place_of_the_one_before():
    board = demo.demo_board()
    board.press_layout(1)
    board.toggle_panel("input", 0, "eq")
    board.choose_cell(0, 0)
    board.ask_menu("input", 2)
    board.copy_settings()
    board.name_selected()
    board.choose_room_output(2)
    board.open_window("effects")
    board.pick_hold(2)
    board.press("input", 0, "mute")
    # Naming a channel opens its settings, where the name is typed.
    assert (len(board.hidden), board.open, board.room_output) == (
        6, {("input", 0): {"eq"}, ("input", 2): {"settings"}}, 2)
    assert None not in (board.cell, board.clipboard, board.naming)
    assert board.history.undo_label == "Vocal Mic mute"
    hold = board.hold_seconds
    other = demo.demo_mixer()
    board.load(other)
    assert board.mixer is other
    # What belonged to the channels of the desk before went with it.
    assert (board.history.undo_label, board.history.redo_label) == ("", "")
    assert [board.groups.badges((channel.row, channel.index))
            for channel in other.channels()] == [""] * 32
    assert (board.snapshots, board.snapshot_selected, board.storing) == ([None] * 8, None, False)
    assert (board.layouts, board.layout_selected, board.hidden) == ([set()] * 6, 0, set())
    assert (board.open, board.confirming) == ({}, None)
    assert (board.cell, board.clipboard, board.naming, board.room_output) == (None, None, None, 0)
    board.reset_fader("output", 0)
    assert board.history.undo_label == "Monitors volume to 0 dB"
    # What belongs to the window stays.
    assert (board.windows, board.hold_seconds, board.view, board.example) == (
        ["effects"], hold, "mixer", True)

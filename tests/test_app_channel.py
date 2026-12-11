"""A channel's panels in the mixer and on the board: what a panel's knob,
switch or handle changes, what a step of the history and a snapshot keep
of it, and what stays outside both. No window is involved.
"""

import pytest

from oscmix_desk_app import demo
from oscmix_desk_app.board import Board
from oscmix_desk_app.processing import Band, Eq
from oscmix_desk_app.values import SILENT


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def board(clock):
    return Board(demo.demo_mixer(), clock)


def vocal(board):
    return board.mixer.channel("input", 0)


def test_the_example_desk_has_a_vocal_with_low_cut_equalizer_and_compressor(board):
    channel = vocal(board)
    assert channel.eq == Eq(True, (Band("Low Shelf", 120, -2.5, 0.7), Band("Peak", 2800, 3.0, 1.4),
                                   Band("High Shelf", 9500, 2.0, 0.7)))
    assert (channel.lowcut.on, channel.lowcut.freq, channel.lowcut.slope) == (True, 90, 2)
    assert (channel.dynamics.on, channel.dynamics.compthres, channel.dynamics.expthres) == (
        True, -22.0, -55.0)
    assert (channel.phantom, channel.settings.autoset, channel.settings.fx) == (True, True, -18.0)
    guitar, synth = board.mixer.channel("input", 2), board.mixer.channel("input", 4)
    assert (guitar.phantom, guitar.settings.hiz, guitar.settings.reflevels) == (
        None, True, ("+13dBu", "+19dBu"))
    assert (synth.settings.autoset, synth.settings.hiz, synth.settings.reflevel) == (
        None, None, "+19dBu")
    assert board.mixer.channel("input", 6).settings.reflevels == ()
    assert board.mixer.channel("playback", 0).eq is None
    phones = board.mixer.channel("output", 3)
    assert (phones.settings.crossfeed, phones.settings.reflevels) == (2, ("Low", "High"))
    assert board.mixer.channel("output", 0).settings.roomdelay == 0.6


def test_a_panels_knob_is_turned_like_any_knob_of_the_strip(board):
    board.turn("input", 0, "eq.band1gain", 0.75)
    assert vocal(board).eq.bands[0].gain == 10.0
    board.step_knob("input", 0, "dynamics.compthres", -2, False)
    assert vocal(board).dynamics.compthres == -24.0
    board.reset_knob("input", 0, "eq.band1gain")
    assert vocal(board).eq.bands[0].gain == 0.0
    board.turn("output", 3, "volumecal", 0.0)
    assert board.mixer.channel("output", 3).settings.volumecal == -24.0


def test_a_knob_the_channel_lacks_is_ignored_and_an_unknown_one_refused(board):
    daw = board.mixer.channel("playback", 0)
    board.turn("playback", 0, "eq.band1gain", 0.9)
    board.step_knob("playback", 0, "dynamics.gain", 3, False)
    board.reset_knob("playback", 0, "lowcut.freq")
    assert (daw.eq, daw.dynamics, daw.lowcut) == (None, None, None)
    assert board.history.undo_label == ""
    with pytest.raises(ValueError, match=r"no such knob: eq\.band4gain"):
        board.turn("input", 0, "eq.band4gain", 0.5)


def test_a_panels_switch_and_a_type_key_are_keys_like_mute(board):
    board.press("input", 0, "eq")
    assert vocal(board).eq.on is False
    board.press("input", 0, "autolevel")
    assert vocal(board).autolevel.on is True
    board.press("input", 2, "hi-z")
    assert board.mixer.channel("input", 2).settings.hiz is False
    board.press("input", 0, "band1type")
    assert vocal(board).eq.bands[0].kind == "High Pass"
    with pytest.raises(ValueError, match="no such key: band4type"):
        board.press("input", 0, "band4type")
    with pytest.raises(ValueError, match="no such switch on this channel: hi-z"):
        board.press("input", 0, "hi-z")


def test_a_step_of_the_history_says_what_was_touched_on_which_channel(board):
    said = []
    for request, arguments in (
            (board.turn, ("input", 0, "eq.band2freq", 0.5)),
            (board.press, ("input", 0, "lowcut")),
            (board.press, ("input", 0, "band3type")),
            (board.step_knob, ("output", 0, "fx", 1, False)),
            (board.reset_knob, ("input", 0, "dynamics.gain")),
            (board.pick, ("input", 0, "preset", 3)),
            (board.pick, ("output", 3, "crossfeed", 0)),
            (board.move_handle, ("input", 0, "band1", 0.4, 0.4)),
            (board.reset_handle, ("input", 0, "band1")),
            (board.step_handle, ("input", 0, "comp", "x", 1, False))):
        request(*arguments)
        said.append(board.history.undo_label)
    assert said == [
        "Vocal Mic EQ band 2 frequency", "Vocal Mic low cut", "Vocal Mic EQ band 3 type",
        "Monitors FX return", "Vocal Mic dynamics gain reset", "Vocal Mic EQ preset",
        "Phones crossfeed", "Vocal Mic EQ band 1", "Vocal Mic EQ band 1 to 0 dB",
        "Vocal Mic compressor"]


def test_undo_takes_back_what_a_panel_changed(board):
    before = vocal(board).eq
    board.pick("input", 0, "preset", 0)
    assert [band.gain for band in vocal(board).eq.bands] == [0.0, 0.0, 0.0]
    board.undo()
    assert vocal(board).eq == before
    board.redo()
    assert [band.freq for band in vocal(board).eq.bands] == [100, 1000, 8000]


def test_a_dragged_handle_is_one_step_and_the_next_drag_another(board, clock):
    before = vocal(board).eq
    board.hold(True)
    for x in (0.60, 0.55, 0.50):
        board.move_handle("input", 0, "band2", x, 0.3)
    board.hold(False)
    between = vocal(board).eq
    assert between.bands[1].freq == 632
    board.hold(True)
    board.move_handle("input", 0, "band2", 0.5, 0.6)
    board.hold(False)
    board.undo()
    assert vocal(board).eq == between
    board.undo()
    assert vocal(board).eq == before
    assert board.history.undo_label == ""


def test_wheel_clicks_on_a_handle_join_into_one_step(board, clock):
    for _ in range(3):
        board.step_handle("input", 0, "comp", "z", 1, False)
        clock.now += 0.2
    assert vocal(board).dynamics.compratio == pytest.approx(3.6)
    board.undo()
    assert vocal(board).dynamics.compratio == 3.0


def test_a_handle_of_a_plot_the_channel_lacks_does_nothing(board):
    board.move_handle("playback", 0, "band1", 0.5, 0.5)
    board.step_handle("playback", 0, "comp", "x", 1, False)
    board.reset_handle("playback", 0, "band2")
    assert board.history.undo_label == ""


def test_a_snapshot_keeps_a_channels_processing(board):
    board.store_mode()
    board.press_snapshot(4)
    board.press("input", 0, "dynamics")
    board.turn("input", 0, "eq.band3gain", 1.0)
    board.pick("output", 3, "crossfeed", 5)
    board.press_snapshot(4)
    assert vocal(board).dynamics.on is True
    assert vocal(board).eq.bands[2].gain == 2.0
    assert board.mixer.channel("output", 3).settings.crossfeed == 2


def test_a_panel_opens_beside_its_strip_and_closes_again(board):
    board.toggle_panel("input", 0, "eq")
    board.toggle_panel("input", 0, "settings")
    assert board.open[("input", 0)] == {"eq", "settings"}
    board.toggle_panel("input", 0, "eq")
    assert board.open[("input", 0)] == {"settings"}
    # A playback channel has settings and nothing else to show.
    board.toggle_panel("playback", 2, "dynamics")
    board.toggle_panel("playback", 2, "eq")
    board.toggle_panel("playback", 2, "settings")
    assert board.open[("playback", 2)] == {"settings"}
    with pytest.raises(ValueError, match="no such panel: routing"):
        board.toggle_panel("input", 0, "routing")
    with pytest.raises(IndexError):
        board.toggle_panel("input", 40, "eq")


def test_phantom_power_is_switched_only_by_the_answer_to_its_question(board):
    assert vocal(board).phantom is True
    board.ask_phantom("input", 0)
    assert board.confirming == ("input", 0)
    assert vocal(board).phantom is True
    board.answer_phantom(False)
    assert (board.confirming, vocal(board).phantom) == (None, True)
    board.ask_phantom("input", 0)
    board.answer_phantom(True)
    assert (board.confirming, vocal(board).phantom) == (None, False)
    # An answer nobody asked for switches nothing.
    board.answer_phantom(True)
    assert vocal(board).phantom is False


def test_a_channel_without_phantom_power_is_not_asked(board):
    board.ask_phantom("input", 4)
    assert board.confirming is None
    board.ask_phantom("output", 0)
    assert board.confirming is None


def test_closing_the_settings_drops_the_question(board):
    board.toggle_panel("input", 0, "settings")
    board.ask_phantom("input", 0)
    board.toggle_panel("input", 0, "settings")
    assert board.confirming is None
    assert vocal(board).phantom is True


def test_phantom_power_stays_out_of_the_history_and_out_of_the_snapshots(board):
    board.store_mode()
    board.press_snapshot(5)
    board.press("input", 0, "msproc")
    board.ask_phantom("input", 0)
    board.answer_phantom(True)
    assert board.history.undo_label == "Vocal Mic M/S"
    board.undo()
    assert (vocal(board).settings.msproc, vocal(board).phantom) == (False, False)
    board.press_snapshot(5)
    assert vocal(board).phantom is False


@pytest.mark.parametrize(("typed", "kept"), [
    ("Lead Vox", "Lead Vox"), ("  Room L  ", "Room L"), ("A very long name", "A very long"),
    ("Gesang \u00e4\u00f6\u00fc 1", "Gesang  1"), ("Tab\tand\nline", "Tabandline"),
    ("", "Vocal Mic"), ("   ", "Vocal Mic"), ("\u00e4\u00f6\u00fc", "Vocal Mic"),
])
def test_a_name_is_kept_as_the_device_can_hold_it(board, typed, kept):
    board.rename("input", 0, typed)
    assert vocal(board).name == kept


def test_a_name_is_no_step_of_the_history_and_no_part_of_a_snapshot(board):
    board.store_mode()
    board.press_snapshot(6)
    board.rename("input", 0, "Lead Vox")
    assert board.history.undo_label == ""
    board.move_fader("input", 0, 0.0)
    assert board.history.undo_label == "Lead Vox send"
    board.press_snapshot(6)
    assert (vocal(board).name, vocal(board).level) == ("Lead Vox", -6.0)
    assert vocal(board).level != SILENT

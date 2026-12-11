"""Values a hand types: a level into a fader's field, a number into a knob
that has the keyboard. No window is involved.
"""

import pytest

from oscmix_desk_app import demo, knobs, matrix, processing
from oscmix_desk_app.board import Board
from oscmix_desk_app.knobs import Parameter
from oscmix_desk_app.mixer import Channel, Mixer, typed_value
from oscmix_desk_app.values import SILENT


@pytest.fixture
def board():
    mixer = Mixer([
        Channel("input", 0, "Vocal", "Mic", level=-6.0, gain=30, gain_max=75),
        Channel("input", 1, "Guitar", "Inst", level=-9.0),
        Channel("playback", 0, "DAW", "Playback", level=0.0),
        Channel("output", 0, "Monitors", "Analog", level=-12.0),
        Channel("output", 1, "Phones", "Phones", level=-18.0),
    ])
    return Board(mixer, lambda: 100.0)


def level(board, row, index):
    return board.mixer.channel(row, index).level


def test_a_typed_level_sets_the_fader_and_is_a_step_of_the_history(board):
    board.type_fader("input", 0, "-12,3")
    assert level(board, "input", 0) == -12.3
    assert board.history.undo_label == "Vocal send"
    board.type_fader("output", 1, "+3 dB")
    assert level(board, "output", 1) == 3.0
    assert board.history.undo_label == "Phones volume"


def test_two_typed_levels_of_one_fader_are_two_steps(board):
    board.type_fader("input", 0, "-20")
    board.type_fader("input", 0, "-30")
    board.undo()
    assert level(board, "input", 0) == -20.0
    board.undo()
    assert level(board, "input", 0) == -6.0


def test_a_typed_level_ends_at_the_faders_ends(board):
    board.type_fader("input", 0, "12")
    assert level(board, "input", 0) == 6.0
    board.type_fader("input", 0, "-65")
    assert level(board, "input", 0) == -65.0
    board.type_fader("input", 0, "-65.1")
    assert level(board, "input", 0) == SILENT
    board.type_fader("input", 1, "-inf")
    assert level(board, "input", 1) == SILENT


def test_the_faders_of_a_group_follow_a_typed_level(board):
    board.groups.members["fader"][0] = {("input", 0), ("input", 1)}
    board.press_group("fader", 0)
    board.type_fader("input", 0, "-10")
    assert (level(board, "input", 0), level(board, "input", 1)) == (-10.0, -13.0)


def test_a_text_that_names_no_level_changes_nothing_and_is_told(board):
    board.type_fader("input", 0, "  loud ")
    assert level(board, "input", 0) == -6.0
    assert board.history.undo_label == ""
    assert board.message == 'Vocal send: "loud" is not a value'


def test_a_typed_pan_names_a_side_or_a_number(board):
    board.type_knob("input", 0, "pan", "L30")
    assert board.mixer.channel("input", 0).pan == -30
    assert board.history.undo_label == "Vocal pan"
    board.type_knob("input", 0, "pan", "r 12")
    assert board.mixer.channel("input", 0).pan == 12
    # Each typed value is a step of its own.
    board.undo()
    assert board.mixer.channel("input", 0).pan == -30
    board.type_knob("input", 0, "pan", "c")
    assert board.mixer.channel("input", 0).pan == 0
    board.type_knob("input", 0, "pan", "-250")
    assert board.mixer.channel("input", 0).pan == -100
    board.type_knob("input", 0, "pan", "40,6")
    assert board.mixer.channel("input", 0).pan == 41


def test_a_typed_gain_stays_inside_the_preamps_range(board):
    board.type_knob("input", 0, "gain", "40,6")
    assert board.mixer.channel("input", 0).gain == 41
    board.type_knob("input", 0, "gain", "99")
    assert board.mixer.channel("input", 0).gain == 75
    board.type_knob("input", 0, "gain", "-3")
    assert board.mixer.channel("input", 0).gain == 0
    # A channel without a preamp has no gain to set.
    board.type_knob("input", 1, "gain", "12")
    assert board.mixer.channel("input", 1).gain is None


def test_a_pair_keeps_the_distance_of_its_two_gains_under_a_typed_one(board):
    channel = board.mixer.channel("input", 0)
    channel.gain_offset = -10
    board.type_knob("input", 0, "gain", "50")
    assert (channel.gain, channel.gain_offset) == (50, -10)


@pytest.mark.parametrize(("knob", "text"), [
    ("pan", "left"), ("pan", "-inf"), ("gain", "-inf"), ("gain", ""), ("eq.band1gain", "up"),
    ("eq.band1gain", "-inf"), ("lowcut.slope", "7"), ("lowcut.slope", "steep"),
])
def test_a_text_that_names_no_value_of_the_knob_is_none(knob, text):
    assert typed_value(knob, text) is None


def test_a_word_without_a_number_is_not_what_a_text_without_one_names():
    spec = Parameter("lowcut", "slope", 0, 2, 1, words=("Off", "6", "12"))
    assert knobs.typed(spec, "12 dB") == 2.0
    assert knobs.typed(spec, "steep") is None


def test_a_knob_the_channel_does_not_have_takes_nothing():
    board = demo.demo_board()
    before = board.mixer.state()
    assert board.mixer.channel("playback", 0).eq is None
    board.type_knob("playback", 0, "eq.band1gain", "3")
    assert board.mixer.state() == before


def test_a_knob_that_is_given_no_value_keeps_its_own_and_says_so():
    board = demo.demo_board()
    before = board.mixer.state()
    board.type_knob("input", 0, "eq.band1gain", "up")
    assert board.mixer.state() == before
    assert board.history.undo_label == ""
    assert board.message == 'Vocal Mic EQ band 1 gain: "up" is not a value'


def test_a_typed_value_is_laid_on_the_knobs_range_and_steps():
    board = demo.demo_board()
    vocal = board.mixer.channel("input", 0)
    board.type_knob("input", 0, "eq.band1gain", "3,2")
    assert vocal.eq.bands[0].gain == 3.0
    assert board.history.undo_label == "Vocal Mic EQ band 1 gain"
    board.type_knob("input", 0, "eq.band1gain", "-50")
    assert vocal.eq.bands[0].gain == -20.0
    board.type_knob("input", 0, "eq.band2freq", "2.8k")
    assert vocal.eq.bands[1].freq == 2800
    board.type_knob("input", 0, "eq.band2freq", "50k")
    assert vocal.eq.bands[1].freq == 20000
    board.type_knob("input", 0, "dynamics.compratio", "4:1")
    assert vocal.dynamics.compratio == 4.0


def test_a_knob_that_can_be_off_takes_silence_and_a_knob_of_words_its_number():
    board = demo.demo_board()
    vocal = board.mixer.channel("input", 0)
    board.type_knob("input", 0, "fx", "-inf")
    assert vocal.settings.fx == SILENT
    board.type_knob("input", 0, "fx", "\u221212")
    assert vocal.settings.fx == -12.0
    assert knobs.text(vocal, processing.PARAMETERS["lowcut.slope"]) == "18?"
    board.type_knob("input", 0, "lowcut.slope", "6")
    assert vocal.lowcut.slope == 0
    assert knobs.text(vocal, processing.PARAMETERS["lowcut.slope"]) == "6?"


def test_the_effects_and_the_control_room_take_typed_values():
    board = demo.demo_board()
    board.type_effect("reverb.time", "2,5")
    assert board.mixer.reverb.time == 2.5
    assert board.history.undo_label == "Reverb time"
    board.type_effect("reverb.time", "3")
    board.undo()
    assert board.mixer.reverb.time == 2.5
    board.type_effect("echo.feedback", "many")
    assert board.mixer.echo.feedback == 35
    assert board.message == 'Echo feedback: "many" is not a value'
    board.type_room("dimreduction", "-30")
    assert board.mixer.room.dimreduction == -30.0
    assert board.history.undo_label == "Dim reduction"
    board.type_room("dimreduction", "5")
    assert board.mixer.room.dimreduction == 0.0
    board.type_room("recallvolume", "soft")
    assert board.message == 'Recall volume: "soft" is not a value'


def test_the_chosen_cell_of_the_matrix_takes_a_typed_level_and_pan(board):
    board.choose_cell(1, 1)
    board.type_cell_knob("level", "-20,25")
    assert board.mixer.send("input", 1, 1) == (-20.2, 0)
    assert board.history.undo_label == "Guitar to Phones"
    board.type_cell_knob("pan", "R20")
    assert board.mixer.send("input", 1, 1) == (-20.2, 20)
    assert board.history.undo_label == "Guitar to Phones pan"
    board.type_cell_knob("pan", "L5")
    board.undo()
    assert board.mixer.send("input", 1, 1) == (-20.2, 20)
    board.type_cell_knob("pan", "12,6")
    assert board.mixer.send("input", 1, 1) == (-20.2, 13)
    board.type_cell_knob("pan", "300")
    assert board.mixer.send("input", 1, 1) == (-20.2, 100)
    board.type_cell_knob("level", "zz")
    assert board.mixer.send("input", 1, 1) == (-20.2, 100)
    assert board.message == 'Guitar to Phones: "zz" is not a value'
    board.type_cell_knob("pan", "zz")
    assert board.message == 'Guitar to Phones pan: "zz" is not a value'


def test_a_matrix_without_a_cell_takes_no_typed_value():
    board = Board(Mixer([Channel("input", 0, "Vocal", "Mic", level=-6.0)]), lambda: 100.0)
    board.type_cell_knob("level", "-3")
    assert board.history.undo_label == ""
    assert board.message == ""


def test_a_cell_has_no_other_knob_to_type_into():
    with pytest.raises(ValueError, match="no such knob of a cell: width"):
        matrix.typed("width", "3")

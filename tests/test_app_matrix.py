"""The matrix: every send in a cell of its own, what a hand may do to a
cell, and what the matrix shows. No window is involved.
"""

import pytest

from oscmix_desk_app import demo, matrix, matrixviews, panels
from oscmix_desk_app.board import Board
from oscmix_desk_app.mixer import Channel, Mixer
from oscmix_desk_app.values import SILENT

VOCAL_TO_MONITORS = ("input", 0, 0)
VOCAL_TO_PHONES = ("input", 0, 3)
MIC2_TO_PHONES = ("input", 1, 3)


@pytest.fixture
def mixer():
    return demo.demo_mixer()


@pytest.fixture
def board():
    return demo.demo_board()


def test_the_lines_are_the_inputs_and_then_the_playback_channels(mixer):
    listed = matrix.sources(mixer)
    assert len(listed) == 22
    assert [channel.name for channel in listed[:2]] == ["Vocal Mic", "Mic 2"]
    assert (listed[11].name, listed[12].name) == ("ADAT 7/8", "DAW \u00b7 main-out")
    assert matrix.at(mixer, 0, 0) == ("input", 0, 0)
    assert matrix.at(mixer, 11, 9) == ("input", 11, 9)
    assert matrix.at(mixer, 12, 3) == ("playback", 0, 3)
    assert matrix.at(mixer, 21, 0) == ("playback", 9, 0)
    for line in (0, 11, 12, 21):
        assert matrix.line_of(mixer, matrix.at(mixer, line, 5)) == line


@pytest.mark.parametrize(("line", "column", "message"), [
    (22, 0, "no such line of the matrix: 22"), (-1, 0, "no such line of the matrix: -1"),
    (0, 10, "no such column of the matrix: 10"), (0, -1, "no such column of the matrix: -1"),
])
def test_a_place_outside_the_matrix_is_refused(mixer, line, column, message):
    with pytest.raises(ValueError, match=message):
        matrix.at(mixer, line, column)


def test_a_cell_holds_the_level_and_the_pan_of_one_send(mixer):
    assert mixer.send("input", 0, 0) == (-6.0, 0)
    assert mixer.send("input", 0, 3) == (-3.0, 0)
    assert mixer.send("input", 0, 6) == (0.0, 0)
    assert mixer.send("input", 0, 1) == (SILENT, 0)
    assert mixer.send("playback", 1, 1) == (0.0, 0)
    assert matrix.name(mixer, VOCAL_TO_PHONES) == "Vocal Mic to Phones"


def test_a_cell_and_a_strip_are_two_views_of_one_send(mixer):
    vocal = mixer.channel("input", 0)
    # The strips show the sends to the monitors: that cell moves the fader.
    mixer.set_send("input", 0, 0, level=-20.0, pan=-30)
    assert (vocal.level, vocal.pan) == (-20.0, -30)
    # Another cell leaves the strip alone, until the mix is made for its output.
    mixer.set_send("input", 0, 3, level=-1.0, pan=40)
    assert (vocal.level, vocal.pan) == (-20.0, -30)
    mixer.mix_for(3)
    assert (vocal.level, vocal.pan) == (-1.0, 40)
    # And a fader that was moved is what its cell holds.
    vocal.level = -7.5
    assert mixer.send("input", 0, 3) == (-7.5, 40)
    assert mixer.send("input", 0, 0) == (-20.0, -30)


def test_only_a_level_or_only_a_pan_can_be_set(mixer):
    mixer.set_send("input", 0, 3, pan=15)
    assert mixer.send("input", 0, 3) == (-3.0, 15)
    mixer.set_send("input", 0, 3, level=SILENT)
    assert mixer.send("input", 0, 3) == (SILENT, 15)


def test_an_output_sends_nowhere_and_a_missing_output_takes_nothing(mixer):
    with pytest.raises(ValueError, match="no channel that sends: output 0"):
        mixer.send("output", 0, 0)
    with pytest.raises(ValueError, match="no channel that sends: input 12"):
        mixer.set_send("input", 12, 0, level=0.0)
    with pytest.raises(ValueError, match="no such output: 10"):
        mixer.send("input", 0, 10)
    with pytest.raises(ValueError, match="no such output: -1"):
        mixer.set_send("input", 0, -1, level=0.0)


def test_the_wheel_moves_a_cell_as_it_moves_a_fader(mixer):
    matrix.step(mixer, VOCAL_TO_PHONES, 1)
    assert mixer.send(*VOCAL_TO_PHONES)[0] == -2.5
    matrix.step(mixer, VOCAL_TO_PHONES, -3)
    assert mixer.send(*VOCAL_TO_PHONES)[0] == -4.0
    # A send that is off starts at the lower end of a fader, and ends there.
    matrix.step(mixer, MIC2_TO_PHONES, 1)
    assert mixer.send(*MIC2_TO_PHONES)[0] == -65.0
    matrix.step(mixer, MIC2_TO_PHONES, -1)
    assert mixer.send(*MIC2_TO_PHONES)[0] == SILENT


def test_a_double_click_switches_a_cell_between_unity_and_off(mixer):
    matrix.toggle(mixer, MIC2_TO_PHONES)
    assert mixer.send(*MIC2_TO_PHONES)[0] == 0.0
    matrix.toggle(mixer, MIC2_TO_PHONES)
    assert mixer.send(*MIC2_TO_PHONES)[0] == SILENT
    matrix.toggle(mixer, VOCAL_TO_PHONES)
    assert mixer.send(*VOCAL_TO_PHONES)[0] == SILENT


def test_the_knobs_of_a_cell_set_its_level_and_its_pan(mixer):
    matrix.turn(mixer, VOCAL_TO_PHONES, "level", 1.0)
    matrix.turn(mixer, VOCAL_TO_PHONES, "pan", 0.25)
    assert mixer.send(*VOCAL_TO_PHONES) == (6.0, -50)
    matrix.turn(mixer, VOCAL_TO_PHONES, "level", 0.0)
    assert mixer.send(*VOCAL_TO_PHONES)[0] == SILENT
    matrix.step_knob(mixer, VOCAL_TO_PHONES, "level", 2, False)
    matrix.step_knob(mixer, VOCAL_TO_PHONES, "pan", 3, False)
    assert mixer.send(*VOCAL_TO_PHONES) == (-64.5, -35)
    matrix.step_knob(mixer, VOCAL_TO_PHONES, "pan", -2, True)
    assert mixer.send(*VOCAL_TO_PHONES)[1] == -37
    matrix.step_knob(mixer, VOCAL_TO_PHONES, "pan", 40, False)
    assert mixer.send(*VOCAL_TO_PHONES)[1] == 100
    matrix.reset(mixer, VOCAL_TO_PHONES, "level")
    matrix.reset(mixer, VOCAL_TO_PHONES, "pan")
    assert mixer.send(*VOCAL_TO_PHONES) == (0.0, 0)


def test_the_keys_of_a_cell_set_unity_off_and_one_level_to_every_output(mixer):
    matrix.press(mixer, MIC2_TO_PHONES, "zero")
    assert mixer.send(*MIC2_TO_PHONES)[0] == 0.0
    matrix.press(mixer, MIC2_TO_PHONES, "off")
    assert mixer.send(*MIC2_TO_PHONES)[0] == SILENT
    mixer.set_send("input", 0, 6, pan=-20)
    matrix.press(mixer, VOCAL_TO_PHONES, "all")
    assert [mixer.send("input", 0, output)[0] for output in range(10)] == [-3.0] * 10
    # The pans stay where they are, and no other source is touched.
    assert mixer.send("input", 0, 6)[1] == -20
    assert mixer.send("input", 2, 0)[0] == -9.0


@pytest.mark.parametrize("request_", [
    lambda mixer: matrix.turn(mixer, VOCAL_TO_PHONES, "gain", 0.5),
    lambda mixer: matrix.step_knob(mixer, VOCAL_TO_PHONES, "gain", 1, False),
    lambda mixer: matrix.reset(mixer, VOCAL_TO_PHONES, "gain"),
])
def test_a_cell_has_two_knobs_and_no_other(mixer, request_):
    with pytest.raises(ValueError, match="no such knob of a cell: gain"):
        request_(mixer)


def test_a_cell_has_three_keys_and_no_other(mixer):
    with pytest.raises(ValueError, match="no such key of a cell: mute"):
        matrix.press(mixer, VOCAL_TO_PHONES, "mute")


def test_the_bar_starts_at_the_first_source_and_the_output_mixed_for(board):
    assert board.chosen_cell() == VOCAL_TO_MONITORS
    board.mix_for(3)
    assert board.chosen_cell() == VOCAL_TO_PHONES
    board.choose_cell(13, 1)
    board.mix_for(0)
    assert board.chosen_cell() == ("playback", 1, 1)


def test_a_desk_without_sources_has_no_cell_to_choose():
    board = Board(Mixer([Channel("output", 0, "Main", "Analog")]))
    assert board.chosen_cell() is None
    board.press_cell("zero")
    board.turn_cell("level", 0.5)
    assert board.history.undo_label == ""
    assert matrixviews.bar(board)["has_cell"] is False
    assert matrixviews.cells(board) == []


def test_the_wheel_on_a_cell_chooses_it_and_is_a_step_of_the_history(board):
    board.step_cell(0, 3, 1)
    assert board.chosen_cell() == VOCAL_TO_PHONES
    assert board.mixer.send(*VOCAL_TO_PHONES)[0] == -2.5
    assert board.history.undo_label == "Vocal Mic to Phones"
    board.undo()
    assert board.mixer.send(*VOCAL_TO_PHONES)[0] == -3.0


def test_wheel_clicks_on_one_cell_join_and_a_double_click_stands_alone():
    moments = iter([0.0, 0.1, 0.2, 0.3, 0.4])
    board = Board(demo.demo_mixer(), clock=lambda: next(moments))
    board.step_cell(0, 3, 1)
    board.step_cell(0, 3, 1)
    board.step_cell(2, 3, 1)
    board.toggle_cell(2, 3)
    assert board.mixer.send(*VOCAL_TO_PHONES)[0] == -2.0
    assert board.mixer.send("input", 2, 3)[0] == SILENT
    board.undo()
    assert board.mixer.send("input", 2, 3)[0] == -11.5
    board.undo()
    assert board.mixer.send("input", 2, 3)[0] == -12.0
    board.undo()
    assert board.mixer.send(*VOCAL_TO_PHONES)[0] == -3.0
    assert board.history.undo_label == ""


def test_the_knobs_and_keys_of_the_bar_act_on_the_chosen_cell(board):
    board.choose_cell(1, 3)
    board.press_cell("zero")
    assert board.mixer.send(*MIC2_TO_PHONES)[0] == 0.0
    assert board.history.undo_label == "Mic 2 to Phones"
    board.turn_cell("pan", 1.0)
    assert board.mixer.send(*MIC2_TO_PHONES)[1] == 100
    assert board.history.undo_label == "Mic 2 to Phones pan"
    board.reset_cell_knob("pan")
    board.step_cell_knob("level", -2, False)
    assert board.mixer.send(*MIC2_TO_PHONES) == (-1.0, 0)
    board.reset_cell_knob("level")
    assert board.mixer.send(*MIC2_TO_PHONES)[0] == 0.0
    board.press_cell("all")
    assert board.mixer.send("input", 1, 9)[0] == 0.0
    board.undo()
    assert board.mixer.send("input", 1, 9)[0] == SILENT


def test_a_fader_group_does_not_reach_into_the_matrix(board):
    # Vocal Mic and Guitar DI are tied in fader group 1, which is on: in the
    # mixer their faders move together, in the matrix a cell is one send.
    board.step_cell(0, 0, 2)
    assert board.mixer.send("input", 0, 0)[0] == -5.0
    assert board.mixer.send("input", 2, 0)[0] == -9.0


def test_the_mixer_and_the_matrix_show_one_send(board):
    board.step_cell(0, 0, 1)
    strip = panels.strip_views(board, "input")[0]
    assert strip["fader_text"] == "\u22125.5"
    board.move_fader("input", 4, 1.0)
    cells = matrixviews.cells(board)
    assert cells[4 * 10]["text"] == "+6.0"


def test_the_window_shows_the_mixer_or_the_matrix(board):
    assert board.view == "mixer"
    board.show("matrix")
    assert board.view == "matrix"
    with pytest.raises(ValueError, match="no such view: routing"):
        board.show("routing")
    # A column's head makes the mix for its output and goes to the mixer.
    board.choose_column(3)
    assert (board.view, board.mixer.submix) == ("mixer", 3)


def test_the_columns_are_the_outputs_with_the_one_mixed_for_marked(board):
    heads = matrixviews.heads(board)
    assert heads[0] == {"name": "Monitors", "pair": "1/2", "target": True}
    assert heads[3] == {"name": "Phones", "pair": "7/8", "target": False}
    assert [head["pair"] for head in heads][-1] == "19/20"
    board.mix_for(3)
    assert [head["target"] for head in matrixviews.heads(board)].index(True) == 3


def test_a_line_names_its_source_and_what_it_is(board):
    lines = matrixviews.lines(board)
    assert len(lines) == 22
    assert lines[0] == {"name": "Vocal Mic", "detail": "Mic"}
    assert lines[6] == {"name": "SPDIF", "detail": "SPDIF"}
    assert lines[12] == {"name": "DAW \u00b7 main-out", "detail": "1/2"}
    assert lines[21] == {"name": "Playback 19/20", "detail": "19/20"}


def test_the_cells_come_line_after_line_and_an_off_send_shows_nothing(board):
    cells = matrixviews.cells(board)
    assert len(cells) == 220
    assert cells[0] == {"on": True, "text": "\u22126.0", "name": "Vocal Mic to Monitors",
                        "value": "\u22126.0 dB", "position": pytest.approx(0.6305, abs=0.0001)}
    assert cells[1] == {"on": False, "text": "", "name": "Vocal Mic to Out 3/4",
                        "value": "off", "position": 0.0}
    assert cells[6]["value"] == "0.0 dB"
    assert cells[12 * 10 + 3]["name"] == "DAW \u00b7 main-out to Phones"
    assert cells[12 * 10 + 3]["text"] == "\u22124.0"
    assert sum(cell["on"] for cell in cells) == 18


def test_the_bar_shows_the_chosen_cell_with_its_two_knobs(board):
    assert matrixviews.bar(board) == {
        "has_cell": True, "title": "Vocal Mic \u2192 Monitors", "line": 0, "column": 0,
        "level": {"name": "Cell level", "text": "\u22126.0", "value": "\u22126.0 dB",
                  "position": pytest.approx(0.6305, abs=0.0001)},
        "pan": {"name": "Cell pan", "text": "C", "value": "C", "position": 0.5},
    }
    board.choose_cell(13, 3)
    board.turn_cell("pan", 0.75)
    bar = matrixviews.bar(board)
    assert (bar["title"], bar["line"], bar["column"]) == ("out-34 \u2192 Phones", 13, 3)
    assert bar["level"] == {"name": "Cell level", "text": "\u2212\u221e", "value": "off",
                            "position": 0.0}
    assert bar["pan"] == {"name": "Cell pan", "text": "R50", "value": "R50", "position": 0.75}

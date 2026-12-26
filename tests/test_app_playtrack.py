"""The track of a take the interface's recorder plays on a channel: what a
hand, a typed text and a report make of it, how it is written, and what
keeps out of it. No window is involved.
"""

import pytest

from oscmix_desk_app import channelviews, demo, reports, wire
from oscmix_desk_app.board import Board
from oscmix_desk_app.processing import Play


@pytest.fixture
def board():
    return Board(demo.demo_mixer(), lambda: 100.0)


def tracks(board, row, index):
    return board.mixer.channel(row, index).play.track


def written(board):
    return {path: value.args[0] for path, value in wire.render(board.mixer).items()
            if path.endswith("/playchan") and value.args[0]}


def panel(board, row, index):
    """The one settings panel that is open in a row."""
    board.toggle_panel(row, index, "settings")
    (view,) = channelviews.settings_views(board, row)
    board.toggle_panel(row, index, "settings")
    return view


def shown(board, row, index):
    return panel(board, row, index)["play"]["text"]


def test_a_pair_holds_one_track_and_both_its_channels_are_written_with_it(board):
    # The vocal is input 1 alone, the synth the pair 5/6, the phones the pair 7/8.
    assert written(board) == {}
    board.step_knob("input", 0, "playchan", 3, False)
    board.step_knob("input", 4, "playchan", 5, False)
    board.type_knob("output", 3, "playchan", "11/12")
    assert (tracks(board, "input", 0), tracks(board, "input", 4), tracks(board, "output", 3)) == (
        3, 5, 11)
    assert written(board) == {"/input/1/playchan": 3, "/input/5/playchan": 5,
                              "/input/6/playchan": 5, "/output/7/playchan": 11,
                              "/output/8/playchan": 11}


def test_the_last_track_is_sixty_and_a_pair_keeps_room_for_its_second(board):
    board.type_knob("input", 0, "playchan", "99")
    board.turn("input", 4, "playchan", 1.0)
    assert (tracks(board, "input", 0), tracks(board, "input", 4)) == (60, 59)
    assert (shown(board, "input", 0), shown(board, "input", 4)) == ("60", "59/60")


@pytest.mark.parametrize("off", ["off", " Off ", "0"])
def test_none_is_typed_as_a_word_or_as_nought(board, off):
    board.type_knob("input", 4, "playchan", "7")
    board.type_knob("input", 4, "playchan", off)
    assert tracks(board, "input", 4) == 0


def test_a_double_click_takes_the_track_of_a_pair_away(board):
    board.type_knob("input", 4, "playchan", "7")
    board.reset_knob("input", 4, "playchan")
    assert tracks(board, "input", 4) == 0


def test_a_report_of_either_channel_is_the_pair_s_and_is_not_made_to_fit(board):
    assert reports.absorb(board.mixer, "/input/5/playchan", (9,)) is True
    assert reports.absorb(board.mixer, "/output/8/playchan", (60,)) is True
    assert (tracks(board, "input", 4), tracks(board, "output", 3)) == (9, 60)
    # The last track has none after it for the pair's second channel.
    assert shown(board, "output", 3) == "60/-"
    assert written(board) == {"/input/5/playchan": 9, "/input/6/playchan": 9,
                              "/output/7/playchan": 60, "/output/8/playchan": 60}


def test_the_knob_reads_the_tracks_of_both_sides(board):
    assert (shown(board, "input", 0), shown(board, "input", 4)) == ("off", "off")
    board.type_knob("input", 0, "playchan", "5")
    board.type_knob("input", 4, "playchan", "5")
    assert (shown(board, "input", 0), shown(board, "input", 4)) == ("5", "5/6")


def test_a_playback_channel_has_none(board):
    board.step_knob("playback", 0, "playchan", 3, False)
    assert board.mixer.channel("playback", 0).play is None
    assert panel(board, "playback", 0)["has_play"] is False
    assert reports.absorb(board.mixer, "/playback/1/playchan", (3,)) is False


def test_a_track_is_no_step_of_the_history_and_no_part_of_a_kept_mix(board):
    kept = board.mixer.state()
    board.type_knob("input", 0, "playchan", "5")
    assert board.history.undo_label == ""
    assert board.mixer.state() == kept
    board.mixer.restore(kept)
    assert board.mixer.channel("input", 0).play == Play(5)

"""The meters' bars: a single channel has one, a pair one for each of its
channels, with one held peak for the strip."""

import pytest

from oscmix_desk_app import demo
from oscmix_desk_app.meters import Meters, level_view
from oscmix_desk_app.values import SILENT


@pytest.fixture
def board():
    return demo.demo_board()


def shown(board, said, row="input", index=4):
    """What the meter of one strip shows while its source says ``said``."""
    def levels(asked_row, asked_index, _seconds):
        return said if (asked_row, asked_index) == (row, index) else (SILENT, SILENT)

    return Meters(board, levels, clock=lambda: 0.0).frame()[row][index]


def test_a_pairs_second_channel_has_a_bar_of_its_own():
    assert level_view(-6.0, -12.0, -3.0, (-30.0, -36.0)) == {
        "peak": pytest.approx(0.9), "rms": pytest.approx(0.8), "pair": True,
        "peak_right": pytest.approx(0.5), "rms_right": pytest.approx(0.4),
        "hold": pytest.approx(0.95), "over": False, "text": "\u22123.0"}
    # A silent second channel is a bar all the same.
    silent = level_view(-6.0, -12.0, -6.0, (SILENT, SILENT))
    assert (silent["pair"], silent["peak_right"], silent["rms_right"]) == (True, 0.0, 0.0)


def test_a_pair_shows_each_channel_and_holds_the_higher_peak(board):
    # Synth is a pair: its second channel is the louder here.
    view = shown(board, (-30.0, -36.0, -12.0, -18.0))
    assert (view["pair"], view["peak"], view["rms"]) == (
        True, pytest.approx(0.5), pytest.approx(0.4))
    assert (view["peak_right"], view["rms_right"]) == (pytest.approx(0.8), pytest.approx(0.7))
    assert (view["text"], view["hold"]) == ("\u221212.0", pytest.approx(0.8))
    # And the first channel where that is the louder.
    view = shown(board, (-9.0, -15.0, -24.0, -30.0))
    assert (view["text"], view["peak"], view["peak_right"]) == (
        "\u22129.0", pytest.approx(0.85), pytest.approx(0.6))
    # An over on either channel is the strip's.
    assert shown(board, (-20.0, -26.0, 0.0, -6.0))["over"] is True
    assert shown(board, (-20.0, -26.0, -0.1, -6.0))["over"] is False


def test_a_source_that_knows_one_level_for_a_pair_shows_it_on_both_bars(board):
    view = shown(board, (-12.0, -18.0))
    assert (view["pair"], view["peak"], view["peak_right"], view["rms"], view["rms_right"]) == (
        True, pytest.approx(0.8), pytest.approx(0.8), pytest.approx(0.7), pytest.approx(0.7))
    assert view["text"] == "\u221212.0"


def test_a_single_channel_has_one_bar_whatever_its_source_says(board):
    # Vocal Mic is one channel: a second level is none of its.
    view = shown(board, (-30.0, -36.0, -3.0, -9.0), index=0)
    assert (view["pair"], view["peak"], view["peak_right"], view["rms_right"]) == (
        False, pytest.approx(0.5), 0.0, 0.0)
    assert view["text"] == "\u221230.0"


def test_every_strip_of_the_example_but_its_four_first_inputs_is_a_pair(board):
    frame = Meters(board, demo.demo_levels, clock=lambda: 1.0).frame()
    assert [view["pair"] for view in frame["input"]] == [False] * 4 + [True] * 8
    assert all(view["pair"] for row in ("playback", "output") for view in frame[row])


def test_the_examples_second_channel_stays_one_to_three_db_under_the_first():
    # A microphone and an instrument input are one channel each.
    assert len(demo.demo_levels("input", 0, 1.0)) == 2
    assert len(demo.demo_levels("input", 2, 1.0)) == 2
    apart = []
    for row, index in (("input", 4), ("playback", 0), ("output", 6)):
        for step in range(120):
            peak, rms, right, right_rms = demo.demo_levels(row, index, step / 10)
            assert right_rms == pytest.approx(right - 6.0)
            assert rms == pytest.approx(peak - 6.0)
            apart.append(peak - right)
    assert (min(apart), max(apart)) == (pytest.approx(1.0, abs=0.02), pytest.approx(3.0, abs=0.02))
    # A strip without a signal says one silent channel, which is shown on both bars.
    assert demo.demo_levels("input", 5, 1.0) == (SILENT, SILENT)

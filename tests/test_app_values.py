"""The laws between a level and a place on a control, and the wording.

Every expected number here is written out from the reviewed design: the
places are those of the marks in the design prototype of 2026-11-30,
measured from the top of the fader's way (0.0008 for +6 dB, 0.2063 for
0 dB and so on). None is computed by the code under test.
"""

import pytest

from oscmix_desk_app import values
from oscmix_desk_app.values import SILENT


@pytest.mark.parametrize(("level", "from_top"), [
    (6.0, 0.0008), (3.0, 0.1095), (0.0, 0.2063), (-3.0, 0.2926),
    (-6.0, 0.3695), (-9.0, 0.4381), (-12.0, 0.4992), (-18.0, 0.6022),
    (-24.0, 0.6840), (-36.0, 0.8006), (-48.0, 0.8742), (SILENT, 1.0),
])
def test_a_fader_mark_stands_where_the_design_puts_it(level, from_top):
    assert 1.0 - values.fader_position(level) == pytest.approx(from_top, abs=0.00006)


def test_the_scale_spans_the_whole_way_of_the_cap():
    places = [values.fader_position(mark) for mark in values.FADER_MARKS]
    assert places[0] == pytest.approx(1.0, abs=0.001)
    assert places[-1] == 0.0
    assert places == sorted(places, reverse=True)
    assert set(values.FADER_NUMBERED) <= set(values.FADER_MARKS)
    assert values.FADER_NUMBERED[0] == 6.0
    assert values.FADER_NUMBERED[-1] == SILENT
    # Every number either has its place in the order a short fader keeps
    # them, the unity mark first, or waits for a roomy fader.
    assert sorted(values.FADER_NUMBER_ORDER + values.FADER_MINOR) == sorted(
        values.FADER_NUMBERED)
    assert values.FADER_NUMBER_ORDER[0] == 0.0


@pytest.mark.parametrize(("position", "level"), [
    (1.0, 6.0), (0.7937, 0.0), (0.6305, -6.0), (0.5008, -12.0),
    (0.3160, -24.0), (0.1258, -48.0), (0.0655, -65.0), (0.064, SILENT),
    (0.003, SILENT), (0.0, SILENT),
])
def test_a_place_of_the_cap_sets_the_level_of_its_mark(position, level):
    assert values.fader_level(position) == level


def test_a_fader_moves_in_half_decibels_and_never_past_its_ends():
    assert values.fader_level(0.80) == 0.0      # 0.2 dB off the step, snapped
    assert values.fader_level(0.78) == -0.5
    assert values.fader_level(1.7) == 6.0
    assert values.fader_level(-0.2) == SILENT


@pytest.mark.parametrize(("level", "steps", "moved"), [
    (-6.0, 1, -5.5), (-6.0, -2, -7.0), (5.5, 3, 6.0), (-65.0, -1, SILENT),
    (SILENT, 1, -65.0), (SILENT, -1, SILENT), (-64.5, -2, SILENT),
])
def test_a_step_moves_a_fader_by_half_a_decibel(level, steps, moved):
    assert values.step_fader(level, steps) == moved


@pytest.mark.parametrize(("level", "filled"), [
    (0.0, 1.0), (-6.0, 0.9), (-30.0, 0.5), (-60.0, 0.0), (-75.0, 0.0),
    (3.0, 1.0), (SILENT, 0.0),
])
def test_a_meter_is_linear_in_decibels_down_to_minus_sixty(level, filled):
    assert values.meter_position(level) == pytest.approx(filled)


@pytest.mark.parametrize(("level", "digits", "text"), [
    (-6.0, 1, "\u22126.0"), (0.0, 1, "0.0"), (4.0, 1, "+4.0"),
    (-12.34, 1, "\u221212.3"), (SILENT, 1, "\u2212\u221e"), (-18.0, 0, "\u221218"),
    (6.0, 0, "+6"),
])
def test_a_level_reads_with_a_true_minus_and_silence_as_infinity(level, digits, text):
    assert values.format_level(level, digits) == text


@pytest.mark.parametrize(("pan", "text"), [
    (0, "C"), (-30, "L30"), (100, "R100"), (0.4, "C"), (-0.6, "L1"),
])
def test_a_pan_reads_as_a_side_and_a_number(pan, text):
    assert values.format_pan(pan) == text

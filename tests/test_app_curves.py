"""The curves a channel panel draws.

Every expected number is a known property of the filter in question,
written out: a peak filter has its gain at its centre, a Butterworth
filter loses 3.01 dB at its corner and 12.30 dB an octave beyond it, a
shelf has half its gain at its corner, and a low cut of n times 6 dB per
octave falls by n times 20 dB per decade. None is computed by the code
under test.
"""

import pytest

from oscmix_desk_app import curves

BUTTERWORTH = 0.70710678


@pytest.mark.parametrize("width", [0.4, 0.7, 1.4, 9.9])
@pytest.mark.parametrize("gain", [6.0, -9.5, 20.0])
def test_a_peak_band_has_its_gain_at_its_centre_whatever_its_width(gain, width):
    assert curves.band_gain(curves.PEAK, 1000, gain, width, 1000) == pytest.approx(gain)


def test_a_peak_band_leaves_far_frequencies_alone_and_is_even_in_octaves():
    assert curves.band_gain(curves.PEAK, 1000, 12.0, 2.0, 20) == pytest.approx(0.0, abs=0.01)
    assert curves.band_gain(curves.PEAK, 1000, 12.0, 2.0, 20000) == pytest.approx(0.0, abs=0.02)
    assert curves.band_gain(curves.PEAK, 1000, 12.0, 2.0, 2000) == pytest.approx(
        curves.band_gain(curves.PEAK, 1000, 12.0, 2.0, 500))


def test_a_narrow_peak_band_is_narrower_than_a_wide_one():
    narrow = curves.band_gain(curves.PEAK, 1000, 12.0, 9.9, 1500)
    wide = curves.band_gain(curves.PEAK, 1000, 12.0, 0.4, 1500)
    assert 0.0 < narrow < 1.0 < 10.0 < wide < 12.0


@pytest.mark.parametrize(("kind", "corner", "octave_beyond", "far_inside"), [
    (curves.LOW_PASS, 1000, 2000, 20), (curves.HIGH_PASS, 1000, 500, 20000)])
def test_a_pass_filter_is_a_butterworth_filter_at_its_flattest(
        kind, corner, octave_beyond, far_inside):
    assert curves.band_gain(kind, corner, 0.0, BUTTERWORTH, corner) == pytest.approx(
        -3.01, abs=0.01)
    assert curves.band_gain(kind, corner, 0.0, BUTTERWORTH, octave_beyond) == pytest.approx(
        -12.30, abs=0.01)
    assert curves.band_gain(kind, corner, 0.0, BUTTERWORTH, far_inside) == pytest.approx(
        0.0, abs=0.01)


def test_a_pass_filter_rises_at_its_corner_by_its_width_and_ignores_a_gain():
    # A resonance of Q 2 stands 20 log 2 = 6.02 dB above the pass band.
    assert curves.band_gain(curves.LOW_PASS, 500, 0.0, 2.0, 500) == pytest.approx(6.02, abs=0.01)
    assert curves.band_gain(curves.HIGH_PASS, 500, 15.0, 2.0, 500) == pytest.approx(6.02, abs=0.01)


@pytest.mark.parametrize(("kind", "full_side", "flat_side"), [
    (curves.LOW_SHELF, 1, 20000), (curves.HIGH_SHELF, 2_000_000, 20)])
@pytest.mark.parametrize("gain", [6.0, -4.0])
def test_a_shelf_has_half_its_gain_at_its_corner_and_all_of_it_beyond(
        kind, full_side, flat_side, gain):
    assert curves.band_gain(kind, 1000, gain, 0.7, 1000) == pytest.approx(gain / 2.0)
    assert curves.band_gain(kind, 1000, gain, 0.7, full_side) == pytest.approx(gain, abs=0.01)
    assert curves.band_gain(kind, 1000, gain, 0.7, flat_side) == pytest.approx(0.0, abs=0.02)


def test_an_unknown_band_type_is_refused():
    with pytest.raises(ValueError, match="no such band type: Notch"):
        curves.band_gain("Notch", 1000, 0.0, 1.0, 1000)


@pytest.mark.parametrize(("slope", "per_decade"), [(0, 20.0), (1, 40.0), (2, 60.0), (3, 80.0)])
def test_a_low_cut_falls_by_six_decibels_an_octave_for_each_step_of_its_slope(
        slope, per_decade):
    # Far below the corner the level falls by 20 dB a decade per order.
    fall = curves.low_cut_gain(1000, slope, 10) - curves.low_cut_gain(1000, slope, 1)
    assert fall == pytest.approx(per_decade, abs=0.05)
    assert curves.low_cut_gain(1000, slope, 100_000) == pytest.approx(0.0, abs=0.01)


def test_a_low_cut_lets_half_the_power_through_at_its_frequency():
    assert curves.low_cut_gain(80, 0, 80) == pytest.approx(-3.01, abs=0.01)
    for slope in (1, 2, 3):
        assert curves.low_cut_gain(80, slope, 80) == pytest.approx(-3.0, abs=0.3)


@pytest.mark.parametrize(("freq", "place"), [
    (20, 0.0), (200, 1 / 3), (632.46, 0.5), (2000, 2 / 3), (20000, 1.0)])
def test_a_plot_gives_each_decade_a_third_of_its_width(freq, place):
    assert curves.frequency_place(freq) == pytest.approx(place, abs=0.0001)
    assert curves.place_frequency(place) == pytest.approx(freq, rel=0.0001)


def test_a_place_beyond_the_plot_is_its_nearest_end():
    assert curves.place_frequency(-0.3) == 20.0
    assert curves.place_frequency(1.7) == pytest.approx(20000.0)


@pytest.mark.parametrize(("level", "out"), [
    (-40.0, -36.0),     # between the thresholds: the level, plus the gain
    (-22.0, -18.0),     # at the compressor's threshold: still unchanged
    (-10.0, -14.0),     # 12 dB above it at 3:1: 4 dB above it
    (0.0, -32.0 / 3),   # 22 dB above it: 7.33 dB above it
    (-55.0, -51.0),     # at the expander's threshold
    (-60.0, -61.0),     # 5 dB below it at 2:1: 10 dB below it
])
def test_the_dynamics_compress_above_one_threshold_and_expand_below_the_other(level, out):
    assert curves.transfer(level, compthres=-22.0, compratio=3.0, expthres=-55.0,
                           expratio=2.0, gain=4.0) == pytest.approx(out)

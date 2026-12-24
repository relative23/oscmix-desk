"""A channel's equalizer, low cut, dynamics, auto level and settings: the
range and the steps of every knob, how each one reads, and what the
handles of the two plots do. No window is involved.

The ranges are those the service declares for the Fireface UCX II in
``oscmix_desk/devices.py``; they are written out here once more, so a
change of either side shows.
"""

import pytest

from oscmix_desk_app import curves, handles, knobs, processing
from oscmix_desk_app.mixer import Channel
from oscmix_desk_app.processing import AutoLevel, Band, Dynamics, Eq, LowCut, Play, Settings
from oscmix_desk_app.values import SILENT


@pytest.fixture
def channel():
    return Channel("input", 0, "Vocal", "Mic", gain=0, gain_max=75,
                   settings=Settings(autoset=False, reflevel="+13dBu",
                                     reflevels=("+13dBu", "+19dBu")),
                   eq=Eq(), lowcut=LowCut(), dynamics=Dynamics(), autolevel=AutoLevel(),
                   play=Play())


def test_a_channel_starts_flat_and_with_everything_off(channel):
    assert [band.kind for band in channel.eq.bands] == ["Low Shelf", "Peak", "High Shelf"]
    assert [(band.freq, band.gain, band.q) for band in channel.eq.bands] == [
        (100, 0.0, 0.7), (1000, 0.0, 1.0), (8000, 0.0, 0.7)]
    assert (channel.eq.on, channel.lowcut.on, channel.dynamics.on, channel.autolevel.on) == (
        False, False, False, False)
    assert channel.settings.fx == SILENT


@pytest.mark.parametrize(("path", "lowest", "highest"), [
    ("fx", "\u2212\u221e", "0.0"), ("volumecal", "\u221224.00", "+3.00"),
    ("roomdelay", "0.00", "42.00"), ("lowcut.freq", "20", "500"),
    ("lowcut.slope", "6", "24"), ("dynamics.gain", "\u221230.0", "+30.0"),
    ("dynamics.attack", "0", "200"), ("dynamics.release", "100", "999"),
    ("dynamics.compthres", "\u221260.0", "0.0"), ("dynamics.compratio", "1.0:1", "10.0:1"),
    ("dynamics.expthres", "\u221299.0", "+20.0"), ("dynamics.expratio", "1.0:1", "10.0:1"),
    ("autolevel.maxgain", "0.0", "+18.0"), ("autolevel.headroom", "+3.0", "+12.0"),
    ("autolevel.risetime", "0.1", "9.9"), ("eq.band1gain", "\u221220.0", "+20.0"),
    ("eq.band2freq", "20", "20k"), ("eq.band3q", "0.4", "9.9"), ("playchan", "0", "60"),
])
def test_a_knob_runs_from_one_end_of_its_range_to_the_other(channel, path, lowest, highest):
    processing.turn(channel, path, -0.5)
    assert processing.text(channel, path) == lowest
    assert processing.position(channel, path) == 0.0
    processing.turn(channel, path, 1.5)
    assert processing.text(channel, path) == highest
    assert processing.position(channel, path) == pytest.approx(1.0)


def test_every_knob_of_the_panels_has_a_name_and_is_tried_above():
    assert len(processing.PARAMETERS) == 25
    for path in processing.PARAMETERS:
        assert processing.name(path), path


@pytest.mark.parametrize(("place", "freq"), [(1 / 3, 200), (0.5, 632), (2 / 3, 2000)])
def test_a_frequency_knob_is_even_in_octaves(channel, place, freq):
    processing.turn(channel, "eq.band2freq", place)
    assert channel.eq.bands[1].freq == freq
    assert processing.position(channel, "eq.band2freq") == pytest.approx(place, abs=0.001)


def test_a_knob_lays_its_value_on_its_steps(channel):
    processing.turn(channel, "eq.band1gain", 0.5131)        # 0.524 dB
    assert channel.eq.bands[0].gain == 0.5
    processing.turn(channel, "dynamics.compratio", 0.2296)  # 3.066:1
    assert channel.dynamics.compratio == 3.1
    processing.turn(channel, "lowcut.freq", 0.1463)         # 90.2 Hz
    assert channel.lowcut.freq == 90
    assert isinstance(channel.lowcut.freq, int)


@pytest.mark.parametrize(("path", "start", "coarse", "fine"), [
    ("eq.band1gain", 0.0, 0.5, 0.5), ("eq.band1q", 0.7, 0.9, 0.8),
    ("dynamics.compthres", -18.0, -17.0, -17.5), ("dynamics.compratio", 3.0, 3.2, 3.1),
    ("dynamics.attack", 10, 13, 11), ("dynamics.release", 200, 215, 201),
    ("dynamics.gain", 0.0, 1.0, 0.5), ("lowcut.freq", 80, 88, 81),
    ("lowcut.slope", 1, 2, 2), ("autolevel.risetime", 1.0, 1.2, 1.1),
    ("volumecal", 0.0, 0.45, 0.05), ("roomdelay", 0.0, 0.7, 0.05),
])
def test_a_step_is_about_a_sixtieth_of_the_way_and_a_fine_one_the_smallest(
        channel, path, start, coarse, fine):
    assert processing.read(channel, path) == start
    processing.step(channel, path, 1, fine=False)
    assert processing.read(channel, path) == pytest.approx(coarse)
    processing.write(channel, path, start)
    processing.step(channel, path, 1, fine=True)
    assert processing.read(channel, path) == pytest.approx(fine)


def test_a_frequency_steps_by_a_semitone_and_always_by_a_hertz_at_least(channel):
    processing.step(channel, "eq.band2freq", 12, fine=False)    # an octave up
    assert channel.eq.bands[1].freq == 2000
    processing.step(channel, "eq.band2freq", -48, fine=True)    # and down again
    assert channel.eq.bands[1].freq == 1000
    processing.write(channel, "eq.band2freq", 20)
    processing.step(channel, "eq.band2freq", 1, fine=True)      # 20.29 Hz would stay 20
    assert channel.eq.bands[1].freq == 21
    processing.step(channel, "eq.band2freq", -5, fine=False)
    assert channel.eq.bands[1].freq == 20


def test_a_step_never_leaves_the_range(channel):
    processing.step(channel, "dynamics.compthres", 500, fine=False)
    assert channel.dynamics.compthres == 0.0
    processing.step(channel, "eq.band3q", -500, fine=True)
    assert channel.eq.bands[2].q == 0.4


def test_the_fx_knob_is_off_at_its_lower_end(channel):
    processing.write(channel, "fx", -64.9)
    assert processing.text(channel, "fx") == "\u221264.9"
    processing.step(channel, "fx", -1, fine=True)
    assert channel.settings.fx == SILENT
    assert processing.spoken(channel, "fx") == "\u2212\u221e dB"
    processing.step(channel, "fx", 1, fine=True)
    assert channel.settings.fx == pytest.approx(-64.9)
    processing.reset(channel, "fx")
    assert channel.settings.fx == SILENT


def test_a_double_click_returns_a_knob_to_its_neutral_value_where_it_has_one(channel):
    for path in ("eq.band2gain", "dynamics.gain", "volumecal", "roomdelay"):
        processing.turn(channel, path, 0.9)
        processing.reset(channel, path)
        assert processing.read(channel, path) == 0.0, path
    processing.write(channel, "eq.band2q", 4.0)
    processing.reset(channel, "eq.band2q")
    assert channel.eq.bands[1].q == 4.0


@pytest.mark.parametrize(("path", "value", "text", "spoken"), [
    ("eq.band1gain", -2.5, "\u22122.5", "\u22122.5 dB"), ("eq.band2freq", 2800, "2.8k", "2800 Hz"),
    ("eq.band3q", 0.7, "0.7", "0.7"), ("lowcut.freq", 90, "90", "90 Hz"),
    ("lowcut.slope", 2, "18", "18 dB/oct"), ("dynamics.compratio", 3.0, "3.0:1", "3.0:1"),
    ("dynamics.attack", 8, "8", "8 ms"), ("dynamics.gain", 4.0, "+4.0", "+4.0 dB"),
    ("autolevel.risetime", 1.0, "1.0", "1.0 s"), ("roomdelay", 0.6, "0.60", "0.60 ms"),
    ("volumecal", -1.5, "\u22121.50", "\u22121.50 dB"),
])
def test_a_knob_reads_short_on_its_disc_and_with_its_unit_when_spoken(
        channel, path, value, text, spoken):
    processing.write(channel, path, value)
    assert processing.text(channel, path) == text
    assert processing.spoken(channel, path) == spoken


@pytest.mark.parametrize(("freq", "text"), [
    (20, "20"), (999, "999"), (1000, "1k"), (1250, "1.25k"), (2800, "2.8k"),
    (9500, "9.5k"), (10000, "10k"), (12500, "12.5k"), (20000, "20k")])
def test_a_frequency_reads_as_a_scale_writes_it(freq, text):
    assert knobs.format_frequency(freq) == text


def test_a_knob_and_a_switch_are_called_by_what_they_set():
    assert processing.name("eq.band2freq") == "EQ band 2 frequency"
    assert processing.name("eq.band3q") == "EQ band 3 Q"
    assert processing.name("band1type") == "EQ band 1 type"
    assert processing.name("dynamics.compthres") == "compressor threshold"
    assert processing.name("fx", "input") == "FX send"
    assert processing.name("fx", "output") == "FX return"
    assert processing.name("hi-z") == "Hi-Z"


def test_a_switch_turns_on_and_off_and_one_the_channel_lacks_is_refused(channel):
    for name, read in (("eq", lambda: channel.eq.on), ("lowcut", lambda: channel.lowcut.on),
                       ("dynamics", lambda: channel.dynamics.on),
                       ("autolevel", lambda: channel.autolevel.on),
                       ("autoset", lambda: channel.settings.autoset),
                       ("msproc", lambda: channel.settings.msproc),
                       ("loopback", lambda: channel.settings.loopback),
                       ("roomeq", lambda: channel.settings.roomeq)):
        assert read() is False, name
        processing.switch(channel, name)
        assert read() is True, name
        processing.switch(channel, name)
        assert read() is False, name
    with pytest.raises(ValueError, match="no such switch on this channel: hi-z"):
        processing.switch(channel, "hi-z")


def test_a_type_key_steps_through_the_types_its_band_offers(channel):
    seen = []
    for _ in range(4):
        processing.next_kind(channel, 0)
        seen.append(channel.eq.bands[0].kind)
    assert seen == ["High Pass", "Low Pass", "Peak", "Low Shelf"]
    processing.next_kind(channel, 2)
    assert channel.eq.bands[2].kind == "Low Pass"
    processing.next_kind(channel, 1)
    assert channel.eq.bands[1].kind == "Peak"


def test_a_preset_sets_gains_and_frequencies_and_switches_the_equalizer_on(channel):
    processing.write(channel, "eq.band2q", 2.2)
    processing.next_kind(channel, 0)
    processing.apply_preset(channel, "Vocal presence")
    assert channel.eq == Eq(True, (Band("High Pass", 120, -2.5, 0.7), Band("Peak", 2800, 3.0, 2.2),
                                   Band("High Shelf", 9500, 2.0, 0.7)))
    assert list(processing.PRESETS) == ["Flat", "Vocal presence", "Guitar DI", "Warmth"]


def test_a_reference_level_and_a_crossfeed_are_taken_from_their_lists(channel):
    processing.choose(channel, "reflevel", 1)
    assert channel.settings.reflevel == "+19dBu"
    processing.choose(channel, "crossfeed", 3)
    assert channel.settings.crossfeed == 3
    processing.choose(channel, "crossfeed", 9)
    assert channel.settings.crossfeed == 5
    with pytest.raises(ValueError, match="no such choice: mirror"):
        processing.choose(channel, "mirror", 0)


def test_the_response_adds_the_bands_that_act_and_the_low_cut():
    eq = Eq(True, (Band("Low Shelf", 100, 6.0), Band("Peak", 1000, -4.0, 1.0),
                   Band("High Shelf", 8000, 0.0)))
    # Each filter's own value at its frequency, the others far away.
    assert processing.response(eq, None, 1000) == pytest.approx(-4.0, abs=0.1)
    assert processing.response(eq, None, 100) == pytest.approx(3.0, abs=0.1)
    assert processing.response(eq, None, 8000) == pytest.approx(0.0, abs=0.1)
    cut = LowCut(True, 100, 0)
    assert processing.response(eq, cut, 100) == pytest.approx(3.0 - 3.01, abs=0.1)
    # Switched off, the equalizer leaves the low cut alone and adds nothing.
    off = Eq(False, eq.bands)
    assert processing.response(off, None, 100) == 0.0
    assert processing.response(off, cut, 100) == pytest.approx(-3.01, abs=0.01)
    assert processing.response(off, LowCut(False, 100, 0), 100) == 0.0


def test_a_band_takes_the_gain_that_brings_the_curve_to_a_level():
    flat = Eq(True, (Band("Low Shelf", 100), Band("Peak", 1000, 0.0, 1.0),
                     Band("High Shelf", 8000)))
    assert processing.gain_for(flat, None, 1, 6.0) == 6.0
    assert processing.gain_for(flat, None, 1, -7.3) == -7.5
    # A shelf has half its gain at its corner: 4 dB there take 8 dB of gain.
    assert processing.gain_for(flat, None, 0, 4.0) == 8.0
    assert processing.gain_for(flat, None, 2, -30.0) == -20.0
    # Another band that lifts the place leaves less for this one to do.
    lifted = Eq(True, (Band("Low Shelf", 1000, 4.0), flat.bands[1], flat.bands[2]))
    assert processing.gain_for(lifted, None, 1, 6.0) == 4.0
    passing = Eq(True, (Band("High Pass", 100, 2.5), flat.bands[1], flat.bands[2]))
    assert processing.gain_for(passing, None, 0, 9.0) == 2.5


# -- the handles of the two plots -------------------------------------------

def test_a_band_handle_takes_its_frequency_from_across_and_its_gain_from_up(channel):
    # A third of the way across is 200 Hz; a third of the way down is +6 dB
    # in a plot that shows 18 dB each way.
    handles.move(channel, "band2", 1 / 3, 1 / 3)
    assert channel.eq.bands[1] == Band("Peak", 200, 6.0, 1.0)
    assert channel.eq.on is True
    handles.move(channel, "band2", 5.0, -3.0)
    assert channel.eq.bands[1] == Band("Peak", 20000, 18.0, 1.0)


def test_the_low_cut_and_the_thresholds_move_sideways_only(channel):
    handles.move(channel, "lowcut", 1 / 3, 0.9)
    assert channel.lowcut.freq == 200
    handles.move(channel, "lowcut", 1.0, 0.0)
    assert channel.lowcut.freq == 500
    handles.move(channel, "comp", 0.5, 0.2)
    assert channel.dynamics.compthres == -30.0
    handles.move(channel, "exp", 0.25, 0.7)
    assert channel.dynamics.expthres == -45.0
    assert channel.dynamics.compratio == 3.0


def test_keys_and_wheel_move_a_handle_along_its_axes(channel):
    handles.step(channel, "band2", "x", 12, fine=False)
    assert channel.eq.bands[1].freq == 2000
    handles.step(channel, "band2", "y", 3, fine=False)
    assert channel.eq.bands[1].gain == 1.5
    handles.step(channel, "band2", "z", 1, fine=False)
    assert channel.eq.bands[1].q == pytest.approx(1.3)
    handles.step(channel, "band2", "z", -2, fine=True)
    assert channel.eq.bands[1].q == pytest.approx(1.1)
    handles.step(channel, "lowcut", "x", 2, fine=False)
    assert channel.lowcut.freq == 90
    handles.step(channel, "lowcut", "z", -1, fine=True)
    assert channel.lowcut.freq == 89
    handles.step(channel, "comp", "x", -2, fine=False)
    assert channel.dynamics.compthres == -20.0
    handles.step(channel, "comp", "z", 1, fine=False)
    assert channel.dynamics.compratio == pytest.approx(3.2)
    handles.step(channel, "exp", "y", 1, fine=True)
    assert channel.dynamics.expratio == pytest.approx(1.6)


def test_a_double_click_takes_a_band_back_to_no_gain_and_a_pass_filter_has_none(channel):
    handles.move(channel, "band3", 0.8, 0.2)
    assert channel.eq.bands[2].gain != 0.0
    handles.reset(channel, "band3")
    assert channel.eq.bands[2].gain == 0.0
    processing.write(channel, "eq.band1gain", 3.0)
    processing.next_kind(channel, 0)                 # a high pass
    handles.reset(channel, "band1")
    handles.step(channel, "band1", "y", 4, fine=False)
    assert channel.eq.bands[0].gain == 3.0
    handles.reset(channel, "comp")
    assert channel.dynamics.compthres == -18.0


def test_a_handle_exists_where_its_plot_does():
    bare = Channel("playback", 0, "DAW", "Playback")
    assert [handles.exists(bare, name) for name in ("band1", "lowcut", "comp")] == [
        False, False, False]
    full = Channel("input", 0, "Mic", "Mic", eq=Eq(), lowcut=LowCut(), dynamics=Dynamics())
    assert [handles.exists(full, name) for name in ("band3", "lowcut", "exp")] == [
        True, True, True]
    assert handles.name("band2") == "EQ band 2"
    assert handles.name("comp") == "compressor"
    with pytest.raises(ValueError, match="no such handle: band4"):
        handles.exists(full, "band4")


def test_the_plots_cover_what_the_handles_can_reach():
    assert handles.EQ_RANGE == 18.0
    assert handles.DYNAMICS_FLOOR == -60.0
    assert curves.LOWEST == 20.0
    assert curves.HIGHEST == 20000.0

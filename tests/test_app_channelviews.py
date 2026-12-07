"""What the panels beside a strip show: where each panel stands, how its
knobs read, where the handles sit and how the curves run. No window is
involved.

The places are worked out by hand from the laws of the plots: a decade
is a third of the equalizer's width, 18 dB half its height, and the
dynamics' plot runs from -60 dB to 0 both ways.
"""

from dataclasses import replace

import pytest

from oscmix_desk_app import channelviews, demo, panels
from oscmix_desk_app.processing import Band, Eq, LowCut


@pytest.fixture
def board():
    return demo.demo_board()


def one(views):
    assert len(views) == 1
    return views[0]


def points(path):
    """A path's points as numbers: ``M x y L x y ...`` up to a closing part."""
    words = path.replace("M", "").replace("Z", "").split("L")
    return [tuple(float(number) for number in word.split()) for word in words]


def test_a_strip_knows_its_panel_keys(board):
    board.toggle_panel("input", 0, "eq")
    views = panels.strip_views(board, "input")
    assert {name: views[0][name] for name in (
        "has_eq", "eq_on", "dynamics_on", "settings_open", "eq_open", "dynamics_open")} == {
        "has_eq": True, "eq_on": True, "dynamics_on": True, "settings_open": False,
        "eq_open": True, "dynamics_open": False}
    # Mic 2 has everything off; the guitar's equalizer is on, its dynamics are not.
    assert (views[1]["eq_on"], views[1]["dynamics_on"], views[1]["eq_curve"]) == (False, False, "")
    assert (views[2]["eq_on"], views[2]["dynamics_on"]) == (True, False)
    daw = panels.strip_views(board, "playback")[0]
    assert (daw["has_eq"], daw["eq_on"], daw["eq_curve"]) == (False, False, "")


def test_a_low_cut_alone_lights_the_equalizers_lamp(board):
    board.press("input", 1, "lowcut")
    view = panels.strip_views(board, "input")[1]
    assert view["eq_on"] is True
    assert view["eq_curve"].startswith("M 0.0 ")


def test_the_key_of_a_strip_shows_its_curve_in_a_small_box(board):
    curve = points(panels.strip_views(board, "input")[0]["eq_curve"])
    assert len(curve) == 21
    assert [x for x, _ in curve] == [2.0 * step for step in range(21)]
    assert all(-20.0 <= y <= 40.0 for _, y in curve)


def test_strips_and_panels_stand_in_their_order_with_the_panels_counted(board):
    for row, index, panel in (("input", 0, "dynamics"), ("input", 0, "settings"),
                              ("input", 2, "eq"), ("input", 5, "settings")):
        board.toggle_panel(row, index, panel)
    strips = panels.strip_views(board, "input")
    counts = [(view["slot"], view["settings_before"], view["eq_before"], view["dynamics_before"])
              for view in strips[:7]]
    assert counts == [(0, 0, 0, 0), (1, 1, 0, 1), (2, 1, 0, 1), (3, 1, 1, 1), (4, 1, 1, 1),
                      (5, 1, 1, 1), (6, 2, 1, 1)]
    settings = channelviews.settings_views(board, "input")
    assert [(view["channel"], view["slot"], view["settings_before"], view["eq_before"],
             view["dynamics_before"]) for view in settings] == [
        ("Vocal Mic", 0, 0, 0, 0), ("Line 7/8", 5, 1, 1, 1)]
    # A strip's own panels stand settings first, then equalizer, then dynamics.
    dynamics = one(channelviews.dynamics_views(board, "input"))
    assert (dynamics["slot"], dynamics["settings_before"], dynamics["eq_before"]) == (0, 1, 0)
    assert one(channelviews.eq_views(board, "input"))["slot"] == 2
    assert channelviews.panel_counts(board, "input") == {"settings": 2, "eq": 1, "dynamics": 1}
    assert channelviews.panel_counts(board, "output") == {"settings": 0, "eq": 0, "dynamics": 0}


def test_a_hidden_strip_takes_its_panels_with_it(board):
    board.toggle_panel("input", 1, "eq")
    board.toggle_panel("input", 2, "eq")
    board.press_layout(1)           # Tracking hides Mic 2, among others
    assert [view["channel"] for view in channelviews.eq_views(board, "input")] == ["Guitar DI"]
    assert one(channelviews.eq_views(board, "input"))["slot"] == 1
    assert channelviews.panel_counts(board, "input")["eq"] == 1
    assert panels.strip_views(board, "input")[2]["eq_before"] == 0


def test_a_knob_of_a_panel_reads_with_its_name_its_text_and_its_place(board):
    vocal = board.mixer.channel("input", 0)
    assert channelviews.knob_view(vocal, "dynamics.compthres") == {
        "path": "dynamics.compthres", "name": "Vocal Mic compressor threshold",
        "text": "\u221222.0", "value": "\u221222.0 dB", "position": pytest.approx(38 / 60)}
    assert channelviews.knob_view(vocal, "eq.band2freq")["value"] == "2800 Hz"
    monitors = board.mixer.channel("output", 0)
    assert channelviews.knob_view(monitors, "fx")["name"] == "Monitors FX return"


def test_the_equalizer_panel_shows_each_band_and_the_low_cut(board):
    board.toggle_panel("input", 0, "eq")
    view = one(channelviews.eq_views(board, "input"))
    assert (view["index"], view["channel"]) == (0, "Vocal Mic")
    assert (view["on"], view["cut_on"]) == (True, True)
    assert [view[band]["kind"] for band in ("band1", "band2", "band3")] == [
        "Low Shelf", "Peak", "High Shelf"]
    assert [view[band]["steps"] for band in ("band1", "band2", "band3")] == [True, False, True]
    assert [view[band]["value"] for band in ("band1", "band2", "band3")] == [
        "120 Hz, \u22122.5 dB, Q 0.7", "2800 Hz, +3.0 dB, Q 1.4", "9500 Hz, +2.0 dB, Q 0.7"]
    assert view["band1"]["gain"]["name"] == "Vocal Mic EQ band 1 gain"
    assert view["band3"]["freq"]["text"] == "9.5k"
    assert view["band2"]["q"]["text"] == "1.4"
    # 90 Hz: log(90 / 20) of three decades.
    assert view["cut_x"] == pytest.approx(0.2177, abs=0.0001)
    assert view["cut_value"] == "90 Hz"
    assert (view["cut_freq"]["text"], view["cut_slope"]["text"]) == ("90", "18?")


def test_a_handle_sits_on_the_curve_at_its_bands_frequency(board):
    channel = board.mixer.channel("input", 1)
    channel.eq = Eq(True, (Band("Low Shelf", 20, 0.0), Band("Peak", 2000, 9.0, 1.0),
                           Band("High Shelf", 20000, 0.0)))
    board.toggle_panel("input", 1, "eq")
    band = one(channelviews.eq_views(board, "input"))["band2"]
    # 2 kHz is two thirds across; +9 dB is half of the 18 dB above the middle.
    assert (band["x"], band["y"]) == (pytest.approx(2 / 3), pytest.approx(0.25))
    assert band["has_gain"] is True


def test_a_handle_keeps_to_its_own_curve_while_the_equalizer_is_off(board):
    channel = board.mixer.channel("input", 1)
    channel.eq = Eq(False, (Band("Low Shelf", 200, 12.0), Band("Peak", 200, -9.0, 1.0),
                            Band("High Shelf", 8000, 0.0)))
    channel.lowcut = LowCut(True, 200, 0)
    board.toggle_panel("input", 1, "eq")
    view = one(channelviews.eq_views(board, "input"))
    # The shelf alone has half its 12 dB at its corner, the peak its -9 dB.
    assert view["band1"]["y"] == pytest.approx(0.5 - 6 / 36)
    assert view["band2"]["y"] == pytest.approx(0.5 + 9 / 36)
    assert (view["fill1"], view["fill2"], view["fill3"]) == ("", "", "")


def test_a_handle_stays_on_the_plot_and_a_pass_filter_reads_without_a_gain(board):
    channel = board.mixer.channel("input", 1)
    # A peak of +20 dB reaches above the 18 dB the plot shows.
    channel.eq = Eq(True, (Band("High Pass", 20, 5.0, 0.7), Band("Peak", 8000, 20.0, 1.0),
                           Band("High Shelf", 8000, 0.0)))
    board.toggle_panel("input", 1, "eq")
    view = one(channelviews.eq_views(board, "input"))
    assert view["band2"]["y"] == 0.0
    assert view["band1"]["value"] == "20 Hz, Q 0.7"
    assert view["band1"]["has_gain"] is False


def test_a_peak_band_shows_its_width_as_whiskers(board):
    channel = board.mixer.channel("input", 1)
    # A Q of 1.414 is one octave between the half-gain points: half an octave
    # each way, and an octave is log 2 of a decade, a third of the plot each.
    channel.eq = Eq(True, (Band("Peak", 100, 3.0, 1.4142), Band("Peak", 1000, 3.0, 0.6667),
                           Band("High Shelf", 8000, 3.0)))
    board.toggle_panel("input", 1, "eq")
    view = one(channelviews.eq_views(board, "input"))
    assert view["band1"]["whisker"] == pytest.approx(0.5 * 0.30103 / 3, abs=0.0001)
    # A Q of 0.667 is two octaves.
    assert view["band2"]["whisker"] == pytest.approx(1.0 * 0.30103 / 3, abs=0.0002)
    assert view["band3"]["whisker"] == 0.0


def test_the_curve_runs_through_its_box_at_the_levels_the_bands_set(board):
    channel = board.mixer.channel("input", 1)
    channel.eq = Eq(True, (Band("Low Shelf", 20, 0.0), Band("Peak", 632, 9.0, 4.0),
                           Band("High Shelf", 20000, 0.0)))
    board.toggle_panel("input", 1, "eq")
    view = one(channelviews.eq_views(board, "input"))
    curve = points(view["curve"])
    assert len(curve) == 151
    assert curve[0] == (0.0, pytest.approx(100.0, abs=0.1))
    assert curve[-1] == (300.0, pytest.approx(100.0, abs=0.1))
    # 632 Hz is the middle of the box; +9 dB is a quarter of its 200 from the top.
    assert curve[75] == (150.0, pytest.approx(50.0, abs=0.1))
    assert view["area"] == view["curve"] + " L 300 100 L 0 100 Z"
    assert view["fill1"] == ""
    assert points(view["fill2"].removesuffix(" L 300 100 L 0 100 Z"))[75] == (
        150.0, pytest.approx(50.0, abs=0.1))


def test_the_curve_of_an_equalizer_that_is_off_shows_the_low_cut_alone(board):
    channel = board.mixer.channel("input", 1)
    channel.eq = Eq(False, (Band("Low Shelf", 100, 12.0), Band("Peak", 632, 9.0, 1.0),
                            Band("High Shelf", 8000, -6.0)))
    board.toggle_panel("input", 1, "eq")
    flat = points(one(channelviews.eq_views(board, "input"))["curve"])
    assert {y for _, y in flat} == {100.0}
    channel.lowcut = LowCut(True, 632, 0)
    cut = points(one(channelviews.eq_views(board, "input"))["curve"])
    # 3.01 dB down at the corner: 3.01 of 18 dB below the middle.
    assert cut[75][1] == pytest.approx(100.0 + 100.0 * 3.01 / 18.0, abs=0.1)
    assert cut[-1][1] == pytest.approx(100.0, abs=0.1)


def test_a_curve_beyond_its_box_keeps_its_slope_to_the_edge(board):
    channel = board.mixer.channel("input", 1)
    channel.lowcut = LowCut(True, 500, 3)
    board.toggle_panel("input", 1, "eq")
    curve = points(one(channelviews.eq_views(board, "input"))["curve"])
    assert curve[0][1] == 400.0         # held at twice the box, not bent to its edge
    assert curve[40][1] > 200.0


def test_the_dynamics_panel_gives_the_corners_of_its_line(board):
    board.toggle_panel("input", 0, "dynamics")
    view = one(channelviews.dynamics_views(board, "input"))
    # Threshold -55 dB at 2:1, threshold -22 dB at 3:1, 4 dB of gain; the plot
    # runs from -60 to 0 dB, so a level stands at (level + 60) / 60 across.
    assert (view["knee1_x"], view["knee1_y"]) == (
        pytest.approx(5 / 60), pytest.approx(1 - 9 / 60))
    assert (view["knee2_x"], view["knee2_y"]) == (
        pytest.approx(38 / 60), pytest.approx(1 - 42 / 60))
    assert view["start_y"] == pytest.approx(1 + 1 / 60)                 # -61 dB out
    assert view["end_y"] == pytest.approx(1 - (60 - 32 / 3) / 60)       # -10.67 dB out
    assert (view["comp_x"], view["comp_y"]) == (view["knee2_x"], view["knee2_y"])
    assert (view["exp_x"], view["exp_y"]) == (view["knee1_x"], view["knee1_y"])
    assert view["comp_value"] == "\u221222.0 dB, 3.0:1"
    assert view["exp_value"] == "\u221255.0 dB, 2.0:1"
    assert (view["on"], view["autolevel"]) == (True, False)
    assert view["attack"]["value"] == "8 ms"
    assert view["maxgain"]["name"] == "Vocal Mic auto level max gain"


def test_a_threshold_outside_the_plot_puts_its_knee_and_its_handle_on_the_edge(board):
    board.toggle_panel("input", 1, "dynamics")
    board.turn("input", 1, "dynamics.expthres", 0.0)     # -99 dB
    board.turn("input", 1, "dynamics.compthres", 1.0)    # 0 dB
    view = one(channelviews.dynamics_views(board, "input"))
    assert (view["knee1_x"], view["exp_x"]) == (0.0, 0.0)
    assert (view["knee2_x"], view["comp_x"]) == (1.0, 1.0)
    # Nothing is compressed or expanded inside the plot: the line of no change.
    assert (view["start_y"], view["end_y"]) == (pytest.approx(1.0), pytest.approx(0.0))
    assert (view["exp_y"], view["comp_y"]) == (pytest.approx(1.0), pytest.approx(0.0))


@pytest.mark.parametrize(("row", "index", "has", "lacks"), [
    ("input", 0, ("phantom", "autoset", "msproc", "phase", "gain", "fx"),
     ("hiz", "loopback", "roomeq", "mute", "output", "crossfeed")),
    ("input", 2, ("autoset", "hiz", "msproc", "phase", "gain", "fx"),
     ("phantom", "loopback", "roomeq", "mute", "output", "crossfeed")),
    ("input", 8, ("msproc", "phase", "fx"),
     ("phantom", "autoset", "hiz", "gain", "loopback", "roomeq", "mute", "output")),
    ("playback", 0, ("mute",),
     ("phantom", "autoset", "hiz", "msproc", "phase", "gain", "fx", "loopback", "output")),
    ("output", 3, ("phase", "loopback", "roomeq", "fx", "output", "crossfeed"),
     ("phantom", "autoset", "hiz", "msproc", "gain", "mute")),
])
def test_a_settings_panel_shows_what_its_channel_has(board, row, index, has, lacks):
    board.toggle_panel(row, index, "settings")
    view = one(channelviews.settings_views(board, row))
    assert [name for name in has if not view["has_%s" % name]] == []
    assert [name for name in lacks if view["has_%s" % name]] == []


def test_a_pair_has_a_phase_for_each_side_in_its_settings(board):
    board.toggle_panel("input", 0, "settings")
    board.toggle_panel("input", 4, "settings")
    board.press("input", 4, "phase-right")
    single, pair = channelviews.settings_views(board, "input")
    assert (single["linked"], single["phase_pair"], single["phase"], single["phase_right"]) == (
        False, False, False, False)
    assert (pair["linked"], pair["phase_pair"], pair["phase"], pair["phase_right"]) == (
        True, True, False, True)
    # A playback pair has no phase at all, an output pair both.
    board.toggle_panel("playback", 0, "settings")
    board.toggle_panel("output", 0, "settings")
    assert one(channelviews.settings_views(board, "playback"))["phase_pair"] is False
    assert one(channelviews.settings_views(board, "output"))["phase_pair"] is True


def test_the_settings_of_an_input_read_as_the_example_sets_them(board):
    board.toggle_panel("input", 0, "settings")
    view = one(channelviews.settings_views(board, "input"))
    assert (view["phantom"], view["autoset"], view["msproc"], view["phase"]) == (
        True, True, False, False)
    assert view["gain"] == {"path": "gain", "name": "Vocal Mic settings gain", "text": "32",
                            "value": "32 dB", "position": pytest.approx(32 / 75)}
    assert (view["gain_caption"], view["fx_caption"]) == ("Gain (AutoSet)", "FX send")
    assert view["fx"]["value"] == "\u221218.0 dB"
    assert (view["reflevels"], view["reflevel"], view["reflevel_at"]) == ([], "", -1)
    assert (view["asking"], view["question"], view["answer"]) == (False, "", "")
    # Where the second channel of a pair stands elsewhere, the caption names it
    # in the knob's place, as the strip's does: both would not fit the column.
    channel = board.mixer.channel("input", 0)
    channel.gain_offset = -12
    assert one(channelviews.settings_views(board, "input"))["gain_caption"] == (
        "R 20 dB (AutoSet)")
    channel.settings = replace(channel.settings, autoset=False)
    assert one(channelviews.settings_views(board, "input"))["gain_caption"] == "R 20 dB"


def test_the_settings_of_an_output_read_as_the_example_sets_them(board):
    board.toggle_panel("output", 3, "settings")
    board.mixer.channel("output", 3).pan = -30
    view = one(channelviews.settings_views(board, "output"))
    assert (view["reflevels"], view["reflevel"]) == (["Low", "High"], "Low")
    assert view["reflevel_at"] == 0
    assert (view["crossfeed"], view["crossfeed_at"]) == ("2", 2)
    assert view["fx_caption"] == "FX return"
    assert view["balance"] == {"path": "pan", "name": "Phones settings balance", "text": "L30",
                               "value": "L30", "position": pytest.approx(0.35)}
    assert view["volumecal"]["text"] == "0.00"
    assert view["roomdelay"]["name"] == "Phones room delay"
    assert view["gain_caption"] == "Gain"


def test_the_question_names_the_channel_and_what_the_answer_would_do(board):
    board.toggle_panel("input", 0, "settings")
    board.toggle_panel("input", 1, "settings")
    board.ask_phantom("input", 0)
    first, second = channelviews.settings_views(board, "input")
    assert (first["asking"], first["question"], first["answer"]) == (
        True, "Switch 48V phantom power off for Vocal Mic?", "Switch off")
    assert (second["asking"], second["question"]) == (False, "")
    board.answer_phantom(False)
    board.ask_phantom("input", 1)
    second = channelviews.settings_views(board, "input")[1]
    assert (second["question"], second["answer"]) == (
        "Switch 48V phantom power on for Mic 2?", "Switch on")


def test_the_plots_lines_stand_at_their_frequencies_and_levels():
    marks = channelviews.plot_marks()
    frequencies = {mark["label"]: (mark["place"], mark["minor"])
                   for mark in marks["eq_frequencies"]}
    assert list(frequencies) == ["50", "100", "200", "500", "1k", "2k", "5k", "10k"]
    assert frequencies["100"] == (pytest.approx(0.2330, abs=0.0001), False)
    assert frequencies["1k"] == (pytest.approx(0.5663, abs=0.0001), False)
    assert frequencies["10k"] == (pytest.approx(0.8997, abs=0.0001), False)
    assert frequencies["200"] == (pytest.approx(1 / 3), True)
    assert [(mark["label"], mark["place"], mark["minor"]) for mark in marks["eq_levels"]] == [
        ("+12", pytest.approx(1 / 6), False), ("+6", pytest.approx(1 / 3), True),
        ("0", 0.5, False), ("\u22126", pytest.approx(2 / 3), True),
        ("\u221212", pytest.approx(5 / 6), False)]
    assert [(mark["label"], mark["place"]) for mark in marks["dynamics_levels"]] == [
        ("\u221248", pytest.approx(0.8)), ("\u221236", pytest.approx(0.6)),
        ("\u221224", pytest.approx(0.4)), ("\u221212", pytest.approx(0.2))]

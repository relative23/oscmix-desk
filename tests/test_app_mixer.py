"""The mixer behind the window: what a control may ask for, and how a strip
reads afterwards. No window is involved.
"""

import sys
from itertools import pairwise

import pytest

from oscmix_desk_app import demo, startup
from oscmix_desk_app.__main__ import main as start
from oscmix_desk_app.meters import Hold, level_view
from oscmix_desk_app.mixer import (
    Channel,
    Mixer,
    scale_marks,
    second_gain,
    strip_view,
)
from oscmix_desk_app.values import SILENT


@pytest.fixture
def mixer():
    return Mixer([
        Channel("input", 0, "Vocal Mic", "Mic", level=-6.0, gain=32, gain_max=75),
        Channel("input", 1, "SPDIF", "SPDIF"),
        Channel("playback", 0, "DAW", "Playback", level=0.0),
        Channel("output", 0, "Monitors", "Analog", level=-12.0, pan=-30),
    ])


def test_the_rows_keep_their_channels_in_order(mixer):
    assert [channel.name for channel in mixer.row("input")] == ["Vocal Mic", "SPDIF"]
    assert mixer.channel("output", 0).name == "Monitors"
    assert mixer.row("playback")[0].level == 0.0


def test_a_strip_is_a_pair_of_the_interfaces_channels_unless_it_is_said_single():
    mixer = Mixer([
        Channel("input", 0, "Mic 1", "Mic", width=1), Channel("input", 1, "Mic 2", "Mic", width=1),
        Channel("input", 2, "Line", "Line"), Channel("input", 3, "SPDIF", "SPDIF"),
        Channel("output", 0, "Monitors", "Analog"),
        Channel("output", 1, "Mono", "Analog", width=1), Channel("output", 2, "Phones", "Phones"),
    ])
    assert [channel.first for channel in mixer.row("input")] == [1, 2, 3, 5]
    assert [channel.numbers for channel in mixer.row("input")] == ["1", "2", "3/4", "5/6"]
    assert [channel.numbers for channel in mixer.row("output")] == ["1/2", "3", "4/5"]
    assert Channel("playback", 0, "DAW", "Playback").width == 2


def test_every_send_to_an_output_is_listed_the_silent_ones_too(mixer):
    assert mixer.mix(0) == [("input", 0, -6.0, 0), ("input", 1, SILENT, 0),
                            ("playback", 0, 0.0, 0)]
    # What a strip shows is the send to the output the mix is made for.
    mixer.channel("input", 1).level = -20.0
    mixer.channel("input", 1).pan = 40
    assert mixer.mix(0)[1] == ("input", 1, -20.0, 40)
    with pytest.raises(IndexError):
        mixer.mix(1)


def test_a_fader_takes_the_level_of_the_place_it_is_moved_to(mixer):
    assert mixer.move_fader("input", 0, 0.7937).level == 0.0
    assert mixer.move_fader("input", 0, 0.0).level == SILENT
    assert mixer.move_fader("input", 0, 1.0).level == 6.0


def test_a_fader_steps_by_half_a_decibel_and_resets_to_unity(mixer):
    assert mixer.step_fader("output", 0, 3).level == -10.5
    assert mixer.step_fader("output", 0, -1).level == -11.0
    assert mixer.reset_fader("output", 0).level == 0.0


def test_a_pan_knob_runs_from_full_left_to_full_right(mixer):
    assert mixer.turn("input", 0, "pan", 0.0).pan == -100
    assert mixer.turn("input", 0, "pan", 0.5).pan == 0
    assert mixer.turn("input", 0, "pan", 0.7).pan == 40
    assert mixer.turn("input", 0, "pan", 3.0).pan == 100


def test_a_pan_knob_steps_by_five_and_by_one_with_shift(mixer):
    assert mixer.step_knob("output", 0, "pan", 1, fine=False).pan == -25
    assert mixer.step_knob("output", 0, "pan", -2, fine=True).pan == -27
    assert mixer.step_knob("output", 0, "pan", -40, fine=False).pan == -100
    assert mixer.reset_knob("output", 0, "pan").pan == 0


def test_a_gain_knob_covers_the_range_of_its_input(mixer):
    assert mixer.turn("input", 0, "gain", 1.0).gain == 75
    assert mixer.turn("input", 0, "gain", 0.2).gain == 15
    assert mixer.step_knob("input", 0, "gain", 2, fine=False).gain == 17
    assert mixer.step_knob("input", 0, "gain", -40, fine=True).gain == 0
    assert mixer.reset_knob("input", 0, "gain").gain == 0


def test_a_channel_without_gain_ignores_a_gain_knob(mixer):
    assert mixer.turn("input", 1, "gain", 0.5).gain is None
    assert mixer.step_knob("input", 1, "gain", 3, fine=False).gain is None
    assert mixer.reset_knob("input", 1, "gain").gain is None


def test_a_key_switches_its_state_and_an_unknown_key_is_refused(mixer):
    assert mixer.press("input", 0, "mute").mute is True
    assert mixer.press("input", 0, "mute").mute is False
    assert mixer.press("input", 0, "solo").solo is True
    assert mixer.press("input", 0, "phase").phase is True
    with pytest.raises(ValueError, match="no such key: level"):
        mixer.press("input", 0, "level")


def test_a_mark_of_the_recorder_is_set_by_its_key_and_is_no_part_of_a_kept_mix(mixer):
    kept = mixer.state()
    assert mixer.press("input", 0, "record").record is True
    assert mixer.press("output", 0, "record").record is True
    # A kept mix says nothing of the marks, and one put back leaves them.
    assert mixer.state() == kept
    mixer.press("input", 0, "mute")
    mixer.restore(kept)
    assert (mixer.channel("input", 0).mute, mixer.channel("input", 0).record) == (False, True)
    assert mixer.press("input", 0, "record").record is False
    assert mixer.channel("output", 0).record is True
    # The recorder takes no playback channel.
    assert mixer.press("playback", 0, "record").record is False


def test_selecting_a_strip_remembers_it_and_a_missing_strip_is_refused(mixer):
    mixer.select("output", 0)
    assert mixer.selected == ("output", 0)
    with pytest.raises(IndexError):
        mixer.select("playback", 4)
    assert mixer.selected == ("output", 0)


def test_an_input_strip_reads_with_gain_pan_and_send(mixer):
    view = strip_view(mixer.channel("input", 0), selected=True)
    assert view == {
        "index": 0, "name": "Vocal Mic", "kind": "Mic", "badges": "", "target": False,
        "shown": True, "slot": 0, "has_gain": True, "gain_text": "32",
        "gain_name": "Vocal Mic gain", "gain_position": pytest.approx(32 / 75),
        "gain_caption": "Gain",
        "pan_text": "C", "pan_position": 0.5, "pan_caption": "Pan",
        "pan_name": "Vocal Mic pan", "fader_position": pytest.approx(0.6305, abs=0.0001),
        "fader_text": "\u22126.0", "fader_name": "Vocal Mic send", "mute": False,
        "solo": False, "phase": False, "phase_part": 0, "has_phase": True, "selected": True,
    }


def test_a_pairs_key_turns_both_sides_and_a_side_key_its_own(mixer):
    pair = mixer.channel("input", 1)
    mixer.press("input", 1, "phase-right")
    assert (pair.phase, pair.phase_right) == (False, True)
    # The strip's key is lit only with both sides turned; the side says which.
    assert (strip_view(pair)["phase"], strip_view(pair)["phase_part"]) == (False, 1)
    mixer.press("input", 1, "phase-left")
    assert (pair.phase, pair.phase_right) == (True, True)
    assert (strip_view(pair)["phase"], strip_view(pair)["phase_part"]) == (True, 0)
    mixer.press("input", 1, "phase-right")
    assert (strip_view(pair)["phase"], strip_view(pair)["phase_part"]) == (False, -1)
    # The strip's key: off while one side is turned, on where neither is.
    mixer.press("input", 1, "phase")
    assert (pair.phase, pair.phase_right) == (False, False)
    mixer.press("input", 1, "phase")
    assert (pair.phase, pair.phase_right) == (True, True)


def test_a_single_channel_has_one_phase_and_no_keys_for_a_side():
    mixer = Mixer([Channel("input", 0, "Mic 1", "Mic", width=1),
                   Channel("output", 0, "Monitors", "Analog")])
    single = mixer.press("input", 0, "phase")
    assert (single.phase, single.phase_right) == (True, False)
    assert (strip_view(single)["phase"], strip_view(single)["phase_part"]) == (True, 0)
    for key in ("phase-left", "phase-right"):
        with pytest.raises(ValueError, match="no such key: %s" % key):
            mixer.press("input", 0, key)
    assert (single.phase, single.phase_right) == (True, False)


def test_a_kept_mix_keeps_the_phase_of_each_side(mixer):
    pair = mixer.channel("output", 0)
    mixer.press("output", 0, "phase-right")
    kept = mixer.state()
    mixer.press("output", 0, "phase")
    assert (pair.phase, pair.phase_right) == (False, False)
    mixer.restore(kept)
    assert (pair.phase, pair.phase_right) == (False, True)


def test_a_pair_keeps_a_gain_for_each_channel_and_a_turn_moves_both():
    # A UCX II was read with 45 dB and 0 dB in the linked pair Mic 1/2.
    mixer = Mixer([Channel("input", 0, "Mic 1/2", "Mic", gain=45, gain_max=75, gain_offset=-45),
                   Channel("output", 0, "Monitors", "Analog")])
    pair = mixer.channel("input", 0)
    assert (second_gain(pair), strip_view(pair)["gain_caption"]) == (0, "R 0 dB")
    mixer.step_knob("input", 0, "gain", 3, False)
    assert (pair.gain, second_gain(pair)) == (48, 3)
    mixer.turn("input", 0, "gain", 0.8)
    assert (pair.gain, second_gain(pair)) == (60, 15)
    # The second never leaves the range of its kind.
    mixer.step_knob("input", 0, "gain", -50, False)
    assert (pair.gain, second_gain(pair), strip_view(pair)["gain_caption"]) == (10, 0, "R 0 dB")
    pair.gain_offset = 70
    assert second_gain(pair) == 75
    pair.gain_offset = -45
    # A kept mix holds both, and a double-click brings both to zero.
    kept = mixer.state()
    mixer.reset_knob("input", 0, "gain")
    assert (pair.gain, pair.gain_offset, strip_view(pair)["gain_caption"]) == (0, 0, "Gain")
    mixer.restore(kept)
    assert (pair.gain, pair.gain_offset) == (10, -45)


def test_an_output_strip_has_a_balance_and_a_volume(mixer):
    view = strip_view(mixer.channel("output", 0))
    assert view["pan_caption"] == "Balance"
    assert view["pan_name"] == "Monitors balance"
    assert view["pan_text"] == "L30"
    assert view["pan_position"] == pytest.approx(0.35)
    assert view["fader_name"] == "Monitors volume"
    assert view["fader_text"] == "\u221212.0"
    assert view["has_gain"] is False
    assert view["selected"] is False


def test_a_playback_strip_has_no_phase_key(mixer):
    assert strip_view(mixer.channel("playback", 0))["has_phase"] is False


def test_the_scale_runs_from_plus_six_at_the_top_to_silence_at_the_bottom():
    marks = scale_marks()
    assert [mark["label"] for mark in marks] == [
        "+6", "", "0", "", "\u22126", "", "\u221212", "", "\u221224", "", "\u221248",
        "\u2212\u221e"]
    assert marks[0]["place"] == pytest.approx(0.0008, abs=0.0001)
    assert marks[-1]["place"] == 1.0
    assert [mark["unity"] for mark in marks].count(True) == 1
    assert marks[2]["unity"] is True
    # The way a fader needs before a number stands beside it, in px: unity
    # always, then the two ends, then the rest where they are 11 px from the
    # ones before them. Worked out by hand from the cube root law (0 dB at
    # 0.2063 of the way from the top, -12 at 0.4992, -48 at 0.8742).
    assert [(mark["label"], pytest.approx(mark["room"], abs=0.05)) for mark in marks
            if mark["label"]] == [
        ("+6", 53.53), ("0", 0.0), ("\u22126", 120.0), ("\u221212", 37.55),
        ("\u221224", 120.0), ("\u221248", 87.45), ("\u2212\u221e", 13.86)]
    assert [mark["room"] for mark in marks if not mark["label"]] == [0.0] * 5


def test_the_numbers_of_a_scale_never_touch_however_short_the_fader():
    marks = [mark for mark in scale_marks() if mark["label"]]

    def numbers(way):
        return [mark["label"] for mark in marks if way >= mark["room"]]

    for way in range(1, 601):
        shown = [mark for mark in marks if way >= mark["room"]]
        apart = [(below["place"] - above["place"]) * way
                 for above, below in pairwise(shown)]
        assert all(gap >= 10.999 for gap in apart), (way, numbers(way))
    assert numbers(10) == ["0"]
    assert numbers(34) == ["0", "\u2212\u221e"]
    assert numbers(40) == ["0", "\u221212", "\u2212\u221e"]
    assert numbers(60) == ["+6", "0", "\u221212", "\u2212\u221e"]
    assert numbers(96) == numbers(119) == [
        "+6", "0", "\u221212", "\u221248", "\u2212\u221e"]
    assert numbers(120) == ["+6", "0", "\u22126", "\u221212", "\u221224", "\u221248",
                            "\u2212\u221e"]


def test_a_meter_holds_its_highest_peak_and_then_lets_it_fall():
    hold = Hold()
    assert hold.update(-20.0, 0.016) == -20.0
    assert hold.update(-6.0, 0.016) == -6.0
    assert hold.update(-30.0, 1.0) == -6.0          # held
    assert hold.update(-30.0, 0.4) == -6.0          # 1.4 s: still held
    assert hold.update(-30.0, 0.2) == pytest.approx(-10.0)   # falling at 20 dB/s
    assert hold.update(-30.0, 2.0) == -30.0         # never below the signal
    assert hold.update(SILENT, 5.0) == SILENT       # and gone below the floor
    # The noise of an open input lies under the meter's scale: its number
    # stays, and does not flash to silence when the hold time is over.
    quiet = Hold()
    assert quiet.update(-102.0, 0.016) == -102.0
    assert quiet.update(-103.0, 2.0) == -103.0


def test_a_meter_reads_peak_rms_and_hold_as_places_and_marks_an_over():
    assert level_view(-6.0, -12.0, -3.0) == {
        "peak": pytest.approx(0.9), "rms": pytest.approx(0.8), "hold": pytest.approx(0.95),
        "over": False, "text": "\u22123.0", "pair": False, "peak_right": 0.0, "rms_right": 0.0}
    assert level_view(0.0, -3.0, 0.0)["over"] is True
    assert level_view(SILENT, SILENT, SILENT) == {
        "peak": 0.0, "rms": 0.0, "hold": 0.0, "over": False, "text": "\u2212\u221e",
        "pair": False, "peak_right": 0.0, "rms_right": 0.0}
    # Five places are the room above a meter: from -100 dB on, whole numbers.
    assert [level_view(SILENT, SILENT, level)["text"]
            for level in (-76.7, -99.94, -99.96, -102.3, -120.0)] == [
        "\u221276.7", "\u221299.9", "\u2212100", "\u2212102", "\u2212120"]
    assert max(len(level_view(SILENT, SILENT, step / 100)["text"])
               for step in range(-12100, 601)) == 5


def test_the_example_desk_is_a_ucx_ii_at_single_speed():
    desk = demo.demo_mixer()
    assert [len(desk.row(row)) for row in ("input", "playback", "output")] == [12, 10, 10]
    assert desk.channel("input", 0).name == "Vocal Mic"
    assert desk.channel("input", 0).gain == 32
    assert desk.channel("input", 6).gain is None
    assert desk.channel("playback", 3).level == -10.0
    assert desk.channel("output", 3).name == "Phones"


def test_the_example_signal_is_the_same_on_every_run():
    assert demo.demo_levels("input", 1, 3.0) == (SILENT, SILENT)
    peak, rms = demo.demo_levels("input", 0, 1.0)
    assert peak == pytest.approx(-13.27, abs=0.01)
    assert rms == pytest.approx(peak - 6.0)
    assert demo.demo_levels("input", 0, 1.0) == (peak, rms)
    loudest = max(demo.demo_levels("output", 0, second / 10)[0] for second in range(60))
    assert loudest == pytest.approx(-12.0, abs=0.05)


@pytest.mark.parametrize(("environment", "refused"), [
    ({}, True), ({"WAYLAND_DISPLAY": "wayland-1"}, False), ({"DISPLAY": ":0"}, False),
    ({"SLINT_BACKEND": "headless"}, False), ({"WAYLAND_DISPLAY": ""}, True),
])
def test_the_window_is_refused_where_no_display_is(environment, refused):
    said = startup.display_refusal(environment)
    assert (said is not None) is refused
    if refused:
        assert "WAYLAND_DISPLAY" in said
        assert "DISPLAY" in said


def test_the_moment_of_the_example_is_no_option_of_a_real_desk(capsys):
    with pytest.raises(SystemExit) as stopped:
        start(["--demo-time", "1"])
    assert stopped.value.code == 2
    assert "--demo-time holds the example signal: it needs --demo" in capsys.readouterr().err


@pytest.mark.parametrize("arguments", [[], ["--demo"]])
def test_without_a_display_neither_the_desk_nor_the_example_is_started(
        arguments, monkeypatch, capsys):
    for name in ("WAYLAND_DISPLAY", "DISPLAY", "SLINT_BACKEND"):
        monkeypatch.delenv(name, raising=False)
    assert start(arguments) == 1
    assert "oscmix-desk-app: no display" in capsys.readouterr().err
    # The toolkit was not loaded: it would draw on the console's screen.
    assert "slint" not in sys.modules


def test_the_window_backend_is_named_unless_one_is_named_already():
    environment = {}
    startup.choose_backend(environment)
    assert environment == {"SLINT_BACKEND": "winit"}
    chosen = {"SLINT_BACKEND": "headless"}
    startup.choose_backend(chosen)
    assert chosen == {"SLINT_BACKEND": "headless"}


@pytest.mark.parametrize("display", ["WAYLAND_DISPLAY", "WAYLAND_SOCKET"])
def test_on_wayland_the_driver_does_not_wait_for_a_window_nobody_sees(display):
    environment = {display: "1", "DISPLAY": ":1"}
    startup.choose_backend(environment)
    assert environment["__GL_SYNC_TO_VBLANK"] == "0"
    # A program the app opens later, such as the browser, waits as ever.
    startup.pass_on(environment)
    assert environment == {display: "1", "DISPLAY": ":1", "SLINT_BACKEND": "winit"}


def test_the_drivers_waiting_is_left_alone_on_x11_and_where_the_user_set_it():
    x11 = {"DISPLAY": ":1"}
    startup.choose_backend(x11)
    assert x11 == {"DISPLAY": ":1", "SLINT_BACKEND": "winit"}
    startup.pass_on(x11)
    own = {"WAYLAND_DISPLAY": "1", "__GL_SYNC_TO_VBLANK": "1"}
    startup.choose_backend(own)
    startup.pass_on(own)
    assert own["__GL_SYNC_TO_VBLANK"] == "1"


@pytest.mark.parametrize(("text", "size"), [
    ("1440x900", (1440, 900)), ("2400X1350", (2400, 1350))])
def test_a_window_size_reads_as_width_and_height(text, size):
    assert startup.window_size(text) == size


@pytest.mark.parametrize("text", ["1440", "x900", "0x900", "1440x", "wide", "14.5x9"])
def test_a_wrong_window_size_is_refused(text):
    with pytest.raises(Exception, match="is not a size such as 1440x900"):
        startup.window_size(text)

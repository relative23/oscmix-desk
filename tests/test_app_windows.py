"""The windows over the mixer and what they add to the model: which
windows stand open, the control room's two settings, the output of the
phones, how long a meter holds its peak, and what each window shows. No
window is involved.
"""

import pytest

from oscmix_desk.devices import UCX2
from oscmix_desk_app import controlroom, demo, knobs, panels, quickviews, windowviews
from oscmix_desk_app.meters import Meters
from oscmix_desk_app.mixer import Mixer
from oscmix_desk_app.values import SILENT


@pytest.fixture
def board():
    return demo.demo_board()


def test_a_key_opens_a_window_in_front_brings_it_there_and_closes_it(board):
    assert windowviews.order(board) == {
        "effects": 0, "roomeq": 0,
        "device": 0, "preferences": 0, "keys": 0, "files": 0, "about": 0,
        "desk": 0, "deskfiles": 0, "desksettings": 0, "playback": 0, "updates": 0}
    board.toggle_window("effects")
    board.toggle_window("preferences")
    assert windowviews.order(board) == {
        "effects": 1, "roomeq": 0,
        "device": 0, "preferences": 2, "keys": 0, "files": 0, "about": 0,
        "desk": 0, "deskfiles": 0, "desksettings": 0, "playback": 0, "updates": 0}
    board.toggle_window("device")
    assert windowviews.order(board) == {
        "effects": 1, "roomeq": 0,
        "device": 3, "preferences": 2, "keys": 0, "files": 0, "about": 0,
        "desk": 0, "deskfiles": 0, "desksettings": 0, "playback": 0, "updates": 0}
    # A window that stands behind another comes to the front first: it
    # may lie wholly under a larger one, where no press reaches it.
    board.toggle_window("preferences")
    assert windowviews.order(board) == {
        "effects": 1, "roomeq": 0,
        "device": 2, "preferences": 3, "keys": 0, "files": 0, "about": 0,
        "desk": 0, "deskfiles": 0, "desksettings": 0, "playback": 0, "updates": 0}
    board.toggle_window("preferences")
    assert windowviews.order(board) == {
        "effects": 1, "roomeq": 0,
        "device": 2, "preferences": 0, "keys": 0, "files": 0, "about": 0,
        "desk": 0, "deskfiles": 0, "desksettings": 0, "playback": 0, "updates": 0}


def test_a_press_brings_a_window_to_the_front_and_its_key_closes_it(board):
    for name in ("effects", "device", "preferences"):
        board.toggle_window(name)
    board.raise_window("effects")
    assert board.windows == ["device", "preferences", "effects"]
    board.raise_window("effects")
    assert board.windows == ["device", "preferences", "effects"]
    board.close_window("preferences")
    board.close_window("preferences")
    assert board.windows == ["device", "effects"]
    # A window that is closed is not opened by a press that came late.
    board.raise_window("preferences")
    assert board.windows == ["device", "effects"]


@pytest.mark.parametrize("request_", ["toggle_window", "raise_window", "close_window"])
def test_a_window_the_app_does_not_have_is_refused(board, request_):
    with pytest.raises(ValueError, match="no such window: mixer"):
        getattr(board, request_)("mixer")


def test_windows_and_preferences_are_no_part_of_the_mix(board):
    board.toggle_window("effects")
    board.raise_window("effects")
    board.pick_hold(3)
    board.close_window("effects")
    assert board.history.undo_label == ""


@pytest.mark.parametrize("knob", ["dimreduction", "recallvolume"])
def test_a_setting_of_the_control_room_keeps_the_range_the_service_declares(knob):
    spec = controlroom.PARAMETERS[knob]
    declared = next(row for row in UCX2.registers
                    if row.template == "/controlroom/" + knob)
    assert (spec.low, spec.high, spec.unit) == (declared.lo, declared.hi, declared.unit)
    assert (spec.low, spec.high, spec.step) == (-65.0, 0.0, 0.1)
    assert spec.step == declared.scale
    assert spec.neutral is None


def test_the_settings_of_the_control_room_turn_as_knobs_and_are_steps(board):
    board.turn_room("dimreduction", 1.0)
    assert board.mixer.room.dimreduction == 0.0
    assert board.history.undo_label == "Dim reduction"
    board.turn_room("dimreduction", 0.0)
    # The lower end is a level, not silence: Dim reduces, it does not mute.
    assert board.mixer.room.dimreduction == -65.0
    board.undo()
    assert board.mixer.room.dimreduction == -20.0
    board.step_room("recallvolume", 1, False)
    assert board.mixer.room.recallvolume == pytest.approx(-16.9)
    board.step_room("recallvolume", -1, True)
    assert board.mixer.room.recallvolume == pytest.approx(-17.0)
    assert board.history.undo_label == "Recall volume"
    assert quickviews.room_view(board)["recall_text"] == "Recall \u221217"
    with pytest.raises(ValueError, match="no such setting of the control room: mainout"):
        board.turn_room("mainout", 0.5)
    with pytest.raises(ValueError, match="no such setting of the control room: dim"):
        board.step_room("dim", 1, False)


def test_the_phones_are_put_on_an_output_or_on_none(board):
    board.pick_phones(1)
    assert board.mixer.room.phones == 1
    assert board.mixer.phones_out() is board.mixer.channel("output", 1)
    assert board.history.undo_label == "Phones output"
    assert [view["role"] for view in panels.strip_views(board, "output")][:4] == [
        "MAIN", "PH", "SPK B", ""]
    board.pick_phones(10)
    assert board.mixer.room.phones is None
    assert quickviews.room_view(board)["has_phones"] is False
    board.undo()
    board.undo()
    assert board.mixer.room.phones == 3


def test_a_meter_holds_its_peak_as_long_as_the_preferences_say(board):
    assert board.hold_seconds == 2.0
    board.pick_hold(2)
    assert board.hold_seconds == 5.0
    board.pick_hold(0)
    assert board.hold_seconds == 1.0
    # A choice beyond the list is its end.
    board.pick_hold(9)
    assert board.hold_seconds == 10.0


def test_the_meters_keep_a_peak_for_the_time_that_is_set(board):
    # A loud peak at the start, then a quiet signal: the meter of the
    # first input holds the peak for the set time and then lets it fall.
    moment = [0.0]

    def levels(row, index, seconds):
        loud = (row, index) == ("input", 0) and seconds == 0.0
        return (-3.0, -9.0) if loud else (-40.0, -46.0)

    def held(seconds):
        moment[0] = seconds
        return meters.frame()["input"][0]["text"]

    board.pick_hold(0)
    meters = Meters(board, levels, clock=lambda: moment[0])
    assert held(0.0) == "\u22123.0"
    assert held(0.9) == "\u22123.0"
    assert held(1.4) == "\u221213.0"       # 1.4 s: past one second, falling at 20 dB/s
    board.pick_hold(3)
    meters = Meters(board, levels, clock=lambda: moment[0])
    assert held(0.0) == "\u22123.0"
    assert held(9.5) == "\u22123.0"
    assert held(10.5) == "\u221223.0"      # past ten seconds: 20 dB down in that second


def test_the_meters_show_every_channel_of_every_row(board):
    frame = Meters(board, demo.demo_levels, clock=lambda: 1.0).frame()
    assert {row: len(views) for row, views in frame.items()} == {
        "input": 12, "playback": 10, "output": 10}
    assert frame["input"][1] == {"peak": 0.0, "rms": 0.0, "hold": 0.0, "over": False,
                                 "text": "\u2212\u221e", "pair": False, "peak_right": 0.0,
                                 "rms_right": 0.0}
    assert frame["input"][0]["peak"] > 0.5


def test_the_meters_of_another_desk_start_anew(board):
    moment = [0.0]

    def levels(row, index, seconds):
        loud = (row, index) == ("input", 0) and seconds == 0.0
        return (-3.0, -9.0) if loud else (-40.0, -46.0)

    meters = Meters(board, levels, clock=lambda: moment[0])
    assert meters.frame()["input"][0]["text"] == "\u22123.0"
    # A desk of the same size: the peak that was held is not this desk's.
    board.load(demo.demo_mixer())
    moment[0] = 0.1
    assert meters.frame()["input"][0]["text"] == "\u221240.0"
    # A desk with fewer and one with more channels in a row.
    small = demo.demo_mixer()
    board.load(Mixer(small.row("input")[:3] + small.row("playback") + small.row("output")))
    assert {row: len(views) for row, views in meters.frame().items()} == {
        "input": 3, "playback": 10, "output": 10}
    board.load(demo.demo_mixer())
    assert {row: len(views) for row, views in meters.frame().items()} == {
        "input": 12, "playback": 10, "output": 10}


def test_the_effects_window_shows_every_value_of_both_effects(board):
    view = windowviews.effects_window(board)
    knobs_shown = sorted(name for name, value in view.items() if isinstance(value, dict))
    assert knobs_shown == [
        "echo_delay", "echo_feedback", "echo_volume", "echo_width", "reverb_attack",
        "reverb_highcut", "reverb_highdamp", "reverb_hold", "reverb_lowcut",
        "reverb_predelay", "reverb_release", "reverb_roomscale", "reverb_smooth",
        "reverb_time", "reverb_volume", "reverb_width"]
    assert view["reverb_width"] == {
        "path": "reverb.width", "name": "Reverb width", "caption": "Width", "unit": "",
        "text": "1.00", "value": "1.00", "position": 1.0}
    assert view["echo_width"]["name"] == "Echo width"
    assert (view["echo_highcut"], view["echo_highcut_at"]) == ("8kHz", 3)
    assert (view["reverb_type"], view["reverb_at"], view["reverb_on"]) == (
        "Medium Room", 1, True)
    assert (view["echo_type"], view["echo_at"], view["echo_on"]) == ("Stereo Echo", 0, False)


@pytest.mark.parametrize(("choice", "used"), [
    (1, {"roomscale"}), (12, {"attack", "hold", "release"}), (13, {"hold", "release"}),
    (14, {"time", "highdamp"}),
])
def test_the_window_tells_which_values_the_type_of_reverb_uses(board, choice, used):
    board.pick_effect("reverb.type", choice)
    view = windowviews.effects_window(board)
    flags = {name.removeprefix("uses_") for name, value in view.items()
             if name.startswith("uses_") and value}
    assert flags == used
    assert sum(name.startswith("uses_") for name in view) == 6


def test_the_window_lists_who_sends_to_the_effects_and_who_takes_them_back(board):
    assert windowviews.fx_levels(board, "input") == [
        {"name": "Vocal Mic", "text": "\u221218.0", "position": pytest.approx(47 / 65)},
        {"name": "Guitar DI", "text": "\u221230.0", "position": pytest.approx(35 / 65)}]
    assert [level["name"] for level in windowviews.fx_levels(board, "output")] == [
        "Monitors", "Phones"]
    board.turn("input", 0, "fx", 0.0)
    assert board.mixer.channel("input", 0).settings.fx == SILENT
    assert [level["name"] for level in windowviews.fx_levels(board, "input")] == ["Guitar DI"]


def test_the_device_window_shows_the_control_rooms_settings(board):
    assert windowviews.device_window(board) == {
        "has_main": True, "main_name": "Monitors (1/2)", "main_at": 0,
        "dim": False, "mono": False, "muteenable": True, "question": "",
        "speakerb_name": "Speakers B (5/6)", "speakerb_at": 2,
        "ext_name": "SPDIF", "ext_at": 6, "talk_name": "Mic 2", "talk_at": 1,
        "dimreduction": {"path": "dimreduction", "name": "Dim reduction",
                         "caption": "Dim reduction", "unit": "dB", "text": "\u221220.0",
                         "value": "\u221220.0 dB", "position": pytest.approx(45 / 65)},
        "recallvolume": {"path": "recallvolume", "name": "Recall volume",
                         "caption": "Recall volume", "unit": "dB", "text": "\u221218.0",
                         "value": "\u221218.0 dB", "position": pytest.approx(47 / 65)},
        "extgain": {"path": "extgain", "name": "Ext. input gain", "caption": "Ext. input gain",
                    "unit": "dB", "text": "0.0", "value": "0.0 dB",
                    "position": pytest.approx(65 / 71)},
        "talkdim": {"path": "talkdim", "name": "Talkback dim", "caption": "Talkback dim",
                    "unit": "dB", "text": "\u221220.0", "value": "\u221220.0 dB",
                    "position": pytest.approx(45 / 65)},
    }
    board.pick_main(10)
    view = windowviews.device_window(board)
    assert (view["has_main"], view["main_name"], view["main_at"]) == (False, "None", 10)


def test_the_preferences_show_what_the_app_keeps(board):
    assert windowviews.preferences_window(board) == {
        "hold_at": 1, "show_rms": True, "phones_name": "Phones (7/8)", "phones_at": 3,
        "updates_on": False, "updates_held": "The example desk asks nothing."}
    board.pick_hold(3)
    board.switch_option("rms")
    board.pick_phones(10)
    assert windowviews.preferences_window(board) == {
        "hold_at": 3, "show_rms": False, "phones_name": "None", "phones_at": 10,
        "updates_on": False, "updates_held": "The example desk asks nothing."}
    assert windowviews.hold_choices() == ["1 s", "2 s", "5 s", "10 s"]


def test_a_knob_of_the_window_and_of_the_panel_are_one_value(board):
    board.step_effect("reverb.predelay", 1, False)
    assert windowviews.effects_window(board)["reverb_predelay"]["text"] == "35"
    assert quickviews.effects_view(board)["reverb2"]["text"] == "35"
    assert knobs.read(board.mixer, controlroom.PARAMETERS["dimreduction"]) == -20.0

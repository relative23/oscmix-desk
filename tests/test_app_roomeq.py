"""The room correction of an output: its nine bands with their ranges and
types, the curve they make, what a handle and a key do, the limit of
sixteen channels, and what its window shows. No window is involved.
"""

import math

import pytest

from oscmix_desk.devices import UCX2
from oscmix_desk.limits import LIMITS
from oscmix_desk_app import curves, demo, handles, knobs, roomeq, roomviews
from oscmix_desk_app.processing import Band
from oscmix_desk_app.roomeq import RoomEq


@pytest.fixture
def board():
    return demo.demo_board()


@pytest.fixture
def out34(board):
    """An output whose correction is flat and off."""
    return board.mixer.channel("output", 1)


def register(path):
    return next(row for row in UCX2.registers if row.template == path)


@pytest.mark.parametrize("path", sorted(roomeq.PARAMETERS))
def test_a_knob_of_a_band_is_a_register_of_the_service_with_its_range(path):
    spec = roomeq.PARAMETERS[path]
    declared = register("/output/{ch}/" + path.replace(".", "/"))
    assert (spec.low, spec.high, spec.unit) == (declared.lo, declared.hi, declared.unit)
    if declared.scale is not None:
        assert round(spec.step / declared.scale, 6) == round(spec.step / declared.scale)


def test_the_bands_offer_the_types_the_service_accepts():
    assert len(roomeq.PARAMETERS) == 27
    for band, kinds in enumerate(roomeq.KINDS, start=1):
        declared = [row for row in UCX2.registers
                    if row.template == "/output/{ch}/roomeq/band%dtype" % band]
        if len(kinds) == 1:
            # A band without a type register is a peak and nothing else.
            assert (declared, kinds) == ([], ("Peak",))
        else:
            assert declared[0].choices == kinds
    assert [len(kinds) for kinds in roomeq.KINDS] == [4, 1, 1, 1, 1, 1, 1, 4, 4]
    assert roomeq.CHANNELS == LIMITS["Fireface UCX II"].roomeq_channels == 16


def test_a_correction_starts_flat_with_a_shelf_at_either_end():
    room = RoomEq()
    assert [band.kind for band in room.bands] == [
        "Low Shelf", "Peak", "Peak", "Peak", "Peak", "Peak", "Peak", "High Shelf", "High Shelf"]
    assert [band.freq for band in room.bands] == [40, 80, 160, 320, 640, 1250, 2500, 5000,
                                                  10000]
    assert {band.gain for band in room.bands} == {0.0}
    assert [roomeq.response(room, freq) for freq in (20.0, 1000.0, 20000.0)] == [0, 0, 0]


def test_the_curve_is_what_the_bands_do_together():
    peak = Band(curves.PEAK, 1000, 6.0, 2.0)
    alone = RoomEq((peak, *RoomEq().bands[1:]))
    # A peak has its gain at its centre, and two of them add up there.
    assert roomeq.response(alone, 1000.0) == pytest.approx(6.0)
    both = RoomEq((peak, Band(curves.PEAK, 1000, -2.0, 2.0), *RoomEq().bands[2:]))
    assert roomeq.response(both, 1000.0) == pytest.approx(4.0)
    # A pass filter acts without a gain: 3 dB down at its corner.
    cut = RoomEq((Band(curves.HIGH_PASS, 100, 0.0, 0.7071), *RoomEq().bands[1:]))
    assert roomeq.response(cut, 100.0) == pytest.approx(-3.01, abs=0.01)


def test_a_handle_sets_the_frequency_and_brings_the_curve_to_its_height(out34):
    # A third of the way is a decade above 20 Hz; a fifth above the
    # middle of a plot of 15 dB either way is +6 dB.
    roomeq.move(out34, 4, 1.0 / 3.0, 0.5 - 6.0 / 30.0)
    band = out34.roomeq.bands[4]
    assert (band.freq, band.gain) == (200, 6.0)
    assert roomeq.response(out34.roomeq, 200.0) == pytest.approx(6.0)
    # Beside a neighbour that already lifts the curve, the band adds
    # what is missing: the handle sits on the sum.
    roomeq.move(out34, 3, 1.0 / 3.0, 0.5 - 9.0 / 30.0)
    assert out34.roomeq.bands[3].freq == 200
    assert out34.roomeq.bands[3].gain == 3.0
    assert roomeq.response(out34.roomeq, 200.0) == pytest.approx(9.0)
    # A place outside the plot is its edge.
    roomeq.move(out34, 8, 7.0, -3.0)
    assert out34.roomeq.bands[8].freq == 20000


def test_keys_and_wheel_move_a_bands_handle(out34):
    roomeq.step(out34, 4, "y", 3, False)
    roomeq.step(out34, 4, "x", 12, False)
    roomeq.step(out34, 4, "z", 1, False)
    roomeq.step(out34, 4, "z", -2, True)
    band = out34.roomeq.bands[4]
    assert (band.gain, band.freq, band.q) == (1.5, 1280, pytest.approx(2.1))
    roomeq.reset(out34, 4)
    assert out34.roomeq.bands[4].gain == 0.0
    assert out34.roomeq.bands[4].freq == 1280


def test_a_type_key_steps_through_the_types_a_band_offers(out34):
    kinds = []
    for _ in range(4):
        roomeq.next_kind(out34, 0)
        kinds.append(out34.roomeq.bands[0].kind)
    assert kinds == ["High Pass", "Low Pass", "Peak", "Low Shelf"]
    roomeq.next_kind(out34, 8)
    assert out34.roomeq.bands[8].kind == "Low Pass"
    roomeq.next_kind(out34, 3)
    assert out34.roomeq.bands[3].kind == "Peak"


def test_a_pass_filter_has_no_gain_to_set(out34):
    roomeq.next_kind(out34, 0)
    roomeq.step(out34, 0, "y", 4, False)
    roomeq.move(out34, 0, 0.2, 0.1)
    roomeq.reset(out34, 0)
    band = out34.roomeq.bands[0]
    assert (band.kind, band.gain) == ("High Pass", 0.0)
    assert band.freq == round(20 * 1000 ** 0.2)
    assert roomeq.gain_for(out34.roomeq, 0, 9.0) == 0.0


def test_every_part_of_a_band_has_a_name():
    assert roomeq.name("roomeq.band3gain") == "Room EQ band 3 gain"
    assert roomeq.name("roomeq.band9freq") == "Room EQ band 9 frequency"
    assert roomeq.name("roomeq.band1q") == "Room EQ band 1 Q"
    assert roomeq.name("roomband8type") == "Room EQ band 8 type"
    assert roomeq.name("room5") == "Room EQ band 5"
    assert handles.name("room5") == "Room EQ band 5"
    with pytest.raises(ValueError, match="no such part of the room correction: band1"):
        roomeq.name("band1")


def test_an_input_has_no_room_to_correct(board):
    vocal = board.mixer.channel("input", 0)
    assert vocal.roomeq is None
    assert handles.exists(vocal, "room1") is False
    board.turn("input", 0, "roomeq.band1gain", 1.0)
    board.press("input", 0, "roomband1type")
    board.move_handle("input", 0, "room1", 0.5, 0.2)
    assert board.history.undo_label == ""
    with pytest.raises(ValueError, match="the channel has no room correction"):
        roomeq.next_kind(vocal, 0)


def test_a_knob_a_key_and_a_handle_are_steps_that_undo_takes_back(board):
    board.turn("output", 0, "roomeq.band2gain", 0.5)
    monitors = board.mixer.channel("output", 0)
    assert monitors.roomeq.bands[1].gain == 0.0
    assert board.history.undo_label == "Monitors Room EQ band 2 gain"
    board.press("output", 0, "roomband1type")
    assert monitors.roomeq.bands[0].kind == "High Pass"
    assert board.history.undo_label == "Monitors Room EQ band 1 type"
    board.move_handle("output", 0, "room5", 2.0 / 3.0, 0.5)
    assert board.history.undo_label == "Monitors Room EQ band 5"
    assert monitors.roomeq.bands[4].freq == 2000
    board.reset_handle("output", 0, "room2")
    board.step_handle("output", 0, "room9", "z", 1, False)
    assert monitors.roomeq.bands[8].q == pytest.approx(1.0)
    for _ in range(5):
        board.undo()
    assert monitors.roomeq.bands[1].gain == -4.5
    assert monitors.roomeq.bands[0].kind == "Low Shelf"
    assert monitors.roomeq.bands[4].freq == 320


def test_a_snapshot_keeps_the_room_correction(board):
    board.store_mode()
    board.press_snapshot(5)
    board.turn("output", 0, "roomeq.band2gain", 1.0)
    board.press_snapshot(5)
    assert board.mixer.channel("output", 0).roomeq.bands[1].gain == -4.5


def test_a_single_output_counts_once_among_the_corrected_channels(board):
    mixer = board.mixer
    mixer.channel("output", 1).width = 1
    board.press("output", 1, "roomeq")
    assert mixer.roomeq_channels() == 3
    for output in range(2, 8):
        board.press("output", output, "roomeq")
    assert mixer.roomeq_channels() == 15
    # One channel is left: a pair no longer fits.
    assert mixer.roomeq_room() is False


def test_the_interface_corrects_sixteen_channels_and_no_more(board):
    mixer = board.mixer
    assert mixer.roomeq_channels() == 2
    for output in range(1, 8):
        board.press("output", output, "roomeq")
    assert mixer.roomeq_channels() == 16
    assert mixer.roomeq_room() is False
    # The ninth pair is refused: nothing changes and nothing is recorded.
    label = board.history.undo_label
    board.press("output", 8, "roomeq")
    assert mixer.channel("output", 8).settings.roomeq is False
    assert (mixer.roomeq_channels(), board.history.undo_label) == (16, label)
    # Switching one off always works, and makes room for another.
    board.press("output", 0, "roomeq")
    board.press("output", 8, "roomeq")
    assert mixer.channel("output", 8).settings.roomeq is True
    assert mixer.roomeq_channels() == 16


def test_the_window_shows_another_output_when_it_is_chosen(board):
    assert board.room_output == 0
    board.choose_room_output(3)
    assert board.room_output == 3
    assert board.history.undo_label == ""
    for missing in (10, -1):
        with pytest.raises(IndexError):
            board.choose_room_output(missing)
    assert board.room_output == 3


def test_the_window_shows_the_chosen_outputs_correction(board):
    view = roomviews.window(board)
    assert {name: view[name] for name in ("has_output", "index", "channel", "on", "used",
                                          "full")} == {
        "has_output": True, "index": 0, "channel": "Monitors", "on": True,
        "used": "2 of 16 channels in use", "full": False}
    assert view["delay"] == {"path": "roomdelay", "name": "Monitors room delay",
                             "text": "0.60", "value": "0.60 ms",
                             "position": pytest.approx(0.6 / 42)}
    assert roomviews.outputs(board)[:2] == [{"name": "Monitors", "on": True},
                                            {"name": "Out 3/4", "on": False}]
    assert len(roomviews.outputs(board)) == 10
    board.choose_room_output(1)
    view = roomviews.window(board)
    assert (view["channel"], view["on"], view["index"]) == ("Out 3/4", False, 1)


def test_the_curve_of_a_flat_correction_is_the_middle_line(board):
    board.choose_room_output(1)
    view = roomviews.window(board)
    points = view["curve"].removeprefix("M ").split(" L ")
    assert len(points) == 421
    assert (points[0], points[210], points[-1]) == ("0.0 90.0", "420.0 90.0", "840.0 90.0")
    assert view["area"] == view["curve"] + " L 840 90 L 0 90 Z"


def test_a_band_shows_its_knobs_and_its_handle_on_the_curve(board):
    board.choose_room_output(1)
    board.turn("output", 1, "roomeq.band2gain", 27.5 / 40)
    bands = roomviews.bands(board)
    assert len(bands) == 9
    band = bands[1]
    assert (band["kind"], band["steps"], band["has_gain"]) == ("Peak", False, True)
    # 80 Hz stands two fifths of a decade above 20 Hz: 0.602 of a third.
    assert band["x"] == pytest.approx(math.log10(4) / 3)
    # +7.5 dB is half the way from the middle to the top.
    assert band["y"] == pytest.approx(0.25)
    assert band["value"] == "80 Hz, +7.5 dB, Q 2.0"
    assert band["gain"] == {"path": "roomeq.band2gain", "name": "Out 3/4 Room EQ band 2 gain",
                            "text": "+7.5", "value": "+7.5 dB", "position": pytest.approx(0.6875)}
    assert band["freq"]["value"] == "80 Hz"
    assert band["q"]["text"] == "2.0"
    assert band["whisker"] > 0
    assert (bands[0]["steps"], bands[0]["whisker"], bands[0]["kind"]) == (True, 0.0, "Low Shelf")
    # A gain beyond the plot keeps the handle at its edge.
    board.turn("output", 1, "roomeq.band2gain", 1.0)
    assert roomviews.bands(board)[1]["y"] == 0.0


def test_the_window_tells_when_no_further_output_can_be_corrected(board):
    for output in range(1, 8):
        board.press("output", output, "roomeq")
    board.choose_room_output(8)
    view = roomviews.window(board)
    assert (view["used"], view["full"], view["on"]) == ("16 of 16 channels in use", True, False)
    # An output that is on can still be switched off.
    board.choose_room_output(2)
    assert roomviews.window(board)["full"] is False


def test_the_plot_marks_octaves_and_levels():
    marks = roomviews.marks()
    assert [mark["label"] for mark in marks["frequencies"]] == [
        "31", "63", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
    assert marks["frequencies"][5]["place"] == pytest.approx(math.log10(50) / 3)
    assert [(mark["label"], mark["place"]) for mark in marks["levels"]] == [
        ("+12", pytest.approx(0.1)), ("+6", pytest.approx(0.3)), ("0", 0.5),
        ("\u22126", pytest.approx(0.7)), ("\u221212", pytest.approx(0.9))]


def test_a_knob_of_a_band_reads_as_an_equalizers_does(out34):
    spec = roomeq.PARAMETERS["roomeq.band7freq"]
    assert (knobs.text(out34, spec), knobs.spoken(out34, spec)) == ("2.5k", "2500 Hz")
    knobs.turn(out34, roomeq.PARAMETERS["roomeq.band7gain"], 0.0)
    assert knobs.text(out34, roomeq.PARAMETERS["roomeq.band7gain"]) == "\u221220.0"

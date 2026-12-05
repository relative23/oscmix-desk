"""The control room: the main out and the phones, the switches the
interface holds, those of the app, and Recall. No window is involved.
"""

import pytest

from oscmix_desk.devices import UCX2
from oscmix_desk_app import controlroom, demo
from oscmix_desk_app.controlroom import ControlRoom
from oscmix_desk_app.mixer import Channel, Mixer
from oscmix_desk_app.values import SILENT


@pytest.fixture
def board():
    return demo.demo_board()


def test_a_desk_starts_on_the_side_on_which_nothing_gets_loud():
    room = Mixer([Channel("output", 0, "Main", "Analog")]).room
    assert room == ControlRoom()
    assert (room.mainout, room.phones) == (None, None)
    assert (room.dim, room.mono, room.muteenable) == (False, False, True)
    assert (room.dimreduction, room.recallvolume) == (0.0, -65.0)
    # What the app does itself is off and has no place to work on.
    assert (room.speakerb, room.extinput, room.mutefx, room.talkback) == (
        False, False, False, False)
    assert (room.speakerbout, room.extsource, room.talksource) == (None, None, None)
    assert (room.extgain, room.talkdim) == (0.0, 0.0)


def test_the_switches_are_those_the_service_declares():
    declared = {row.template.removeprefix("/controlroom/") for row in UCX2.registers
                if row.template.startswith("/controlroom/")}
    assert declared == {"mainout", "dimreduction", "recallvolume", "dim", "mainmono",
                        "muteenable"}
    # The app's words for the three switches the interface holds (mono is
    # the service's mainmono), then the four the app does itself, of
    # which the service knows nothing.
    assert list(controlroom.SWITCHES) == ["dim", "mono", "muteenable", "speakerb", "extinput",
                                          "mutefx", "talkback"]
    assert not declared & {"speakerb", "extinput", "mutefx", "talkback"}


def test_the_output_pairs_are_counted_as_the_service_names_the_main_out():
    names = next(row.choices for row in UCX2.registers
                 if row.template == "/controlroom/mainout")
    outputs = demo.demo_mixer().row("output")
    assert [channel.numbers for channel in outputs] == list(names[:10])
    assert names[10] == "None"
    assert [channel.numbers for channel in demo.demo_mixer().row("input")] == [
        "1", "2", "3", "4", "5/6", "7/8", "9/10", "11/12", "13/14", "15/16", "17/18", "19/20"]


def test_a_switch_turns_on_and_off_again(board):
    mixer = board.mixer
    for key in ("dim", "mono", "muteenable", "speakerb", "extinput", "mutefx", "talkback"):
        before = getattr(mixer.room, key)
        controlroom.switch(mixer, key)
        assert getattr(mixer.room, key) is not before
        controlroom.switch(mixer, key)
        assert getattr(mixer.room, key) is before
    with pytest.raises(ValueError, match="no such key of the control room: recall"):
        controlroom.switch(mixer, "recall")


def test_the_main_out_and_the_phones_are_outputs_of_the_desk(board):
    mixer = board.mixer
    assert mixer.main_out() is mixer.channel("output", 0)
    assert mixer.phones_out() is mixer.channel("output", 3)
    # The phones on the main out are no second volume.
    controlroom.choose_main(mixer, 3)
    assert mixer.main_out() is mixer.channel("output", 3)
    assert mixer.phones_out() is None
    controlroom.choose_main(mixer, None)
    assert mixer.main_out() is None
    assert mixer.phones_out() is mixer.channel("output", 3)


def test_an_output_the_desk_does_not_have_is_no_main_out():
    mixer = Mixer([Channel("output", 0, "Main", "Analog")])
    mixer.room = ControlRoom(mainout=4, phones=-1)
    assert mixer.main_out() is None
    assert mixer.phones_out() is None


def test_a_key_of_the_control_room_is_a_step_that_undo_takes_back(board):
    board.press_room("dim")
    assert board.mixer.room.dim is True
    assert board.history.undo_label == "Dim"
    board.press_room("mono")
    assert board.history.undo_label == "Main mono"
    board.press_room("muteenable")
    assert board.mixer.room.muteenable is False
    assert board.history.undo_label == "Mute enable"
    board.undo()
    board.undo()
    assert (board.mixer.room.mono, board.mixer.room.muteenable) == (False, True)
    assert board.mixer.room.dim is True


def test_recall_sets_the_main_out_to_its_volume_and_grouped_faders_follow(board):
    monitors, speakers = board.mixer.channel("output", 0), board.mixer.channel("output", 2)
    assert (monitors.level, speakers.level) == (-12.0, -14.0)
    board.press_room("recall")
    # Monitors and Speakers B are tied in fader group 2: both go down by 6 dB.
    assert (monitors.level, speakers.level) == (-18.0, -20.0)
    assert board.history.undo_label == "Recall Monitors volume"
    board.undo()
    assert (monitors.level, speakers.level) == (-12.0, -14.0)


def test_recall_does_nothing_without_a_main_out(board):
    board.pick_main(10)
    levels = [channel.level for channel in board.mixer.row("output")]
    board.press_room("recall")
    assert [channel.level for channel in board.mixer.row("output")] == levels
    assert board.history.undo_label == "Main out"


def test_the_main_out_is_chosen_from_the_outputs_and_none_is_the_last_choice(board):
    board.pick_main(6)
    assert board.mixer.room.mainout == 6
    assert board.history.undo_label == "Main out"
    board.pick_main(10)
    assert board.mixer.room.mainout is None
    board.undo()
    assert board.mixer.room.mainout == 6
    board.undo()
    assert board.mixer.room.mainout == 0


def test_the_volume_of_the_main_out_is_its_fader(board):
    # The knob of the control room asks as the fader of its output does.
    board.move_fader("output", 0, 0.0)
    assert board.mixer.main_out().level == SILENT
    assert board.history.undo_label == "Monitors volume"

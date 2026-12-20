"""The session across more than one desk and more than one line: a line that
is lost and stands again, channels the interface links another way, the
meters of a strip, and the example that is no desk of an interface. The
line is a double and time is a number. No window and no socket is involved.
"""

import pytest
from app_session import NAME, Line, Scene, dump

from oscmix_desk_app import demo
from oscmix_desk_app.link import Event
from oscmix_desk_app.session import Session
from oscmix_desk_app.values import SILENT, fader_position

INFINITY = float("inf")


@pytest.fixture
def scene():
    return Scene()


@pytest.fixture
def ready(scene):
    scene.connect()
    return scene


def test_capture_waits_for_the_last_headphone_send_to_come_back(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.ask_menu("input", 0)
    board.monitor_input()
    session.flush()
    assert line.written == [("/mix/7/input/1", "fi", (-65.0, 0))]
    assert "Phones 7/8" in board.capture_refusal()
    line.went()
    session.tick()
    ready.pass_time(0.2)
    board.monitor_input()
    session.flush()
    line.went()
    line.say({"/mix/7/input/1": (SILENT, 0)})
    session.tick()
    ready.pass_time(0.4)
    assert line.reads == 0
    ready.pass_time(0.2)
    assert line.reads == 1
    assert "Phones 7/8" in board.capture_refusal()
    line.say({"/mix/7/input/1": (-12., 0)})
    assert session.tick()
    assert board.capture_refusal() == ""
    assert board.desk_said()["/mix/7/input/1"] == (-12., 0)
    ready.pass_time(1.0)
    assert line.reads == 1


def test_a_line_that_stands_again_before_channels_linked_another_way_gives_another_desk(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.rename("output", 3, "Cans")
    session.flush()
    ready.settle()
    old = board.mixer
    line.events.append(Event("absent", "the connection to the backend was lost: gone"))
    session.tick()
    said = dump()
    said.update({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    ready.connect(said)
    assert board.mixer is not old
    assert len(board.mixer.row("input")) == 11
    assert board.mixer.channel("output", 3).name == "Cans"
    assert board.message == ("The interface links its channels in another way: "
                             "the desk was read anew")
    assert line.written == []


def test_a_value_that_had_not_gone_out_when_the_line_was_lost_goes_out_after(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.step_knob("input", 0, "gain", 2, False)
    board.press("input", 1, "mute")
    session.flush()
    # The mute went out, the gain did not.
    line.events.append(Event("wrote", "/input/2/mute", (1,)))
    session.tick()
    line.written.clear()
    line.events.append(Event("absent", "the connection to the backend was lost: gone"))
    session.tick()
    # The interface says what it held before: the hand's gain stays and
    # is written again, the mute is not.
    said = dump()
    said["/input/1/gain"] = (31.0,)
    ready.connect(said)
    assert board.mixer.channel("input", 0).gain == 32
    assert line.written == [("/input/1/gain", "f", (32.0,))]
    assert board.mixer.channel("input", 1).mute is True
    assert board.history.undo_label == "Mic 2 mute"


def test_a_line_that_was_lost_and_stands_again_keeps_the_desk(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.rename("input", 0, "Vocal")
    board.mixer.set_send("playback", 0, 0, level=-3.0)
    session.flush()
    ready.settle()
    mixer = board.mixer
    line.events.append(Event("absent", "the connection to the backend was lost: gone"))
    session.tick()
    assert board.interface == "No interface: the connection to the backend was lost: gone"
    # A hand goes on meanwhile; nothing is written.
    board.move_fader("output", 3, fader_position(-25.0))
    session.flush()
    assert line.written == []
    said = dump()
    said.update({"/output/1/volume": (-40.0,), "/output/2/volume": (-40.0,),
                 "/clock/samplerate": (44100,)})
    ready.connect(said)
    assert board.mixer is mixer
    assert mixer.channel("input", 0).name == "Vocal"
    assert mixer.send("playback", 0, 0) == (-3.0, 0)
    # What the interface changed meanwhile is taken in, what the hand
    # changed goes out.
    assert mixer.channel("output", 0).level == -40.0
    assert line.written == [("/output/7/volume", "f", (-25.0,)),
                            ("/output/8/volume", "f", (-25.0,))]
    assert board.interface == "Fireface UCX II \u00b7 44.1 kHz"


def test_channels_linked_in_another_way_give_another_desk_that_keeps_what_it_can(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.rename("input", 2, "Guitar")
    board.rename("output", 3, "Cans")
    board.mixer.set_send("playback", 0, 3, level=-4.0, pan=20)
    board.press("playback", 1, "mute")
    board.move_fader("output", 3, fader_position(-25.0))
    board.press("input", 3, "mute")
    board.press("input", 1, "mute")
    board.press("input", 2, "solo")
    session.flush()
    ready.settle()
    old = board.mixer
    line.say({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    assert session.tick() is True
    mixer = board.mixer
    assert mixer is not old
    assert [strip.name for strip in mixer.row("input")][:3] == ["Mic 1/2", "Guitar", "Inst 4"]
    assert len(mixer.row("input")) == 11
    assert mixer.channel("output", 3).name == "Cans"
    assert mixer.send("playback", 0, 3) == (-4.0, 20)
    assert mixer.channel("playback", 1).mute is True
    assert mixer.send("input", 1, 0) == (-9.0, 10)
    # A value the app wrote is the app's to hand on: the interface said
    # the other side of a pair at most.
    assert mixer.channel("output", 3).level == -25.0
    assert mixer.channel("input", 2).mute is True
    # What the app did itself ended with the old desk: the silence its
    # solo kept on the interface is taken back.
    assert mixer.channel("input", 1).solo is False
    assert board.message == ("The interface links its channels in another way: "
                             "the desk was read anew")
    assert board.history.undo_label == ""
    # The second microphone was muted: the pair is, and its first channel
    # is told so.
    assert mixer.channel("input", 0).mute is True
    assert line.written == [("/input/1/mute", "i", (1,)),
                            ("/mix/1/input/1", "fi", (-6.0, 0)),
                            ("/mix/7/input/1", "fi", (-3.0, 0)),
                            ("/mix/7/playback/1", "fi", (-4.0, 20))]
    session.flush()
    assert len(line.written) == 4


def test_a_value_on_its_way_out_goes_on_settling_in_another_desk(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.step_knob("input", 0, "gain", 2, False)
    session.flush()
    assert line.written == [("/input/1/gain", "f", (32.0,))]
    # Before it went out the interface links two other channels.
    line.say({"/input/3/stereo": (1,), "/input/4/stereo": (1,)})
    session.tick()
    assert len(board.mixer.row("input")) == 11
    assert board.mixer.channel("input", 0).gain == 32
    assert len(line.written) == 1
    # A report from before the write does not take its place.
    ready.pass_time(2.0)
    line.say({"/input/1/gain": (30.5,)})
    session.tick()
    assert board.mixer.channel("input", 0).gain == 32
    line.events.append(Event("wrote", "/input/1/gain", (32.0,)))
    session.tick()
    ready.pass_time(0.6)
    line.say({"/input/1/gain": (20.0,)})
    session.tick()
    assert board.mixer.channel("input", 0).gain == 20


def test_a_typed_level_goes_out_to_the_tenth_it_was_typed_to(ready):
    board, session, line = ready.board, ready.session, ready.line
    # Finer than a fader's steps of half a decibel, and to both channels of the pair.
    board.type_fader("output", 0, "-12,3")
    session.flush()
    assert line.written == [("/output/1/volume", "f", (-12.3,)),
                            ("/output/2/volume", "f", (-12.3,))]
    board.type_fader("input", 0, "-7.1")
    session.flush()
    assert line.written[2:] == [("/mix/1/input/1", "fi", (-7.1, 0))]


def test_a_strip_says_the_levels_of_each_of_its_channels(ready):
    line, levels = ready.line, ready.session.levels
    # A pair of which nothing was heard: two silent channels.
    assert levels("input", 4, 0.0) == (SILENT, SILENT, SILENT, SILENT)
    line.meters = {"/input/5/level": (-20.0, -26.0), "/input/6/level": (-12.0, -30.0),
                   "/input/1/level": (-3.0, -9.0), "/output/7/level": (-INFINITY, -INFINITY),
                   "/playback/3/level": (-6.0, -12.0), "/input/20/level": (-1.0, -2.0)}
    # The first channel's peak and RMS level, then the second's.
    assert levels("input", 4, 0.0) == (-20.0, -26.0, -12.0, -30.0)
    assert levels("input", 0, 0.0) == (-3.0, -9.0)
    assert levels("input", 1, 0.0) == (SILENT, SILENT)
    assert levels("output", 3, 0.0) == (SILENT, SILENT, SILENT, SILENT)
    # A channel that was not heard of is silent beside the one that was.
    assert levels("playback", 1, 0.0) == (-6.0, -12.0, SILENT, SILENT)
    # The last strip has a level; a place that is none has not.
    assert levels("input", 11, 0.0) == (SILENT, SILENT, -1.0, -2.0)
    assert levels("input", 12, 0.0) == (SILENT, SILENT)
    assert levels("input", -1, 0.0) == (SILENT, SILENT)


def test_the_example_is_not_what_a_session_starts_from():
    board = demo.demo_board()
    line = Line()
    session = Session(board, line)
    line.events.append(Event("connected", NAME))
    line.say(dump())
    session.tick()
    assert board.example is True
    assert board.mixer.channel("input", 0).name == "Vocal Mic"

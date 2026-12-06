"""The desk and the interface, kept the same: the desk built from what an
interface says, a hand's changes written as differences, and reports
weighed as echo, as the app's own doing or as news. The line is a double
and time is a number. No window and no socket is involved.
"""

import pytest
from app_session import NAME, Scene, dump

from oscmix_desk_app import panels
from oscmix_desk_app.link import Event
from oscmix_desk_app.values import SILENT, fader_position

INFINITY = float("inf")


@pytest.fixture
def scene():
    return Scene()


@pytest.fixture
def ready(scene):
    scene.connect()
    return scene


def test_without_a_line_the_bar_says_so_and_nothing_is_written(scene):
    assert (scene.board.interface, scene.board.presence) == (
        "No interface: looking for the backend", "absent")
    scene.board.move_fader("output", 0, 0.5)
    scene.session.flush()
    scene.line.events.append(Event("absent", "no backend runs for this desk"))
    assert scene.session.tick() is True
    assert (scene.board.interface, scene.board.presence) == (
        "No interface: no backend runs for this desk", "absent")
    scene.session.flush()
    scene.session.leave()
    assert scene.line.written == []
    assert scene.session.tick() is False


def test_an_interface_is_read_before_its_desk_is_built(scene):
    said = dump()
    last = said.pop("/playback/20/stereo")
    scene.line.events.append(Event("connected", NAME))
    scene.line.say(said)
    scene.session.tick()
    # The serial number is no part of what the window shows.
    assert (scene.board.interface, scene.board.presence) == (
        "Fireface UCX II: reading its state", "waiting")
    assert scene.session.state == "reading"
    # Quiet, but it has not said how every channel is linked.
    scene.pass_time(1.0)
    assert scene.session.state == "reading"
    scene.line.say({"/playback/20/stereo": last})
    scene.session.tick()
    scene.pass_time(0.29)
    assert scene.session.state == "reading"
    assert len(scene.board.mixer.row("input")) == 12
    scene.pass_time(0.02)
    assert scene.session.state == "ready"
    assert (scene.board.interface, scene.board.presence) == (
        "Fireface UCX II \u00b7 48 kHz", "ready")


def test_a_desk_is_built_from_what_the_interface_said_and_nothing_is_written(ready):
    mixer = ready.board.mixer
    assert [strip.name for strip in mixer.row("input")][:5] == [
        "Mic 1", "Mic 2", "Inst 3", "Inst 4", "Analog 5/6"]
    assert (mixer.channel("input", 0).gain, mixer.channel("input", 0).phantom) == (30, True)
    assert mixer.channel("input", 2).settings.hiz is True
    assert (mixer.channel("output", 0).level, mixer.channel("output", 3).level) == (-12.0, -18.0)
    assert mixer.send("input", 0, 0) == (-6.0, 0)
    assert mixer.send("input", 2, 0) == (-9.0, 10)
    assert mixer.send("input", 0, 3) == (-3.0, 0)
    assert (mixer.main_out().name, mixer.reverb.kind) == ("Analog 1/2", "Medium Room")
    assert ready.board.example is False
    # A first desk is nothing to remark on.
    assert (ready.board.message, ready.board.said) == ("", 0)
    assert ready.line.written == []
    ready.session.flush()
    ready.session.leave()
    assert ready.line.written == []


def test_an_interface_that_stays_silent_gets_its_desk_after_a_while(scene):
    scene.line.events.append(Event("connected", NAME))
    scene.session.tick()
    scene.line.say({"/output/1/volume": (-30.0,)})
    scene.pass_time(4.9)
    assert scene.session.state == "reading"
    scene.pass_time(0.2)
    assert scene.session.state == "ready"
    assert scene.board.mixer.channel("output", 0).level == -30.0
    assert (scene.board.interface, scene.board.presence) == (
        "Fireface UCX II", "ready")


def test_what_a_hand_changes_is_written_and_nothing_else(ready):
    board, session, line = ready.board, ready.session, ready.line
    # An output is a pair here: its volume goes to both of its channels.
    board.move_fader("output", 0, fader_position(-20.0))
    session.flush()
    assert line.written == [("/output/1/volume", "f", (-20.0,)),
                            ("/output/2/volume", "f", (-20.0,))]
    session.flush()
    assert len(line.written) == 2
    board.press("input", 0, "mute")
    board.step_knob("input", 0, "gain", 2, False)
    session.flush()
    assert line.written[2:] == [("/input/1/mute", "i", (1,)), ("/input/1/gain", "f", (32.0,))]
    # Which output the strips show their sends for is no value of the interface.
    board.mix_for(3)
    session.flush()
    assert len(line.written) == 4
    # A pair has one cell in the mix.
    board.move_fader("input", 0, fader_position(0.0))
    session.flush()
    assert line.written[4:] == [("/mix/7/input/1", "fi", (0.0, 0))]
    board.undo()
    session.flush()
    assert line.written[5:] == [("/mix/7/input/1", "fi", (-3.0, 0))]


def test_a_solo_goes_out_as_silence_on_every_other_channel_and_ends_with_the_app(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 0, "solo")
    session.flush()
    assert line.written == [("/mix/1/input/3", "fi", (-65.0, 10))]
    ready.settle()
    session.leave()
    assert line.written == [("/mix/1/input/3", "fi", (-9.0, 10))]


def test_a_report_of_a_value_that_is_settling_is_passed_over(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.move_fader("output", 0, fader_position(-20.0))
    session.flush()
    # A report from before the write is on its way while the write waits.
    line.say({"/output/1/volume": (-12.0,)})
    ready.pass_time(3.0)
    assert board.mixer.channel("output", 0).level == -20.0
    line.went()
    session.tick()
    # The same holds for a while after it went out, for both channels.
    line.say({"/output/2/volume": (-12.0,)})
    ready.pass_time(0.49)
    assert board.mixer.channel("output", 0).level == -20.0
    assert board.history.undo_label == "Analog 1/2 volume"
    # Later the same report is the interface's word.
    ready.pass_time(0.02)
    line.say({"/output/2/volume": (-12.0,)})
    session.tick()
    assert board.mixer.channel("output", 0).level == -12.0


def test_of_a_control_that_still_moves_only_the_last_value_settles(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.step_knob("input", 0, "gain", 2, False)
    session.flush()
    board.step_knob("input", 0, "gain", 2, False)
    session.flush()
    assert line.written == [("/input/1/gain", "f", (32.0,)), ("/input/1/gain", "f", (34.0,))]
    # The first went out, the second still waits: a report long after
    # the first is no word on the second.
    line.events.append(Event("wrote", "/input/1/gain", (32.0,)))
    session.tick()
    ready.pass_time(2.0)
    line.say({"/input/1/gain": (32.0,)})
    session.tick()
    assert board.mixer.channel("input", 0).gain == 34
    line.events.append(Event("wrote", "/input/1/gain", (34.0,)))
    session.tick()
    ready.pass_time(0.6)
    line.say({"/input/1/gain": (20.0,)})
    session.tick()
    assert board.mixer.channel("input", 0).gain == 20


def test_news_from_the_interface_is_taken_in_ends_the_history_and_is_not_written_back(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 1, "mute")
    session.flush()
    ready.settle()
    assert board.history.undo_label == "Mic 2 mute"
    said = board.said
    line.say({"/output/1/volume": (-30.0,), "/input/5/gain": (12.5,),
              "/reverb/type": (5, "Attack")})
    assert session.tick() is True
    mixer = board.mixer
    assert (mixer.channel("output", 0).level, mixer.channel("input", 4).gain) == (-30.0, 13)
    assert mixer.reverb.kind == "Attack"
    assert (board.history.undo_label, board.history.redo_label) == ("", "")
    assert board.message == "Changed at the interface: the steps before it cannot be taken back"
    assert board.said == said + 1
    session.flush()
    assert line.written == []
    # With no step to lose there is nothing to say.
    line.say({"/output/1/volume": (-31.0,)})
    session.tick()
    assert board.said == said + 1


def test_a_report_that_says_what_the_app_knows_is_no_news(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 1, "mute")
    session.flush()
    ready.settle()
    line.say({"/input/2/mute": (1,), "/output/1/volume": (-12.0,), "/output/2/volume": (-12.0,),
              "/mix/1/input/3": (-9.04, 11), "/reverb/type": (1, "Medium Room"),
              "/mix/1/input/2": (-INFINITY, 0), "/input/1/gain": (30.0,),
              "/hardware/dspload": (12,), "/input/1/level": (0.0,)})
    session.tick()
    assert board.history.undo_label == "Mic 2 mute"
    assert board.mixer.send("input", 2, 0) == (-9.0, 10)
    assert line.written == []
    # A tenth of a dB or two steps of the pan are another value.
    line.say({"/mix/1/input/3": (-9.1, 10)})
    session.tick()
    assert board.mixer.send("input", 2, 0) == (-9.1, 10)
    line.say({"/mix/1/input/3": (-9.1, 12)})
    session.tick()
    assert board.mixer.send("input", 2, 0) == (-9.1, 12)


def test_a_value_that_goes_and_comes_back_is_news_both_times(ready):
    board, session, line = ready.board, ready.session, ready.line
    for level in (-30.0, -12.0, -30.0):
        line.say({"/output/1/volume": (level,)})
        session.tick()
        assert board.mixer.channel("output", 0).level == level
    assert line.written == []


def test_a_report_that_says_again_what_its_path_said_is_no_news(ready):
    board, session, line = ready.board, ready.session, ready.line
    # The app shows a gain in whole dB; the interface holds 12.4.
    line.say({"/input/5/gain": (12.4,)})
    session.tick()
    assert board.mixer.channel("input", 4).gain == 12
    board.press("input", 1, "mute")
    session.flush()
    ready.settle()
    # The interface is read again and says the same; and a value that
    # reads the same in whole dB is no news either.
    line.say({"/input/5/gain": (12.4,)})
    session.tick()
    line.say({"/input/5/gain": (12.3,)})
    session.tick()
    assert board.history.undo_label == "Mic 2 mute"
    assert line.written == []
    line.say({"/input/5/gain": (12.6,)})
    session.tick()
    assert (board.mixer.channel("input", 4).gain, board.history.undo_label) == (13, "")
    assert line.written == []


def test_a_pair_whose_channels_differ_on_the_interface_is_left_as_it_is(scene):
    said = dump()
    said.update({"/input/5/gain": (10.0,), "/input/6/gain": (20.0,)})
    scene.connect(said)
    board, session, line = scene.board, scene.session, scene.line
    assert board.mixer.channel("input", 4).gain == 10
    board.press("input", 1, "mute")
    session.flush()
    scene.settle()
    # Read again, the interface says the same of both channels: the strip
    # stays with its first channel, and nothing is written to even them out.
    line.say({"/input/5/gain": (10.0,), "/input/6/gain": (20.0,)})
    session.tick()
    line.say({"/input/6/gain": (20.0,), "/input/5/gain": (10.0,)})
    session.tick()
    assert board.mixer.channel("input", 4).gain == 10
    assert (board.history.undo_label, line.written) == ("Mic 2 mute", [])
    # A hand on the gain moves both channels by the same amount: the
    # interface keeps a gain for each, and neither is brought to the other.
    board.step_knob("input", 4, "gain", 1, False)
    session.flush()
    assert line.written == [("/input/5/gain", "f", (11.0,)), ("/input/6/gain", "f", (21.0,))]


def test_a_change_another_program_makes_is_told_by_the_partner_channel(ready):
    # Measured on the interface: a write to one channel of a pair is
    # reported for the other one, and for that one alone.
    board, session, line = ready.board, ready.session, ready.line
    line.say({"/output/2/volume": (-30.0,)})
    session.tick()
    assert board.mixer.channel("output", 0).level == -30.0
    assert line.written == []
    # The app takes both channels to hold it; the hand's next value goes to both.
    board.move_fader("output", 0, fader_position(-20.0))
    session.flush()
    assert line.written == [("/output/1/volume", "f", (-20.0,)),
                            ("/output/2/volume", "f", (-20.0,))]


def test_what_the_app_does_itself_is_not_taken_for_the_mix_as_it_is_kept(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.assign_room("speakerbout", 2)
    board.press_room("speakerb")
    session.flush()
    assert ("/mix/1/input/1", "fi", (-65.0, 0)) in line.written
    assert ("/mix/5/input/1", "fi", (-6.0, 0)) in line.written
    ready.settle()
    # The interface is read anew and says what the app made of the mix.
    line.say({"/mix/1/input/1": (-INFINITY, 0), "/mix/1/input/3": (-INFINITY, 10),
              "/mix/5/input/1": (-6.0, 0), "/mix/5/input/3": (-9.0, 10)})
    session.tick()
    mixer = board.mixer
    assert (mixer.send("input", 0, 0), mixer.send("input", 2, 0)) == ((-6.0, 0), (-9.0, 10))
    assert mixer.send("input", 0, 2) == (SILENT, 0)
    assert line.written == []
    # Another program sets a send of the main mix: it is the kept mix's
    # now, and the silence the app keeps there is written again.
    line.say({"/mix/1/input/1": (-20.0, 0)})
    session.tick()
    assert mixer.send("input", 0, 0) == (-20.0, 0)
    assert line.written == [("/mix/1/input/1", "fi", (-65.0, 0)),
                            ("/mix/5/input/1", "fi", (-20.0, 0))]


def test_a_desk_operation_is_said_in_the_bar_and_the_writes_are_left_to_the_line(ready):
    board, session, line = ready.board, ready.session, ready.line
    line.events.append(Event("busy"))
    assert session.tick() is True
    assert (board.interface, board.presence) == (
        "Fireface UCX II: a desk operation is setting it, changes wait", "waiting")
    board.press("input", 1, "mute")
    session.flush()
    assert line.written == [("/input/2/mute", "i", (1,))]
    # What the operation sets arrives while the write still waits: the
    # hand's value is not given up for it.
    line.say({"/input/2/mute": (0,), "/output/1/volume": (-40.0,)})
    session.tick()
    assert board.mixer.channel("input", 1).mute is True
    assert board.mixer.channel("output", 0).level == -40.0
    line.events.append(Event("free"))
    session.tick()
    assert (board.interface, board.presence) == (
        "Fireface UCX II \u00b7 48 kHz", "ready")


def test_a_tick_asks_for_a_new_picture_only_when_the_board_shows_something_else(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 1, "mute")
    session.flush()
    # A real interface says its dynamics meters some hundred times a second;
    # the board shows them nowhere. Nor does it show that a value went out,
    # or an echo of it.
    line.went()
    line.say({"/input/1/dynamics/meter": (112,), "/input/2/autolevel/meter": (0,),
              "/input/2/mute": (1,)})
    assert session.tick() is False
    line.say({"/clock/samplerate": (44100,)})
    assert session.tick() is True
    assert board.interface == "Fireface UCX II \u00b7 44.1 kHz"
    line.events.append(Event("refused", "/input/2/mute", ("code 2",)))
    assert session.tick() is True


def test_a_pair_keeps_its_two_gains_apart_when_a_hand_turns_the_knob(scene):
    # A UCX II was read with 45 dB and 0 dB in one linked pair: a turn of
    # the strip's knob must not bring the second channel up to the first.
    said = dump()
    said.update({"/input/5/gain": (20.0,), "/input/6/gain": (3.0,)})
    scene.connect(said)
    board, session, line = scene.board, scene.session, scene.line
    assert line.written == []
    board.step_knob("input", 4, "gain", 2, False)
    session.flush()
    assert line.written == [("/input/5/gain", "f", (22.0,)), ("/input/6/gain", "f", (5.0,))]
    scene.settle()
    board.undo()
    session.flush()
    assert line.written == [("/input/5/gain", "f", (20.0,)), ("/input/6/gain", "f", (3.0,))]
    scene.settle()
    # The second channel's own word moves the second alone.
    line.say({"/input/6/gain": (9.0,)})
    session.tick()
    board.step_knob("input", 4, "gain", -1, False)
    session.flush()
    assert line.written == [("/input/5/gain", "f", (19.0,)), ("/input/6/gain", "f", (8.0,))]


def test_a_value_the_interface_did_not_take_is_said(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.step_knob("input", 0, "gain", 2, False)
    session.flush()
    assert line.written == [("/input/1/gain", "f", (32.0,))]
    line.events.append(Event("refused", "/input/1/gain", ("code 2",)))
    session.tick()
    assert board.message == "The interface did not take /input/1/gain"
    # It is not asked again, and it is not settling: the interface's next
    # word on it counts.
    session.flush()
    assert len(line.written) == 1
    line.say({"/input/1/gain": (20.0,)})
    session.tick()
    assert board.mixer.channel("input", 0).gain == 20


def test_the_interface_is_read_again_when_asked_and_only_when_it_can_be(scene):
    board, session, line = scene.board, scene.session, scene.line
    session.read_again()
    assert (line.reads, board.message) == (0, "No interface to read")
    line.events.append(Event("connected", NAME))
    session.tick()
    session.read_again()
    assert (line.reads, board.message) == (0, "The interface is being read")
    line.say(dump())
    session.tick()
    scene.pass_time(0.3)
    line.events.append(Event("busy"))
    session.tick()
    session.read_again()
    assert (line.reads, board.message) == (
        0, "The interface is read when the desk operation is over")
    line.events.append(Event("free"))
    session.tick()
    session.read_again()
    assert (line.reads, board.message) == (1, "Reading the interface again")


def test_a_read_shows_what_the_interface_holds_where_it_did_not_take_a_value(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.step_fader("output", 0, -4)
    session.flush()
    assert line.written == [("/output/1/volume", "f", (-14.0,)),
                            ("/output/2/volume", "f", (-14.0,))]
    ready.settle()
    # The interface kept its level and said nothing. Read again, it says
    # so: the strip shows it, and the app does not write its own once more.
    session.read_again()
    line.say(dump())
    assert session.tick() is True
    assert board.mixer.channel("output", 0).level == -12.0
    assert line.written == []


def test_until_the_interface_is_read_the_window_says_so_and_then_what_it_replaced(scene):
    board, session, line = scene.board, scene.session, scene.line

    def notice():
        return panels.status_view(board)["notice"]

    assert notice() == "Not read yet"
    # A hand sets something on the desk the app assumes: it goes nowhere.
    board.step_fader("output", 0, 4)
    session.flush()
    line.events.append(Event("connected", NAME))
    session.tick()
    assert notice() == "Not read yet"
    line.say(dump())
    session.tick()
    scene.pass_time(0.3)
    assert (notice(), board.message) == (
        "", "The interface was read: its state took the place of what was set before")
    assert board.mixer.channel("output", 0).level == -12.0
    assert (board.history.undo_label, line.written) == ("", [])
    # The window keeps the interface's desk when the line is lost.
    line.events.append(Event("absent", "gone"))
    session.tick()
    assert notice() == ""


def test_a_first_read_that_replaces_nothing_says_nothing(scene):
    scene.connect()
    assert (panels.status_view(scene.board)["notice"], scene.board.message) == ("", "")

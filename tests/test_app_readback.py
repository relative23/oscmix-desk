"""What this app wrote and the interface has not said since: when the
session asks for a read of it, and what it does about a value the interface
never says. The line is a double and time is a number."""

import pytest
from app_session import NAME, Scene

from oscmix_desk_app.deskeditor import EXPORT
from oscmix_desk_app.link import Event


@pytest.fixture
def ready():
    scene = Scene()
    scene.connect()
    return scene


def _turn(scene, gain):
    """A hand turns the gain of input 3, and the value goes out."""
    scene.board.mixer.channel("input", 2).gain = gain
    scene.session.flush()
    scene.line.went()
    scene.line.written.clear()
    scene.session.tick()


def test_with_the_desk_window_open_a_written_value_is_read_back_once(ready):
    board, line = ready.board, ready.line
    board.windows.append("desk")
    _turn(ready, 20)
    assert (board.unheard, line.reads) == (True, 0)
    ready.pass_time(0.3)
    _turn(ready, 21)
    # The hand still moves: its last value settles first.
    ready.pass_time(0.4)
    assert line.reads == 0
    ready.pass_time(0.2)
    assert (board.unheard, line.reads) == (True, 1)
    ready.pass_time(3.0)
    assert (board.unheard, line.reads) == (True, 1)
    line.say({"/input/3/gain": (21.0,)})
    ready.pass_time(0.0)
    assert (board.unheard, board.desk_said()["/input/3/gain"]) == (False, (21.0,))
    ready.pass_time(60.0)
    assert line.reads == 1


def test_the_last_of_several_values_settles_first(ready):
    ready.board.windows.append("desk")
    _turn(ready, 20)
    ready.pass_time(0.4)
    ready.board.mixer.channel("input", 1).mute = True
    ready.session.flush()
    ready.line.went()
    ready.pass_time(0.0)
    ready.pass_time(0.3)
    assert ready.line.reads == 0
    ready.pass_time(0.3)
    assert ready.line.reads == 1


def test_a_report_from_before_the_write_is_no_answer(ready):
    ready.board.windows.append("desk")
    _turn(ready, 20)
    ready.line.say({"/input/3/gain": (0.0,)})
    ready.pass_time(0.4)
    assert ready.board.unheard is True
    ready.pass_time(0.2)
    assert ready.line.reads == 1


def test_with_no_look_at_the_desk_the_interface_is_left_alone_until_one_opens(ready):
    _turn(ready, 20)
    ready.pass_time(60.0)
    assert (ready.board.unheard, ready.line.reads) == (True, 0)
    ready.board.windows.append("deskfiles")
    ready.pass_time(0.0)
    assert ready.line.reads == 1


def test_a_value_written_while_the_read_runs_is_read_too(ready):
    ready.board.windows.append("desk")
    _turn(ready, 20)
    ready.pass_time(0.5)
    ready.pass_time(1.0)
    _turn(ready, 22)
    ready.line.say({"/input/3/gain": (20.0,)})
    ready.pass_time(0.2)
    assert (ready.board.unheard, ready.line.reads) == (True, 1)
    ready.pass_time(0.4)
    assert ready.line.reads == 2


def test_a_desk_operation_goes_first(ready):
    ready.board.windows.append("desk")
    _turn(ready, 20)
    ready.line.events.append(Event("busy"))
    ready.pass_time(5.0)
    assert ready.line.reads == 0
    ready.line.events.append(Event("free"))
    ready.pass_time(0.0)
    assert ready.line.reads == 1


def test_a_value_the_interface_does_not_say_is_given_up(ready):
    ready.board.windows.append("desk")
    _turn(ready, 20)
    ready.pass_time(0.5)
    ready.pass_time(19.9)
    assert ready.board.unheard is True
    ready.pass_time(0.1)
    assert (ready.board.unheard, ready.line.reads) == (False, 1)


def test_a_playback_channel_is_never_waited_for(ready):
    ready.board.windows.append("desk")
    ready.board.mixer.channel("playback", 1).mute = True
    ready.session.flush()
    assert {path for path, _tags, _args in ready.line.written} == {
        "/playback/3/mute", "/playback/4/mute"}
    ready.line.went()
    ready.pass_time(0.0)
    ready.pass_time(1.0)
    assert (ready.board.unheard, ready.line.reads) == (False, 0)


def test_a_line_that_stands_again_waits_for_nothing_of_the_one_before(ready):
    _turn(ready, 20)
    ready.line.events.append(Event("connected", NAME))
    ready.pass_time(0.0)
    assert ready.board.unheard is False


def test_the_text_of_the_interface_is_made_again_once_it_was_read_back(ready):
    board = ready.board
    _turn(ready, 20)
    exports = []

    class Desks(type(board.desks)):
        def export(self, heard, _written, /):
            exports.append(heard.said.get("/input/3/gain"))
            return "the text", ""
    board.desks = Desks()
    board.unread = False
    board.open_files(EXPORT)
    assert (exports, board.export_done.tone) == ([None], "wait")
    assert board.export_done.words.endswith(
        "; what this app has just set is being read back, and it is made again then")
    board.watch_desk(5.0)
    assert exports == [None]
    ready.pass_time(1.0)
    ready.line.say({"/input/3/gain": (20.0,)})
    ready.pass_time(0.0)
    assert board.watch_desk(10.0) is True
    assert (exports, board.export_done.tone) == ([None, (20.0,)], "ok")
    board.watch_desk(15.0)
    assert len(exports) == 2

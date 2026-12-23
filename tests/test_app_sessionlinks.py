"""The session and a link a hand asks for: the link goes out after the
values that wait, the interface is read anew, and the desk is built from
what it says then. The line is a double and time is a number. No window
and no socket is involved.
"""

import pytest
from app_session import Scene, dump

from oscmix_desk_app import pairs
from oscmix_desk_app.link import Event
from oscmix_desk_app.values import fader_position

INFINITY = float("inf")
PARTED = {"/input/5/stereo": (0,), "/input/6/stereo": (0,)}
SNAPSHOTS = "; the snapshots were of the desk before"


@pytest.fixture
def ready():
    scene = Scene()
    scene.connect()
    return scene


def names(board, row="input"):
    return [strip.name for strip in board.mixer.row(row)]


def asked(scene, row="input", index=4):
    """A hand presses a strip's Stereo key, and the link goes out."""
    scene.board.press(row, index, "link")
    scene.session.flush()
    scene.line.went()
    scene.session.tick()
    scene.line.written.clear()


def said(scene, reports):
    """The interface says its state, and then nothing for a while."""
    scene.line.say(reports)
    scene.session.tick()
    scene.pass_time(0.4)


def test_a_link_goes_out_after_the_values_that_wait_and_the_interface_is_read_anew(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 0, "mute")
    board.press("input", 4, "link")
    assert board.message == "Parting Analog 5/6"
    session.flush()
    assert line.written == [("/input/1/mute", "i", (1,)), ("/input/5/stereo", "i", (0,))]
    # The steps before a link end with it; the desk waits for the interface.
    assert (board.relink, board.history.undo_label) == (None, "")
    session.tick()
    assert (line.reads, session.state, len(names(board))) == (0, "ready", 12)
    line.went()
    assert session.tick() is True
    assert (line.reads, session.state, board.presence) == (1, "reading", "waiting")
    assert board.interface == "Fireface UCX II: reading its state"
    assert len(names(board)) == 12
    line.written.clear()
    said(ready, {**dump(), **PARTED, "/input/1/mute": (1,),
                 "/mix/1/input/5": (-12.0, -100), "/mix/1/input/6": (-12.0, 100)})
    assert names(board)[3:7] == ["Inst 4", "Analog 5", "Analog 6", "Analog 7/8"]
    assert board.message == "Analog 5/6 is two channels now"
    assert (session.state, board.presence, line.reads) == ("ready", "ready", 1)
    assert board.mixer.send("input", 4, 0) == (-12.0, -100)
    assert board.mixer.send("input", 5, 0) == (-12.0, 100)
    assert board.mixer.channel("input", 0).mute is True
    # The desk is the interface's: nothing is written to it.
    assert line.written == []
    session.flush()
    assert line.written == []


def test_a_name_by_itself_does_not_go_over_to_the_channels_of_a_parted_pair(ready):
    board = ready.board
    for name in ("Keys", "Analog 5/6"):
        board.rename("input", 4, name)
        ready.session.flush()
        ready.settle()
    asked(ready)
    said(ready, {**dump(), **PARTED})
    assert names(board)[4:6] == ["Analog 5", "Analog 6"]
    # The interface holds the pair's name for the first of them.
    assert ready.line.written == [("/input/5/name", "s", ("Analog 5",))]


def test_nothing_else_is_written_while_a_link_is_on_its_way(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 4, "link")
    session.flush()
    board.press("input", 0, "mute")
    board.press("input", 5, "link")
    session.flush()
    assert line.written == [("/input/5/stereo", "i", (0,))]
    assert board.relink is None
    # Another value that was refused changes nothing of that.
    line.events.append(Event("refused", "/output/1/volume", (-12.0,)))
    session.tick()
    session.flush()
    assert len(line.written) == 1
    # A link the backend refuses is on its way no longer: what waits goes out.
    line.events.append(Event("refused", "/input/5/stereo", (0,)))
    session.tick()
    assert board.message == "The interface did not take /input/5/stereo"
    session.flush()
    assert line.written[1:] == [("/input/1/mute", "i", (1,))]
    assert (session.state, line.reads) == ("ready", 0)


def test_two_channels_are_linked_the_same_way(ready):
    board, line = ready.board, ready.line
    board.press("input", 3, "link")
    assert board.message == "Linking Inst 3 and Inst 4"
    ready.session.flush()
    assert line.written == [("/input/3/stereo", "i", (1,))]
    line.went()
    ready.session.tick()
    said(ready, {**dump(), "/input/3/stereo": (1,), "/input/4/stereo": (1,),
                 "/mix/1/input/3": (-9.0, 0)})
    assert names(board)[:4] == ["Mic 1", "Mic 2", "Inst 3/4", "Analog 5/6"]
    assert board.message == "Inst 3 and Inst 4 are one pair now"
    assert board.mixer.send("input", 2, 0) == (-9.0, 0)


def test_of_a_send_the_interface_does_not_say_again_nothing_is_assumed(ready):
    board = ready.board
    assert board.mixer.send("input", 2, 0) == (-9.0, 10)
    asked(ready, index=3)
    answer = {**dump(), "/input/3/stereo": (1,), "/input/4/stereo": (1,)}
    del answer["/mix/1/input/3"]
    said(ready, answer)
    # What the third input sent alone is not what the pair sends.
    assert names(board)[2] == "Inst 3/4"
    assert board.mixer.send("input", 2, 0) == (-INFINITY, 0)
    assert ready.line.written == []


def test_the_interface_is_not_read_before_it_has_said_every_link_again(ready):
    board, session = ready.board, ready.session
    asked(ready)
    # What it said of its links before the change does not count.
    said(ready, {"/mix/1/input/5": (-12.0, -100), **PARTED})
    assert (session.state, len(names(board))) == ("reading", 12)
    ready.pass_time(2.0)
    assert session.state == "reading"
    said(ready, {**dump(), **PARTED})
    assert (session.state, len(names(board))) == ("ready", 13)


def test_a_link_the_interface_does_not_take_leaves_the_desk_and_is_said(ready):
    board, session, line = ready.board, ready.session, ready.line
    old = board.mixer
    asked(ready, index=2)
    # What it says of the two channels' sends meanwhile is taken.
    said(ready, {**dump(), "/mix/1/input/3": (-12.0, 10)})
    assert (session.state, board.mixer is old) == ("ready", True)
    assert board.message == "The interface did not take the link"
    assert board.mixer.send("input", 2, 0) == (-12.0, 10)
    # An interface that says nothing at all is waited for no longer than
    # any read; what was known of its links stands.
    asked(ready, index=2)
    ready.pass_time(4.9)
    assert session.state == "reading"
    ready.pass_time(0.2)
    assert (session.state, board.mixer is old) == ("ready", True)
    assert board.message == "The interface did not take the link"
    assert line.written == []
    # What was known of the two channels' sends is known still: a desk
    # that another program gives its shape later has them.
    line.say({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    session.tick()
    assert [strip.name for strip in board.mixer.row("input")][:2] == ["Mic 1/2", "Inst 3"]
    assert board.mixer.send("input", 1, 0) == (-12.0, 10)


def test_what_the_app_wrote_of_the_two_channels_sends_is_the_interfaces_to_say(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.move_fader("input", 4, fader_position(-20.0))
    board.move_fader("input", 5, fader_position(-30.0))
    session.flush()
    assert line.written == [("/mix/1/input/5", "fi", (-20.0, 0)),
                            ("/mix/1/input/7", "fi", (-30.0, 0))]
    ready.settle()
    asked(ready)
    # A pair's cell reads another way once its channels stand alone.
    said(ready, {**dump(), **PARTED, "/mix/1/input/5": (-20.0, -100),
                 "/mix/1/input/6": (-20.0, 100)})
    mixer = board.mixer
    assert mixer.send("input", 4, 0) == (-20.0, -100)
    assert mixer.send("input", 5, 0) == (-20.0, 100)
    # What the app wrote elsewhere is still the app's to hand on: the
    # interface said nothing of it.
    assert (mixer.channel("input", 6).name, mixer.send("input", 6, 0)) == (
        "Analog 7/8", (-30.0, 0))
    assert line.written == []


def test_the_kept_mix_of_a_resting_pair_of_speakers_goes_with_the_channels(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.assign_room("speakerbout", 2)
    board.mix_for(2)
    board.move_fader("input", 4, fader_position(-10.0))
    session.flush()
    # The second pair rests: the send is kept, and the interface holds the
    # silence that stands in its place already.
    assert line.written == []
    assert board.mixer.send("input", 4, 2) == (-10.0, 0)
    ready.settle()
    asked(ready)
    said(ready, {**dump(), **PARTED, "/mix/5/input/5": (-65.0, 0), "/mix/5/input/6": (-65.0, 0)})
    mixer = board.mixer
    assert (mixer.room.speakerbout, mixer.submix) == (2, 2)
    assert mixer.send("input", 4, 2) == (-10.0, -100)
    assert mixer.send("input", 5, 2) == (-10.0, 100)
    # The pair still rests: only where the kept sends point goes out.
    assert line.written == [("/mix/5/input/5", "fi", (-65.0, -100)),
                            ("/mix/5/input/6", "fi", (-65.0, 100))]


def test_what_a_hand_sets_while_the_interface_is_read_is_not_kept_and_said(ready):
    board, line = ready.board, ready.line
    asked(ready)
    board.press("input", 0, "mute")
    ready.session.flush()
    assert line.written == []
    said(ready, {**dump(), **PARTED})
    assert board.message == "Analog 5/6 is two channels now: what was set meanwhile is not kept"
    assert board.mixer.channel("input", 0).mute is False
    assert (line.written, board.history.undo_label) == ([], "")


def test_the_snapshots_end_with_the_desk_and_the_rest_goes_with_its_channels(ready):
    board = ready.board
    board.snapshots[0] = board.mixer.state()
    board.groups.members["mute"][0] = {("input", 5), ("input", 11)}
    board.hidden = {("input", 6)}
    board.toggle_panel("input", 4, "settings")
    asked(ready)
    said(ready, {**dump(), **PARTED})
    assert board.message == "Analog 5/6 is two channels now" + SNAPSHOTS
    assert board.snapshots == [None] * 8
    assert board.groups.members["mute"][0] == {("input", 6), ("input", 12)}
    assert (board.hidden, board.open) == ({("input", 7)}, {("input", 4): {"settings"}})


def test_channels_another_program_links_keep_what_stood_on_their_strips(ready):
    board, line = ready.board, ready.line
    board.snapshots[2] = board.mixer.state()
    board.groups.members["fader"][0] = {("input", 2), ("output", 1)}
    line.say({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    ready.session.tick()
    assert board.message == ("The interface links its channels in another way: "
                             "the desk was read anew" + SNAPSHOTS)
    assert board.groups.members["fader"][0] == {("input", 1), ("output", 1)}
    assert (line.reads, board.snapshots) == (0, [None] * 8)


def test_no_link_is_asked_of_an_interface_that_is_read_or_held(ready):
    board, session, line = ready.board, ready.session, ready.line
    again = pairs.Change("input", 5, True, "", "")
    asked(ready)
    board.press("input", 5, "link")
    assert (board.message, board.relink) == (
        "No interface that is ready to link channels on", None)
    # A link goes out now or never: it does not wait for the read to end.
    board.relink = again
    session.flush()
    assert (line.written, board.relink) == ([], None)
    said(ready, {**dump(), **PARTED})
    # Nor for a desk operation, which owns the interface.
    line.events.append(Event("busy"))
    session.tick()
    board.press("input", 5, "link")
    assert (board.message, board.relink) == (
        "No interface that is ready to link channels on", None)
    board.relink = again
    session.flush()
    line.events.append(Event("free"))
    session.tick()
    session.flush()
    assert (line.written, board.relink, session.state) == ([], None, "ready")


def test_a_line_that_is_lost_takes_the_asked_link_with_it(ready):
    board, session, line = ready.board, ready.session, ready.line
    board.press("input", 4, "link")
    session.flush()
    line.written.clear()
    line.events.append(Event("absent", "the connection to the backend was lost"))
    session.tick()
    ready.connect()
    # The read at the new line is a read like any other.
    assert (len(names(board)), line.reads) == (12, 0)
    assert board.message != "The interface did not take the link"
    line.events.append(Event("wrote", "/input/5/stereo", (0,)))
    session.tick()
    assert (line.reads, session.state) == (0, "ready")

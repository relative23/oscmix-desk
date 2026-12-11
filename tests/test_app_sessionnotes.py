"""What an app that is killed leaves on the interface, and how the next
one puts it back: the session with its note on disk, before a line that
records. No window is involved.
"""

import errno

import pytest
from app_session import NAME, Line, Scene, dump
from support import short_directory

from oscmix_desk_app.link import Event
from oscmix_desk_app.standins import Notes, Standin

SILENCE = float("-inf")
PUT_BACK = ("The app last ended while a solo or a control room key was on: "
            "the mix kept under it was put back")
#: What a solo of Mic 2 puts in the mix's place on the desk of ``dump``.
SOLO = {"/mix/1/input/1": Standin("fi", (-6.0, 0), (-65.0, 0)),
        "/mix/1/input/3": Standin("fi", (-9.0, 10), (-65.0, 10)),
        "/mix/7/input/1": Standin("fi", (-3.0, 0), (-65.0, 0))}


@pytest.fixture
def folder():
    return short_directory()


def soloed(folder):
    """An app before an interface, with Mic 2 soloed and the silence of
    the others on the interface."""
    scene = Scene(Notes(folder))
    scene.connect()
    scene.board.press("input", 1, "solo")
    scene.session.flush()
    scene.settle()
    return scene


def killed(scene):
    """The app is gone without a word: the system closes what it held."""
    for lock in scene.session._notes._locks.values():
        lock.close()


def left(*more):
    """What the interface says after a solo of Mic 2 was left on it;
    ``more`` says other values in their place."""
    said = dump()
    said.update({"/mix/1/input/1": (SILENCE, 0), "/mix/1/input/3": (SILENCE, 10),
                 "/mix/7/input/1": (SILENCE, 0)})
    said.update(more)
    return said


def test_what_a_solo_stands_in_place_of_is_noted_before_it_goes_out(folder):
    scene, notes = Scene(Notes(folder)), Notes(folder)
    board, session, line = scene.board, scene.session, scene.line
    scene.connect()
    assert notes.load(NAME) == {}
    seen = []
    line.write = lambda path, tags, args: seen.append((path, sorted(notes.load(NAME))))
    board.press("input", 1, "solo")
    session.flush()
    # At each request to write, the note of all three was on disk already.
    assert seen == [(path, sorted(SOLO)) for path in SOLO]
    assert notes.load(NAME) == SOLO


def test_the_note_goes_when_the_kept_values_are_back_on_the_interface(folder):
    scene, notes = soloed(folder), Notes(folder)
    board, session, line = scene.board, scene.session, scene.line
    # The kept level of a silenced channel is set anew: the note follows.
    board.mixer.set_send("input", 0, 0, level=-20.0)
    session.flush()
    assert line.written == []
    assert notes.load(NAME)["/mix/1/input/1"] == Standin("fi", (-20.0, 0), (-65.0, 0))
    board.press("input", 1, "solo")
    session.flush()
    assert [path for path, _tags, _args in line.written] == list(SOLO)
    # Asked for is not written: until the values went out the note stays.
    session.tick()
    assert sorted(notes.load(NAME)) == sorted(SOLO)
    line.went()
    session.tick()
    assert notes.load(NAME) == {}


def test_leaving_takes_the_note_away_only_for_what_still_went_out(folder):
    scene, notes = soloed(folder), Notes(folder)
    scene.session.leave()
    scene.session.ended()
    assert notes.load(NAME) == SOLO
    # The line's last word: two of the three went out.
    scene.line.events += [Event("wrote", path, SOLO[path].kept)
                          for path in ("/mix/1/input/1", "/mix/7/input/1")]
    scene.session.ended()
    assert notes.load(NAME) == {"/mix/1/input/3": SOLO["/mix/1/input/3"]}


def test_the_next_app_puts_back_what_a_killed_one_left_silent(folder):
    killed(soloed(folder))
    assert Notes(folder).load(NAME) == SOLO
    scene = Scene(Notes(folder))
    scene.connect(left())
    board, line = scene.board, scene.line
    assert line.written == [("/mix/1/input/1", "fi", (-6.0, 0)),
                            ("/mix/1/input/3", "fi", (-9.0, 10)),
                            ("/mix/7/input/1", "fi", (-3.0, 0))]
    assert board.message == PUT_BACK
    assert board.mixer.send("input", 0, 0) == (-6.0, 0)
    assert board.mixer.send("input", 2, 0) == (-9.0, 10)
    # Nothing of it is a step a hand could take back, and nobody is soloed.
    assert (board.history.undo_label, board.solo_count()) == ("", 0)
    # Until the values are back the note stays, for a start after this one.
    assert Notes(folder).load(NAME) == SOLO
    scene.settle()
    assert Notes(folder).load(NAME) == {}


def test_a_value_somebody_set_since_stays_as_it_is(folder):
    killed(soloed(folder))
    scene = Scene(Notes(folder))
    scene.connect(left(("/mix/1/input/1", (-20.0, 0))))
    assert scene.line.written == [("/mix/1/input/3", "fi", (-9.0, 10)),
                                  ("/mix/7/input/1", "fi", (-3.0, 0))]
    assert scene.board.mixer.send("input", 0, 0) == (-20.0, 0)
    assert sorted(Notes(folder).load(NAME)) == ["/mix/1/input/3", "/mix/7/input/1"]


def test_what_the_interface_never_says_goes_back_while_what_it_says_still_stands(folder):
    first = Scene(Notes(folder))
    first.connect()
    first.board.mixer.set_send("playback", 0, 0, level=-10.0)
    first.session.flush()
    first.settle()
    first.board.press("input", 1, "solo")
    first.session.flush()
    first.settle()
    killed(first)
    assert Notes(folder).load(NAME)["/mix/1/playback/1"] == Standin(
        "fi", (-10.0, 0), (-65.0, 0))
    scene = Scene(Notes(folder))
    scene.connect(left())
    assert ("/mix/1/playback/1", "fi", (-10.0, 0)) in scene.line.written
    assert len(scene.line.written) == 4
    assert scene.board.mixer.send("playback", 0, 0) == (-10.0, 0)


def test_an_interface_that_was_set_anew_everywhere_it_can_be_asked_gets_nothing_back(folder):
    first = Scene(Notes(folder))
    first.connect()
    first.board.mixer.set_send("playback", 0, 0, level=-10.0)
    first.board.press("input", 1, "solo")
    first.session.flush()
    first.settle()
    killed(first)
    scene = Scene(Notes(folder))
    # Every cell the interface says holds a level again: a hand was there.
    scene.connect(dump())
    assert scene.line.written == []
    assert scene.board.message == ""
    assert scene.board.mixer.send("playback", 0, 0) == (SILENCE, 0)
    assert Notes(folder).load(NAME) == {}


def test_a_note_of_nothing_the_interface_says_is_put_back_as_it_is(folder):
    notes = Notes(folder)
    notes.claim(NAME)
    notes.store(NAME, {"/mix/1/playback/1": Standin("fi", (-10.0, 0), (-65.0, 0))})
    killed_lock = notes._locks.pop(NAME)
    killed_lock.close()
    scene = Scene(Notes(folder))
    scene.connect()
    assert scene.line.written == [("/mix/1/playback/1", "fi", (-10.0, 0))]
    assert scene.board.message == PUT_BACK


def test_a_second_window_of_the_app_neither_puts_back_nor_notes(folder):
    first = soloed(folder)
    second = Scene(Notes(folder))
    second.connect(left(("/mix/3/input/5", (-4.0, 0))))
    assert second.line.written == []
    assert second.board.message == ""
    second.board.press("input", 0, "solo")
    second.session.flush()
    # Its own solo goes out, and the note stays the first window's.
    assert second.line.written == [("/mix/3/input/5", "fi", (-65.0, 0))]
    assert Notes(folder).load(NAME) == SOLO
    # The first window is still there, with its solo.
    assert first.board.solo_count() == 1


class Full(Notes):
    """A folder with no room left."""

    def __init__(self, folder):
        super().__init__(folder)
        self.asked = []

    def store(self, interface, standins):
        self.asked.append((interface, sorted(standins)))
        raise OSError(errno.ENOSPC, "No space left on device")


def test_a_note_that_cannot_be_written_is_said_once_and_the_solo_goes_out(folder):
    notes = Full(folder)
    scene = Scene(notes)
    scene.connect()
    scene.board.press("input", 1, "solo")
    scene.session.flush()
    assert scene.board.message == (
        "No note is kept of what a solo stands in place of: No space left on device")
    assert [path for path, _tags, _args in scene.line.written] == list(SOLO)
    # The app goes on without a note: it does not try again at every change.
    scene.settle()
    scene.board.press("input", 1, "solo")
    scene.session.flush()
    scene.settle()
    assert notes.asked == [(NAME, sorted(SOLO))]


def test_a_folder_that_cannot_be_made_is_said_and_nothing_is_put_back(folder):
    (folder / "file").write_text("")
    scene = Scene(Notes(folder / "file" / "app"))
    scene.connect(left())
    assert scene.board.message == (
        "No note is kept of what a solo stands in place of: Not a directory")
    assert scene.line.written == []


def test_without_notes_a_session_writes_and_says_what_it_did_before():
    scene = Scene()
    scene.connect(left())
    assert (scene.line.written, scene.board.message) == ([], "")
    assert isinstance(scene.line, Line)


class Counted(Notes):
    """Notes that count how often they are written."""

    def __init__(self, folder):
        super().__init__(folder)
        self.stored = []

    def store(self, interface, standins):
        self.stored.append(sorted(standins))
        super().store(interface, standins)


def test_the_note_is_written_when_it_changes_and_not_at_every_look(folder):
    notes = Counted(folder)
    scene = Scene(notes)
    scene.connect()
    scene.board.press("input", 1, "solo")
    for _ in range(3):
        scene.session.flush()
        scene.pass_time(0.1)
    scene.settle()
    scene.board.press("input", 1, "solo")
    for _ in range(3):
        scene.session.flush()
        scene.pass_time(0.1)
    scene.settle()
    scene.pass_time(1.0)
    assert notes.stored == [sorted(SOLO), []]


def test_a_desk_read_anew_with_a_solo_on_is_no_start_after_a_kill(folder):
    scene = soloed(folder)
    board, line = scene.board, scene.line
    # The line is lost, and when it stands again two inputs are one pair.
    line.events.append(Event("absent", "gone"))
    scene.session.tick()
    scene.connect(left(("/input/1/stereo", (1,)), ("/input/2/stereo", (1,))))
    assert board.message == (
        "The interface links its channels in another way: the desk was read anew")
    # The new desk has no solo: the kept values go out, and the note with them.
    assert [path for path, _tags, _args in line.written] == list(SOLO)
    assert sorted(Notes(folder).load(NAME)) == sorted(SOLO)
    scene.settle()
    assert Notes(folder).load(NAME) == {}

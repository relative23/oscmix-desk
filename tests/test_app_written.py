"""What was written last where the interface never says it: the service's
journals and the app's own, read as one, and the app's writes kept for the
next start. The journals lie in the test's own lock directory; the session
that uses them stands before a double of the line."""

import re

import pytest
from app_session import NAME, Scene, dump

from oscmix_desk.devices import UCX2
from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import APP, DESK, REMOTE, journal_path, read_journal, record_entries
from oscmix_desk.locking import control_path
from oscmix_desk.names import NAME_LENGTH
from oscmix_desk.registers import REESTABLISHED, WRITE_ONLY
from oscmix_desk_app import mixer, wire
from oscmix_desk_app.link import Event
from oscmix_desk_app.written import Written

KEY = lock_key("2a39:3fd9", "12345678")
SEND = "/mix/1/playback/1"
EARLY, LATE, LATER = ("2026-12-23T1%d:00:00.000000Z" % hour for hour in (0, 1, 2))


@pytest.fixture
def path(tmp_path):
    routing = tmp_path / "routing.conf"
    routing.write_text("[device]\nname = Fireface UCX II\n")
    # Where the backend's socket lies, which the app is connected through.
    control_path(routing, KEY).parent.mkdir(parents=True)
    return routing


def noted(path, kind, entries):
    """A journal of this interface with these writes in it."""
    journal = journal_path(path, KEY, kind=kind)
    assert record_entries(journal, entries)


def kept(path):
    return read_journal(journal_path(path, KEY, kind=APP))


def test_the_registers_the_interface_never_speaks_of_are_the_service_s():
    never = {REESTABLISHED, WRITE_ONLY}
    for register in UCX2.registers:
        path = re.sub(r"\{\w+\}", "1", register.template)
        assert wire.never_said(path) == (register.verify in never), path


def test_a_name_is_as_long_in_the_app_as_in_the_desk_s_file():
    assert mixer.NAME_LENGTH == NAME_LENGTH


def test_of_the_journals_the_later_write_counts(path):
    noted(path, DESK, {"/input/1/name": ("s", ("Desk",), EARLY),
                       "/input/3/name": ("s", ("Desk",), LATE),
                       "/output/1/volume": ("f", (-10.0,), LATER)})
    noted(path, APP, {"/input/1/name": ("s", ("App",), LATE),
                      "/input/3/name": ("s", ("App",), EARLY),
                      "/output/1/loopback": ("i", (1,), EARLY)})
    noted(path, REMOTE, {"/output/1/loopback": ("i", (0,), LATE)})
    took = {}
    written = Written(lambda: took, lambda: path)
    assert written.known() == {}
    found = {"/input/1/name": ("s", ("App",), LATE), "/input/3/name": ("s", ("Desk",), LATE),
             "/output/1/loopback": ("i", (0,), LATE)}
    assert written.read(NAME) == found
    # What the backend takes from the app now is later than any.
    took[SEND] = ("fi", (-6.0, 0), LATER)
    took["/input/3/name"] = ("s", ("Now",), LATER)
    took["/input/3/gain"] = ("f", (12.0,), LATER)
    assert written.known() == {**found, SEND: ("fi", (-6.0, 0), LATER),
                               "/input/3/name": ("s", ("Now",), LATER)}


@pytest.mark.parametrize(("interface", "text"), [
    ("Fireface UCX II", None), (NAME, "[device]\nname = Fireface UCX II\n\nno option\n"),
    (NAME, ""),
])
def test_without_a_serial_or_a_desk_nothing_is_read_and_nothing_kept(path, interface, text):
    noted(path, DESK, {"/input/1/name": ("s", ("Desk",), EARLY)})
    find = lambda: path  # noqa: E731
    if text == "":
        find = lambda: None  # noqa: E731
    elif text is not None:
        path.write_text(text)
    written = Written(lambda: {SEND: ("fi", (-6.0, 0), LATER)}, find)
    assert written.read(interface) == {SEND: ("fi", (-6.0, 0), LATER)}
    written.went(SEND)
    written.keep(interface, 5.0)
    assert kept(path) == {}


def test_what_the_app_writes_is_kept_once_a_second_and_only_what_is_never_said(path):
    took, looks = {}, []

    def find():
        looks.append(path)
        return path

    written = Written(lambda: took, find)
    took["/input/3/gain"] = ("f", (12.0,), EARLY)
    written.went("/input/3/gain")
    written.keep(NAME, 5.0)
    assert not journal_path(path, KEY, kind=APP).exists()
    took[SEND] = ("fi", (-6.0, 0), EARLY)
    written.went(SEND)
    written.keep(NAME, 5.0)
    assert kept(path) == {SEND: ("fi", (-6.0, 0), EARLY)}
    took[SEND] = ("fi", (-7.0, 0), LATE)
    written.went(SEND)
    written.went("/input/3/gain")
    written.keep(NAME, 5.9)
    assert kept(path) == {SEND: ("fi", (-6.0, 0), EARLY)}
    written.keep(NAME, 6.0)
    assert kept(path) == {SEND: ("fi", (-7.0, 0), LATE)}
    # With nothing written since, nobody even looks for the file.
    journal_path(path, KEY, kind=APP).unlink()
    looks.clear()
    written.keep(NAME, 9.0)
    assert (looks, journal_path(path, KEY, kind=APP).exists()) == ([], False)


def test_only_what_is_new_is_added_to_the_journal(path):
    took = {SEND: ("fi", (-6.0, 0), EARLY)}
    written = Written(lambda: took, lambda: path)
    written.went(SEND)
    written.keep(NAME, 5.0)
    # Another window of the app wrote the same send later.
    noted(path, APP, {SEND: ("fi", (-9.0, 0), LATER)})
    took["/input/3/name"] = ("s", ("Bass",), LATE)
    written.went("/input/3/name")
    written.keep(NAME, 8.0)
    assert kept(path) == {SEND: ("fi", (-9.0, 0), LATER), "/input/3/name": ("s", ("Bass",), LATE)}


# -- the session ----------------------------------------------------------

def scene_of(path, took=dict):
    return Scene(written=Written(took, lambda: path))


def test_the_desk_starts_with_what_was_written_last_and_writes_none_of_it(path):
    noted(path, DESK, {"/input/3/name": ("s", ("Bass",), EARLY),
                       "/output/3/loopback": ("i", (1,), EARLY),
                       "/output/4/loopback": ("i", (1,), EARLY),
                       "/playback/1/mute": ("i", (1,), EARLY),
                       "/playback/2/mute": ("i", (1,), EARLY)})
    noted(path, APP, {SEND: ("fi", (-7.5, 10), EARLY)})
    scene = scene_of(path)
    scene.connect()
    desk = scene.board.mixer
    assert desk.channel("input", 2).name == "Bass"
    assert desk.channel("output", 1).settings.loopback is True
    assert desk.channel("playback", 0).mute is True
    assert desk.send("playback", 0, 0) == (-7.5, 10)
    scene.session.flush()
    assert scene.line.written == []
    # A hand's change goes out alone.
    scene.board.rename("input", 2, "Upright")
    scene.session.flush()
    assert scene.line.written == [("/input/3/name", "s", ("Upright",))]


def test_a_desk_operation_s_writes_are_shown_once_it_is_over(path):
    scene = scene_of(path)
    scene.connect()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    noted(path, DESK, {SEND: ("fi", (-4.0, 0), LATE), "/input/3/name": ("s", ("Bass",), LATE)})
    scene.pass_time(3.0)
    assert scene.board.mixer.channel("input", 2).name == "Inst 3"
    scene.line.events.append(Event("free"))
    scene.session.tick()
    # The service writes the last of its journal as it lets go.
    scene.pass_time(0.4)
    assert scene.board.mixer.channel("input", 2).name == "Inst 3"
    assert scene.pass_time(0.2) is True
    assert scene.board.mixer.channel("input", 2).name == "Bass"
    assert scene.board.mixer.send("playback", 0, 0) == (-4.0, 0)
    scene.session.flush()
    assert scene.line.written == []
    # One look is enough.
    noted(path, DESK, {"/input/3/name": ("s", ("Later",), LATER)})
    assert scene.pass_time(5.0) is False
    assert scene.board.mixer.channel("input", 2).name == "Bass"


def test_a_name_set_during_an_operation_stands_over_an_older_one(path):
    noted(path, DESK, {"/input/3/name": ("s", ("Bass",), EARLY)})
    scene = scene_of(path)
    scene.connect()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    scene.board.rename("input", 2, "Upright")
    scene.line.events.append(Event("free"))
    scene.session.tick()
    scene.session.flush()
    # The backend has not said yet that it took the new one.
    scene.pass_time(0.6)
    scene.session.flush()
    assert scene.board.mixer.channel("input", 2).name == "Upright"
    assert scene.line.written == [("/input/3/name", "s", ("Upright",))]


def test_a_read_anew_shows_what_a_client_wrote_over_osc(path):
    scene = scene_of(path)
    scene.connect()
    # The notes are looked at once more half a second after the first read.
    scene.pass_time(0.5)
    noted(path, REMOTE, {"/input/3/name": ("s", ("Bass",), LATE)})
    assert scene.pass_time(5.0) is False
    scene.session.read_again()
    assert scene.session.tick() is True
    assert scene.board.mixer.channel("input", 2).name == "Bass"
    scene.session.flush()
    assert scene.line.written == []


def test_a_line_that_stands_again_takes_what_was_written_meanwhile(path):
    scene = scene_of(path)
    scene.connect()
    scene.line.events.append(Event("absent", "gone"))
    scene.session.tick()
    noted(path, DESK, {"/input/3/name": ("s", ("Bass",), LATE)})
    scene.connect()
    assert scene.board.mixer.channel("input", 2).name == "Bass"
    assert scene.line.written == []


def test_a_value_that_never_went_out_goes_out_after_a_link_too(path):
    scene = scene_of(path)
    scene.connect()
    scene.board.rename("input", 2, "Bass")
    scene.session.flush()
    scene.settle()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    scene.board.rename("input", 2, "Upright")
    scene.session.flush()
    scene.line.written.clear()
    # The line is lost before the name went out, and the first two inputs are a pair after.
    scene.line.events.append(Event("absent", "gone"))
    scene.session.tick()
    scene.connect({**dump(), "/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    assert scene.board.mixer.channel("input", 1).name == "Upright"
    scene.session.flush()
    assert ("/input/3/name", "s", ("Upright",)) in scene.line.written


def test_what_the_app_wrote_is_kept_when_it_ends(path):
    took = {}
    scene = scene_of(path, lambda: took)
    scene.connect()
    scene.board.rename("input", 2, "Bass")
    scene.session.flush()
    took["/input/3/name"] = ("s", ("Bass",), EARLY)
    scene.line.went()
    scene.session.tick()
    assert kept(path) == {"/input/3/name": ("s", ("Bass",), EARLY)}
    scene.board.rename("input", 2, "Upright")
    scene.session.flush()
    took["/input/3/name"] = ("s", ("Upright",), LATE)
    scene.line.events.append(Event("wrote", "/input/3/name", ("Upright",)))
    scene.session.ended()
    assert kept(path) == {"/input/3/name": ("s", ("Upright",), LATE)}
    # The next app knows it.
    scene = scene_of(path)
    scene.connect()
    assert scene.board.mixer.channel("input", 2).name == "Upright"

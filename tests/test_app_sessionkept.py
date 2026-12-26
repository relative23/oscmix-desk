"""What the app keeps between two runs, as a session keeps it: the
window's look whenever a hand changes it, the control room's places once
an interface has been read. No window is involved.
"""

import json

import pytest
from app_session import NAME, Scene, dump
from support import short_directory

from oscmix_desk_app.link import Event
from oscmix_desk_app.preferences import Preferences

NONE = {"phones": None, "speakerbout": None, "extsource": None, "talksource": None,
        "extgain": 0.0, "talkdim": 0.0}


@pytest.fixture
def path():
    return short_directory() / "app" / "preferences.json"


def started(path):
    """An app as it starts: the look that was kept is the board's."""
    kept = Preferences(path)
    scene = Scene(kept=kept)
    kept.apply_view(scene.board)
    return scene


def said(path):
    return json.loads(path.read_text())


def test_the_look_is_kept_with_no_interface_and_the_places_only_of_one_that_was_read(path):
    scene = started(path)
    scene.session.flush()
    assert path.exists() is False
    scene.board.switch_option("two-rows")
    # A place set on the desk the app assumes is nobody's: the read replaces it.
    scene.board.pick_phones(3)
    scene.session.flush()
    assert said(path) == {"version": 1, "interfaces": {}, "view": {
        "show_rms": True, "two_rows": True, "record_view": False,
        "check_for_updates": True, "hold_seconds": 2.0}}
    # The same holds while the interface is being read.
    scene.line.events.append(Event("connected", NAME))
    scene.session.tick()
    scene.board.pick_phones(2)
    scene.session.flush()
    assert said(path)["interfaces"] == {}
    scene.connect()
    assert scene.board.mixer.room.phones is None
    assert said(path)["interfaces"] == {}
    scene.board.pick_phones(3)
    scene.board.assign_room("talksource", 1)
    scene.session.flush()
    assert said(path)["interfaces"] == {NAME: {**NONE, "phones": 7, "talksource": 2}}


def test_the_next_app_starts_with_the_look_and_gives_the_interface_its_places(path):
    first = started(path)
    first.connect()
    first.board.switch_option("rms")
    first.board.pick_phones(3)
    first.board.assign_room("extsource", 6)
    first.session.flush()
    scene = started(path)
    assert scene.board.show_rms is False
    assert scene.board.mixer.room.phones is None
    scene.connect()
    room = scene.board.mixer.room
    assert (room.phones, room.extsource) == (3, 6)
    # Neither is a step a hand could take back, and nothing was written for it.
    assert (scene.board.history.undo_label, scene.line.written) == ("", [])
    # A desk read anew keeps them, by their channels: the microphones are one pair now.
    scene.line.say({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    scene.session.tick()
    room = scene.board.mixer.room
    assert (room.phones, room.extsource) == (3, 5)


def test_a_second_pair_of_speakers_that_was_kept_rests_again_once_the_interface_is_read(path):
    heard = dump()
    heard["/mix/3/input/1"] = (-4.0, 0)
    first = started(path)
    first.connect(heard)
    first.board.assign_room("speakerbout", 1)
    first.session.flush()
    assert first.line.written == [("/mix/3/input/1", "fi", (-65.0, 0))]
    first.settle()
    first.session.leave()
    assert first.line.written == [("/mix/3/input/1", "fi", (-4.0, 0))]
    # The next app knows the pair again and does the same, unasked: the
    # one thing a kept preference writes when the app connects.
    scene = started(path)
    scene.connect(heard)
    assert scene.board.mixer.room.speakerbout == 1
    assert scene.line.written == [("/mix/3/input/1", "fi", (-65.0, 0))]
    assert scene.board.mixer.send("input", 0, 1) == (-4.0, 0)


def test_preferences_that_cannot_be_kept_are_said_once_and_the_app_goes_on(path):
    path.parent.parent.mkdir(parents=True, exist_ok=True)
    path.parent.write_text("a file where the folder should be")
    scene = started(path)
    scene.board.switch_option("rms")
    scene.session.flush()
    assert scene.board.message == "The preferences cannot be kept: File exists"
    spoken = scene.board.said
    scene.board.switch_option("two-rows")
    scene.session.flush()
    scene.connect()
    assert scene.board.said == spoken
    assert scene.board.two_rows is True


def test_without_preferences_a_session_keeps_nothing_and_reads_as_before(path):
    scene = Scene()
    scene.board.switch_option("rms")
    scene.session.flush()
    scene.line.events.append(Event("connected", NAME))
    scene.connect()
    assert path.parent.exists() is False
    assert scene.board.mixer.room.phones is None


def test_the_first_read_gives_the_desk_what_was_kept_of_it(path):
    first = started(path)
    first.connect()
    first.board.rename("input", 0, "Vocal")
    first.board.store_mode()
    first.board.press_snapshot(1)
    first.session.flush()
    stored = first.board.snapshots[1]
    scene = started(path)
    # The desk the app assumes before the read is nobody's: it gets nothing.
    scene.line.events.append(Event("connected", NAME))
    scene.session.tick()
    assert scene.board.mixer.channel("input", 0).name == "Mic 1"
    assert scene.board.snapshots[1] is None
    scene.connect()
    assert scene.board.mixer.channel("input", 0).name == "Vocal"
    assert scene.board.snapshots[1] == stored
    assert (scene.board.history.undo_label, scene.line.written) == ("", [])
    # A desk read anew after a link keeps the name; its snapshots end.
    scene.line.say({"/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    scene.session.tick()
    assert scene.board.mixer.channel("input", 0).name == "Vocal"
    assert scene.board.snapshots == [None] * 8
    assert "snapshots" not in said(path)["interfaces"][NAME]["desk"]

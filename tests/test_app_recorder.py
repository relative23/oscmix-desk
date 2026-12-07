"""The recorder as the app shows it: what the interface says of it, in
words, and how the session keeps what is said of every file."""

import pytest
from app_session import Scene, dump

from oscmix_desk_app import demo, panels, recorder
from oscmix_desk_app.link import Event

#: What an interface says of a medium with two takes while it plays the second.
PLAYING = {
    "/durec/status": (10, "Playing"), "/durec/position": (69,), "/durec/time": (754,),
    "/durec/usbload": (31,), "/durec/usberrors": (0,),
    "/durec/totalspace": (2009.0,), "/durec/freespace": (559.0,),
    "/durec/numfiles": (2,), "/durec/file": (1,),
    "/durec/next": (-1,), "/durec/playmode": (0, "Single"), "/durec/recordtime": (0,),
}
#: The two takes, each described by four reports that begin with its place.
TAKES = [
    ("/durec/name", (0, "TAKE0001")), ("/durec/samplerate", (0, 48000)),
    ("/durec/channels", (0, 2)), ("/durec/length", (0, 61)),
    ("/durec/name", (1, "LIVE")), ("/durec/samplerate", (1, 96000)),
    ("/durec/channels", (1, 20)), ("/durec/length", (1, 3600)),
]
NOTHING = {"status": "Not reported", "tone": "", "known": False, "time": "", "position": 0.0,
           "file": "", "holds": "", "medium": "", "usb": "", "errors": False}


def kept(*more):
    """What is known of the recorder: PLAYING, the takes by their places, and ``more``."""
    known = dict(PLAYING)
    known.update({recorder.place(path, args): args for path, args in TAKES})
    for change in more:
        known.update(change)
    return known


def test_a_file_s_description_is_kept_by_its_place_in_the_list():
    assert recorder.place("/durec/name", (3, "TAKE0004")) == "/durec/name 3"
    assert recorder.place("/durec/samplerate", (0, 48000)) == "/durec/samplerate 0"
    assert recorder.place("/durec/channels", (12, 2)) == "/durec/channels 12"
    assert recorder.place("/durec/length", (1049, 5)) == "/durec/length 1049"
    # Everything else is kept under its path, and so is a description without a place.
    assert recorder.place("/durec/time", (754,)) == "/durec/time"
    assert recorder.place("/durec/file", (3,)) == "/durec/file"
    assert recorder.place("/input/1/mute", (1,)) == "/input/1/mute"
    assert recorder.place("/durec/name", ()) == "/durec/name"
    assert recorder.place("/durec/name", ("TAKE0004",)) == "/durec/name"


def test_of_everything_an_interface_reports_only_this_is_of_the_recorder():
    seen = {"/durec/status": (5, "Stopped"), "/durec/name 0": (0, "A"), "/input/1/mute": (1,),
            "/hardware/dspload": (27,), "/durecx": (1,)}
    assert recorder.said(seen) == {"/durec/status": (5, "Stopped"), "/durec/name 0": (0, "A")}


def test_while_the_interface_has_said_nothing_the_recorder_is_not_reported():
    assert recorder.view({}) == NOTHING
    # A medium's words alone, without a state, say nothing either.
    assert recorder.view({"/durec/time": (12,), "/durec/freespace": (5.0,)}) == NOTHING


@pytest.mark.parametrize(("number", "word", "tone"), [
    (0, "No Media", ""), (1, "Filesystem Error", "bad"), (2, "Initializing", ""),
    (3, "Reinitializing", ""), (5, "Stopped", ""), (6, "Recording", "record"),
    (10, "Playing", "play"), (11, "Paused", "wait"),
    # A state the backend has no name for reads as its number.
    (7, "Status 7", ""), (4, "Status 4", ""),
])
def test_every_state_reads_as_the_backend_names_it(number, word, tone):
    shown = recorder.view({"/durec/status": (number,)})
    assert (shown["status"], shown["tone"], shown["known"]) == (word, tone, True)


@pytest.mark.parametrize("number", [0, 1, 2, 3, 7])
def test_without_a_medium_there_is_only_the_state_to_say(number):
    # The interface keeps reporting a size and a time it last knew.
    shown = recorder.view(kept({"/durec/status": (number,)}))
    assert {key: value for key, value in shown.items() if key not in ("status", "tone")} == {
        "known": True, "time": "", "position": 0.0, "file": "", "holds": "", "medium": "",
        "usb": "", "errors": False}


def test_a_playing_recorder_reads_in_words():
    assert recorder.view(kept()) == {
        "status": "Playing", "tone": "play", "known": True, "time": "0:12:34", "position": 0.69,
        "file": "LIVE · 1:00:00", "holds": "96 kHz · 20 ch",
        "medium": "559 of 2009 GB free", "usb": "USB load 31 %", "errors": False}


@pytest.mark.parametrize(("number", "word"), [(5, "Stopped"), (6, "Recording"),
                                              (10, "Playing"), (11, "Paused")])
def test_with_a_medium_every_state_says_its_time_its_file_and_its_medium(number, word):
    shown = recorder.view(kept({"/durec/status": (number,)}))
    assert [shown[key] for key in ("status", "time", "file", "medium", "usb")] == [
        word, "0:12:34", "LIVE · 1:00:00", "559 of 2009 GB free", "USB load 31 %"]


def test_the_position_counts_only_while_a_file_plays():
    for number, position in ((10, 0.69), (11, 0.69), (5, 0.0), (6, 0.0)):
        assert recorder.view(kept({"/durec/status": (number,)}))["position"] == position
    assert recorder.view(kept({"/durec/position": (195,)}))["position"] == 1.0
    assert recorder.view(kept({"/durec/position": (-3,)}))["position"] == 0.0


@pytest.mark.parametrize(("seconds", "words"), [
    (0, "0:00:00"), (59, "0:00:59"), (3600, "1:00:00"), (32767, "9:06:07"),
    # The backend reads the word signed: the second half of its range comes out negative.
    (-32768, "9:06:08"), (-1, "18:12:15"),
])
def test_the_time_reads_in_hours_minutes_and_seconds(seconds, words):
    assert recorder.view(kept({"/durec/time": (seconds,)}))["time"] == words


def test_the_chosen_file_reads_with_its_length_and_what_it_holds():
    assert recorder.view(kept({"/durec/file": (0,)}))["file"] == "TAKE0001 · 1:01"
    assert recorder.view(kept({"/durec/file": (0,)}))["holds"] == "48 kHz · 2 ch"
    # A rate of 44100 keeps its fraction.
    odd = kept({"/durec/samplerate 1": (1, 44100), "/durec/channels 1": (1, 1)})
    assert recorder.view(odd)["holds"] == "44.1 kHz · 1 ch"
    # A file nothing was said of is the file of its place, counted from one.
    assert recorder.view(kept({"/durec/numfiles": (9,), "/durec/file": (4,)}))["file"] == "File 5"
    assert recorder.view(kept({"/durec/numfiles": (9,), "/durec/file": (4,)}))["holds"] == ""
    # A file of which only a part was said shows that part.
    part = kept({"/durec/file": (2,), "/durec/length 2": (2, 5), "/durec/channels 2": (2, 0),
                 "/durec/samplerate 2": (2, 0), "/durec/name 2": (2, "")})
    assert (recorder.view(part)["file"], recorder.view(part)["holds"]) == ("File 3 · 0:05", "")
    # A length of zero is no length, and a name that is no word is no name.
    assert recorder.view(kept({"/durec/length 1": (1, 0)}))["file"] == "LIVE"
    assert recorder.view(kept({"/durec/name 1": (1, 7)}))["file"] == "File 2 · 1:00:00"
    # No file on the medium, and no file chosen.
    assert recorder.view(kept({"/durec/numfiles": (0,)}))["file"] == "No file"
    assert recorder.view(kept({"/durec/file": (-1,)}))["file"] == ""
    assert recorder.view({"/durec/status": (5,)})["file"] == ""


@pytest.mark.parametrize(("free", "total", "words"), [
    (29.8, 32.0, "29.8 of 32.0 GB free"), (559.0, 2009.0, "559 of 2009 GB free"),
    (99.9375, 100.0, "99.9 of 100 GB free"), (0.0, 7.4375, "0.0 of 7.4 GB free"),
    # Sixteenths of a gigabyte in a signed word: from 2048 GB on it comes out negative.
    (1000.0, -1096.0, "1000 of 3000 GB free"), (-2048.0, -0.0625, "2048 of 4096 GB free"),
])
def test_the_medium_reads_as_free_of_all_in_gigabytes(free, total, words):
    shown = recorder.view(kept({"/durec/freespace": (free,), "/durec/totalspace": (total,)}))
    assert shown["medium"] == words


def test_a_medium_of_which_one_size_is_missing_says_none():
    known = kept()
    del known["/durec/totalspace"]
    assert recorder.view(known)["medium"] == ""


def test_errors_of_the_medium_s_connection_take_the_load_s_place():
    assert recorder.view(kept({"/durec/usberrors": (1,)}))["usb"] == "1 USB error"
    assert recorder.view(kept({"/durec/usberrors": (1,)}))["errors"] is True
    assert recorder.view(kept({"/durec/usberrors": (12,)}))["usb"] == "12 USB errors"
    known = kept()
    del known["/durec/usbload"], known["/durec/usberrors"]
    assert (recorder.view(known)["usb"], recorder.view(known)["errors"]) == ("", False)


def test_values_of_the_wrong_kind_are_not_read():
    odd = kept({"/durec/time": ("soon",), "/durec/position": (0.5,), "/durec/usbload": ("x",),
                "/durec/freespace": ("much",), "/durec/file": (1.0,)})
    assert recorder.view(odd) == {
        "status": "Playing", "tone": "play", "known": True, "time": "", "position": 0.0,
        "file": "", "holds": "", "medium": "", "usb": "", "errors": False}
    assert recorder.view({"/durec/status": ("Playing",)}) == NOTHING


def test_the_example_desk_has_a_recorder_that_stands_still():
    assert panels.recorder_view(demo.demo_board()) == {
        "status": "Stopped", "tone": "", "known": True, "time": "0:00:00", "position": 0.0,
        "file": "UCX_0007 · 0:58", "holds": "48 kHz · 8 ch",
        "medium": "29.8 of 32.0 GB free", "usb": "USB load 4 %", "errors": False}


def test_the_session_hands_on_what_the_interface_says_of_its_recorder_and_writes_none_of_it():
    scene = Scene()
    assert scene.board.recorder == {}
    assert panels.recorder_view(scene.board) == NOTHING
    scene.connect({**dump(), **PLAYING})
    assert scene.board.recorder == PLAYING
    # Every file's description stays, though the four paths are the same for all files.
    for path, args in TAKES:
        scene.line.say({path: args})
    assert scene.session.tick() is True
    assert scene.board.recorder == kept()
    assert panels.recorder_view(scene.board)["file"] == "LIVE · 1:00:00"
    # A hand's step stays a step while the recorder's time runs.
    scene.board.press("input", 1, "mute")
    scene.session.flush()
    scene.settle()
    scene.line.say({"/durec/time": (755,)})
    assert scene.session.tick() is True
    assert panels.recorder_view(scene.board)["time"] == "0:12:35"
    assert scene.board.history.undo_label == "Mic 2 mute"
    # Said again, it is nothing to draw.
    scene.line.say({"/durec/time": (755,)})
    assert scene.session.tick() is False
    assert scene.line.written == []


def test_an_interface_that_is_gone_says_nothing_of_its_recorder():
    scene = Scene()
    scene.connect({**dump(), **PLAYING})
    for path, args in TAKES:
        scene.line.say({path: args})
    scene.session.tick()
    scene.line.events.append(Event("absent", "the connection to the backend was lost"))
    assert scene.session.tick() is True
    assert scene.board.recorder == {}
    assert panels.recorder_view(scene.board) == NOTHING

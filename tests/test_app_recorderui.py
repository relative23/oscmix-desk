"""The side column's recorder before a scripted backend: it follows what
the interface says of it, in words and in the colours of its lamp, its
bar and its errors, and nothing is written."""

import os
import time

import pytest
from app_window import AVAILABLE, REASON, live
from support import short_directory
from test_app_liveui import Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TRACK, GREEN, AMBER, RED = (10, 12, 15), (87, 201, 143), (242, 193, 78), (255, 95, 85)


def recorder_lamp(window):
    """The colour of the recorder's lamp, and of its bar a tenth and nine
    tenths of the way along."""
    state, bar = window.named("Recorder state"), window.named("Recorder position")
    picture, row = window.picture(), int(bar.y) + 2
    return (picture.pixel(int(state.x) + 4, int(state.y) + 9),
            picture.pixel(int(bar.x + bar.width * 0.1), row),
            picture.pixel(int(bar.x + bar.width * 0.9), row))


def reddish(window):
    """Whether the words at the right end of the medium's line are written in red."""
    line, picture = window.named("Recorder medium"), window.picture()
    spots = (picture.pixel(x, y) for x in range(int(line.x + line.width / 2), int(line.right))
             for y in range(int(line.y), int(line.bottom)))
    return any(red > 200 and green < 130 and blue < 120 for red, green, blue in spots)


def test_the_side_column_follows_what_the_interface_says_of_its_recorder():
    backend = Desk(short_directory() / "control", reports=(dump(),))
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            # What the interface has not said is not taken for a recorder without a medium.
            assert window.named("Recorder state").value == "Not reported"
            assert window.named("Recorder file").value == ""
            assert recorder_lamp(window) == (TRACK, TRACK, TRACK)
            for path, tags, *args in (
                    ("/durec/status", "is", 10, "Playing"), ("/durec/position", "i", 50),
                    ("/durec/time", "i", 754), ("/durec/numfiles", "i", 2),
                    ("/durec/file", "i", 1), ("/durec/usbload", "i", 31),
                    ("/durec/usberrors", "i", 0), ("/durec/totalspace", "f", 2009.0),
                    ("/durec/freespace", "f", 559.0),
                    ("/durec/name", "is", 0, "TAKE0001"), ("/durec/length", "ii", 0, 61),
                    ("/durec/name", "is", 1, "LIVE"), ("/durec/length", "ii", 1, 3600),
                    ("/durec/samplerate", "ii", 1, 96000), ("/durec/channels", "ii", 1, 20)):
                backend.say(path, tags, *args)
            assert reads(window, "Recorder state", "Playing") == "Playing"
            assert reads(window, "Recorder medium", "559 of 2009 GB free, USB load 31 %")
            assert reddish(window) is False
            assert {name: window.named(name).value for name in (
                "Recorder time", "Recorder position", "Recorder file")} == {
                    "Recorder time": "0:12:34", "Recorder position": "50 %",
                    "Recorder file": "LIVE · 1:00:00, 96 kHz · 20 ch"}
            # Green while it plays, the bar filled as far as the file has come.
            assert recorder_lamp(window) == (GREEN, GREEN, TRACK)
            backend.say("/durec/status", "is", 11, "Paused")
            reads(window, "Recorder state", "Paused")
            assert recorder_lamp(window) == (AMBER, AMBER, TRACK)
            backend.say("/durec/status", "is", 6, "Recording")
            backend.say("/durec/file", "i", 0)
            backend.say("/durec/usberrors", "i", 2)
            reads(window, "Recorder state", "Recording")
            assert reads(window, "Recorder file", "TAKE0001 · 1:01") == "TAKE0001 · 1:01"
            assert window.named("Recorder medium").value == "559 of 2009 GB free, 2 USB errors"
            assert reddish(window) is True
            # Red while it records; a position is of a file that plays.
            assert recorder_lamp(window) == (RED, TRACK, TRACK)
            backend.say("/durec/status", "is", 0, "No Media")
            reads(window, "Recorder state", "No Media")
            assert window.named("Recorder medium").value == ""
            assert window.named("Recorder time").value == ""
            time.sleep(0.3)
            assert backend.written() == []
    finally:
        backend.close()

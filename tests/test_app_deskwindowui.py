"""The desk's window in the app's window, without a display: on the
example desk, and before a scripted backend with a routing.conf of a
test's own, which the window follows as the file and the interface
change. Nothing here writes to the interface."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, KEY = "Desk", "Desk window"
SUM = "Desk against the interface"
POINTED = "What follows"


def facts(window):
    return [window.named(name).value for name in ("Desk name", "Desk file", SUM)]


def test_the_toolbar_key_opens_the_window_with_the_example_desk_and_closes_it():
    with running() as window:
        assert not window.has(TITLE)
        window.click(window.named(KEY))
        assert window.named(KEY).checked is True
        assert facts(window) == [
            "routing.conf", "Example desk (not a file)",
            "5 differ · 1 kept by AutoSet · 3 not reported · 3 match"]
        assert not window.has("Desk note")
        assert window.named("Show All").checked is True
        assert window.named("/input/1/stereo").value == (
            "desk 1, interface 0, Differs · PIN")
        assert window.named("/mix/7/input/1").value == (
            "desk -6.0 C, interface -3.0 C, Differs · PIN")
        assert window.named("/mix/1/playback/1").value == (
            "desk 0.0 C, interface 0.0 C, Written last")
        assert window.named(POINTED).value == (
            "Point at a line to see what follows from its state; press it to act on it.")
        window.click(window.named("Close " + TITLE))
        assert not window.has(TITLE)
        assert window.named(KEY).checked is False


def test_the_window_fits_the_smallest_window_with_its_list_whole():
    with running(width=960, height=768) as window:
        window.click(window.named(KEY))
        frame = window.named(TITLE)
        assert frame.x >= 0
        assert frame.y >= window.named("Toolbar").bottom
        assert frame.right <= window.width
        assert frame.bottom <= window.named("Status bar").y
        line = window.named("/input/3/hi-z")
        assert frame.y < line.y
        assert line.bottom < window.named(POINTED).y
        assert window.named(POINTED).bottom < frame.bottom


def test_a_filter_keeps_its_lines_and_the_window_keeps_its_size():
    with running() as window:
        window.click(window.named(KEY))
        size = window.named(TITLE).height
        window.click(window.named("Show Pinned"))
        assert window.named("Show Pinned").checked is True
        assert window.named("Show All").checked is False
        assert not window.has("/output/1/volume")
        assert window.has("/output/3/reflevel")
        window.click(window.named("Show AutoSet"))
        assert window.named("Channel and global state · 1").value == ""
        assert window.named("/input/1/gain").value == (
            "desk 40.0, interface 32.0, Differs · kept by AutoSet")
        assert not window.has("/input/3/hi-z")
        assert window.named(TITLE).height == size


def test_the_line_under_the_pointer_says_what_follows_from_its_state():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("/output/1/volume"))
        assert window.named(POINTED).value == (
            "Remembered: the interface's value stays until the next start or a switch.")
        window.click(window.named("/playback/1/stereo"))
        assert window.named(POINTED).value == (
            "Never reported: every apply writes the desk's value.")


def test_the_wheel_moves_a_list_longer_than_the_window_and_stops_at_its_end():
    # Twelve lines and three heads: one more than the fourteen that show.
    with running() as window:
        window.click(window.named(KEY))
        bar = window.named("Every declared register, position")
        assert (bar.value, window.has("Links · 4")) == ("0", True)
        assert not window.has("/output/3/reflevel")
        window.scroll(window.named("/output/1/volume"), up=False)
        assert window.named("Every declared register, position").value == "1"
        assert not window.has("Links · 4")
        assert window.has("/output/3/reflevel")
        window.scroll(window.named("/output/1/volume"), up=True)
        assert window.named("Every declared register, position").value == "0"


def test_the_window_follows_what_a_hand_sets_on_the_example_interface():
    # The example's signal stands at one moment; the desk is looked at as time passes.
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("Monitors volume"), double=True)
        assert window.named("Monitors volume").value == "0.0"
        reads(window, "/output/1/volume", "desk -10.0, interface 0.0, Differs · kept by REMEMBER")


def test_the_desk_menu_opens_the_window_with_a_filter_chosen():
    with running() as window:
        window.click(window.named("Desk menu"))
        window.click(window.named("Desk menu: Show not reported"))
        assert window.named("Show Not reported").checked is True
        assert [window.has(path) for path in ("/playback/1/stereo", "/input/1/gain")] == [
            True, False]


ROUTING = """\
[device]
name = Fireface UCX II

[input:1]
gain = 30.0

[input:2]
gain = 20.0

[route:main]
playback = 1/2
output = 1/2
level = 0.0
volume = -12.0
"""


def test_before_an_interface_the_window_follows_the_file_and_what_the_interface_says():
    backend = Desk(short_directory() / "control")
    folder = short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING)
    try:
        with live(backend.path, os.getpid(), environment={"OSCMIX_CONFIG": str(conf)}) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            window.click(window.named(KEY))
            assert window.named("Desk file").value == str(conf)
            # The interface says the gain and the volumes; it reports no
            # second gain, and never a playback cell or a playback link.
            assert reads(window, SUM, "0 differ · 1 missing · 2 not reported"
                                      " · 4 match")
            assert window.named("/input/2/gain").value == "desk 20.0, interface -, Missing"
            # With AutoSet off the gain is the desk's to pin; while the
            # interface has not said so, AutoSet may own it.
            backend.say("/input/1/gain", "f", 25.0)
            reads(window, "/input/1/gain", "desk 30.0, interface 25.0, Differs · kept by AutoSet")
            backend.say("/input/1/autoset", "i", 0)
            reads(window, SUM, "1 differ · 1 missing · 2 not reported · 3 match")
            assert window.named("/input/1/gain").value == (
                "desk 30.0, interface 25.0, Differs · PIN")
            # The file changes: the window follows within a look.
            conf.write_text(ROUTING.replace("gain = 30.0", "gain = 25.0"))
            reads(window, SUM, "0 differ · 1 missing · 2 not reported · 4 match")
            conf.write_text("[device]\nname = Fireface UCX II\n\n[input:1]\ngain = loud\n")
            wait_for(lambda: window.named("Desk name").value == "None", timeout=SAYS)
            assert window.named("Every declared register, none").value.startswith(
                "The desk cannot be read: [input:1] gain")
            # Looking at the desk wrote nothing.
            assert backend.written() == []
    finally:
        backend.close()

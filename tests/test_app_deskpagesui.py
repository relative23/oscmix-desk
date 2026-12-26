"""The desk window's two other pages in the app's window, without a
display: two desks against each other and the check of the desk's files,
on the example desk and before a scripted backend with desk files of a
test's own. Nothing here writes to the interface."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, KEY = "Desk", "Desk window"
POINTED = "What follows"
INTERFACE, COMPARE, CHECK = "Desk page Interface", "Desk page Compare", "Desk page Check"
FIRST, SECOND = "First desk to compare", "Second desk to compare"
COMPARED, CHECKED = "Desks compared", "Desk files check"
#: The colours of the check's lamp (Theme.ok, Theme.bad), and of a line's
#: dot for a register a switch changes and one it leaves (Theme.wait, fg-3).
OK, BAD = (0x57, 0xC9, 0x8F), (0xFF, 0x5F, 0x55)
#: A refusal in the list is drawn in Theme.bad: 394 pixels of it, measured
#: on 2026-12-12; a plain empty list has none.
RED_TEXT = 150
CHANGED, LEFT = (0xF2, 0xC1, 0x4E), (0xA9, 0xB1, 0xBB)


def lamp(window):
    """The colour at the middle of the lamp before what the check came to."""
    head = window.named(CHECKED)
    return window.picture().pixel(round(head.x + 4), round(head.y + head.height / 2))


def dot(window, name):
    """The colour at the middle of a line's dot."""
    line = window.named(name)
    return window.picture().pixel(round(line.x + 404 + 4), round(line.y + 10))


def red(window, name):
    """How many pixels of a part are drawn in Theme.bad."""
    part = window.named(name)
    picture = window.picture()
    return sum(picture.pixel(x, y) == BAD
               for x in range(round(part.x), round(part.right))
               for y in range(round(part.y), round(part.bottom)))


def test_the_page_keys_hold_two_desks_against_each_other_and_check_the_files():
    with running() as window:
        window.click(window.named(KEY))
        assert window.named(INTERFACE).checked is True
        size = window.named(TITLE).height
        window.click(window.named(COMPARE))
        assert [window.named(name).checked for name in (INTERFACE, COMPARE, CHECK)] == [
            False, True, False]
        assert window.named(TITLE).height == size
        # The desk in effect against the one beside it, without the device.
        assert [window.named(name).value for name in (FIRST, SECOND, COMPARED)] == [
            "routing.conf", "late", "8 differ; no device access"]
        assert window.has("Show All") is False
        assert (window.has("Two desks against each other"),
                window.has("Every declared register")) == (True, False)
        line = window.named("/output/1/volume")
        assert (line.value, line.description) == (
            "routing.conf -10.0, late -30.0, Changes",
            "A switch from the first desk to the second writes the second value.")
        assert window.named("/input/3/hi-z").value == "routing.conf on, late -, Left as it is"
        assert window.named("Columns").value == "Register, routing.conf, late, On a switch"
        assert (dot(window, "/output/1/volume"), dot(window, "/input/3/hi-z")) == (
            CHANGED, LEFT)
        window.click(window.named("/input/3/hi-z"))
        assert window.named(POINTED).value == (
            "The second desk leaves it alone: after a switch the first value stays.")
        # Both sides on one desk: nothing differs.
        window.click(window.named(SECOND))
        window.click(window.named(SECOND + " routing.conf \u00b7 in effect"))
        assert window.named(SECOND).value == "routing.conf"
        assert window.named(COMPARED).value == "0 differ; no device access"
        assert window.named("Two desks against each other, none").value == (
            "The two desks set the same registers to the same values")
        window.click(window.named(CHECK))
        assert window.named(CHECKED).value == (
            "Configuration check passed (2 files); no device access")
        assert window.named(TITLE).height == size
        assert [window.named(name).value for name in ("routing.conf", "profiles/late.conf")] \
            == ["Valid", "Valid"]
        assert lamp(window) == OK
        assert window.named("Columns").value == "File, Check"
        assert window.has("The desk's files") is True
        assert window.has(COMPARED) is False
        window.click(window.named(INTERFACE))
        assert window.named("Show All").checked is True
        assert window.named("/output/1/volume").value.startswith("desk -10.0, interface ")
        assert window.named("Columns").value == "Register, Desk, Interface, State"


def test_the_comparison_fits_the_smallest_window_with_its_list_whole():
    with running(width=840, height=672) as window:
        window.click(window.named(KEY))
        window.click(window.named(COMPARE))
        frame = window.named(TITLE)
        assert frame.y >= window.named("Toolbar").bottom
        assert frame.right <= window.width
        assert frame.bottom <= window.named("Status bar").y
        assert window.named(COMPARE).right <= frame.right
        assert window.named(COMPARED).right <= frame.right
        assert window.named(FIRST).right < window.named(SECOND).x
        assert window.named(SECOND).right < window.named(COMPARED).x
        line = window.named("/output/3/reflevel")
        assert window.named(COMPARED).bottom < line.y
        assert line.bottom < window.named(POINTED).y < frame.bottom


def test_the_desk_menu_opens_the_window_at_the_comparison_and_at_the_check():
    with running() as window:
        window.click(window.named("Desk menu"))
        window.click(window.named("Desk menu: Compare two desks\u2026"))
        assert window.named(COMPARE).checked is True
        assert window.named(COMPARED).value == "8 differ; no device access"
        window.click(window.named("Desk menu"))
        window.click(window.named("Desk menu: Check the desk's files\u2026"))
        assert window.named(CHECK).checked is True
        assert window.has("profiles/late.conf") is True
        # A filter of the menu goes back to the desk against the interface.
        window.click(window.named("Desk menu"))
        window.click(window.named("Desk menu: Show pinned"))
        assert (window.named(INTERFACE).checked, window.named("Show Pinned").checked) == (
            True, True)


ROUTING = """\
[device]
name = Fireface UCX II

[input:1]
gain = 30.0

[route:main]
playback = 1/2
output = 1/2
level = 0.0
volume = -12.0
"""

QUIET = """\
[route:main]
playback = 1/2
output = 1/2
level = -6.0
volume = -12.0
"""


def test_before_an_interface_the_pages_follow_the_desk_s_files_and_write_nothing():
    backend = Desk(short_directory() / "control")
    folder = short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING)
    (folder / "profiles").mkdir()
    (folder / "profiles" / "quiet.conf").write_text(QUIET)
    try:
        with live(backend.path, os.getpid(), environment={"OSCMIX_CONFIG": str(conf)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            window.click(window.named(KEY))
            window.click(window.named(COMPARE))
            assert reads(window, COMPARED, "2 differ; no device access")
            assert window.named("/mix/1/playback/1").value == (
                "routing.conf 0.0 C, quiet -6.0 C, Changes")
            assert window.named("/input/1/gain").value == (
                "routing.conf 30.0, quiet -, Left as it is")
            window.click(window.named(CHECK))
            assert reads(window, CHECKED, "Configuration check passed (2 files);"
                                          " no device access")
            # A profile that breaks is refused within a look, in red.
            (folder / "profiles" / "broken.conf").write_text("[output:5]\nvolume = loud\n")
            reads(window, CHECKED, "Configuration check refused")
            assert window.named("The desk's files, none").value == (
                "profiles/broken.conf: [output:5] volume: 'loud' is not a number in dB")
            wait_for(lambda: lamp(window) == BAD, timeout=SAYS)
            assert red(window, "The desk's files, none") > RED_TEXT
            window.click(window.named(COMPARE))
            window.click(window.named(SECOND))
            window.click(window.named(SECOND + " broken"))
            assert window.named("Two desks against each other, none").value == (
                "The desk cannot be read: [output:5] volume: 'loud' is not a number in dB")
            # Comparing and checking wrote nothing.
            assert backend.written() == []
    finally:
        backend.close()

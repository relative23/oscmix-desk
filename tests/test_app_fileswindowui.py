"""The window of the recorder's files in the app's window, without a
display: on the example desk, and before a scripted backend with a
long list that keeps what the app writes."""

import itertools
import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE = "Recorder files"
KEY = "Recorder files window"
INK, DIM, ACCENT = (235, 239, 243), (169, 177, 187), (106, 170, 240)
FIRST = "Stop the recorder first"


@pytest.fixture
def window():
    with running() as shown:
        shown.click(shown.named(KEY))
        yield shown


def worn(window, name, colour):
    """How many places of an element wear a colour now."""
    part, picture = window.named(name), window.picture()
    return sum(picture.pixel(x, y) == colour
               for y in range(int(part.y), int(part.bottom))
               for x in range(int(part.x), int(part.right)))


def said(window):
    return window.named("Status message").value


def test_the_key_in_the_recorder_s_heading_opens_the_window_and_closes_it():
    with running() as window:
        assert not window.has(TITLE)
        assert window.named(KEY).checked is False
        window.click(window.named(KEY))
        frame = window.named(TITLE)
        assert window.named(KEY).checked is True
        assert frame.x >= 0
        assert frame.y >= window.named("Toolbar").bottom
        assert frame.right <= window.width
        assert frame.bottom <= window.named("Status bar").y
        window.click(window.named(KEY))
        assert not window.has(TITLE)
        assert window.named(KEY).checked is False


def test_a_press_brings_the_window_before_another_and_its_title_s_key_closes_it():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("Preferences window"))
        frame, other = window.named(TITLE), window.named("Preferences")
        assert (frame.description, other.description) == ("", "in front")
        # The other window's title lies over the list, between two columns.
        spot = int(other.x) + 70, int(other.y) + 16
        line = window.named("UCX_0006.wav")
        assert line.x + 150 < spot[0] < line.x + 200
        assert line.y < spot[1] < line.bottom
        title = sum(window.picture().pixel(*spot))
        window.click(window.named(TITLE + " title bar"))
        assert (window.named(TITLE).description, window.named("Preferences").description) == (
            "in front", "")
        # The same spot now shows the list's card, which is lighter than a title.
        assert sum(window.picture().pixel(*spot)) > title + 60
        window.click(window.named("Close " + TITLE))
        assert not window.has(TITLE)
        assert window.named(KEY).checked is False
        assert window.named("Preferences").description == "in front"


def test_a_line_of_the_device_menu_opens_the_window():
    with running() as window:
        window.click(window.named("Device menu"))
        window.click(window.named("Device menu: Recorder files\u2026"))
        assert window.has(TITLE)
        assert window.named(KEY).checked is True


def test_the_window_stands_wholly_in_the_smallest_window():
    with running(960, 768) as window:
        window.click(window.named(KEY))
        frame = window.named(TITLE)
        assert frame.x >= 0
        assert frame.right <= 960
        assert frame.y >= window.named("Toolbar").bottom
        assert frame.bottom <= window.named("Status bar").y


def test_the_list_tells_every_file_of_the_medium_a_line_each(window):
    lines = [window.named(name) for name in ("UCX_0005.wav", "UCX_0006.wav", "UCX_0007.wav")]
    assert [line.value for line in lines] == [
        "3:42, 48 kHz, 12 ch", "11:05, 48 kHz, 12 ch", "0:58, 48 kHz, 8 ch"]
    assert [line.checked for line in lines] == [False, False, True]
    card = window.named("Files on the medium")
    for above, below in itertools.pairwise(lines):
        assert below.y - above.y == 20
        assert (below.x, below.width, below.height) == (above.x, above.width, 20)
    assert card.x < lines[0].x
    assert lines[0].right < card.right
    assert card.y + 36 < lines[0].y
    # The list has room for four lines at least; under it stand the line
    # of the note and the card's edge.
    assert card.bottom - lines[-1].bottom == 20 + 18 + 12
    assert window.named("Files on the medium, number").value == "3 files"
    # Three files need no bar, and the wheel has nothing to move.
    assert not window.has("Files on the medium, position")
    window.scroll(lines[1], up=False)
    assert window.named("UCX_0005.wav").y == lines[0].y


def test_the_window_tells_in_what_order_the_interface_plays(window):
    assert window.named("Recorder play mode").value == "Single"
    assert window.named("Recorder next file").value == "None"
    order, files = window.named("Order of play"), window.named("Files on the medium")
    assert order.y >= files.bottom
    assert (order.x, order.width) == (files.x, files.width)
    assert order.bottom < window.named(TITLE).bottom


def test_the_chosen_file_s_line_wears_the_lamp_and_the_others_do_not(window):
    assert worn(window, "UCX_0007.wav", ACCENT) > 10
    assert worn(window, "UCX_0005.wav", ACCENT) == 0
    assert worn(window, "UCX_0006.wav", ACCENT) == 0


def test_a_press_on_a_line_asks_the_recorder_for_that_file(window):
    window.click(window.named("UCX_0005.wav"))
    assert said(window) == "Asked the recorder for UCX_0005"
    assert window.named("UCX_0005.wav").checked is True
    assert window.named("UCX_0007.wav").checked is False
    assert worn(window, "UCX_0005.wav", ACCENT) > 10
    assert worn(window, "UCX_0007.wav", ACCENT) == 0
    # The side column tells the same file.
    assert window.named("Recorder file").value == "UCX_0005 · 3:42, 48 kHz · 12 ch"
    # A press on the chosen file asks nothing.
    window.click(window.named("UCX_0005.wav"))
    assert said(window) == "UCX_0005 is the chosen file"


def test_no_other_file_is_chosen_while_the_recorder_plays(window):
    note = window.named("Files on the medium, note")
    assert note.value == ""
    assert worn(window, "UCX_0005.wav", INK) > 20
    window.click(window.named("Play"))
    # The lines of the other files stand dimmed, the chosen one does not,
    assert worn(window, "UCX_0005.wav", INK) == 0
    assert worn(window, "UCX_0005.wav", DIM) > 20
    assert worn(window, "UCX_0007.wav", INK) > 20
    # the window says why, and a press says it in the status bar.
    assert window.named("Files on the medium, note").value == FIRST
    window.click(window.named("UCX_0005.wav"))
    assert said(window) == FIRST
    assert window.named("UCX_0007.wav").checked is True
    window.click(window.named("Stop"))
    assert window.named("Files on the medium, note").value == ""
    assert worn(window, "UCX_0005.wav", INK) > 20


def takes(count, chosen, state=(5, "Stopped")):
    """A recorder with so many takes on its medium, each named by its number."""
    said = [("/durec/status", "is", state), ("/durec/numfiles", "i", (count,)),
            ("/durec/file", "i", (chosen,))]
    said += [("/durec/name", "is", (at, "TAKE%04d" % (at + 1))) for at in range(count)]
    return Desk(short_directory() / "control", reports=(dump(*said),))


def shown(window):
    """The numbers of the takes whose lines show, from the top."""
    lines = sorted(window.of_kind("FileRow"), key=lambda line: line.y)
    return [int(line.label[4:8]) for line in lines]


def test_a_long_list_shows_twelve_lines_around_the_chosen_file_and_moves_by_wheel_and_bar():
    desk = takes(40, 20)
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Recorder file", "TAKE0021")
            window.click(window.named(KEY))
            assert shown(window) == list(range(15, 27))
            assert window.named("TAKE0021.wav").checked is True
            assert window.named("Files on the medium, number").value == "40 files"
            bar = window.named("Files on the medium, position")
            assert bar.value == "14"
            first = window.named("TAKE0015.wav")
            assert (bar.y, bar.height) == (first.y, 240)
            # Twelve lines fill the list's room.
            card = window.named("Files on the medium")
            assert card.bottom - window.named("TAKE0026.wav").bottom == 18 + 12
            assert first.right <= bar.x
            # A turn of the wheel moves the list by six lines; it stops at its end.
            window.scroll(window.named("TAKE0018.wav"), up=False)
            assert shown(window) == list(range(21, 33))
            assert window.named("Files on the medium, position").value == "20"
            window.scroll(window.named("TAKE0024.wav"), up=False)
            window.scroll(window.named("TAKE0032.wav"), up=False)
            assert shown(window) == list(range(29, 41))
            window.scroll(window.named("TAKE0032.wav"), up=True)
            assert shown(window) == list(range(23, 35))
            # The bar moves it by the part of its length the hand moves: a
            # quarter of its 240 px is ten of the forty lines.
            bar = window.named("Files on the medium, position")
            window.drag(bar, bar.x + 3, bar.y + bar.height / 2 - 60)
            assert shown(window) == list(range(13, 25))
            assert window.named("Files on the medium, position").value == "12"
            # Moving the list asked nothing of the interface. A press does.
            assert desk.written() == []
            window.click(window.named("TAKE0013.wav"))
            wait_for(lambda: len(desk.written()) == 1)
            assert desk.written() == [("/durec/file", "i", (12,))]
            assert said(window) == "Asked the recorder for TAKE0013"
            # The list stays where the hand put it, and marks what the interface says.
            desk.say("/durec/file", "i", 12)
            wait_for(lambda: window.named("TAKE0013.wav").checked)
            assert shown(window) == list(range(13, 25))
            # Asked for the file after it by the side column's key, the list follows again.
            window.click(window.named("Next file"))
            wait_for(lambda: len(desk.written()) == 2)
            assert desk.written()[1] == ("/durec/file", "i", (13,))
            desk.say("/durec/file", "i", 13)
            wait_for(lambda: window.named("TAKE0014.wav").checked)
            assert shown(window) == list(range(8, 20))
    finally:
        desk.close()


def test_without_a_medium_the_list_says_so_and_has_no_line():
    desk = takes(3, 0, state=(0, "No Media"))
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Recorder state", "No Media")
            window.click(window.named(KEY))
            none = window.named("Files on the medium, none")
            assert (none.value, none.height) == ("No medium", 80)
            assert window.of_kind("FileRow") == []
            assert window.named("Files on the medium, number").value == ""
            assert window.named("Recorder next file").value == "Not reported"
            # A medium comes: the list fills.
            desk.say("/durec/status", "is", 5, "Stopped")
            wait_for(lambda: len(window.of_kind("FileRow")) == 3)
            assert not window.has("Files on the medium, none")
    finally:
        desk.close()

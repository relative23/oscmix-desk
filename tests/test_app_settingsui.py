"""The window "Desk settings", without a display: every page of the form
worked by pointer and keys on the example desk, its lines beside the text
they change, the question about 48V, the lists that open up or down, the
window at the smallest size; and, before a scripted backend, a desk on disk
a test made, where a save replaces the file and writes nothing to the
interface."""

import os
from itertools import pairwise

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_deskfilesui import END, PANE, typed
from test_app_deskline import ROUTING
from test_app_desklineui import INKED, STATUS, ink
from test_app_liveui import SAYS, Desk, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, STATE = "Desk settings", "State of the settings"
CHECK, SAVE = "Check the settings", "Save the settings"
REVERT, RESTORE = "Revert the settings to the file on disk", "Take the changes back"
RELOAD, TEXT = "Have the service read the settings", "Show the file as text"
FILE, NOTE, BAR = "File of the settings", "About this page", "Settings, position"
PAGES = ("Desk", "Pins", "Mirrors", "Remote control", "Service")
#: A line of each page.
LINES = ("Clock source", "Input gain", "Output 1/2", "UDP port", "USB ID")
BACKSPACE = chr(8)


def opened(window, page="Desk"):
    window.click(window.named("Desk menu"))
    window.click(window.named("Desk menu: Desk settings\u2026"))
    if page != "Desk":
        turned(window, page)


def turned(window, page):
    window.click(on_the_form(window, "Settings page " + page))
    wait_for(lambda: LINES[PAGES.index(page)] in parts(window), timeout=SAYS)


def parts(window):
    """What stands in the window of the settings, by its accessible names."""
    return {part.label: part for part in window.within(window.named(TITLE))
            if part.label and part.role}


def on_the_form(window, label):
    """A control of the form whose name another part of the window has, too."""
    return window.inside(window.named(TITLE), label)


def picked(window, line, word):
    window.click(window.named(line))
    window.click(window.named("%s %s" % (line, word)))


def test_every_page_shows_its_lines_and_what_it_is_about():
    with running() as window:
        opened(window)
        assert window.named(TITLE).description == "in front"
        for page, line in zip(PAGES, LINES, strict=True):
            turned(window, page)
            shown = parts(window)
            assert shown["Settings page " + page].checked
            assert [other for other in LINES if other in shown] == [line]
            assert len(shown[NOTE].value) > 40
            assert shown[FILE].value == "routing.conf"
            # The remote control and the service are routing.conf's alone.
            assert shown[FILE].enabled is (page not in ("Remote control", "Service"))


def test_a_choice_stands_in_the_text_and_is_checked_saved_and_taken_back():
    with running() as window:
        opened(window)
        assert ink(window, SAVE) == 0
        picked(window, "Clock source", "Word Clock")
        assert reads(window, "Clock source", "Word Clock")
        assert reads(window, STATE, "Edited, not saved")
        assert ink(window, SAVE) > INKED
        window.click(window.named(CHECK))
        assert reads(window, STATE, "Checked: it loads, and so does the profile read onto it")
        window.click(window.named(REVERT))
        assert reads(window, "Clock source", "Not set")
        window.click(window.named(RESTORE))
        assert reads(window, "Clock source", "Word Clock")
        window.click(window.named(SAVE))
        said = "Example: routing.conf holds the edit now; no file was written"
        assert reads(window, STATE, said)
        assert window.named(STATUS).value == said
        assert ink(window, SAVE) == 0

        window.click(window.named(TEXT))
        assert window.named("Desk files").description == "in front"
        assert window.named(PANE).value.endswith("\n[clock]\nsource = Word Clock\n")


def test_another_file_of_the_form_is_chosen_above_it():
    with running() as window:
        opened(window)
        picked(window, "Base", "Silence everything else")
        picked(window, FILE, "profiles/late.conf")
        assert reads(window, FILE, "profiles/late.conf")
        assert window.named("Base").value == "Keep the rest as it is"
        turned(window, "Service")
        assert reads(window, FILE, "routing.conf")
        turned(window, "Desk")
        assert window.named("Base").value == "Silence everything else"


def test_the_remote_control_is_switched_and_typed():
    with running() as window:
        opened(window, "Remote control")
        switch = on_the_form(window, "Remote control")
        assert switch.checked is False
        window.click(switch)
        assert wait_for(lambda: on_the_form(window, "Remote control").checked, timeout=SAYS)
        window.click(window.named("Clients"))
        # As a hand types it: a space at the end of what is there stays.
        typed(window, "10.0.0.2, 10.0.0.3:9000")
        assert reads(window, "Clients", "10.0.0.2, 10.0.0.3:9000")
        window.click(window.named(CHECK))
        assert reads(window, STATE, (
            "Refused: [remote] clients: 10.0.0.2 cannot reach 127.0.0.1; set listen to an address "
            "of this machine it can reach, or to 0.0.0.0 for all of them"))
        window.click(window.named("Clients"))
        window.key(END)
        for _ in range(23):
            window.key(BACKSPACE)
        reads(window, "Clients", "")
        # A comment's sign is not taken, and the field says so.
        typed(window, "127.0.0.1:9000 # me")
        window.click(window.named("UDP port"))
        assert reads(window, "Clients", "127.0.0.1:9000  me")
        typed(window, "9100")
        assert reads(window, "UDP port", "9100")
        window.click(window.named(TEXT))
        assert window.named(PANE).value.endswith(
            "\n[remote]\nenabled = on\nclients = 127.0.0.1:9000  me\nlisten = 127.0.0.1:9100\n")


def test_48v_by_a_client_is_asked_first():
    with running() as window:
        opened(window, "Remote control")
        window.click(window.named("48V by a client"))
        assert reads(window, STATE, (
            "Let a client switch 48V? It acts at once and without a question. 48V can damage a "
            "ribbon microphone or a line source"))
        assert window.named("48V by a client").checked is False
        assert CHECK not in parts(window)
        window.click(window.named("Leave the settings as they are"))
        reads(window, STATE, "")
        assert window.named("48V by a client").checked is False
        window.click(window.named("Clients"))  # another control: no double press
        window.click(window.named("48V by a client"))
        window.click(window.named("Allow 48V by a client"))
        assert reads(window, STATE, "Edited, not saved")
        assert window.named("48V by a client").checked is True


def test_a_long_page_is_turned_by_the_wheel_and_by_its_bar():
    with running() as window:
        opened(window, "Mirrors")
        first, last = "Output 1/2", "Output 20 alone"
        top, check = window.named(first).y, window.named(CHECK).y
        assert window.named(BAR).value == "0"
        assert last not in parts(window), "it stands under the room"
        window.scroll(window.named(first), up=False)
        assert window.named(first).y < top
        for _ in range(8):
            window.scroll(window.named(BAR), up=False)
        assert window.named(BAR).value == "18"
        assert window.named(last).bottom < check
        # A line that came up is worked where it stands, and its list opens
        # upward, over the lines and inside the window.
        window.click(window.named(last))
        window.click(window.named(last + " Output 5"))
        assert reads(window, last, "Output 5")
        bar = window.named(BAR)
        window.drag(bar, bar.x + 3, bar.y - 40)
        assert window.named(BAR).value == "0"
        assert window.named(first).y == top
        # Another page begins at its head.
        for _ in range(8):
            window.scroll(window.named(BAR), up=False)
        turned(window, "Pins")
        assert window.named(BAR).value == "0"
        turned(window, "Desk")
        assert BAR not in parts(window)


#: Theme.accent-warm, the lamp of a list's chosen line.
LAMP = (0xF0, 0x9A, 0x4A)


def lamps(window):
    """The rows of the picture with a chosen line's lamp."""
    picture, form = window.picture(), window.named(TITLE)
    left = round(window.named("Output 1/2").x)
    return [y for y in range(round(form.y), round(form.bottom))
            if any(all(abs(one - other) <= 24 for one, other in zip(
                picture.pixel(x, y), LAMP, strict=True)) for x in range(left, left + 24))]


@pytest.mark.parametrize(("line", "below"), [("Output 1/2", True), ("Output 2 alone", False)])
def test_a_list_opens_where_it_has_room(line, below):
    with running() as window:
        opened(window, "Mirrors")
        assert lamps(window) == []
        control = window.named(line)
        window.click(control)
        rows = lamps(window)
        assert rows, "the list shows which line holds"
        assert (min(rows) > control.bottom) is below
        assert (max(rows) < control.y) is not below


def test_the_window_fits_the_smallest_one():
    with running(width=960, height=768) as window:
        opened(window, "Remote control")
        window.click(window.named("Send the meters"))
        frame, status = window.named(TITLE), window.named(STATUS)
        assert frame.x >= 0
        assert frame.right <= 960
        assert frame.bottom <= status.y
        names = (*("Settings page " + page for page in PAGES), FILE, NOTE, "UDP port", "Clients",
                 STATE, CHECK, SAVE, REVERT, RELOAD, TEXT)
        shown = parts(window)
        for name, part in ((name, shown[name]) for name in names):
            assert frame.x < part.x, name
            assert part.right < frame.right, name
            assert frame.y < part.y, name
            assert part.bottom < frame.bottom, name
        keys = [shown[name] for name in names[names.index(CHECK):]]
        assert all(one.right < other.x for one, other in pairwise(keys))
        assert shown[STATE].bottom <= shown[CHECK].y


def test_before_a_scripted_backend_a_save_replaces_the_file_and_a_reload_is_asked():
    backend = Desk(short_directory() / "control")
    folder, locks = short_directory(), short_directory()
    conf = folder / "routing.conf"
    conf.write_bytes(ROUTING.encode())
    try:
        with live(backend.path, os.getpid(), environment={
                "OSCMIX_CONFIG": str(conf), "OSCMIX_LOCK_DIR": str(locks)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            before = backend.written()
            opened(window, "Remote control")
            window.click(on_the_form(window, "Remote control"))
            window.click(window.named(SAVE))
            assert reads(window, STATE, (
                "Saved routing.conf: oscmix.service uses it once it reads its desk again"))
            assert conf.read_text() == ROUTING + "\n[remote]\nenabled = on\n"
            # What another program writes is shown while no hand edits.
            conf.write_text(ROUTING + "\n[remote]\nenabled = on\nmeters = no\n")
            wait_for(lambda: not window.named("Send the meters").checked, timeout=SAYS)
            assert window.named("Send the meters").checked is False
            # The reload is asked for in this window and put away here.
            window.click(window.named(RELOAD))
            wait_for(lambda: "Reload" in parts(window), timeout=SAYS)
            assert "oscmix.service" in window.named(STATE).value
            window.click(window.named("Leave the settings as they are"))
            assert "Reload" not in parts(window)
            assert backend.written() == before
    finally:
        backend.close()

"""The Desk window's page of what the desk does not say, in the app's window
without a display: on the example desk, and before a scripted backend with a
desk file of a test's own, where a value and a send set in the app end in the
file and nothing else changes there."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_desklineui import INKED, ROUTING, ink
from test_app_liveui import SAYS, Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, KEY, PAGE = "Desk", "Desk window", "Desk page Add"
POINTED, OPERATION, STATUS = "What follows", "Desk operation", "Status message"
SHOW = "Show of what the desk does not say "
ADD = "Add the chosen line to the desk"
HEADROOM = "/input/1/autolevel/headroom"


def chosen(window, name):
    """Whether a line has the accent's ground: at its left end blue leads
    red by 33 to 34 there and by 11 to 12 elsewhere, measured on 2026-12-23."""
    line = window.named(name)
    red, _green, blue = window.picture().pixel(
        round(line.x + 3), round(line.y + line.height / 2))
    return blue - red > 22


def opened(window, shown):
    window.click(window.named(KEY))
    window.click(window.named(PAGE))
    window.click(window.named(SHOW + shown))


def test_a_line_and_a_whole_section_are_added_on_the_example():
    with running() as window:
        opened(window, "Inputs")
        assert ink(window, ADD) == 0
        window.click(window.named(ADD))
        assert window.named(STATUS).value == (
            "Press a line of the list or the head of a section first")
        window.click(window.named(HEADROOM))
        window.click(window.named(POINTED))
        assert chosen(window, HEADROOM)
        assert not chosen(window, "/input/1/autolevel")
        assert window.named(POINTED).value == (
            "One entry chosen. Add writes it into the desk's file.")
        assert ink(window, ADD) > INKED
        window.click(window.named(ADD))
        assert window.named(OPERATION).value == (
            "Add headroom = 6.0 under [autolevel:input:1] to routing.conf? What the file says "
            "now stays as it is; oscmix.service uses the addition once it reads its desk again.")
        window.click(window.named("Add to routing.conf"))
        reads(window, OPERATION, "Example: Added [autolevel:input:1] headroom = 6.0 to "
                                 "routing.conf; no file was written")
        assert not window.has(HEADROOM)

        # A screen reader chooses the head as a pointer does.
        window.act(window.named("[autolevel:input:1] \u00b7 3"))
        window.click(window.named(POINTED))
        assert chosen(window, "[autolevel:input:1] \u00b7 3")
        window.click(window.named(ADD))
        window.click(window.named("Add to routing.conf"))
        reads(window, OPERATION, "Example: Added 3 entries to routing.conf; no file was written")


def test_the_page_fits_the_smallest_window():
    with running(width=840, height=672) as window:
        opened(window, "Others")
        assert [window.named(SHOW + name).checked for name in ("Set in this app", "Others")] == [
            False, True]
        frame = window.named(TITLE)
        for name in (PAGE, "Desk page Interface", SHOW + "Set in this app", SHOW + "Others", ADD,
                     POINTED):
            part = window.named(name)
            assert frame.x < part.x
            assert part.right < frame.right
            assert frame.y < part.y
            assert part.bottom < frame.bottom
        assert window.named(SHOW + "Others").bottom <= window.named("[clock] \u00b7 4").y


def test_what_was_set_in_the_app_ends_in_the_file_before_a_scripted_backend():
    backend = Desk(short_directory() / "control", reports=(dump(),))
    folder = short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING)
    try:
        with live(backend.path, os.getpid(), environment={"OSCMIX_CONFIG": str(conf)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            window.click(window.named("Mic 2 mute"))
            # The interface says the mute at the next read, and no sooner.
            backend.peer.reports = (dump(("/input/2/mute", "i", (1,))),)
            for _ in range(3):
                window.scroll(window.named("Playback 3/4 send"), up=True)
            wait_for(lambda: backend.written()[-1:] == [("/mix/1/playback/3", "fi", (-64.0, 0))],
                     timeout=SAYS)
            written = backend.written()
            assert {path for path, _tags, _args in written} == {
                "/input/2/mute", "/mix/1/playback/3"}
            window.click(window.named(KEY))
            window.click(window.named(PAGE))
            reads(window, "/input/2/mute", "key mute, interface true, Not in the desk \u00b7 "
                                           "REMEMBER")
            assert window.named("[route:pb3-4-out1-2]").value == (
                "key , interface -64.0 dB, Playback 3/4 to output 1/2")
            window.click(window.named("All that this app has set \u00b7 2"))
            window.click(window.named(ADD))
            assert window.named(OPERATION).value.startswith(
                "Add 2 values and routes to routing.conf?")
            window.click(window.named("Add to routing.conf"))
            reads(window, OPERATION, "Added 2 entries to routing.conf; oscmix.service uses it "
                                     "once it reads its desk again")
            assert conf.read_text() == ROUTING + (
                "\n[route:pb3-4-out1-2]\nplayback = 3/4\noutput = 1/2\nlevel = -64.0\n"
                "\n[input:2]\nmute = true\n")
            assert sorted(os.listdir(folder)) == ["routing.conf"]
            assert backend.written() == written
    finally:
        backend.close()

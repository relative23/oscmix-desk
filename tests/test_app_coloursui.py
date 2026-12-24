"""The colours of the strips before a scripted backend, in the app's window
without a display: the desk's file states one, a hand chooses another, and
the next start and a change of the file each find the right one."""

import os

import pytest
from app_window import AVAILABLE, REASON, live
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, leave, reads
from test_app_stripmenuui import choose, shades

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

ROUTING = """[device]
name = Fireface UCX II

[input:1]
colour = red
"""


def strongest(window):
    """Which of red, green and blue the plate of the first microphone is
    made of most: none on a strip without a mark, which is grey."""
    plate, _ground = shades(window, "Mic 1")
    first, second = sorted(plate, reverse=True)[:2]
    return ("red", "green", "blue")[plate.index(first)] if first > second + 30 else ""


def test_a_strip_wears_the_files_colour_the_hands_and_the_files_next_one():
    folder = short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING.replace("colour = red\n", ""))
    environment = {"OSCMIX_CONFIG": str(conf), "XDG_CONFIG_HOME": str(short_directory())}
    backend = Desk(short_directory() / "control")
    try:
        with live(backend.path, os.getpid(), environment=environment) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            assert strongest(window) == ""
            # The file is saved while the app runs, with no window of the desk open.
            conf.write_text(ROUTING)
            wait_for(lambda: strongest(window) == "red", timeout=SAYS)
            choose(window, "Mic 1 select", "Colour blue")
            assert strongest(window) == "blue"
            assert leave(window) == 0
        assert backend.written() == []
    finally:
        backend.close()
    backend = Desk(short_directory() / "control")
    try:
        with live(backend.path, os.getpid(), environment=environment) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            wait_for(lambda: strongest(window) == "blue", timeout=SAYS)
            conf.write_text(ROUTING.replace("red", "green"))
            wait_for(lambda: strongest(window) == "green", timeout=SAYS)
            assert conf.read_text() == ROUTING.replace("red", "green")
            assert backend.written() == []
    finally:
        backend.close()

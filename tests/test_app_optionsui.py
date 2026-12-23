"""The clock and the hardware options in the running device window: a list
and a switch by the pointer and by the keyboard, the question before a
value that can stop the sound, and a list that stays open while the
interface goes on saying what it says.
"""

import os
import time

import pytest
from app_window import AVAILABLE, REASON, live, running
from support import short_directory
from test_app_liveui import Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

RETURN = "\n"
QUESTION = ("Take the clock from Optical? Without a clock at that input the sound stops or "
            "crackles until another source is chosen.")
SAID = (("/clock/source", "is", (0, "Internal")), ("/clock/wckout", "i", (0,)),
        ("/hardware/lockkeys", "is", (0, "Off")), ("/hardware/dspload", "i", (27,)))


def option(window, name):
    """A control of the device window, by what it is called."""
    return window.inside(window.named("Device"), name)


def test_a_switch_and_a_list_set_an_option_and_undo_has_no_part_in_it():
    with running(960, 768) as window:
        window.click(window.named("Device window"))
        assert option(window, "Word clock out").checked is False
        window.click(option(window, "Word clock out"))
        assert reads(window, "Status message", "Word clock out: On")
        assert option(window, "Word clock out").checked is True
        window.click(option(window, "Lock keys"))
        window.click(window.named("Lock keys Keys"))
        assert reads(window, "Status message", "Lock keys: Keys")
        assert option(window, "Lock keys").value == "Keys"
        # The keyboard is on the list still: Return opens it again.
        window.key(RETURN)
        assert window.has("Lock keys All")
        window.key(RETURN)
        assert window.named("Undo").enabled is False


def test_a_new_clock_source_is_asked_about_where_there_is_room_for_it():
    with running(960, 768) as window:
        window.click(window.named("Device window"))
        frame = window.named("Device")
        for answer, source in (("Leave the option as it is", "Internal"),
                               ("Set the option", "Optical")):
            window.click(option(window, "Clock source"))
            window.click(window.named("Clock source Optical"))
            asked = window.named(QUESTION)
            assert asked.x > frame.x
            assert asked.right < window.named("DSP").x
            assert asked.y > window.named("Done by this app").bottom
            assert asked.bottom < frame.bottom
            assert option(window, "Clock source").value == "Internal"
            window.click(window.named(answer))
            assert not window.has(QUESTION)
            assert option(window, "Clock source").value == source


def test_before_an_interface_one_word_goes_out_and_an_open_list_stays_open():
    after = dump(*SAID[:2], ("/hardware/lockkeys", "is", (2, "All")), SAID[3])
    backend = Desk(short_directory() / "control", reports=(dump(*SAID),))
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            backend.peer.reports = (after,)
            window.click(window.named("Device window"))
            window.click(option(window, "Lock keys"))
            # The interface says its load all the time: the list is not drawn anew by it.
            backend.say("/hardware/dspload", "i", 31)
            assert reads(window, "DSP load", "31 %")
            window.click(window.named("Lock keys All"))
            assert reads(window, "Lock keys", "All")
            # What the read after it says stands in the window, and nothing else was written.
            assert reads(window, "DSP load", "27 %")
            assert option(window, "Lock keys").value == "All"
            time.sleep(0.3)
            assert backend.written() == [("/hardware/lockkeys", "i", (2,))]
    finally:
        backend.close()

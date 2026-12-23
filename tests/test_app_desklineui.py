"""A line of the desk window chosen by a press, and its two keys, in the
app's window without a display: on the example desk, and before a scripted
backend with a desk file of a test's own, where "Use desk" writes the
desk's value and "Save live" writes the file and nothing else."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, dump, reads

from oscmix_desk_app.deskstate import EFFECTS, PINNED

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, KEY = "Desk", "Desk window"
POINTED, OPERATION, STATUS = "What follows", "Desk operation", "Status message"
USE = "Use the desk's value of the chosen line"
SAVE = "Save the interface's value of the chosen line into the desk"
REFLEVEL = "/output/3/reflevel"
#: The ground of a chosen line (Theme.accent-soft over the card) and of one
#: that is not, at the line's left end inside its edge: measured on
#: 2026-12-12; the card's ground shades by a step from line to line.
CHOSEN, PLAIN = (0x3E, 0x4E, 0x5F), (0x34, 0x39, 0x3F)


def ground(window, name):
    """The colour of a line's ground, as the nearest of the two."""
    line = window.named(name)
    found = window.picture().pixel(round(line.x + 3), round(line.y + line.height / 2))
    for colour in (CHOSEN, PLAIN):
        if all(abs(one - other) <= 3 for one, other in zip(found, colour, strict=True)):
            return colour
    return found


#: A key that may act has 41 and 49 pixels of Theme.fg in its word, a
#: dimmed one none: measured on 2026-12-12.
INKED = 20


def ink(window, name):
    """How many pixels of a key are drawn in Theme.fg, the colour of a key
    that is not dimmed."""
    part = window.named(name)
    picture = window.picture()
    return sum(picture.pixel(x, y) == (0xEB, 0xEF, 0xF3)
               for x in range(round(part.x), round(part.right))
               for y in range(round(part.y), round(part.bottom)))


def test_a_pressed_line_is_chosen_and_both_keys_ask_first_on_the_example():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named(USE))
        assert window.named(STATUS).value == "Press a line of the list first"
        window.scroll(window.named("/input/1/gain"), up=False)
        # Away from the list, where the line under the pointer is lit.
        window.click(window.named(POINTED))
        assert ground(window, REFLEVEL) == PLAIN
        window.click(window.named(REFLEVEL))
        window.click(window.named(POINTED))
        assert window.named(POINTED).value == EFFECTS[PINNED]
        assert ink(window, USE) > INKED
        assert ink(window, SAVE) > INKED
        assert (ground(window, REFLEVEL), ground(window, "/input/1/gain")) == (CHOSEN, PLAIN)

        window.click(window.named(USE))
        assert window.named(OPERATION).value == (
            "Set /output/3/reflevel to the desk's +13dBu? The interface holds +4dBu. The app "
            "writes /output/3/reflevel and /output/4/reflevel; Undo takes it back.")
        assert window.named(USE).enabled is False
        window.click(window.named("Set on the interface"))
        assert window.named(OPERATION).value == (
            "The app wrote the desk's +13dBu to /output/3/reflevel and /output/4/reflevel; "
            "Undo takes it back")
        assert reads(window, REFLEVEL, "desk +13dBu, interface +13dBu, Matches")
        assert window.named("Undo").description == "Undo /output/3/reflevel from the desk"
        window.click(window.named("Undo"))
        assert reads(window, REFLEVEL, "desk +13dBu, interface +4dBu, Differs · PIN")

        window.click(window.named(SAVE))
        assert window.named(OPERATION).value == (
            "Write the interface's +4dBu into routing.conf as [output:3] reflevel? The desk "
            "says +13dBu now; oscmix.service uses the new value once it reads its desk again.")
        window.click(window.named("Save into routing.conf"))
        assert reads(window, OPERATION, "Example: routing.conf now says [output:3] reflevel = "
                                        "+4dBu (it was +13dBu); no file was written")
        assert reads(window, REFLEVEL, "desk +4dBu, interface +4dBu, Matches")
        # Neither key can act on a line that matches any more.
        window.click(window.named(POINTED))
        assert (ink(window, USE), ink(window, SAVE)) == (0, 0)


def test_a_key_that_cannot_act_says_why_and_a_cancelled_question_does_nothing():
    with running() as window:
        window.click(window.named(KEY))
        assert (ink(window, USE), ink(window, SAVE)) == (0, 0)
        hint = window.named(OPERATION).value
        window.click(window.named("/input/1/gain"))
        window.click(window.named(POINTED))
        assert ink(window, USE) == 0
        assert ink(window, SAVE) > INKED
        window.click(window.named(USE))
        assert window.named(STATUS).value == "AutoSet owns this gain: switch AutoSet off first"
        assert window.named(OPERATION).value == hint
        window.click(window.named("/input/3/hi-z"))
        window.click(window.named(SAVE))
        assert window.named(STATUS).value == "The desk holds the interface's value already"
        window.click(window.named("/mix/7/input/1"))
        window.click(window.named(USE))
        window.click(window.named("Leave the desk as it is"))
        assert window.named(OPERATION).value == hint
        assert window.named("/mix/7/input/1").value == (
            "desk -6.0 C, interface -3.0 C, Differs · PIN")
        assert window.named("Undo").enabled is False
        # The other pages have no line to choose and no keys for one.
        window.click(window.named("Desk page Compare"))
        assert not window.has(USE)
        window.click(window.named("/mix/7/playback/1"))
        window.click(window.named("Desk page Interface"))
        window.click(window.named(POINTED))
        assert window.named(POINTED).value == EFFECTS[PINNED]


def test_a_send_is_saved_into_the_route_that_makes_it():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("/mix/7/input/1"))
        window.click(window.named(SAVE))
        assert window.named(OPERATION).value == (
            "Write level = -3.0 into routing.conf for [route:mics-to-phones]? The route follows "
            "its sends; oscmix.service uses it once it reads its desk again.")
        window.click(window.named("Save into routing.conf"))
        reads(window, OPERATION, "Example: Saved [route:mics-to-phones] level = -3.0 (it was "
                                 "-6.0) into routing.conf; no file was written")
        reads(window, "/mix/7/input/1", "desk -3.0 C, interface -3.0 C, Matches")


def test_the_keys_and_the_question_fit_the_smallest_window():
    with running(width=960, height=768) as window:
        window.click(window.named(KEY))
        frame = window.named(TITLE)
        window.click(window.named("/mix/7/input/1"))
        window.click(window.named(USE))
        question = window.named(OPERATION)
        assert question.value.startswith("Set /mix/7/input/1 to the desk's -6.0 C?")
        for part in (window.named(USE), window.named(SAVE), window.named(POINTED), question,
                     window.named("Set on the interface")):
            assert frame.x < part.x
            assert part.right < frame.right
            assert frame.y < part.y
            assert part.bottom < frame.bottom
        assert window.named(POINTED).y >= window.named("/input/3/hi-z").bottom
        assert frame.bottom <= window.named("Status bar").y


ROUTING = """\
[device]
name = Fireface UCX II

[route:main]
playback = 1/2
output = 1/2
level = 0.0
volume = -12.0

[input:1]
gain = 40.0   # the vocal

[output:3]
reflevel = +13dBu
"""


def test_before_a_scripted_backend_use_writes_the_value_and_save_writes_the_file():
    backend = Desk(short_directory() / "control", reports=(dump(
        ("/output/3/reflevel", "is", (0, "+4dBu")), ("/output/4/reflevel", "is", (0, "+4dBu"))),))
    folder = short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING)
    try:
        with live(backend.path, os.getpid(), environment={"OSCMIX_CONFIG": str(conf)}) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            window.click(window.named(KEY))
            reads(window, REFLEVEL, "desk +13dBu, interface +4dBu, Differs · PIN")
            window.click(window.named(REFLEVEL))
            window.click(window.named(USE))
            # What was written is read back: the interface holds it by then.
            backend.peer.reports = (dump(("/output/3/reflevel", "is", (1, "+13dBu")),
                                         ("/output/4/reflevel", "is", (1, "+13dBu"))),)
            window.click(window.named("Set on the interface"))
            wanted = [("/output/3/reflevel", "i", (1,)), ("/output/4/reflevel", "i", (1,))]
            wait_for(lambda: backend.written() == wanted, timeout=SAYS)
            reads(window, REFLEVEL, "desk +13dBu, interface +13dBu, Matches")

            window.click(window.named("/input/1/gain"))
            window.click(window.named(SAVE))
            assert window.named(OPERATION).value == (
                "Write the interface's 30.0 into routing.conf as [input:1] gain? The desk says "
                "40.0 now; oscmix.service uses the new value once it reads its desk again.")
            window.click(window.named("Save into routing.conf"))
            reads(window, OPERATION, "Saved [input:1] gain = 30.0 into routing.conf (it was "
                                     "40.0); oscmix.service uses it once it reads its desk again")
            assert conf.read_text() == ROUTING.replace("gain = 40.0", "gain = 30.0")
            reads(window, "/input/1/gain", "desk 30.0, interface 30.0, Matches")
            assert sorted(os.listdir(folder)) == ["routing.conf"]
            assert backend.written() == wanted
    finally:
        backend.close()

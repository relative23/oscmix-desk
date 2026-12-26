"""The desk window's operations in the app's window, without a display, on
the example desk: a switch and a reload are asked first, and what they
came to stays beneath the keys with a lamp of how it stands. The service's
own operation behind the window's keys is qualified before the built
backend (tests/backend_app.py). Nothing here writes to an interface."""

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, KEY = "Desk", "Desk window"
CHOOSER, SWITCH, RELOAD = ("Desk to switch to", "Switch to the chosen desk",
                           "Have the service read its desk again")
OPERATION = "Desk operation"
HINT = "Switch to a desk, reload the service or act on a line: what it came to stands here."
#: The colours of the outcome's lamp (Theme.ok, Theme.wait).
OK, WAIT = (0x57, 0xC9, 0x8F), (0xF2, 0xC1, 0x4E)


def lamp(window):
    """The colour at the middle of the lamp before the outcome's words."""
    words = window.named(OPERATION)
    return window.picture().pixel(round(words.x + 4), round(words.y + 8))


def test_a_switch_is_asked_first_and_what_it_came_to_stays_with_its_lamp():
    with running() as window:
        window.click(window.named(KEY))
        assert window.named(OPERATION).value == HINT
        assert window.named(CHOOSER).value == "routing.conf"
        assert window.named(SWITCH).enabled is True
        # The example has no interface to read again.
        assert window.named("Read the interface again").enabled is False
        size = window.named(TITLE).height
        window.click(window.named(CHOOSER))
        window.click(window.named(CHOOSER + " late"))
        assert window.named(CHOOSER).value == "late"
        window.click(window.named(SWITCH))
        assert window.named(OPERATION).value == (
            "Switch to the profile late? The service writes its 7 values and reads them "
            "back. Against the interface now: 3 differ · 2 not reported · 2 match.")
        # The question takes the keys' place; the window keeps its size.
        assert not window.has(SWITCH)
        assert window.named(TITLE).height == size
        window.click(window.named("Switch to late"))
        done = "Example: the profile late is the desk in effect now; nothing was written"
        assert window.named(OPERATION).value == done
        assert window.named("Desk name").value == "Profile late"
        assert window.named("Status message").value == done
        assert window.named(CHOOSER).value == "late"
        assert lamp(window) == OK
        assert window.named(TITLE).height == size


def test_a_reload_cancelled_asks_nothing_and_one_answered_says_what_came_of_it():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named(RELOAD))
        assert window.named(OPERATION).value == (
            "Have oscmix.service read routing.conf again? It writes again what the desk pins "
            "and keeps what REMEMBER keeps; 3 pinned values differ on the interface now.")
        window.click(window.named("Leave the desk as it is"))
        assert window.named(OPERATION).value == HINT
        assert window.has(SWITCH)
        window.click(window.named(RELOAD))
        window.click(window.named("Reload"))
        assert window.named(OPERATION).value == (
            "Example: no service was asked; nothing was written")
        assert lamp(window) == WAIT


def test_the_question_fits_the_smallest_window():
    with running(width=840, height=672) as window:
        window.click(window.named(KEY))
        window.click(window.named(SWITCH))
        frame, words = window.named(TITLE), window.named(OPERATION)
        assert frame.bottom <= window.named("Status bar").y
        assert frame.y < words.y
        assert words.bottom < window.named("Every declared register").y
        assert window.named("Switch to routing.conf").bottom <= words.y

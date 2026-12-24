"""The window's own keys work after the control that had the keyboard is
gone: a press gives a key the keyboard, and some keys go from the window
with what they did. One window is taken through them; X tells each time
whether the app still hears it.
"""

import pytest
from app_window import AVAILABLE, REASON, running
from control_peer import wait_for

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

#: What is pressed, one after the other; the last key goes with its press.
GOING = {
    "a panel's closing key": ("Vocal Mic EQ panel", "Close Vocal Mic EQ"),
    "a window's closing key": ("Preferences window", "Close Preferences"),
    "the answer about phantom power": (
        "Vocal Mic settings panel", "Vocal Mic 48V", "Leave phantom power as it is"),
    "the answer about a file": ("Delete file", "Leave the recorder as it is"),
    "the answer about the desk": (
        "Desk window", "Have the service read its desk again", "Leave the desk as it is"),
}


#: What stays open then. A test closes it: the desk's window lies over the strips.
LEFT = {"Leave phantom power as it is": "Close Vocal Mic Settings",
        "Leave the desk as it is": "Close Desk"}


@pytest.fixture(scope="module")
def window():
    with running() as shown:
        yield shown


def heard(window):
    """X shows the matrix, and X again the mixer."""
    window.key("x")
    wait_for(lambda: not window.of_kind("Strip"), timeout=10)
    window.key("x")
    wait_for(lambda: window.of_kind("Strip"), timeout=10)


@pytest.mark.parametrize("presses", GOING.values(), ids=GOING)
def test_the_keyboard_is_the_window_s_again_when_the_pressed_key_is_gone(window, presses):
    for name in presses:
        window.click(window.named(name))
    assert not window.has(presses[-1])
    heard(window)
    if presses[-1] in LEFT:
        window.click(window.named(LEFT[presses[-1]]))


def test_the_keyboard_is_the_window_s_again_when_the_view_went_with_the_pressed_key(window):
    window.click(window.named("Vocal Mic mute"))
    heard(window)


def test_a_key_that_stays_keeps_the_keyboard(window):
    panel = "Mic 2 EQ"
    window.click(window.named(panel + " panel"))
    assert window.has(panel)
    window.key(" ")
    wait_for(lambda: not window.has(panel), timeout=10)
    window.key(" ")
    wait_for(lambda: window.has(panel), timeout=10)
    window.click(window.named("Close " + panel))

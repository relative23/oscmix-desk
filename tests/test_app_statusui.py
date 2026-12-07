"""The status bar in the app's window, without a display.

Every test starts from the example desk in a window of its own.
"""

import time

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

ACCENT = (106, 170, 240)


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def message(window):
    return window.named("Status message")


def lit(window, part):
    """How many places of a part wear the accent now."""
    picture = window.picture()
    return sum(picture.pixel(x, y) == ACCENT
               for y in range(int(part.y), int(part.bottom))
               for x in range(int(part.x), int(part.right)))


def test_the_status_bar_stands_at_the_foot_across_the_window(window):
    bar = window.named("Status bar")
    assert (bar.x, bar.width, bar.height) == (0, window.width, 24)
    assert bar.bottom == window.height
    # The rows and the side column end above it.
    assert window.named("Outputs").bottom <= bar.y
    assert window.of_kind("Sidebar")[0].bottom == bar.y


def test_it_tells_the_interface_the_last_message_and_the_kind_of_data(window):
    bar = window.named("Status bar")
    interface, said, kind = (window.named("Interface"), message(window),
                             window.named("Kind of data"))
    assert interface.value == "No interface connected"
    # Its lamp, at the left of the words, is red, and so is the glow around it.
    picture, row = window.picture(), int(interface.y + interface.height / 2)
    assert picture.pixel(int(interface.x) + 3, row) == (255, 95, 85)
    red, green, blue = picture.pixel(int(interface.x) - 1, row)
    assert red > green
    assert red > blue
    assert said.value == "Ready"
    assert kind.value == "Example data"
    assert bar.x < interface.x
    assert interface.right < said.x
    assert said.right < kind.x
    assert kind.right < bar.right
    for part in (interface, said, kind):
        assert bar.y <= part.y
        assert part.bottom <= bar.bottom


def test_the_bar_fits_the_smallest_window():
    # Asked to be smaller, the window keeps its least size: what three rows
    # and the bars above them need, 24 px for this bar and 24 px for the
    # side column's recorder with its keys.
    with running(width=700, height=600) as small:
        assert (small.width, small.height) == (960, 768)
        bar = small.named("Status bar")
        assert (bar.width, bar.bottom) == (960, 768)
        assert small.named("Kind of data").right < 960
        assert small.named("Interface").right < small.named("Status message").x


def test_a_message_is_news_for_a_moment(window):
    said = message(window)
    assert (said.description, lit(window, said)) == ("", 0)
    window.key("z", control=True)
    said = message(window)
    assert (said.value, said.description) == ("Nothing to undo", "new")
    assert lit(window, said) > 0
    time.sleep(2.7)
    said = message(window)
    assert (said.value, said.description) == ("Nothing to undo", "")
    assert lit(window, said) == 0


def test_the_same_words_said_again_are_news_again_and_the_time_starts_anew(window):
    window.key("z", control=True)
    time.sleep(2.0)
    window.key("z", control=True)
    time.sleep(0.9)
    # 2.9 s after the first message, which alone would be old by now.
    assert message(window).description == "new"
    time.sleep(1.8)
    assert message(window).description == ""


def test_what_a_key_did_unseen_is_told(window):
    window.click(window.named("Vocal Mic select"))
    window.key("c", control=True)
    assert message(window).value == "Copied the settings of Vocal Mic"
    window.key("3", control=True)
    assert message(window).value == "Recalled snapshot Podcast"
    window.key("z", control=True)
    assert message(window).value == "Undid: Recall snapshot Podcast"

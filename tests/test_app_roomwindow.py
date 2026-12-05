"""The room correction's window in the app: the outputs to choose from,
the curve with its nine handles and the grid of the bands, driven by
pointer and key events without a display.

Every test starts from the example desk in a window of its own. Where a
pointer sets a value, one pixel is a little under a hundredth of an
octave or a sixth of a decibel, so such a value is held to what a pixel
can tell.
"""

import math

import pytest
from app_window import AVAILABLE, REASON, RIGHT, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

#: The plot shows 15 dB above and below its middle on a screen 180 high.
RANGE = 15.0


@pytest.fixture
def window():
    with running() as shown:
        shown.click(shown.named("Room EQ window"))
        yield shown


def value(window, name):
    return window.named(name).value


def reading(text):
    """A band's reading as numbers: ``1000 Hz, +6.0 dB, Q 1.4``."""
    parts = text.replace("\u2212", "-").replace("Hz", "").replace("dB", "").replace("Q", "")
    return [float(part) for part in parts.split(",")]


def spot(screen, freq, level):
    """Where a frequency and a level stand on the plot's screen."""
    across = math.log10(freq / 20.0) / 3.0
    return (screen.x + across * screen.width,
            screen.y + (0.5 - level / (2.0 * RANGE)) * screen.height)


def test_the_window_shows_the_correction_of_the_first_output(window):
    frame = window.named("Room EQ")
    assert window.named("Room EQ window").checked is True
    assert frame.right <= window.width
    assert frame.bottom <= window.height
    assert window.named("Room EQ of Monitors").checked is True
    assert window.named("Room EQ of Monitors").description == "on"
    assert window.named("Room EQ of Phones").description == "off"
    assert window.named("Monitors Room EQ on").checked is True
    assert value(window, "Room EQ channels") == "2 of 16 channels in use"
    handles = [window.named("Monitors Room EQ band %d" % band) for band in range(1, 10)]
    assert reading(handles[1].value) == [80, -4.5, 4.0]
    screen = window.named("Monitors Room EQ response")
    assert (screen.width, screen.height) == (840, 180)
    for handle in handles:
        assert screen.x <= handle.x
        assert handle.right <= screen.right
        assert screen.y <= handle.y
        assert handle.bottom <= screen.bottom
    # The handles stand in the order of their frequencies, and each
    # stands above its column of the grid's order.
    assert [handle.x for handle in handles] == sorted(handle.x for handle in handles)
    knobs = [element for element in window.of_kind("ParamKnob")
             if frame.x < element.x < frame.right and frame.y < element.y < frame.bottom]
    assert len(knobs) == 28
    for knob in knobs:
        assert knob.bottom < frame.bottom - 8


def test_a_key_chooses_the_output_whose_room_is_shown(window):
    window.click(window.named("Room EQ of Phones"))
    assert window.named("Room EQ of Phones").checked is True
    assert window.named("Room EQ of Monitors").checked is False
    assert window.named("Phones Room EQ on").checked is False
    assert not window.has("Monitors Room EQ on")
    # A flat correction: every handle on the middle line.
    screen = window.named("Phones Room EQ response")
    for band in range(1, 10):
        handle = window.named("Phones Room EQ band %d" % band)
        assert handle.centre[1] == screen.y + screen.height / 2
    assert reading(value(window, "Phones Room EQ band 5")) == [640, 0.0, 2.0]
    assert window.named("Undo").enabled is False


def test_the_switch_turns_an_outputs_correction_on_and_counts_its_channels(window):
    window.click(window.named("Room EQ of Out 3/4"))
    window.click(window.named("Out 3/4 Room EQ on"))
    assert window.named("Out 3/4 Room EQ on").checked is True
    assert window.named("Room EQ of Out 3/4").description == "on"
    assert value(window, "Room EQ channels") == "4 of 16 channels in use"
    assert window.named("Undo").description == "Undo Out 3/4 Room EQ"


def test_a_handle_is_dragged_to_a_frequency_and_a_gain_as_one_step(window):
    window.click(window.named("Room EQ of Out 3/4"))
    screen = window.named("Out 3/4 Room EQ response")
    # A click of the wheel and, at once, a drag on the same handle: the
    # hand that takes the handle starts a step of its own. Were the
    # taking not told, the drag would join the wheel's step.
    window.scroll(window.named("Out 3/4 Room EQ band 5"), up=True)
    handle = window.named("Out 3/4 Room EQ band 5")
    window.drag(handle, *spot(screen, 1000, 6.0))
    freq, gain, width = reading(value(window, "Out 3/4 Room EQ band 5"))
    assert freq == pytest.approx(1000, rel=0.012)
    assert (gain, width) == (6.0, 2.3)
    # Its knobs in the grid read the same, and the handle sits where it was put.
    assert value(window, "Out 3/4 Room EQ band 5 gain") == "+6.0 dB"
    moved = window.named("Out 3/4 Room EQ band 5")
    assert moved.centre[0] == pytest.approx(spot(screen, 1000, 6.0)[0], abs=1.5)
    assert moved.centre[1] == pytest.approx(spot(screen, 1000, 6.0)[1], abs=1.5)
    assert window.named("Undo").description == "Undo Out 3/4 Room EQ band 5"
    window.click(window.named("Undo"))
    assert reading(value(window, "Out 3/4 Room EQ band 5")) == [640, 0.0, 2.3]
    window.click(window.named("Undo"))
    assert reading(value(window, "Out 3/4 Room EQ band 5")) == [640, 0.0, 2.0]
    assert window.named("Undo").enabled is False


def test_wheel_keys_and_a_double_click_move_a_handle(window):
    window.click(window.named("Room EQ of Out 3/4"))
    window.scroll(window.named("Out 3/4 Room EQ band 3"), up=True)
    assert reading(value(window, "Out 3/4 Room EQ band 3")) == [160, 0.0, 2.3]
    window.click(window.named("Out 3/4 Room EQ band 6"))
    window.key(UP)
    window.key(UP)
    window.key(RIGHT)
    assert reading(value(window, "Out 3/4 Room EQ band 6")) == [1324, 1.0, 2.0]
    window.click(window.named("Room EQ of Monitors"))
    window.click(window.named("Monitors Room EQ band 2"), double=True)
    assert reading(value(window, "Monitors Room EQ band 2")) == [80, 0.0, 4.0]


def test_a_knob_of_the_grid_and_the_handle_are_one_value(window):
    window.scroll(window.named("Monitors Room EQ band 2 gain"), up=True)
    assert value(window, "Monitors Room EQ band 2 gain") == "\u22124.0 dB"
    assert reading(value(window, "Monitors Room EQ band 2")) == [80, -4.0, 4.0]
    window.scroll(window.named("Monitors Room EQ band 9 Q"), up=True)
    assert value(window, "Monitors Room EQ band 9 Q") == "0.9"
    assert window.named("Undo").description == "Undo Monitors Room EQ band 9 Q"
    window.scroll(window.named("Monitors room delay"), up=True)
    assert value(window, "Monitors room delay") == "1.30 ms"


def test_a_type_key_steps_where_a_band_offers_more_than_a_peak(window):
    first = window.named("Monitors Room EQ band 1 type")
    assert (first.value, first.enabled) == ("Low Shelf", True)
    window.click(first)
    assert value(window, "Monitors Room EQ band 1 type") == "High Pass"
    # A pass filter has no gain: its knob waits.
    assert window.named("Monitors Room EQ band 1 gain").enabled is False
    assert window.named("Undo").description == "Undo Monitors Room EQ band 1 type"
    middle = window.named("Monitors Room EQ band 4 type")
    assert (middle.value, middle.enabled) == ("Peak", False)
    window.click(middle)
    assert value(window, "Monitors Room EQ band 4 type") == "Peak"
    window.click(window.named("Monitors Room EQ band 9 type"))
    assert value(window, "Monitors Room EQ band 9 type") == "Low Pass"


def test_no_more_than_sixteen_channels_can_be_switched_on(window):
    for name in ("Out 3/4", "Speakers B", "Phones", "SPDIF", "AES", "Stream", "ADAT 3/4"):
        window.click(window.named("Room EQ of %s" % name))
        window.click(window.named("%s Room EQ on" % name))
    assert value(window, "Room EQ channels") == "16 of 16 channels in use"
    window.click(window.named("Room EQ of ADAT 5/6"))
    switch = window.named("ADAT 5/6 Room EQ on")
    assert (switch.checked, switch.enabled) == (False, False)
    window.click(switch)
    assert window.named("ADAT 5/6 Room EQ on").checked is False
    # One that is on can be switched off, and then there is room again.
    window.click(window.named("Room EQ of Monitors"))
    assert window.named("Monitors Room EQ on").enabled is True
    window.click(window.named("Monitors Room EQ on"))
    window.click(window.named("Room EQ of ADAT 5/6"))
    assert window.named("ADAT 5/6 Room EQ on").enabled is True
    assert value(window, "Room EQ channels") == "14 of 16 channels in use"


def test_the_window_fits_the_smallest_app_window_and_its_parts_fit_it():
    with running(width=960, height=744) as small:
        small.click(small.named("Room EQ window"))
        frame = small.named("Room EQ")
        assert frame.x >= 0
        assert frame.right <= small.width
        assert frame.bottom <= small.height
        keys = [small.named("Room EQ of %s" % name) for name in ("Monitors", "Stream")]
        last = small.named("Monitors Room EQ band 9 Q")
        for part in (*keys, last, small.named("Room EQ channels"),
                     small.named("Monitors room delay")):
            assert frame.x < part.x
            assert part.right < frame.right
            assert part.bottom < frame.bottom

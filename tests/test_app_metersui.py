"""The meters in the app's window, read from its picture: a single
channel has one bar, a pair a bar for each of its channels in the same
room, and each bar shows its own channel's level."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import METERS, wait_for
from support import short_directory
from test_app_liveui import Desk, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

#: The colour of the line that holds a peak under full scale.
HELD = (246, 211, 76)


def bars(window, name):
    """The bars of a meter, each as its first and its last column inside
    the meter: the columns in which the scale shows, lit or dimmed."""
    meter, picture = window.named(name), window.picture()
    rows = range(int(meter.y) + 3, int(meter.bottom) - 3)
    found, first = [], None
    for column in range(int(meter.width) + 1):
        spots = (picture.pixel(int(meter.x) + column, row) for row in rows)
        scale = column < int(meter.width) and any(green - red > 15 for red, green, _ in spots)
        if scale and first is None:
            first = column
        elif not scale and first is not None:
            found.append((first, column - 1))
            first = None
    return found


def lit(window, meter, place, strength=100):
    """Whether the left and the right bar of a pair's meter are lit at a
    place of the scale (0 its floor, 1 full scale): above 100 of green a
    bar shows the peak there, above 190 the RMS level. A dark line
    crosses the bars every three pixels, so three rows are looked at."""
    picture = window.picture()
    row = int(meter.y + 2 + (meter.height - 4) * (1 - place))
    return tuple(max(picture.pixel(int(meter.x + meter.width * part), row + step)[1]
                     for step in range(3)) > strength for part in (0.3, 0.7))


@pytest.mark.parametrize(("width", "height", "single", "pair"), [
    (1600, 1000, [(2, 13)], [(2, 6), (9, 13)]),
    # Twice as high as the largest window at full size: all is twice as large.
    (2000, 2518, [(4, 27)], [(4, 13), (18, 27)]),
])
def test_a_single_channel_has_one_bar_and_a_pair_one_for_each_channel(
        width, height, single, pair):
    with running(width, height) as window:
        # With a signal and without one.
        assert bars(window, "Vocal Mic level") == single
        assert bars(window, "Mic 2 level") == single
        assert bars(window, "Synth level") == pair
        assert bars(window, "Line 7/8 level") == pair
        assert bars(window, "DAW \u00b7 main-out level") == pair
        assert bars(window, "Monitors level") == pair


def held(window, name, part):
    """The rows of a meter, counted from its top, in which the line of the
    held peak crosses it at a part of its width."""
    meter, picture = window.named(name), window.picture()
    column = int(meter.x + meter.width * part)
    return [row - int(meter.y) for row in range(int(meter.y), int(meter.bottom))
            if picture.pixel(column, row) == HELD]


def test_the_held_peak_is_one_line_across_both_bars_of_a_pair():
    with running() as window:
        meter = window.named("Synth level")
        # The strip's highest peak: at a still moment the louder channel's level.
        # The line is drawn at the nearest row.
        place = round(2 + (meter.height - 4) * (1 - float(meter.value)))
        assert held(window, "Synth level", 0.3) == [place, place + 1]
        assert held(window, "Synth level", 0.7) == [place, place + 1]
        # Between the bars the meter's ground shows.
        assert held(window, "Synth level", 0.5) == []


def test_each_bar_of_a_pair_shows_its_own_channel():
    backend = Desk(short_directory() / "control")
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            meter = window.in_row("Inputs", "Analog 5/6 level")
            assert lit(window, meter, 0.1) == (False, False)
            # The first channel at -6 dBFS, the second at -40: at the place of
            # -24 only the left bar is lit, at the place of -48 both are.
            backend.say("/input/5/level", "ffffi", -6.0, -12.0, 0.0, 0.0, 0, origin=METERS)
            backend.say("/input/6/level", "ffffi", -40.0, -46.0, 0.0, 0.0, 0, origin=METERS)
            wait_for(lambda: lit(window, meter, 0.2) == (True, True))
            assert lit(window, meter, 0.6) == (True, False)
            # Each bar has its channel's RMS level too: the second's is at
            # -46, so at the place of -42 its bar shows the peak alone.
            assert lit(window, meter, 0.3, 190) == (True, False)
            assert lit(window, meter, 0.15, 190) == (True, True)
            # And the other way round.
            backend.say("/input/5/level", "ffffi", -40.0, -46.0, 0.0, 0.0, 0, origin=METERS)
            backend.say("/input/6/level", "ffffi", -12.0, -18.0, 0.0, 0.0, 0, origin=METERS)
            wait_for(lambda: lit(window, meter, 0.6) == (False, True))
            assert lit(window, meter, 0.2) == (True, True)
            assert lit(window, meter, 0.3, 190) == (False, True)
    finally:
        backend.close()

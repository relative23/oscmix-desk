"""The mixer at every width a strip can have, without a display: each part
stands inside its strip and on no other, and no print is cut.

Before this, a strip from 108 px on had its three panel keys beside the
fader, where they need more than that: they stood up to 16 px outside the
strip in windows from 1650 to 1830 px wide, and no test had such a window.
"""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

import pytest
from app_window import (
    AVAILABLE,
    REASON,
    Element,
    Picture,
    Window,
    headless_environment,
    running,
    started,
)

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

# A strip is 88 to 128 px wide, and twelve of them share the window's width:
# these windows show every width there is, pixel by pixel.
WIDTHS = range(1440, 1931, 10)
RECORD_VIEW = "Record view: a REC key on every input and output"
# The first strip of each row: one with two knobs, one without an equalizer, one with a
# role; and the one whose role and kind together are the widest.
STRIPS = ("Vocal Mic", "DAW · main-out", "Monitors", "Speakers B")


def _drawn(window: Window, strip: Element) -> list[Element]:
    """Every part of a strip, whether it answers a hand or not."""
    tree = window._tool("get_element_tree", elementHandle=strip.handle, maxElements=1000)
    entries = tree["elements"]
    assert isinstance(entries, list)
    parts = [window.element(entry["handle"]) for entry in entries]
    # The grounds of the strip reach from edge to edge of it.
    return [part for part in parts if part.width > 0 and part.height > 0
            and (part.x > strip.x + 0.1 or part.right < strip.right - 0.1)]


def _misplaced(window: Window) -> tuple[set[float], list[str]]:
    """The widths of the strips looked at, and what stands wrong in them."""
    widths, wrong = set(), []
    for name in STRIPS:
        strip = window.named(name)
        widths.add(strip.width)
        drawn = _drawn(window, strip)
        # The level's field reaches from one inner edge of the strip to the other.
        field = next(part for part in drawn if part.label.endswith(" field"))
        assert (field.x - strip.x, strip.right - field.right) in {(5, 5), (6, 6)}
        wrong += ["%s stands out of %s" % (part.label or part.kind, name) for part in drawn
                  if part.x < field.x - 0.1 or part.right > field.right + 0.1
                  or part.y < strip.y + 4.9 or part.bottom > strip.bottom - 4.9]
        # The controls and the meter stand clear of each other.
        parts = [part for part in drawn
                 if part.role in {"Button", "Slider", "ProgressIndicator"}]
        assert len(parts) >= 7, "%s: only %d parts were found" % (name, len(parts))
        wrong += ["%s stands on %s" % (one.label, other.label)
                  for one, other in combinations(parts, 2)
                  if min(one.right, other.right) - max(one.x, other.x) > 0.1
                  and min(one.bottom, other.bottom) - max(one.y, other.y) > 0.1]
    return widths, wrong


# The lowest window, with the row of REC keys too, and one with every part a strip can have.
@pytest.mark.parametrize(("height", "record"), [(768, True), (1100, False)])
def test_every_part_stands_inside_its_strip_at_every_width_of_a_strip(height, record):
    def look(width: int) -> tuple[set[float], list[str]]:
        with running(width=width, height=height) as window:
            assert (window.width, window.height) == (width, height)
            if record:
                window.click(window.named(RECORD_VIEW))
            return _misplaced(window)

    with ThreadPoolExecutor(4) as pool:
        seen = dict(zip(WIDTHS, pool.map(look, WIDTHS), strict=True))
    assert {width for widths, _wrong in seen.values() for width in widths} == set(range(88, 129))
    assert {width: wrong for width, (_widths, wrong) in seen.items() if wrong} == {}


def _ink(picture: Picture, left: int, top: int, right: int, bottom: int,
         wanted: tuple[int, int, int], near: int) -> list[tuple[int, int]]:
    """The places of a part of the picture that wear a colour, or nearly."""
    return [(x, y) for y in range(top, bottom) for x in range(left, right)
            if max(abs(one - other) for one, other
                   in zip(picture.pixel(x, y), wanted, strict=True)) <= near]


@pytest.mark.parametrize("width", [1290, 1600])
def test_the_number_above_a_meter_is_printed_whole_on_a_narrow_strip(width):
    def length(window: Window) -> int:
        meter = window.named("Guitar DI level")
        left, top = int(meter.x), int(meter.y)
        # The number -34.3 stands in the 14 px above the meter.
        ink = _ink(window.picture(), left - 6, top - 14, left + 44, top - 2, (170, 176, 186), 45)
        return max(x for x, _y in ink) - min(x for x, _y in ink)

    with running(width=1920, height=1080) as wide:
        whole = length(wide)
    assert 22 <= whole <= 32
    with running(width=width) as narrow:
        assert length(narrow) == whole


def test_the_lamp_of_a_low_key_stands_clear_of_its_letters():
    with running(width=1440) as window:
        key = window.named("Guitar DI EQ panel")
        assert key.height == 21
        picture = window.picture()
        place = (int(key.x) + 1, int(key.y) + 1, int(key.right) - 1, int(key.bottom) - 1)
        lamp = _ink(picture, *place, (255, 154, 77), 40)
        letters = _ink(picture, *place, (232, 236, 242), 40)
        assert len(lamp) >= 6
        assert len(letters) >= 12
        assert max(y for _x, y in lamp) < min(y for _x, y in letters)


@pytest.mark.parametrize("width", [1440, 1500, 1560, 1600, 1700, 1920])
def test_the_gaps_between_the_keys_of_a_line_are_alike(width):
    with running(width=width) as window:
        mute, solo, phase = (window.named("Vocal Mic " + name)
                             for name in ("mute", "solo", "phase"))
        assert (solo.x - mute.right, phase.x - solo.right) == (3, 3)
        assert mute.width == phase.width
        assert all(value == int(value) for value in (mute.width, solo.width, phase.width))
        if window.named("Vocal Mic dynamics panel").y == window.named("Vocal Mic EQ panel").y:
            for above, below in ((mute, "settings"), (solo, "EQ"), (phase, "dynamics")):
                panel = window.named("Vocal Mic %s panel" % below)
                assert (panel.x, panel.width) == (above.x, above.width)


def test_the_window_opens_with_room_for_long_faders():
    with started(["-m", "oscmix_desk_app", "--demo", "--demo-time", "1.0"]) as window:
        assert (window.width, window.height) == (1700, 1000)
        fader = window.named("Vocal Mic send")
        # The way of the cap, which is 34 px long and stays inside.
        assert fader.height - 36 >= 90
        # The knobs are there, and the three rows end at one edge.
        assert window.has("Vocal Mic gain")
        ends = {window.in_row("Inputs", "ADAT 7/8").right,
                window.named("Effects").right, window.named("Control room").right}
        assert len(ends) == 1


#: The example's window, which says how small it can be: before it is shown, in its
#: first second and after that. One pixel less than the width it opens with, which the
#: texts need (tests/package_app_late.py, with the binary a package brings).
LEAST = '''import datetime
import sys

import slint

from oscmix_desk_app import demo
from oscmix_desk_app.adapter import MixerWindow

window = MixerWindow(demo.demo_board(), demo.demo_levels, version="1.0")
window.open_at(1728, 1019, sys.argv[1] == "held")


def say():
    print("%d x %d" % (window.window.least_width, window.window.least_height))


def end():
    say()
    window.close()


say()
slint.Timer.single_shot(datetime.timedelta(milliseconds=500), say)
slint.Timer.single_shot(datetime.timedelta(milliseconds=1500), end)
window.run()
'''


@pytest.mark.parametrize(("held", "least"), [
    ("held", ["1727 x 1019", "1727 x 1019", "960 x 768"]),
    ("not held", ["960 x 768"] * 3),
])
def test_a_desktop_cannot_shrink_the_window_in_its_first_second_and_a_hand_can_later(held, least):
    said = subprocess.run([sys.executable, "-c", LEAST, held], env=headless_environment(),
                          capture_output=True, text=True, check=True, timeout=60)
    assert said.stdout.splitlines() == least

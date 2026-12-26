"""The mixer at every size a strip can have, without a display: each part
stands inside its strip and on no other, and no print is cut.

Before this, the three panel keys stood up to 16 px outside the strip in
windows from 1650 to 1830 px wide, and no test had such a window.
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

# A strip is 87 px wide in a low window and grows from there with the height, but between 926 and
# 1259 px, where it stays 100 px wide and one part after the other finds room in it.
HEIGHTS = (672, 700, 740, 780, *range(810, 927, 8), *range(966, 1259, 40), *range(1259, 1621, 10))
# With the line of REC keys a strip has its full width from 978 px on.
RECORDED = (672, 740, 810, 866, 922, 978, 1040)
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
        # The level's field reaches from one inner edge of the strip to the other,
        # 5 px at full size.
        field = next(part for part in drawn if part.label.endswith(" field"))
        edge = field.x - strip.x
        assert 4.3 <= edge <= 6.5
        assert strip.right - field.right == pytest.approx(edge, abs=0.01)
        wrong += ["%s stands out of %s" % (part.label or part.kind, name) for part in drawn
                  if part.x < field.x - 0.1 or part.right > field.right + 0.1
                  or part.y < strip.y + edge - 0.1 or part.bottom > strip.bottom - edge + 0.1]
        # The controls and the meter stand clear of each other.
        parts = [part for part in drawn
                 if part.role in {"Button", "Slider", "ProgressIndicator"}]
        assert len(parts) >= 7, "%s: only %d parts were found" % (name, len(parts))
        wrong += ["%s stands on %s" % (one.label, other.label)
                  for one, other in combinations(parts, 2)
                  if min(one.right, other.right) - max(one.x, other.x) > 0.1
                  and min(one.bottom, other.bottom) - max(one.y, other.y) > 0.1]
    return widths, wrong


@pytest.mark.parametrize(("heights", "record", "widths"), [
    (HEIGHTS, False, set(range(87, 129))),
    (RECORDED, True, {87, 88, 93, 100})])
def test_every_part_stands_inside_its_strip_at_every_size_of_a_strip(heights, record, widths):
    def look(height: int) -> tuple[set[float], list[str]]:
        with running(width=1300, height=height) as window:
            assert (window.width, window.height) == (1300, height)
            if record:
                window.click(window.named(RECORD_VIEW))
            return _misplaced(window)

    with ThreadPoolExecutor(4) as pool:
        seen = dict(zip(heights, pool.map(look, heights), strict=True))
    assert {width for found, _wrong in seen.values() for width in found} == widths
    assert {height: wrong for height, (_found, wrong) in seen.items() if wrong} == {}


def _ink(picture: Picture, left: int, top: int, right: int, bottom: int,
         wanted: tuple[int, int, int], near: int) -> list[tuple[int, int]]:
    """The places of a part of the picture that wear a colour, or nearly."""
    return [(x, y) for y in range(top, bottom) for x in range(left, right)
            if max(abs(one - other) for one, other
                   in zip(picture.pixel(x, y), wanted, strict=True)) <= near]


@pytest.mark.parametrize(("height", "share"), [(672, 0.875), (880, 0.95)])
def test_the_number_above_a_meter_is_printed_whole_on_a_small_strip(height, share):
    def length(window: Window) -> int:
        meter = window.named("Guitar DI level")
        left, top = int(meter.x), int(meter.y)
        # The number -34.3 stands in the 14 px above the meter.
        ink = _ink(window.picture(), left - 6, top - 14, left + 44, top - 2, (170, 176, 186), 45)
        return max(x for x, _y in ink) - min(x for x, _y in ink)

    with running(width=1920, height=1080) as large:
        whole = length(large)
    assert 22 <= whole <= 32
    with running(height=height) as small:
        assert length(small) == pytest.approx(whole * share, abs=1.5)


@pytest.mark.parametrize(("height", "key_height"), [(672, 24.5), (1000, 28)])
def test_the_lamp_of_a_panel_key_stands_clear_of_its_letters(height, key_height):
    with running(height=height) as window:
        key = window.named("Guitar DI EQ panel")
        assert key.height == key_height
        picture = window.picture()
        place = (int(key.x) + 1, int(key.y) + 1, int(key.right) - 1, int(key.bottom) - 1)
        # The curve in the lower half of the key has the lamp's colour.
        lamp = [(x, y) for x, y in _ink(picture, *place, (255, 154, 77), 40)
                if y < key.centre[1]]
        letters = _ink(picture, *place, (232, 236, 242), 40)
        assert len(lamp) >= 6
        assert len(letters) >= 12
        # A free pixel at least lies between them, to every side.
        assert min(max(abs(x - left), abs(y - top)) for x, y in lamp for left, top in letters) >= 2


@pytest.mark.parametrize(("height", "gap", "key"), [
    (672, 2.63, 24), (880, 2.85, 26), (1000, 3, 28), (1350, 3.22, 30), (1440, 3.43, 32)])
def test_the_gaps_between_the_keys_of_a_line_are_alike(height, gap, key):
    with running(height=height) as window:
        mute, solo, phase = (window.named("Vocal Mic " + name)
                             for name in ("mute", "solo", "phase"))
        assert (solo.x - mute.right, phase.x - solo.right) == pytest.approx((gap, gap), abs=0.01)
        assert (mute.width, phase.width) == pytest.approx((key, key), abs=0.01)
        # The panel keys below end where the line ends.
        assert window.named("Vocal Mic EQ panel").right == pytest.approx(phase.right, abs=0.01)


def test_the_window_opens_with_room_for_long_faders():
    with started(["-m", "oscmix_desk_app", "--demo", "--demo-time", "1.0"]) as window:
        assert (window.width, window.height) == (1700, 1000)
        fader = window.named("Vocal Mic send")
        # The way of the cap, which is 34 px long and stays inside.
        assert fader.height - 36 >= 90
        # The knobs are there, and the three rows are seen from end to end.
        assert window.has("Vocal Mic gain")
        assert not any(window.has("%s row position" % row)
                       for row in ("Inputs", "Playback", "Outputs"))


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
    ("held", ["1727 x 1019", "1727 x 1019", "840 x 672"]),
    ("not held", ["840 x 672"] * 3),
])
def test_a_desktop_cannot_shrink_the_window_in_its_first_second_and_a_hand_can_later(held, least):
    said = subprocess.run([sys.executable, "-c", LEAST, held], env=headless_environment(),
                          capture_output=True, text=True, check=True, timeout=60)
    assert said.stdout.splitlines() == least

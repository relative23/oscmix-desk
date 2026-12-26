"""How large the window draws its parts: its height sets the size of all of
them, its width only shows more strips or fewer.

Before this, a strip took its width from the window's: 88 to 128 px at a
height of 205 to 669, and the panels at the rows' ends 212 to 390. Every
measure below is worked out by hand from the design: a strip is 100 wide
with 6 to the next, the panels at the right and the side column are 220.
"""

import pytest
from app_window import AVAILABLE, REASON, Window, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

RECORD_VIEW = "Record view: a REC key on every input and output"
TWO_ROWS = "Two rows: hide the playback row"

# The window's size; the width and height of a strip and the way to the next; the width of the
# side column and of the panels at the right; the height of a key.
SIZES = [
    # Seven eighths, the least there is.
    (840, 672, (87, 179.7), 92, 192.5, 19.25),
    (2400, 672, (87, 179.7), 92, 192.5, 19.25),
    # 880 of the 926 px from which on all has its full size.
    (1600, 880, (94, 245.2), 100, 209.1, 20.91),
    # Full size: a higher window makes the strips longer, a wider one nothing larger.
    (1200, 1019, (100, 289), 106, 220, 22),
    (1727, 1019, (100, 289), 106, 220, 22),
    (3440, 1019, (100, 289), 106, 220, 22),
    (1600, 1259, (100, 369), 106, 220, 22),
    # Above 1259 px everything grows with the height: by 7.2 % and by 71.6 %.
    (1200, 1350, (107, 395.7), 113, 235.9, 23.59),
    (2400, 1350, (107, 395.7), 113, 235.9, 23.59),
    (3840, 2160, (171, 633.1), 181, 377.4, 37.74),
    # The bars above the rows need 960 px at full size, and this window is narrower.
    (900, 1200, (93, 352.5), 99, 206.3, 20.63),
]


@pytest.mark.parametrize(("width", "height", "strip", "pitch", "panel", "key"), SIZES)
def test_the_height_of_the_window_sets_every_size_and_its_width_none(
        width, height, strip, pitch, panel, key):
    with running(width=width, height=height) as window:
        assert (window.width, window.height) == (width, height)
        shown = [part for part in window.of_kind("Strip") if part.width > 0]
        assert {(round(one.width, 1), round(one.height, 1)) for one in shown} == {strip}
        # Whole pixels lie between the strips, so that each is drawn as the one beside it.
        ways = [(one.x - shown[0].x) / pitch for one in shown]
        assert len(ways) >= 12
        assert ways == pytest.approx([round(way) for way in ways], abs=0.001)
        for name in ("Side column", "Control room", "Effects"):
            assert window.named(name).width == pytest.approx(panel, abs=0.06), name
        assert window.named("Monitors mute").height == pytest.approx(key, abs=0.01)


def test_two_rows_and_the_rec_keys_change_the_faders_and_no_other_size():
    def sizes(window: Window) -> tuple[list[float], float]:
        parts = [window.named(name) for name in (
            "Vocal Mic", "Control room", "Side column", "Monitors mute")]
        return ([part.width for part in parts],
                round(window.named("Monitors volume").height, 1))

    with running(width=1727, height=1019) as window:
        plain, fader = sizes(window)
        assert fader == 143
        window.click(window.named(RECORD_VIEW))
        # Inputs and outputs share the 52 px of their two lines of REC keys with the playback.
        assert sizes(window) == (plain, 125.7)
        window.click(window.named(RECORD_VIEW))
        window.click(window.named(TWO_ROWS))
        assert sizes(window) == (plain, 277.5)


@pytest.mark.parametrize(("width", "height", "whole"), [
    # `WHOLE_ROWS` in screens.py, at full size and at seven eighths; there the
    # whole pixels between the strips leave 8 px over.
    (1548, 1000, True), (1547, 1000, False), (1355, 700, True), (1345, 700, False)])
def test_a_desk_of_pairs_is_seen_from_end_to_end_from_the_width_the_opening_counts_with(
        width, height, whole):
    with running(width=width, height=height) as window:
        assert window.has("Outputs row position") is not whole

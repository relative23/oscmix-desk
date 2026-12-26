"""A short strip in the running window: the fader comes first, and its
scale shows only the numbers that have room.

Before this, a window 800 px high left the fader a way of 7 px beside its
knobs, at 900 px the two lowest numbers of the scale lay on each other, and
on a wide strip the third panel key beside a short fader lay on the level's
field.
"""

from itertools import pairwise

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

SILENT = "\u2212\u221e"
# A fader's cap is 34 px long at full size, and so is the least way a fader keeps.
CAP = 34
# The window's height and the scale it draws at, whether a strip shows its knobs there, and
# the numbers beside its fader, top to bottom. The knobs come at a height of 760.
SIZES = [
    (672, 0.875, False, ["+6", "0", "\u221212", SILENT]),
    (759, 0.875, False, ["+6", "0", "\u221212", "\u221248", SILENT]),
    (760, 0.875, True, ["+6", "0", "\u221212", SILENT]),
    (860, 0.929, True, ["+6", "0", "\u221212", SILENT]),
    (1000, 1, True, ["+6", "0", "\u221212", "\u221248", SILENT]),
    (1080, 1, True, ["+6", "0", "\u221212", "\u221248", SILENT]),
    (1259, 1, True, ["+6", "0", "\u22126", "\u221212", "\u221224", "\u221248", SILENT]),
    (1350, 1.072, True, ["+6", "0", "\u22126", "\u221212", "\u221224", "\u221248", SILENT]),
]


@pytest.mark.parametrize(("height", "scale", "knobs", "numbers"), SIZES)
def test_a_strip_keeps_its_fader_a_way_and_its_scale_apart(height, scale, knobs, numbers):
    with running(height=height) as window:
        fader = window.named("Vocal Mic send")
        # The way of the cap's centre: the fader less half a cap and 1 px at each end.
        assert fader.height >= (CAP + 2 + CAP) * scale
        assert ("Vocal Mic gain" in {knob.label for knob in window.of_kind("Knob")}) is knobs
        # The numbers reach 1.5 px into the gap beside the meter.
        printed = sorted((text for text in window.of_kind("Text")
                          if fader.x - 2 <= text.x and text.right <= fader.x + 24
                          and fader.y <= text.y and text.bottom <= fader.bottom),
                         key=lambda text: text.y)
        assert [text.label for text in printed] == numbers
        apart = [below.y - above.y for above, below in pairwise(printed)]
        assert all(gap >= 10.9 * scale for gap in apart), apart
        # The panel keys beside the fader end above its end.
        assert window.named("Vocal Mic dynamics panel").bottom <= fader.bottom

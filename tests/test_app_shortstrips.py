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
# A fader's cap is 34 px long, and so is the least way a fader keeps.
CAP = 34
# The window's size, whether a strip shows its knobs there, and the numbers
# beside its fader, top to bottom. The strips of a window 1440 px wide are
# narrow (their panel keys stand in a row of their own), those of the wider
# ones wide; either kind has two sizes around the height its knobs come at.
SIZES = [
    (1440, 768, False, ["0", "\u221212", SILENT]),
    (1440, 800, False, ["+6", "0", "\u221212", SILENT]),
    (1440, 864, False, ["+6", "0", "\u221212", SILENT]),
    (1440, 886, True, ["0", SILENT]),
    (1440, 900, True, ["0", "\u221212", SILENT]),
    (1920, 890, False, ["+6", "0", "\u221212", "\u221248", SILENT]),
    (1920, 896, True, ["+6", "0", "\u221212", SILENT]),
    (1920, 1080, True, ["+6", "0", "\u221212", "\u221248", SILENT]),
    (2400, 1350, True, ["+6", "0", "\u22126", "\u221212", "\u221224", "\u221248", SILENT]),
]


@pytest.mark.parametrize(("width", "height", "knobs", "numbers"), SIZES)
def test_a_strip_keeps_its_fader_a_way_and_its_scale_apart(width, height, knobs, numbers):
    with running(width=width, height=height) as window:
        fader = window.named("Vocal Mic send")
        # The way of the cap's centre: the fader less half a cap and 1 px at each end.
        assert fader.height - CAP - 2 >= CAP
        assert ("Vocal Mic gain" in {knob.label for knob in window.of_kind("Knob")}) is knobs
        scale = sorted((text for text in window.of_kind("Text")
                        if fader.x <= text.x and text.right <= fader.x + 24
                        and fader.y <= text.y and text.bottom <= fader.bottom),
                       key=lambda text: text.y)
        assert [text.label for text in scale] == numbers
        apart = [below.y - above.y for above, below in pairwise(scale)]
        assert all(gap >= 10.9 for gap in apart), apart
        # The panel keys end where the fader ends, in a row above it or beside it.
        assert window.named("Vocal Mic dynamics panel").bottom <= fader.bottom

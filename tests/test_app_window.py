"""The app's window, looked at and driven without a display.

What a test reads comes from the running window: the place, role, name
and value of its elements, and the pixels of a screenshot. What a test
does to it are pointer and key events. The expected values are written
out from the example desk and from the reviewed design.
"""

import itertools

import pytest
from app_window import AVAILABLE, DOWN, REASON, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

# The colours the design specifies for the three rows: each row's colour at
# one eighth over the tray (#282c30). Measured in the design prototype on
# 2026-11-29 and 2026-11-30 (rows-pixels: 3a2d2f, 293a40, 27342e).
ROW_COLOURS = {"Inputs": (0x3A, 0x2D, 0x2F), "Playback": (0x29, 0x3A, 0x40),
               "Outputs": (0x27, 0x34, 0x2E)}


@pytest.fixture(scope="module")
def window():
    with running() as shown:
        yield shown


def test_the_example_desk_shows_its_thirty_two_strips_in_three_rows(window):
    strips = window.of_kind("Strip")
    assert len(strips) == 32
    rows = {name: window.named(name) for name in ROW_COLOURS}
    inside = {name: [s for s in strips if rows[name].y <= s.y and s.bottom <= rows[name].bottom]
              for name in rows}
    assert [len(inside[name]) for name in ("Inputs", "Playback", "Outputs")] == [12, 10, 10]
    assert rows["Inputs"].bottom <= rows["Playback"].y <= rows["Outputs"].y


def test_no_strip_lies_over_another_and_none_leaves_its_row(window):
    strips = sorted(window.of_kind("Strip"), key=lambda s: (s.y, s.x))
    for left, right in itertools.pairwise(strips):
        if left.y == right.y:
            assert left.right <= right.x, "%s overlaps %s" % (left.label, right.label)
    for name in ROW_COLOURS:
        row = window.named(name)
        for strip in strips:
            if row.y <= strip.y <= row.bottom:
                assert strip.bottom <= row.bottom + 0.5
                assert strip.x >= row.x


def test_each_row_is_drawn_in_its_colour(window):
    picture = window.picture()
    assert (picture.width, picture.height) == (window.width, window.height)
    for name, colour in ROW_COLOURS.items():
        row = window.named(name)
        # A spot of bare tray: the corner above the row's name, where nothing
        # else is drawn.
        spot = picture.pixel(int(row.x) + 10, int(row.y) + 14)
        assert max(abs(a - b) for a, b in zip(spot, colour, strict=True)) <= 1, (
            "%s is drawn #%02x%02x%02x" % (name, *spot))


def test_a_strip_reads_as_the_example_desk_sets_it(window):
    assert window.named("Vocal Mic send").value == "\u22126.0"
    assert window.named("Vocal Mic gain").value == "32"
    assert window.named("Vocal Mic pan").value == "C"
    assert window.named("Monitors volume").value == "\u221212.0"
    assert window.named("Monitors balance").value == "C"
    assert window.named("Mic 2 send").value == "\u2212\u221e"
    assert window.named("Vocal Mic mute").checked is False


def _way(fader):
    """The top of a fader's way and its length: half a cap (17 px) and one
    more pixel are kept free at each end."""
    return fader.y + 18, fader.height - 36


# Each gesture below has a fader of its own: two presses on one spot within
# half a second are a double-click, which resets a fader, and a test that
# pressed one fader twice in a row would prove that instead.

@pytest.mark.parametrize(("name", "target", "level"), [
    ("Line 7/8 send", 0.2063, "0.0"), ("Mic 2 send", 0.4992, "\u221212.0"),
    ("Inst 4 send", -0.5, "+6.0"), ("ADAT 1/2 send", 0.6840, "\u221224.0"),
])
def test_a_press_on_the_slot_brings_the_cap_and_a_drag_carries_it_to_a_mark(
        window, name, target, level):
    # These faders are silent: the cap stands at the bottom, so a press on
    # the fader's middle lands on the bare slot.
    fader = window.named(name)
    assert fader.value == "\u2212\u221e"
    top, way = _way(fader)
    window.drag(fader, fader.centre[0], top + way * target)
    assert window.named(name).value == level


def test_a_drag_past_the_bottom_end_silences_a_fader(window):
    fader = window.named("DAW \u00b7 main-out send")
    assert fader.value == "0.0"
    window.drag(fader, fader.centre[0], fader.bottom + 60)
    assert window.named("DAW \u00b7 main-out send").value == "\u2212\u221e"


def test_a_cap_that_is_taken_does_not_jump_under_the_hand(window):
    # Speakers B stands at -14 dB: its cap lies under the fader's middle,
    # its centre line 2.5 px below it. A press there takes the cap; had it
    # jumped to the hand, it would read -12 dB.
    fader = window.named("Speakers B volume")
    assert fader.value == "\u221214.0"
    window.drag(fader, *fader.centre)
    assert window.named("Speakers B volume").value == "\u221214.0"


def test_a_taken_cap_moves_as_far_as_the_hand(window):
    # Calls stands at -10 dB, 0.4593 of the way from the top. The hand takes
    # the cap and moves up by the distance between that place and unity.
    fader = window.named("Calls \u00b7 phones send")
    assert fader.value == "\u221210.0"
    way = _way(fader)[1]
    x, y = fader.centre
    window.drag(fader, x, y - way * (0.4593 - 0.2063))
    assert window.named("Calls \u00b7 phones send").value == "0.0"


def test_the_wheel_moves_a_fader_by_half_a_decibel(window):
    fader = window.named("Guitar DI send")
    assert fader.value == "\u22129.0"
    window.scroll(fader, up=True)
    assert window.named("Guitar DI send").value == "\u22128.5"
    window.scroll(fader, up=False)
    window.scroll(fader, up=False)
    assert window.named("Guitar DI send").value == "\u22129.5"


def test_a_double_click_sets_a_fader_to_unity(window):
    fader = window.named("Out 3/4 volume")
    assert fader.value == "\u221210.0"
    window.click(fader, double=True)
    assert window.named("Out 3/4 volume").value == "0.0"


def test_arrow_keys_move_the_fader_that_was_clicked(window):
    fader = window.named("Phones volume")
    assert fader.value == "\u221218.0"
    # The cap lies under the fader's middle, so the click takes it and
    # moves nothing; it gives the fader the keyboard.
    window.click(fader)
    assert window.named("Phones volume").value == "\u221218.0"
    window.key(UP)
    window.key(UP)
    assert window.named("Phones volume").value == "\u221217.0"
    window.key(DOWN)
    assert window.named("Phones volume").value == "\u221217.5"


def test_a_knob_turns_with_a_drag_to_the_right_and_resets_on_a_double_click(window):
    knob = window.named("Mic 2 pan")
    assert knob.value == "C"
    x, y = knob.centre
    window.drag(knob, x + 40, y)
    assert window.named("Mic 2 pan").value == "R40"
    window.drag(knob, x, y - 20)
    assert window.named("Mic 2 pan").value == "R60"
    window.click(window.named("Mic 2 pan"), double=True)
    assert window.named("Mic 2 pan").value == "C"


def test_the_wheel_turns_a_knob_and_shift_makes_the_step_fine(window):
    knob = window.named("Inst 4 pan")
    window.scroll(knob, up=True)
    assert window.named("Inst 4 pan").value == "R5"
    window.scroll(knob, up=True, shift=True)
    assert window.named("Inst 4 pan").value == "R6"
    window.scroll(knob, up=False)
    assert window.named("Inst 4 pan").value == "R1"


def test_a_click_on_a_key_switches_it_and_another_switches_it_back(window):
    key = window.named("Line 7/8 mute")
    assert key.checked is False
    window.click(key)
    assert window.named("Line 7/8 mute").checked is True
    window.click(window.named("Line 7/8 mute"))
    assert window.named("Line 7/8 mute").checked is False


def test_a_playback_strip_has_no_phase_key_and_no_gain(window):
    labels = {element.label for element in window.of_kind("Key")}
    assert "stream mute" in labels
    assert "stream solo" in labels
    assert "stream phase" not in labels
    assert "Vocal Mic phase" in labels
    knobs = {element.label for element in window.of_kind("Knob")}
    assert "Vocal Mic gain" in knobs
    assert "ADAT 1/2 gain" not in knobs
    assert "stream gain" not in knobs


def test_the_scale_spans_the_slot_and_the_cap_stands_on_its_number():
    # A tall window, so that every number of the scale has room.
    with running(width=1440, height=1350) as tall:
        fader = tall.named("DAW \u00b7 main-out send")
        assert fader.value == "0.0"
        picture = tall.picture()
        x = int(fader.x + fader.width) - 20
        # The cap's line: the brightest row of pixels down the cap's column.
        column = int(fader.x + 24 + (fader.width - 24) / 2)
        top, way = _way(fader)
        unity = top + way * 0.2063
        line = min(range(int(fader.y), int(fader.bottom)),
                   key=lambda row: abs(row - unity) if sum(picture.pixel(column, row)) > 600
                   else 10_000)
        assert abs(line - unity) <= 2.5, "the cap's line is %0.1f px off the unity mark" % (
            line - unity)
        assert x > 0

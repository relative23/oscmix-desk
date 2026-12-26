"""Pairs in the app's window: the Stereo key of a strip's settings, which
links two channels and parts a pair, and the phase of each side of a
pair, driven by pointer events without a display.

Every test starts from the example desk in a window of its own; the
example answers a link as an interface would.
"""

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

#: A key at rest, a key of which one side is on (on that half), and a
#: key that is on, as measured in the window's picture. A key is kept as a
#: picture placed on whole pixels, so its shade at one spot may be a step
#: or two off: a colour within three steps of one of these is that one.
REST, HALF, LIT = (64, 71, 79), (95, 145, 200), (106, 170, 240)


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def opened(window, channel):
    """Open a strip's settings by the key at the strip and return the panel."""
    window.click(window.named("%s settings panel" % channel))
    return window.named("%s Settings" % channel)


def known(colour):
    """REST, HALF or LIT, whichever the colour is within three steps of,
    or the colour itself."""
    for shade in (REST, HALF, LIT):
        if max(abs(part - want) for part, want in zip(colour, shade, strict=True)) <= 3:
            return shade
    return colour


def halves(window, name):
    """The colours of a key's left and right half, above its glyph."""
    key = window.named(name)
    picture = window.picture()
    row = int(key.y + 3)
    return (known(picture.pixel(int(key.x + key.width * 0.25), row)),
            known(picture.pixel(int(key.x + key.width * 0.75), row)))


def keys(window, channel):
    """The keys of a channel's settings, by row and then from the left."""
    found = [key for key in window.of_kind("CellKey") if key.label.startswith(channel + " ")]
    assert len({(key.x, key.y) for key in found}) == len(found), "two keys stand in one cell"
    return [key.label.removeprefix(channel + " ")
            for key in sorted(found, key=lambda key: (key.y, key.x))]


def test_the_settings_begin_with_the_link_and_a_pair_has_a_phase_key_for_each_side(window):
    shown = {}
    for channel in ("Synth", "Guitar DI", "Monitors", "out-34"):
        # One panel at a time: a read of the window ends after a thousand elements.
        opened(window, channel)
        shown[channel] = (keys(window, channel),
                          window.named("%s stereo link" % channel).checked)
        window.click(window.named("%s settings panel" % channel))
    assert shown == {
        "Synth": (["stereo link", "M/S", "settings phase left", "settings phase right"], True),
        "Guitar DI": (["stereo link", "AutoSet", "Hi-Z", "M/S", "settings phase"], False),
        "Monitors": (["stereo link", "loopback", "settings phase left", "settings phase right",
                      "Room EQ"], True),
        # A playback channel has no phase.
        "out-34": (["stereo link", "settings mute"], True),
    }
    # The two sides stand in one line, the left one first.
    opened(window, "Synth")
    left = window.named("Synth settings phase left")
    right = window.named("Synth settings phase right")
    assert (left.y, left.x < right.x) == (right.y, True)


def test_a_side_of_a_pairs_phase_lights_its_half_of_the_key_at_the_strip(window):
    opened(window, "Synth")
    assert halves(window, "Synth phase") == (REST, REST)
    window.click(window.named("Synth settings phase right"))
    assert window.named("Synth settings phase right").checked is True
    assert window.named("Synth settings phase left").checked is False
    # The key at the strip is the pair's: on when both sides are.
    assert window.named("Synth phase").checked is False
    assert halves(window, "Synth phase") == (REST, HALF)
    assert window.named("Undo").description == "Undo Synth phase R"
    window.click(window.named("Synth settings phase left"))
    assert window.named("Synth phase").checked is True
    assert halves(window, "Synth phase") == (LIT, LIT)
    opened(window, "Line 7/8")
    window.click(window.named("Line 7/8 settings phase left"))
    assert halves(window, "Line 7/8 phase") == (HALF, REST)
    # The pair's key turns both sides off where either is on.
    window.click(window.named("Line 7/8 phase"))
    assert window.named("Line 7/8 settings phase left").checked is False
    assert window.named("Line 7/8 settings phase right").checked is False


def test_the_stereo_key_parts_a_pair_and_links_two_channels(window):
    assert window.has("Analog 6 send") is False
    opened(window, "Synth")
    window.click(window.named("Synth stereo link"))
    assert window.named("Status message").value == (
        "Synth is two channels now; the snapshots were of the desk before")
    # The panel stays with the first of the two, which has one phase now.
    assert keys(window, "Synth") == ["stereo link", "M/S", "settings phase"]
    assert window.named("Synth stereo link").checked is False
    assert (window.named("Synth send").value, window.named("Analog 6 send").value) == (
        "\u221214.0", "\u221214.0")
    assert (window.named("Synth pan").value, window.named("Analog 6 pan").value) == (
        "L100", "R100")
    # Either of the two channels links them again.
    opened(window, "Analog 6")
    window.click(window.named("Analog 6 stereo link"))
    assert window.named("Status message").value == "Synth and Analog 6 are one pair now"
    assert window.has("Analog 6 send") is False
    assert window.named("Synth stereo link").checked is True
    assert window.named("Synth pan").value == "C"


def test_the_gain_of_a_pair_keeps_its_caption_clear_of_what_stands_beside_it(window):
    # The widest caption there is: the second channel at the top of its range,
    # under AutoSet.
    opened(window, "Mic 2")
    knob = window.named("Mic 2 settings gain")
    window.drag(knob, knob.x + 10, knob.y - 400)
    assert window.named("Mic 2 settings gain").value == "75 dB"
    window.click(window.named("Mic 2 settings panel"))
    opened(window, "Vocal Mic")
    window.click(window.named("Vocal Mic stereo link"))
    assert window.named("Status message").value.startswith("Vocal Mic and Mic 2 are one pair now")
    gain = window.named("Vocal Mic settings gain")
    beside = [key.right for key in window.of_kind("CellKey")
              if key.label.startswith("Vocal Mic ")]
    assert len(beside) == 6
    assert max(beside) + 6 <= gain.x
    assert gain.right + 6 <= window.named("Vocal Mic name").x


def test_a_playback_pair_and_an_output_are_parted_the_same_way(window):
    assert (window.has("Playback 4 mute"), window.has("Analog 4 volume")) == (False, False)
    opened(window, "out-34")
    window.click(window.named("out-34 stereo link"))
    assert window.named("Status message").value == (
        "out-34 is two channels now; the snapshots were of the desk before")
    opened(window, "Out 3/4")
    window.click(window.named("Out 3/4 stereo link"))
    assert window.named("Status message").value == "Out 3/4 is two channels now"
    assert (window.has("Playback 4 mute"), window.has("Analog 4 volume")) == (True, True)
    # An output the control room works on stays a pair, and says so.
    opened(window, "Monitors")
    window.click(window.named("Monitors stereo link"))
    assert window.named("Status message").value == (
        "Monitors stays a pair while the control room works on it")
    assert window.named("Monitors stereo link").checked is True


@pytest.mark.parametrize(("width", "height", "scale"), [(840, 672, 0.875), (2400, 1350, 1.072)])
def test_three_lines_of_keys_fit_the_settings_of_a_pair(width, height, scale):
    with running(width=width, height=height) as window:
        frame = opened(window, "Vocal Mic")
        window.click(window.named("Vocal Mic stereo link"))
        assert keys(window, "Vocal Mic") == [
            "stereo link", "48V", "AutoSet", "M/S", "settings phase left",
            "settings phase right"]
        for channel in ("Vocal Mic", "Monitors"):
            frame = opened(window, channel) if channel == "Monitors" else frame
            for key in window.of_kind("CellKey"):
                if key.label.startswith(channel + " "):
                    assert frame.x < key.x < key.right < frame.right, key.label
                    assert frame.y + 25 * scale <= key.y, key.label
                    assert key.bottom <= frame.bottom - 6 * scale, key.label

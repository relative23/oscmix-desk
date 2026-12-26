"""The menu of a strip in the app's window: asked for by a right press,
used by pointer and by keys, without a display.

Every test starts from the example desk in a window of its own.
"""

import pytest
from app_window import AVAILABLE, DOWN, ESCAPE, LEFT, REASON, RETURN, RIGHT, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

MENU = "Channel menu: "
RENAME = MENU + "Rename\u2026"
ACCENT = (106, 170, 240)
#: Where the first key of the menu's "Fader group" line begins, counted
#: from the menu's corner: the line stands at 240, its keys 4 below, the
#: first of the four 118 from the left with its edge.
KEY_FROM_CORNER = (134, 245)
MENU_HEIGHT = 445


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def ask(window, name):
    """A right press on a named part of a strip."""
    window.click(window.named(name), right=True)


def choose(window, name, line):
    ask(window, name)
    window.click(window.named(MENU + line))


def value(window, name):
    return window.named(name).value


def lit(picture):
    """The places of the picture that wear the accent."""
    return {(x, y) for y in range(picture.height) for x in range(picture.width)
            if picture.pixel(x, y) == ACCENT}


def corner(before, after, key):
    """Where a menu stands that was opened between two pictures, told
    from the one key of its group lines that is lit."""
    new = lit(after) - lit(before)
    assert new, "no lit key appeared"
    left, top = min(x for x, _ in new), min(y for _, y in new)
    return left - KEY_FROM_CORNER[0] - 27 * (key - 1), top - KEY_FROM_CORNER[1]


@pytest.mark.parametrize("part", [
    "Guitar DI select", "Guitar DI pan", "Guitar DI gain", "Guitar DI mute", "Guitar DI solo",
    "Guitar DI phase", "Guitar DI send", "Guitar DI settings panel", "Guitar DI EQ panel",
    "Guitar DI dynamics panel", "Guitar DI level"])
def test_a_right_press_anywhere_on_a_strip_asks_for_its_channels_menu(window, part):
    assert not window.has(RENAME)
    ask(window, part)
    # The menu is there, and stays after the button is let go.
    assert window.has(RENAME)
    assert window.named("Guitar DI select").checked is True
    # The press did nothing else to what it fell on.
    assert value(window, "Guitar DI pan") == "C"
    assert value(window, "Guitar DI gain") == "18"
    assert value(window, "Guitar DI send") == "\u22129.0"
    assert window.named("Guitar DI mute").checked is False
    assert window.named("Guitar DI solo").checked is False
    assert window.named("Guitar DI phase").checked is False
    for panel in ("settings", "EQ", "dynamics"):
        assert window.named("Guitar DI %s panel" % panel).checked is False
    assert window.named("Undo").enabled is False


def test_the_keys_beside_the_fader_of_a_wide_strip_ask_for_the_menu_too():
    with running(width=2400, height=1350) as wide:
        fader, key = wide.named("Guitar DI send"), wide.named("Guitar DI EQ panel")
        # In a wide strip the three keys stand beside the fader.
        assert fader.y < key.centre[1] < fader.bottom
        wide.click(key, right=True)
        assert wide.has(RENAME)
        assert wide.named("Guitar DI select").checked is True
        assert wide.named("Guitar DI EQ panel").checked is False


def test_the_menu_stands_where_the_pointer_asked_for_it(window):
    # The guitar is in fader group 1: that key of its menu is lit.
    plate = window.named("Guitar DI select")
    window.click(plate)
    before = window.picture()
    ask(window, "Guitar DI select")
    assert corner(before, window.picture(), key=1) == plate.centre


def test_near_the_windows_foot_the_menu_moves_up_to_stay_inside(window):
    choose(window, "Out 3/4 select", "Fader group 2")
    fader = window.named("Out 3/4 volume")
    assert fader.centre[1] + MENU_HEIGHT > window.height
    before = window.picture()
    ask(window, "Out 3/4 volume")
    left, top = corner(before, window.picture(), key=2)
    assert abs(left - fader.centre[0]) <= 0.5
    assert top == window.height - MENU_HEIGHT
    assert value(window, "Out 3/4 volume") == "\u221210.0"


def test_asking_an_output_for_its_menu_leaves_the_mix_where_it_is(window):
    ask(window, "Phones select")
    assert window.named("Phones select").checked is True
    assert value(window, "Mix for") == "Monitors"
    assert value(window, "Vocal Mic send") == "\u22126.0"


def test_the_panel_lines_open_and_close_the_panels_and_show_them_open(window):
    choose(window, "Mic 2 select", "Settings")
    assert window.has("Mic 2 Settings")
    assert not window.has(RENAME)
    ask(window, "Mic 2 select")
    assert window.named(MENU + "Settings").checked is True
    assert window.named(MENU + "EQ").checked is False
    window.click(window.named(MENU + "EQ"))
    assert window.named("Mic 2 EQ panel").checked is True
    choose(window, "Mic 2 select", "Settings")
    assert not window.has("Mic 2 Settings")
    assert window.named("Mic 2 EQ panel").checked is True


def test_solo_and_mute_show_their_state_and_their_keys(window):
    ask(window, "Mic 2 select")
    mute = window.named(MENU + "Mute")
    assert (mute.checked, mute.value) == (False, "M")
    assert window.named(MENU + "Solo").value == "S"
    window.click(mute)
    assert window.named("Mic 2 mute").checked is True
    ask(window, "Mic 2 select")
    assert window.named(MENU + "Mute").checked is True
    window.click(window.named(MENU + "Solo"))
    assert window.named("Mic 2 solo").checked is True
    assert window.named("Undo").description == "Undo Mic 2 solo"


def test_a_group_key_of_the_menu_puts_the_channel_into_its_group(window):
    ask(window, "Mic 2 select")
    keys = [window.named(MENU + "Mute group %d" % number) for number in (1, 2, 3, 4)]
    assert [key.checked for key in keys] == [False, False, False, False]
    assert [key.x for key in keys] == sorted(key.x for key in keys)
    window.click(keys[2])
    assert not window.has(RENAME)
    assert value(window, "Mic 2 groups") == "M3"
    assert value(window, "Status message") == "Mic 2 joins mute group 3"
    choose(window, "Mic 2 select", "Fader group 4")
    assert value(window, "Mic 2 groups") == "F4 M3"
    ask(window, "Mic 2 select")
    assert window.named(MENU + "Mute group 3").checked is True
    assert window.named(MENU + "Fader group 4").checked is True
    assert window.named(MENU + "Solo group 3").checked is False
    window.click(window.named(MENU + "Mute group 3"))
    assert value(window, "Mic 2 groups") == "F4"
    assert value(window, "Status message") == "Mic 2 leaves mute group 3"


def shades(window, name):
    """The colour of a strip's plate and of its ground beside the plate,
    each at a place no text and no control stands on."""
    plate, picture = window.named(name + " select"), window.picture()
    return (picture.pixel(round(plate.x) + 2, round(plate.centre[1])),
            picture.pixel(round(plate.x) - 3, round(plate.centre[1])))


def test_a_swatch_of_the_menu_marks_the_strip_in_its_colour(window):
    plain = shades(window, "Mic 2")
    ask(window, "Mic 2 select")
    swatches = [window.named(MENU + "Colour " + colour) for colour in (
        "none", "grey", "red", "orange", "yellow", "green", "blue", "pink")]
    assert [swatch.checked for swatch in swatches] == [True] + [False] * 7
    assert [swatch.x for swatch in swatches] == sorted(swatch.x for swatch in swatches)
    window.click(swatches[2])
    assert not window.has(RENAME)
    plate, ground = shades(window, "Mic 2")
    # Red on both, and far stronger on the plate of the name.
    assert plate[0] > 150
    assert max(plate[1:]) < 60
    assert 80 < ground[0] < 110
    assert max(ground[1:]) < 60
    # The strip beside it keeps its grey.
    assert shades(window, "Inst 4") == plain
    ask(window, "Mic 2 select")
    assert window.named(MENU + "Colour red").checked is True
    # The arrow keys reach the swatches: up from the foot of the menu.
    for key in (UP,) * 6 + (RIGHT,) * 7 + (LEFT,):
        window.key(key)
    window.key(RETURN)
    plate, ground = shades(window, "Mic 2")
    assert plate[2] > 150
    assert plate[0] < 60
    assert ground[2] > ground[0] + 40
    choose(window, "Mic 2 select", "Colour none")
    assert shades(window, "Mic 2") == plain
    assert window.named("Undo").enabled is False


def contrast(one, other):
    """How far two colours stand apart, as WCAG 2 counts it."""
    def light(colour):
        parts = [value / 255 for value in colour]
        red, green, blue = (value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
                            for value in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    low, high = sorted((light(one), light(other)))
    return (high + 0.05) / (low + 0.05)


def test_every_colour_leaves_the_texts_of_its_strip_readable(window):
    strips = {"Vocal Mic": "grey", "Mic 2": "red", "Guitar DI": "orange", "Inst 4": "yellow",
              "Synth": "green", "Line 7/8": "blue", "Monitors": "pink"}
    for name, colour in strips.items():
        choose(window, name + " select", "Colour " + colour)
    plates, grounds = zip(*(shades(window, name) for name in strips),
                          strict=True)
    assert len(set(plates)) == len(set(grounds)) == 7
    # The name on its plate, and the weakest text of a strip on its ground.
    assert min(contrast(plate, (0xeb, 0xef, 0xf3)) for plate in plates) >= 4.5
    assert min(contrast(ground, (0xa9, 0xb1, 0xbb)) for ground in grounds) >= 4.5


def test_hiding_copying_pasting_and_resetting_from_the_menu(window):
    choose(window, "Vocal Mic select", "Copy settings")
    assert value(window, "Status message") == "Copied the settings of Vocal Mic"
    ask(window, "Mic 2 select")
    paste = window.named(MENU + "Paste settings")
    assert (paste.enabled, paste.value) == (True, "Ctrl+V")
    window.click(paste)
    assert window.named("Mic 2 EQ panel").description == "on"
    assert window.named("Undo").description == "Undo Paste settings to Mic 2"
    choose(window, "Mic 2 select", "Reset channel")
    assert window.named("Mic 2 EQ panel").description == "off"
    choose(window, "Mic 2 select", "Hide channel")
    assert not window.has("Mic 2 select")
    assert value(window, "Status message") == (
        "Mic 2 is hidden; Mixer \u203a Show all channels brings it back")


def test_rename_in_the_menu_asks_for_the_name(window):
    choose(window, "Mic 2 select", "Rename\u2026")
    assert window.has("Mic 2 Settings")
    for sign in "Snare":
        window.key(sign)
    window.key(RETURN)
    assert window.has("Snare select")
    assert not window.has("Mic 2 select")


def test_show_in_matrix_chooses_the_channels_send(window):
    choose(window, "Guitar DI select", "Show in matrix")
    assert window.named("Show the matrix").checked is True
    assert value(window, "Chosen cell") == "Guitar DI \u2192 Monitors"


def test_a_playback_channel_offers_its_settings_and_nothing_to_copy(window):
    ask(window, "Calls \u00b7 phones select")
    assert window.has(MENU + "Settings")
    assert not window.has(MENU + "EQ")
    assert not window.has(MENU + "Dynamics")
    assert window.named(MENU + "Copy settings").enabled is False
    assert window.named(MENU + "Reset channel").enabled is False
    # The example puts this channel into mute group 1.
    assert window.named(MENU + "Mute group 1").checked is True


def test_the_menu_takes_the_arrow_keys_return_and_escape(window):
    ask(window, "Mic 2 select")
    # Down to the seventh line that can be chosen, the mute groups; two
    # keys to the right, one too many to the left and back.
    for key in (DOWN,) * 7 + (RIGHT, RIGHT, RIGHT, RIGHT, RIGHT, LEFT):
        window.key(key)
    window.key(RETURN)
    assert not window.has(RENAME)
    assert value(window, "Mic 2 groups") == "M3"
    # A line's own command: the second line down is the settings panel.
    ask(window, "Mic 2 select")
    window.key(DOWN)
    window.key(DOWN)
    window.key(RETURN)
    assert window.has("Mic 2 Settings")
    # Escape closes the menu and does nothing else.
    ask(window, "Mic 2 select")
    window.key(DOWN)
    window.key(ESCAPE)
    assert not window.has(RENAME)
    assert window.has("Mic 2 Settings")
    # The keys are the window's again: M mutes the channel of the menu.
    window.key("m")
    assert window.named("Mic 2 mute").checked is True


def test_the_menu_goes_with_a_press_beside_it_or_on_a_line_that_waits(window):
    ask(window, "Mic 2 select")
    window.click(window.named(MENU + "Paste settings"))
    assert not window.has(RENAME)
    assert window.named("Undo").enabled is False
    ask(window, "Mic 2 select")
    window.click(window.named("Synth select"))
    assert not window.has(RENAME)
    # The press beside the menu only sent it away.
    assert window.named("Synth select").checked is False
    assert window.named("Mic 2 select").checked is True


def test_the_right_button_let_go_over_the_menu_leaves_it_open(window):
    # The menu opens under the pointer, so the button that asked for it is
    # let go over it: that neither sends the menu away nor chooses a line.
    ask(window, "Guitar DI select")
    window.click(window.named(MENU + "Solo"), right=True)
    assert window.has(MENU + "Solo")
    assert window.named("Guitar DI solo").checked is False
    window.click(window.named(MENU + "Solo"))
    assert not window.has(MENU + "Solo")
    assert window.named("Guitar DI solo").checked is True


def test_the_right_button_turns_no_knob_and_moves_no_fader(window):
    knob = window.named("Guitar DI pan")
    window.drag(knob, knob.centre[0] + 60, knob.centre[1] - 40, right=True)
    assert value(window, "Guitar DI pan") == "C"
    window.key(ESCAPE)
    fader = window.named("Mic 2 send")
    window.drag(fader, fader.centre[0], fader.centre[1] - 40, right=True)
    assert value(window, "Mic 2 send") == "\u2212\u221e"
    assert window.named("Undo").enabled is False
    # The left button does both, from the same places.
    window.key(ESCAPE)
    knob = window.named("Guitar DI pan")
    window.drag(knob, knob.centre[0] + 60, knob.centre[1] - 40)
    assert value(window, "Guitar DI pan") == "R100"


def test_the_right_button_moves_no_window_and_no_handle(window):
    # Neither is part of a strip: no menu, and nothing goes along.
    window.click(window.named("Effects window"))
    frame = window.named("Effects: reverb and echo")
    title = window.named("Effects: reverb and echo title bar")
    window.drag(title, title.centre[0] + 80, title.centre[1] + 60, right=True)
    after = window.named("Effects: reverb and echo")
    assert (after.x, after.y) == (frame.x, frame.y)
    assert not window.has(RENAME)
    window.click(window.named("Close Effects: reverb and echo"))
    window.click(window.named("Room EQ window"))
    assert value(window, "Monitors Room EQ band 2") == "80 Hz, \u22124.5 dB, Q 4.0"
    handle = window.named("Monitors Room EQ band 2")
    window.drag(handle, handle.centre[0] + 40, handle.centre[1] - 30, right=True)
    assert value(window, "Monitors Room EQ band 2") == "80 Hz, \u22124.5 dB, Q 4.0"
    assert window.named("Undo").enabled is False


def test_the_right_button_does_not_move_a_row_by_its_bar():
    with running(width=840, height=672) as small:
        bar = small.named("Inputs row position")
        small.drag(bar, bar.centre[0] + 200, bar.centre[1], right=True)
        assert small.named("Inputs row position").value == "0"
        # The left button moves it, from the same place.
        bar = small.named("Inputs row position")
        small.drag(bar, bar.centre[0] + 200, bar.centre[1])
        assert float(small.named("Inputs row position").value) > 0

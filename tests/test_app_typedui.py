"""Typed values in the app's window: a knob that has the keyboard and the
level at a strip's foot, driven by pointer and key events without a
display.

Every test starts from the example desk in a window of its own. A press
goes to a control once: two presses on one spot are a double-click.
"""

import pytest
from app_window import AVAILABLE, ESCAPE, REASON, RETURN, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

ACCENT = (106, 170, 240)
RENAME = "Channel menu: Rename\u2026"


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def value(window, name):
    return window.named(name).value


def keys(window, text):
    for sign in text:
        window.key(sign)


def typed(window, name, text):
    """Give a knob the keyboard, open its value with Return and type one."""
    window.click(window.named(name))
    window.key(RETURN)
    keys(window, text)
    window.key(RETURN)


def undo(window):
    return window.named("Undo").description


def test_return_on_a_knob_opens_its_value_for_a_typed_one(window):
    window.click(window.named("Guitar DI pan"))
    assert not window.has("Guitar DI pan typed")
    window.key(RETURN)
    assert value(window, "Guitar DI pan typed") == "C"
    # The value stands chosen: what is typed takes its place.
    keys(window, "L30")
    assert value(window, "Guitar DI pan typed") == "L30"
    assert value(window, "Guitar DI pan") == "C"
    window.key(RETURN)
    assert not window.has("Guitar DI pan typed")
    assert value(window, "Guitar DI pan") == "L30"
    assert undo(window) == "Undo Guitar DI pan"
    # The knob has the keyboard again: an arrow turns it.
    window.key(UP)
    assert value(window, "Guitar DI pan") == "L25"


def test_a_digit_or_a_sign_on_a_knob_begins_a_new_value(window):
    window.click(window.named("Vocal Mic gain"))
    window.key("4")
    assert value(window, "Vocal Mic gain typed") == "4"
    window.key("0")
    window.key(RETURN)
    assert value(window, "Vocal Mic gain") == "40"
    # One sign is a value as well.
    window.click(window.named("Guitar DI gain"))
    window.key("7")
    window.key(RETURN)
    assert value(window, "Guitar DI gain") == "7"
    for name, sign in (("Vocal Mic pan", "."), ("Mic 2 pan", ","), ("Guitar DI pan", "-"),
                       ("Inst 4 pan", "\u2212")):
        window.click(window.named(name))
        window.key(sign)
        assert value(window, name + " typed") == sign
        window.key(ESCAPE)
    # A letter and a key of the app are no beginning of a value: they
    # reach the app.
    window.click(window.named("Synth pan"))
    window.key("m")
    assert not window.has("Synth pan typed")
    assert value(window, "Status message") == "Select a channel first"
    window.key("2", control=True)
    assert not window.has("Synth pan typed")
    assert undo(window) == "Undo Recall snapshot Mixing"


def test_the_field_lies_on_the_knobs_disc_with_the_accent_around_it():
    for width, height, scale in ((1600, 1000, 1), (2400, 1350, 1.0723)):
        with running(width, height) as window:
            knob, size = window.named("Guitar DI pan"), 42 * scale
            assert knob.width == pytest.approx(size, abs=0.01)
            window.click(knob)
            window.key(RETURN)
            field = window.named("Guitar DI pan typed")
            assert field.height == pytest.approx(20 * scale, abs=0.01)
            assert field.centre == pytest.approx((knob.centre[0], knob.y + size / 2), abs=0.01)
            # The text's room is 3 px inside the field.
            assert field.width == pytest.approx(36 * scale, abs=0.01)
            if scale == 1:
                # Elsewhere the line around the field lies across two rows of pixels.
                picture = window.picture()
                assert picture.pixel(round(field.centre[0]), round(field.y)) == ACCENT


def test_escape_keeps_the_value_and_the_knob_keeps_the_keyboard(window):
    window.click(window.named("Mic 2 pan"))
    window.key(RETURN)
    keys(window, "R40")
    assert value(window, "Mic 2 pan typed") == "R40"
    window.key(ESCAPE)
    assert not window.has("Mic 2 pan typed")
    assert value(window, "Mic 2 pan") == "C"
    assert undo(window) == "Nothing to undo"
    window.key(UP)
    assert value(window, "Mic 2 pan") == "R5"


def test_a_press_elsewhere_drops_what_was_typed_and_the_keyboard_stays_there(window):
    window.click(window.named("Mic 2 pan"))
    window.key(RETURN)
    window.key("9")
    window.click(window.named("Inst 4 pan"))
    assert not window.has("Mic 2 pan typed")
    window.key(UP)
    assert (value(window, "Mic 2 pan"), value(window, "Inst 4 pan")) == ("C", "R5")
    # A level's field closes the same way.
    window.click(window.named("Mic 2 send field"))
    window.key("3")
    window.click(window.named("Guitar DI pan"))
    assert not window.has("Mic 2 send typed")
    assert value(window, "Mic 2 send") == "\u2212\u221e"


def test_return_on_the_value_as_it_stood_sets_nothing(window):
    window.click(window.named("Vocal Mic EQ panel"))
    name = "Vocal Mic EQ band 2 frequency"
    window.scroll(window.named(name), up=True, shift=True)
    assert value(window, name) == "2841 Hz"
    window.click(window.named(name))
    window.key(RETURN)
    # The disc shows less than the value holds: it is not read back.
    assert value(window, name + " typed") == "2.84k"
    window.key(RETURN)
    assert not window.has(name + " typed")
    assert value(window, name) == "2841 Hz"


def test_a_text_that_is_no_value_is_told_and_changes_nothing(window):
    typed(window, "Inst 4 pan", "x")
    assert not window.has("Inst 4 pan typed")
    assert value(window, "Inst 4 pan") == "C"
    assert undo(window) == "Nothing to undo"
    assert value(window, "Status message") == 'Inst 4 pan: "x" is not a value'


def test_a_press_on_the_level_at_a_strips_foot_opens_it_for_a_typed_level(window):
    box = window.named("Guitar DI send field")
    window.click(box)
    field = window.named("Guitar DI send typed")
    assert field.value == "\u22129.0"
    # The field fills the level's box and wears the accent.
    assert (field.x, field.y, field.right, field.height) == (
        box.x + 3, box.y, box.right - 3, box.height)
    assert window.picture().pixel(round(box.x), round(box.centre[1])) == ACCENT
    keys(window, "-12,3")
    window.key(RETURN)
    assert not window.has("Guitar DI send typed")
    assert value(window, "Guitar DI send") == "\u221212.3"
    assert undo(window) == "Undo Guitar DI send"
    # The fader has the keyboard: an arrow moves it to its next step.
    window.key(UP)
    assert value(window, "Guitar DI send") == "\u221212.0"
    # Silence is typed as it is written.
    window.click(window.named("Vocal Mic send field"))
    keys(window, "-inf")
    window.key(RETURN)
    assert value(window, "Vocal Mic send") == "\u2212\u221e"


def test_a_fader_with_the_keyboard_opens_its_level_by_return_a_digit_or_a_sign(window):
    # A press on a fader's slot moves it there and gives it the keyboard.
    window.click(window.named("Guitar DI send"))
    keys(window, "-20")
    assert value(window, "Guitar DI send typed") == "-20"
    window.key(RETURN)
    assert value(window, "Guitar DI send") == "\u221220.0"
    # After a typed level the fader has the keyboard: Return opens the
    # level as it stands, and Escape gives the keyboard back.
    window.key(RETURN)
    assert value(window, "Guitar DI send typed") == "\u221220.0"
    keys(window, "3")
    window.key(ESCAPE)
    assert not window.has("Guitar DI send typed")
    window.key(UP)
    assert value(window, "Guitar DI send") == "\u221219.5"
    # A key of the app is no beginning of a level.
    window.key("2", control=True)
    assert not window.has("Guitar DI send typed")
    assert undo(window) == "Undo Recall snapshot Mixing"


def test_letters_typed_into_a_level_are_not_the_apps_keys(window):
    window.click(window.named("Mic 2 send field"))
    keys(window, "ms")
    assert value(window, "Mic 2 send typed") == "ms"
    assert window.named("Mic 2 mute").checked is False
    assert window.named("Mic 2 solo").checked is False
    window.key(RETURN)
    assert value(window, "Mic 2 send") == "\u2212\u221e"
    assert value(window, "Status message") == 'Mic 2 send: "ms" is not a value'


def test_a_right_press_on_the_level_asks_for_the_strips_menu(window):
    window.click(window.named("Inst 4 send field"), right=True)
    assert window.has(RENAME)
    assert not window.has("Inst 4 send typed")


def test_a_knob_of_a_panel_takes_a_typed_value(window):
    window.click(window.named("Vocal Mic EQ panel"))
    typed(window, "Vocal Mic EQ band 1 gain", "3,2")
    assert value(window, "Vocal Mic EQ band 1 gain") == "+3.0 dB"
    assert undo(window) == "Undo Vocal Mic EQ band 1 gain"


def test_a_knob_of_the_effects_takes_a_typed_value(window):
    typed(window, "Echo feedback", "50")
    assert value(window, "Echo feedback") == "50"
    assert undo(window) == "Undo Echo feedback"


def test_a_volume_of_the_control_room_takes_a_typed_level(window):
    typed(window, "Control room main volume", "-30")
    assert value(window, "Control room main volume") == "\u221230.0 dB"
    assert value(window, "Monitors volume") == "\u221230.0"
    assert undo(window) == "Undo Monitors volume"


def test_a_setting_in_the_device_window_takes_a_typed_value(window):
    window.click(window.named("Device window"))
    typed(window, "Dim reduction", "-30")
    assert value(window, "Dim reduction") == "\u221230.0 dB"
    assert undo(window) == "Undo Dim reduction"


def test_the_knobs_above_the_matrix_take_typed_values(window):
    window.click(window.named("Show the matrix"))
    window.click(window.named("Vocal Mic to Monitors"))
    typed(window, "Cell level", "-20")
    assert value(window, "Cell level") == "\u221220.0 dB"
    assert undo(window) == "Undo Vocal Mic to Monitors"
    typed(window, "Cell pan", "R20")
    assert value(window, "Cell pan") == "R20"
    assert undo(window) == "Undo Vocal Mic to Monitors pan"

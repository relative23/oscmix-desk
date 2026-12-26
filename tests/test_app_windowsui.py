"""The windows over the mixer in the app's window: the effects, the
device and the preferences, opened, moved and used by pointer and key
events without a display.

Every test starts from the example desk in a window of its own. A
control that stands in a panel and in a window is read inside its part.
"""

import itertools

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

EFFECTS = "Effects: reverb and echo"


@pytest.fixture
def window():
    with running() as shown:
        yield shown


@pytest.fixture
def wide():
    with running(width=1920, height=1080) as shown:
        yield shown


def opened(window, key, title):
    """Open a window by its key in the toolbar and return its frame."""
    window.click(window.named("%s window" % key))
    return window.named(title)


def test_a_key_of_the_toolbar_opens_a_window_and_closes_it(window):
    assert not window.has(EFFECTS)
    assert window.named("Effects window").checked is False
    frame = opened(window, "Effects", EFFECTS)
    assert window.named("Effects window").checked is True
    # It stands in the room below the toolbar, wholly inside it.
    assert frame.x >= 0
    assert frame.y >= window.named("Toolbar").bottom
    assert frame.right <= window.width
    assert frame.bottom <= window.height
    window.click(window.named("Effects window"))
    assert not window.has(EFFECTS)
    assert window.named("Effects window").checked is False


def test_the_key_in_a_windows_title_closes_it(window):
    opened(window, "Device", "Device")
    window.click(window.named("Close Device"))
    assert not window.has("Device")
    assert window.named("Device window").checked is False


def test_the_effects_panel_opens_the_window_with_every_value(window):
    key = window.named("Every value of the effects")
    assert key.checked is False
    window.click(key)
    assert window.has(EFFECTS)
    assert window.named("Every value of the effects").checked is True
    assert window.named("Effects window").checked is True
    window.click(window.named("Every value of the effects"))
    assert not window.has(EFFECTS)


def test_the_windows_open_one_before_the_other_and_a_press_brings_one_forward(window):
    effects = opened(window, "Effects", EFFECTS)
    smaller = opened(window, "Preferences", "Preferences")
    assert (window.named(EFFECTS).description, smaller.description) == ("", "in front")
    # The smaller window stands wholly before the larger one, and its title
    # lies over a card of the effects window, where the card is plain.
    assert effects.x < smaller.x
    assert smaller.right < effects.right
    assert effects.y < smaller.y
    assert smaller.bottom < effects.bottom
    spot = int(smaller.x) + 70, int(smaller.y) + 16
    card = window.inside(effects, "Reverb")
    assert card.x + 100 < spot[0] < card.right - 60
    assert card.y + 8 < spot[1] < card.bottom
    title = sum(window.picture().pixel(*spot))
    window.click(window.named(EFFECTS + " title bar"))
    assert (window.named(EFFECTS).description, window.named("Preferences").description) == (
        "in front", "")
    # The same spot now shows the card of the effects window, which is lighter.
    assert sum(window.picture().pixel(*spot)) > title + 60
    # The smaller window lies wholly under the larger one: its key in the
    # toolbar brings it back to the front, and a second press closes it.
    window.click(window.named("Preferences window"))
    assert window.named("Preferences").description == "in front"
    assert sum(window.picture().pixel(*spot)) == title
    window.click(window.named("Preferences window"))
    assert not window.has("Preferences")
    assert window.named(EFFECTS).description == "in front"


def test_a_window_moves_by_its_title_and_stays_in_reach(window):
    frame = opened(window, "Preferences", "Preferences")
    title = window.named("Preferences title bar")
    window.drag(title, title.centre[0] + 150, title.centre[1] + 90)
    moved = window.named("Preferences")
    assert (moved.x, moved.y) == (frame.x + 150, frame.y + 90)
    # Dragged far out to the left and below, its title stays where a hand
    # finds it: above the status bar.
    title = window.named("Preferences title bar")
    window.drag(title, -900, window.height + 400)
    far = window.named("Preferences")
    assert far.right == 120
    assert far.y == window.named("Status bar").y - 32
    # And far up, the title does not slip under the toolbar.
    title = window.named("Preferences title bar")
    window.drag(title, title.centre[0] + 600, -300)
    assert window.named("Preferences").y == window.named("Toolbar").bottom


def test_a_window_takes_the_pointer_from_what_lies_below():
    with running(width=840, height=672) as small:
        frame = opened(small, "Effects", EFFECTS)
        assert frame.x >= 0
        assert frame.right <= small.width
        assert frame.bottom <= small.height
        # The rows below could move by the wheel, and a click could choose
        # a strip: neither passes the window, on its title or beside its
        # controls.
        small.scroll(small.named(EFFECTS + " title bar"), up=False)
        card = small.inside(frame, "FX returns of the outputs")
        small.scroll(card, up=False)
        small.click(card)
        assert small.named("Inputs row position").value == "0"
        assert small.named("Playback row position").value == "0"
        assert not any(element.checked for element in small._read()
                       if element.label.endswith(" select"))


def test_the_effects_window_holds_every_knob_and_dims_what_the_type_leaves(window):
    frame = opened(window, "Effects", EFFECTS)
    knobs = [element for element in window.of_kind("WindowKnob")
             if frame.x < element.x < frame.right]
    assert len(knobs) == 16
    for knob in knobs:
        assert frame.y + 32 < knob.y
        assert knob.bottom < frame.bottom
    used = {knob.label for knob in knobs if knob.enabled}
    assert used == {
        "Reverb pre-delay", "Reverb room scale", "Reverb low cut", "Reverb high cut",
        "Reverb smooth", "Reverb width", "Reverb volume", "Echo delay", "Echo feedback",
        "Echo width", "Echo volume"}
    attack = window.inside(frame, "Reverb attack")
    window.click(window.inside(frame, "Reverb type"))
    window.click(window.named("Reverb type Envelope"))
    after = window.inside(window.named(EFFECTS), "Reverb attack")
    assert (attack.enabled, after.enabled) == (False, True)
    # The knob waited in its place: nothing moved when the type changed.
    assert (after.x, after.y) == (attack.x, attack.y)
    assert window.inside(window.named(EFFECTS), "Reverb room scale").enabled is False


def test_a_knob_of_the_window_and_of_the_panel_turn_one_value(window):
    frame = opened(window, "Effects", EFFECTS)
    panel = window.named("Effects")
    window.scroll(window.inside(frame, "Reverb pre-delay"), up=True)
    assert window.inside(frame, "Reverb pre-delay").value == "35 ms"
    assert window.inside(panel, "Reverb pre-delay").value == "35 ms"
    assert window.named("Undo").description == "Undo Reverb pre-delay"
    window.click(window.inside(frame, "Echo on"))
    assert window.inside(panel, "Echo on").checked is True


def test_the_window_reaches_the_values_the_panel_has_no_room_for(window):
    frame = opened(window, "Effects", EFFECTS)
    window.scroll(window.named("Reverb width"), up=False)
    assert window.named("Reverb width").value == "0.98"
    window.scroll(window.named("Echo width"), up=False)
    assert window.named("Echo width").value == "0.98"
    assert window.named("Echo high cut").value == "8kHz"
    window.click(window.named("Echo high cut"))
    window.click(window.named("Echo high cut 2kHz"))
    assert window.named("Echo high cut").value == "2kHz"
    assert window.named("Undo").description == "Undo Echo high cut"
    # A double-click has no value to return to here either.
    window.click(window.inside(frame, "Reverb volume"), double=True)
    assert window.inside(frame, "Reverb volume").value == "\u22126.0 dB"


def test_the_window_lists_the_sends_and_the_returns_that_are_on(window):
    frame = opened(window, "Effects", EFFECTS)
    sends = window.inside(frame, "FX sends of the inputs")
    returns = window.inside(frame, "FX returns of the outputs")
    assert window.inside(sends, "Vocal Mic").value == "\u221218.0 dB"
    assert window.inside(sends, "Guitar DI").value == "\u221230.0 dB"
    assert window.inside(returns, "Monitors").value == "\u22126.0 dB"
    assert window.inside(returns, "Phones").value == "\u221210.0 dB"


def test_the_device_window_sets_what_dim_and_recall_stand_for(window):
    frame = opened(window, "Device", "Device")
    assert window.named("Dim reduction").value == "\u221220.0 dB"
    window.scroll(window.named("Dim reduction"), up=True)
    assert window.named("Dim reduction").value == "\u221218.9 dB"
    assert window.named("Undo").description == "Undo Dim reduction"
    window.scroll(window.named("Recall volume"), up=False, shift=True)
    assert window.named("Recall volume").value == "\u221218.1 dB"
    # Neither has a neutral value: a double-click leaves it where it stands.
    window.click(window.named("Recall volume"), double=True)
    assert window.named("Recall volume").value == "\u221218.1 dB"
    # The switches are the keys of the control room panel once more.
    panel = window.of_kind("RoomPanel")[0]
    assert window.inside(panel, "Dim the main out").checked is False
    window.click(window.inside(frame, "Dim the main out"))
    assert window.inside(panel, "Dim the main out").checked is True
    assert window.inside(frame, "Dim the main out").checked is True


def test_the_device_window_chooses_the_main_out_as_the_panel_does(wide):
    frame = opened(wide, "Device", "Device")
    panel = wide.of_kind("RoomPanel")[0]
    wide.click(wide.inside(frame, "Main out"))
    wide.click(wide.named("Main out Out 3/4 (3/4)"))
    assert wide.inside(frame, "Main out").value == "Out 3/4 (3/4)"
    assert wide.inside(panel, "Main out").value == "Out 3/4 (3/4)"
    assert wide.named("Out 3/4 role").value == "MAIN"
    wide.click(wide.inside(wide.named("Device"), "Main out"))
    wide.click(wide.named("Main out None"))
    for name in ("Dim the main out", "Main out in mono"):
        assert wide.inside(wide.named("Device"), name).enabled is False
    assert wide.inside(wide.named("Device"), "Mute enable").enabled is True


def test_the_device_window_gives_the_apps_four_what_they_work_on(wide):
    frame = opened(wide, "Device", "Device")
    room, own = wide.inside(frame, "Control room"), wide.named("Done by this app")
    assert frame.y < room.y < room.bottom < own.y < own.bottom < frame.bottom
    for name, value in (("Speaker B output", "Speakers B (5/6)"),
                        ("Ext. input source", "SPDIF"), ("Talkback input", "Mic 2"),
                        ("Ext. input gain", "0.0 dB"), ("Talkback dim", "\u221220.0 dB")):
        part = wide.named(name)
        assert part.value == value
        assert own.x < part.x
        assert part.right < own.right
        assert own.y < part.y
        assert part.bottom < own.bottom
    # Another input for the external input: its key then plays that one.
    wide.click(wide.named("Ext. input source"))
    wide.click(wide.named("Ext. input source AES"))
    assert wide.named("Ext. input source").value == "AES"
    assert wide.named("Undo").description == "Undo Ext. input source"
    wide.click(wide.named("Ext. input"))
    assert wide.named("Status message").value == "Ext. input on: the main out plays AES alone"
    wide.click(wide.named("Talkback input"))
    wide.click(wide.named("Talkback input Vocal Mic"))
    wide.click(wide.named("Talkback"))
    assert wide.named("Status message").value == (
        "Talkback on: Vocal Mic speaks to Phones, the rest 20 dB lower")


def test_without_its_output_speaker_b_stays_off_and_says_what_it_needs(wide):
    opened(wide, "Device", "Device")
    assert wide.named("Speakers B role").value == "SPK B"
    wide.click(wide.named("Speaker B output"))
    wide.click(wide.named("Speaker B output None"))
    assert wide.named("Speaker B output").value == "None"
    assert wide.named("Undo").description == "Undo Speaker B output"
    assert not wide.has("Speakers B role")
    lacks = "Speaker B needs its output: choose it in the Device window"
    assert wide.named("Speaker B").description == lacks
    wide.click(wide.named("Speaker B"))
    assert wide.named("Speaker B").checked is False
    assert wide.named("Status message").value == lacks
    # Given the main out's own output it is no second pair either.
    wide.click(wide.named("Speaker B output"))
    wide.click(wide.named("Speaker B output Monitors (1/2)"))
    assert wide.named("Speaker B").description == (
        "Speaker B needs an output other than the main out")


def test_the_two_knobs_of_the_app_set_a_gain_and_how_far_talkback_lowers(window):
    opened(window, "Device", "Device")
    window.scroll(window.named("Ext. input gain"), up=False)
    assert window.named("Ext. input gain").value == "\u22121.0 dB"
    assert window.named("Undo").description == "Undo Ext. input gain"
    window.scroll(window.named("Talkback dim"), up=True, shift=True)
    assert window.named("Talkback dim").value == "\u221219.5 dB"
    assert window.named("Undo").description == "Undo Talkback dim"
    window.click(window.named("Talkback"))
    assert window.named("Status message").value == (
        "Talkback on: Mic 2 speaks to Phones, the rest 19.5 dB lower")


def test_the_device_window_fits_the_smallest_window():
    with running(width=840, height=672) as small:
        frame = opened(small, "Device", "Device")
        assert frame.x >= 0
        assert frame.right <= small.width
        assert frame.y >= small.named("Toolbar").bottom
        assert frame.bottom <= small.named("Status bar").y
        assert small.named("Done by this app").bottom < frame.bottom
        # Beside them stands what the interface says of itself, a line each.
        own, last = small.named("Done by this app"), None
        for title, lines in (("Clock", 5), ("Hardware options", 8), ("DSP", 2)):
            card = small.named(title)
            said = [part for part in small.of_kind("FactRow")
                    if card.y < part.y and part.bottom < card.bottom]
            assert len(said) == lines
            assert all(card.x < part.x and part.right < card.right for part in said)
            assert all(under.y >= over.bottom for over, under in itertools.pairwise(said))
            assert card.x > own.right
            assert card.right < frame.right
            assert last is None or card.y > last.bottom
            last = card
        assert last.bottom < frame.bottom


def test_the_device_window_says_what_an_interface_says_of_itself(window):
    frame = opened(window, "Device", "Device")
    lists = {"Clock source": "Internal", "Optical out": "ADAT", "SPDIF format": "Consumer",
             "Class-compliant mix": "TotalMix App", "Standalone ARC": "Normal", "Lock keys": "Off"}
    words = {"Sample rate": "48 kHz", "Class-compliant mode": "On", "DSP version": "36",
             "DSP load": "27 %"}
    switches = {"Word clock out": False, "Word clock termination": False,
                "Word clock single speed": False, "Standalone MIDI": True, "Remap keys": False}
    said = {name: window.inside(frame, name) for name in (*lists, *words, *switches)}
    assert {name: said[name].value for name in (*lists, *words)} == {**lists, **words}
    assert {name: said[name].checked for name in switches} == switches
    # What the interface only says is a word: a press on it changes nothing.
    window.click(said["Class-compliant mode"])
    assert window.inside(frame, "Class-compliant mode").value == "On"


def test_the_preferences_put_the_phones_on_an_output(wide):
    frame = opened(wide, "Preferences", "Preferences")
    panel = wide.of_kind("RoomPanel")[0]
    assert wide.inside(frame, "Phones output").value == "Phones (7/8)"
    assert wide.inside(panel, "Phones output").value == "Phones (7/8)"
    assert wide.named("Phones role").value == "PH"
    wide.click(wide.inside(frame, "Phones output"))
    wide.click(wide.named("Phones output Out 3/4 (3/4)"))
    assert wide.inside(frame, "Phones output").value == "Out 3/4 (3/4)"
    assert wide.inside(panel, "Phones output").value == "Out 3/4 (3/4)"
    assert wide.named("Out 3/4 role").value == "PH"
    assert not wide.has("Phones role")
    assert wide.named("Control room phones volume").value == "\u221210.0 dB"
    assert wide.named("Undo").description == "Undo Phones output"
    wide.click(wide.inside(frame, "Phones output"))
    wide.click(wide.named("Phones output None"))
    assert wide.inside(frame, "Phones output").value == "None"
    assert not wide.has("Control room phones volume")


def test_the_preferences_set_the_peak_hold_and_the_rms_bars(window):
    opened(window, "Preferences", "Preferences")
    assert window.named("Peak hold 2 s").checked is True
    window.click(window.named("Peak hold 10 s"))
    assert window.named("Peak hold 10 s").checked is True
    assert window.named("Peak hold 2 s").checked is False
    # The switch and the option of the side column are one setting.
    assert window.named("Show the RMS level with the peak").checked is True
    window.click(window.named("Show the RMS level with the peak"))
    assert window.named("Show the RMS level with the peak").checked is False
    assert window.named("Show the RMS level in the meters").checked is False
    assert window.named("Undo").enabled is False


def test_the_windows_stay_open_over_the_matrix(window):
    opened(window, "Effects", EFFECTS)
    window.click(window.named("Show the matrix"))
    assert window.has(EFFECTS)
    assert window.has("Matrix")
    window.scroll(window.named("Echo feedback"), up=True)
    assert window.named("Echo feedback").value == "37"

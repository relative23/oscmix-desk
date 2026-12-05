"""The effects panel and the control room panel in the app's window, read
and driven by pointer and key events without a display.

Every test starts from the example desk in a window of its own. The
panels stand at the end of the playback and the output row; a window
too narrow for a row shows them once the row is moved to its end.
"""

import pytest
from app_window import AVAILABLE, END, REASON, RETURN, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

GAP = 6
THIS_APP = ("Speaker B", "Ext. input", "Mute FX", "Talkback")
#: The ground of an open list, as the window's colours name it (panel-2).
LIST_GROUND = (43, 48, 54)
ACCENT = (106, 170, 240)


@pytest.fixture
def window():
    with running() as shown:
        yield shown


@pytest.fixture
def wide():
    with running(width=1920, height=1080) as shown:
        yield shown


def value(window, name):
    return window.named(name).value


def row(window, title):
    """A row of the mixer; a strip's tag can wear the same word."""
    found = [element for element in window.of_kind("Row") if element.label == title]
    assert len(found) == 1
    return found[0]


def to_the_end(window, title):
    """Move a row that is wider than its room to its end, by the wheel on
    its bar."""
    if window.has("%s row position" % title):
        for _ in range(8):
            window.scroll(window.named("%s row position" % title), up=False)


def test_each_panel_stands_at_the_end_of_its_row_as_wide_as_two_strips(wide):
    effects, room = wide.named("Effects"), wide.named("Control room")
    last = wide.named("Playback 19/20")
    assert effects.x == last.right + GAP
    assert effects.width == 2 * last.width + GAP
    assert (effects.y, effects.height) == (last.y, last.height)
    assert effects.right <= row(wide, "Playback").right
    assert (room.x, room.width) == (effects.x, effects.width)
    assert row(wide, "Outputs").y < room.y < room.bottom <= row(wide, "Outputs").bottom
    # Ten strips and a panel are as wide as the twelve inputs: nothing moves.
    assert effects.right == wide.named("ADAT 1/2").right + 3 * (last.width + GAP)
    for title in ("Inputs", "Playback", "Outputs"):
        assert not wide.has("%s row position" % title)


def test_a_panel_keeps_its_least_width_where_the_strips_are_narrow(window):
    effects, room = window.named("Effects"), window.named("Control room")
    strip = window.named("Playback 19/20")
    assert strip.width < 107
    assert (effects.width, room.width) == (212, 212)
    assert effects.x == strip.right + GAP
    # The strips give the panel its room: the rows still fit the window.
    assert effects.right <= row(window, "Playback").right
    for title in ("Inputs", "Playback", "Outputs"):
        assert not window.has("%s row position" % title)
    # Two volumes side by side would cut the name of the main out: a
    # panel this narrow shows the main out alone.
    assert not window.has("Control room phones volume")
    assert window.named("Main out").width == effects.width - 18


def test_a_switch_turns_its_effect_off_and_undo_turns_it_on_again(window):
    assert window.named("Reverb on").checked is True
    assert window.named("Echo on").checked is False
    window.click(window.named("Reverb on"))
    assert window.named("Reverb on").checked is False
    assert window.named("Undo").description == "Undo Reverb"
    window.click(window.named("Echo on"))
    assert window.named("Echo on").checked is True
    window.click(window.named("Undo"))
    window.click(window.named("Undo"))
    assert window.named("Reverb on").checked is True
    assert window.named("Echo on").checked is False


def test_a_drag_turns_a_knob_of_the_reverb_and_is_one_step(window):
    knob = window.named("Reverb pre-delay")
    assert knob.value == "18 ms"
    # 200 px are the whole way of 999 ms: 40 px to the right add a fifth.
    window.drag(knob, knob.centre[0] + 40, knob.centre[1])
    assert value(window, "Reverb pre-delay") == "218 ms"
    assert window.named("Undo").description == "Undo Reverb pre-delay"
    window.click(window.named("Undo"))
    assert value(window, "Reverb pre-delay") == "18 ms"
    assert window.named("Undo").enabled is False


def test_wheel_and_arrow_keys_step_a_knob_of_the_echo(window):
    assert value(window, "Echo feedback") == "35"
    window.scroll(window.named("Echo feedback"), up=True)
    assert value(window, "Echo feedback") == "37"
    window.scroll(window.named("Echo feedback"), up=True, shift=True)
    assert value(window, "Echo feedback") == "38"
    window.click(window.named("Echo delay"))
    window.key(UP)
    assert value(window, "Echo delay") == "0.453 s"


def test_the_knobs_of_an_effect_that_is_off_still_turn(window):
    assert window.named("Echo on").checked is False
    window.scroll(window.named("Echo volume"), up=False)
    assert value(window, "Echo volume") == "\u221213.2 dB"


def test_a_double_click_leaves_a_knob_of_an_effect_where_it_stands(window):
    window.click(window.named("Reverb volume"), double=True)
    assert value(window, "Reverb volume") == "\u22126.0 dB"
    assert window.named("Undo").enabled is False


def test_the_type_of_the_reverb_is_chosen_from_its_list_and_changes_its_knobs(window):
    assert value(window, "Reverb type") == "Medium Room"
    assert window.has("Reverb room scale")
    window.click(window.named("Reverb type"))
    window.click(window.named("Reverb type Space"))
    assert value(window, "Reverb type") == "Space"
    assert not window.has("Reverb type Gated"), "the list closes after the choice"
    assert value(window, "Reverb time") == "1.2 s"
    assert not window.has("Reverb room scale")
    assert window.named("Undo").description == "Undo Reverb type"
    window.click(window.named("Echo type"))
    window.click(window.named("Echo type Pong Echo"))
    assert value(window, "Echo type") == "Pong Echo"


def test_a_high_panel_shows_five_values_of_the_reverb_and_a_low_one_two():
    with running(width=1440, height=900) as low:
        assert len(low.of_kind("EffectKnob")) == 6
        assert not low.has("Reverb smooth")
    with running(width=2400, height=1350) as high:
        assert len(high.of_kind("EffectKnob")) == 9
        assert value(high, "Reverb smooth") == "50"
        assert high.named("Reverb volume").y > high.named("Reverb room scale").bottom


def test_the_main_knob_is_the_fader_of_the_main_out(window):
    knob = window.named("Control room main volume")
    assert knob.value == "\u221212.0 dB"
    window.drag(knob, knob.centre[0] + 20, knob.centre[1])
    assert value(window, "Control room main volume") == "\u22127.5 dB"
    assert value(window, "Monitors volume") == "\u22127.5"
    # Speakers B is tied to the monitors in fader group 2 and follows.
    assert value(window, "Speakers B volume") == "\u22129.5"
    assert window.named("Undo").description == "Undo Monitors volume"
    window.click(window.named("Undo"))
    assert value(window, "Control room main volume") == "\u221212.0 dB"
    assert value(window, "Speakers B volume") == "\u221214.0"


def test_a_volume_knob_steps_by_the_wheel_and_has_no_value_to_return_to(window):
    window.scroll(window.named("Control room main volume"), up=True)
    assert value(window, "Monitors volume") == "\u221211.5"
    # A double-click on a fader sets 0 dB; on the volume of a room that
    # would be a blast, so the knob stays where it is.
    window.click(window.named("Control room main volume"), double=True)
    assert value(window, "Monitors volume") == "\u221211.5"


def test_the_phones_have_a_knob_of_their_own_beside_the_main_out(wide):
    assert value(wide, "Phones output") == "Phones (7/8)"
    main, phones = (wide.named("Control room main volume"),
                    wide.named("Control room phones volume"))
    assert phones.value == "\u221218.0 dB"
    assert main.right < phones.x
    assert (main.y, main.width) == (phones.y, phones.width)
    wide.scroll(phones, up=False)
    assert value(wide, "Phones volume") == "\u221218.5"
    assert value(wide, "Control room phones volume") == "\u221218.5 dB"


def test_recall_returns_the_main_out_to_its_volume_and_shows_it(window):
    key = window.named("Recall the main volume")
    assert key.checked is False
    window.click(key)
    assert value(window, "Monitors volume") == "\u221218.0"
    assert window.named("Recall the main volume").checked is True
    assert window.named("Undo").description == "Undo Recall Monitors volume"
    window.scroll(window.named("Control room main volume"), up=True)
    assert window.named("Recall the main volume").checked is False


def test_the_keys_of_the_interface_switch_and_are_steps_of_the_history(window):
    assert window.named("Mute enable").checked is True
    for name, step in (("Dim the main out", "Dim"), ("Main out in mono", "Main mono")):
        assert window.named(name).checked is False
        window.click(window.named(name))
        assert window.named(name).checked is True
        assert window.named("Undo").description == "Undo %s" % step
    window.click(window.named("Mute enable"))
    assert window.named("Mute enable").checked is False
    window.click(window.named("Undo"))
    assert window.named("Mute enable").checked is True
    assert window.named("Dim the main out").checked is True


def test_the_four_keys_of_the_app_switch_and_say_what_they_do(window):
    said = {"Speaker B": "Speaker B on: Speakers B plays the main mix, Monitors is silent",
            "Ext. input": "Ext. input on: the main out plays SPDIF alone",
            "Mute FX": "Mute FX on: no reverb and no echo on the main out",
            "Talkback": "Talkback on: Mic 2 speaks to Phones, the rest 20 dB lower"}
    for name in THIS_APP:
        key = window.named(name)
        assert (key.enabled, key.checked, key.description) == (True, False, "")
        window.click(key)
        assert window.named(name).checked is True
        assert window.named("Status message").value == said[name]
        assert window.named("Undo").description == "Undo %s" % name
    window.click(window.named("Undo"))
    assert window.named("Talkback").checked is False
    assert window.named("Mute FX").checked is True


def brightest(window, part):
    """The lightest place of a part, as the sum of its three colours."""
    picture = window.picture()
    return max(sum(picture.pixel(x, y))
               for y in range(int(part.y) + 2, int(part.bottom) - 2)
               for x in range(int(part.x) + 2, int(part.right) - 2))


def test_a_key_of_the_app_that_lacks_something_says_what_and_stays_off(wide):
    # A key that has all it needs is printed in the light of the text
    # (235, 239, 243).
    assert brightest(wide, wide.named("Speaker B")) == 717
    wide.click(wide.named("Main out"))
    wide.click(wide.named("Main out None"))
    key = wide.named("Speaker B")
    assert (key.enabled, key.description) == (True, "Speaker B needs a main out")
    # It stands dimmed (169, 177, 187) and still takes the press.
    assert brightest(wide, key) == 533
    wide.click(key)
    assert wide.named("Speaker B").checked is False
    assert wide.named("Status message").value == "Speaker B needs a main out"
    assert wide.named("Undo").description == "Undo Main out"
    # Talkback works on the phones and lacks nothing.
    assert wide.named("Talkback").description == ""
    assert brightest(wide, wide.named("Talkback")) == 717


def test_the_strips_show_the_second_pair_and_which_of_the_two_plays(wide):
    def filled(tag):
        # Left of the word, inside the tag.
        return wide.picture().pixel(int(tag.x) - 3, int(tag.y) + 7) == ACCENT

    main, second = wide.named("Monitors role"), wide.named("Speakers B role")
    assert (main.value, main.description) == ("MAIN", "")
    assert (second.value, second.description) == ("SPK B", "silent")
    assert (filled(main), filled(second)) == (True, False)
    wide.click(wide.named("Speaker B"))
    main, second = wide.named("Monitors role"), wide.named("Speakers B role")
    assert (main.description, second.description) == ("silent", "")
    assert (filled(main), filled(second)) == (False, True)


def test_the_main_out_is_chosen_from_the_outputs_and_the_strips_show_it(wide):
    assert value(wide, "Main out") == "Monitors (1/2)"
    assert (value(wide, "Monitors role"), value(wide, "Phones role")) == ("MAIN", "PH")
    wide.click(wide.named("Main out"))
    wide.click(wide.named("Main out Phones (7/8)"))
    assert value(wide, "Main out") == "Phones (7/8)"
    assert value(wide, "Phones role") == "MAIN"
    assert not wide.has("Monitors role")
    assert value(wide, "Control room main volume") == "\u221218.0 dB"
    # The phones on the main out are no second volume.
    assert not wide.has("Control room phones volume")
    assert wide.named("Undo").description == "Undo Main out"


def test_without_a_main_out_its_knob_and_its_keys_wait(wide):
    wide.click(wide.named("Main out"))
    wide.click(wide.named("Main out None"))
    assert value(wide, "Main out") == "None"
    knob = wide.named("Control room main volume")
    assert (knob.enabled, knob.value) == (False, "no output")
    for name in ("Dim the main out", "Recall the main volume", "Main out in mono"):
        assert wide.named(name).enabled is False
    assert wide.named("Mute enable").enabled is True
    assert wide.named("Control room phones volume").enabled is True
    assert not wide.has("Monitors role")


@pytest.mark.parametrize(("width", "height"), [(960, 744), (1440, 900), (1920, 1080),
                                               (2400, 1350)])
def test_the_panels_hold_their_parts_at_every_size(width, height):
    with running(width=width, height=height) as shown:
        to_the_end(shown, "Playback")
        to_the_end(shown, "Outputs")
        for title, kinds in (("Effects", ("EffectKnob", "Switch", "Chooser")),
                             ("Control room", ("Knob", "RoomKey", "Chooser"))):
            frame = shown.named(title)
            assert frame.right <= shown.named("Side column").x
            parts = [element for kind in kinds for element in shown.of_kind(kind)
                     if frame.x <= element.x < frame.right and frame.y <= element.y < frame.bottom]
            assert len(parts) >= 9, title
            for part in parts:
                assert frame.x + 9 <= part.x, part.label
                assert part.right <= frame.right - 9 + 0.5, part.label
                assert frame.y + 25 <= part.y, part.label
                assert part.bottom <= frame.bottom - 8 + 0.5, part.label
        # The echo begins below the reverb's knobs, the keys below the volumes.
        assert shown.named("Reverb volume").bottom <= shown.named("Echo on").y
        assert shown.named("Main out").bottom <= shown.named("Dim the main out").y
        assert shown.named("Control room main volume").bottom <= shown.named("Main out").y + 9


def test_a_long_list_stands_in_two_columns_and_opens_away_from_the_lower_edge():
    # An element of an open list tells its place within the list, not in
    # the window: where the list stands is read from the picture.
    with running(width=960, height=744) as small:
        to_the_end(small, "Playback")
        to_the_end(small, "Outputs")
        types = small.named("Reverb type")
        small.click(types)
        first, second = small.named("Reverb type Small Room"), small.named("Reverb type Echoistic")
        assert first.y == second.y
        assert first.right <= second.x
        assert small.named("Reverb type Old School").bottom == first.y + 8 * first.height
        assert small.picture().pixel(int(types.x) + 2, int(types.bottom) + 10) == LIST_GROUND
        small.click(small.named("Reverb type Small Room"))
        # The list of outputs opens upwards: it stands above its chooser
        # and leaves the keys below it uncovered.
        chooser, key = small.named("Main out"), small.named("Dim the main out")
        above = int(chooser.x) + 2, int(chooser.y) - 10
        below = int(key.x) + 3, int(key.y) + 3
        before = small.picture()
        assert before.pixel(*above) != LIST_GROUND
        small.click(chooser)
        opened = small.picture()
        assert opened.pixel(*above) == LIST_GROUND
        assert opened.pixel(*below) == before.pixel(*below)


def test_the_wheel_moves_a_row_from_its_bar():
    with running(width=960, height=744) as small:
        assert value(small, "Playback row position") == "0"
        small.scroll(small.named("Playback row position"), up=False)
        assert value(small, "Playback row position") == "120"
        small.scroll(small.named("Playback row position"), up=True)
        assert value(small, "Playback row position") == "0"


def test_a_panel_beside_a_strip_moves_the_effects_further_along_the_row(wide):
    wide.click(wide.named("out-34 settings panel"))
    panel = wide.named("out-34 Settings")
    to_the_end(wide, "Playback")
    assert wide.named("Playback 19/20").x > panel.right
    effects = wide.named("Effects")
    assert effects.x == wide.named("Playback 19/20").right + GAP
    assert effects.right == row(wide, "Playback").right - GAP


def test_a_renamed_output_is_renamed_in_the_lists_that_offer_it(wide):
    wide.click(wide.named("Stream settings panel"))
    wide.click(wide.named("Stream name"))
    wide.key(END)
    wide.key("2")
    wide.key(RETURN)
    wide.click(wide.named("Close Stream2 Settings"))
    wide.click(wide.named("Mix for"))
    assert wide.has("Mix for Stream2")
    wide.click(wide.named("Mix for Stream2"))
    wide.click(wide.named("Main out"))
    assert wide.has("Main out Stream2 (13/14)")
    assert not wide.has("Main out Stream (13/14)")

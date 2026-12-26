"""The panels beside a strip in the app's window: settings, equalizer and
dynamics, opened, read and driven by pointer and key events without a
display.

Every test starts from the example desk in a window of its own. Where a
pointer sets a value, one pixel is a few hertz or a fraction of a
decibel, so such a value is held to what a pixel can tell.
"""

import math

import pytest
from app_window import AVAILABLE, BACKSPACE, END, LEFT, REASON, RETURN, RIGHT, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

GAP = 6


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def value(window, name):
    return window.named(name).value


def opened(window, channel, panel):
    """Open a panel by its key at the strip and return it."""
    window.click(window.named("%s %s panel" % (channel, panel)))
    title = {"EQ": "EQ", "dynamics": "Dynamics", "settings": "Settings"}[panel]
    return window.named("%s %s" % (channel, title))


def reading(text):
    """A band's reading as numbers: ``1000 Hz, +6.0 dB, Q 1.4``."""
    parts = text.replace("\u2212", "-").replace("Hz", "").replace("dB", "").replace("Q", "")
    return [float(part) for part in parts.split(",")]


def across(screen, freq):
    """Where a frequency stands in the equalizer's plot: a decade a third."""
    return screen.x + screen.width * math.log10(freq / 20.0) / 3.0


def test_every_strip_has_the_keys_of_the_panels_it_can_open(window):
    keys = {element.label: element for element in window.of_kind("SideKey")}
    for channel in ("Vocal Mic", "Line 7/8", "Monitors", "Stream"):
        for panel in ("settings", "EQ", "dynamics"):
            assert "%s %s panel" % (channel, panel) in keys
    assert "out-34 settings panel" in keys
    assert "out-34 EQ panel" not in keys
    assert "out-34 dynamics panel" not in keys
    # The lamps: the vocal has both on, the guitar its equalizer, Mic 2 nothing.
    assert [keys[name].description for name in (
        "Vocal Mic EQ panel", "Vocal Mic dynamics panel", "Guitar DI EQ panel",
        "Guitar DI dynamics panel", "Mic 2 EQ panel")] == ["on", "on", "on", "off", "off"]
    assert keys["Vocal Mic EQ panel"].checked is False


def test_a_panel_opens_beside_its_strip_and_closes_with_its_key(window):
    was = window.named("Mic 2").x
    panel = opened(window, "Vocal Mic", "EQ")
    strip = window.named("Vocal Mic")
    assert panel.x == strip.right + GAP
    assert (panel.y, panel.height) == (strip.y, strip.height)
    assert window.named("Mic 2").x == panel.right + GAP
    assert window.named("Vocal Mic EQ panel").checked is True
    window.click(window.named("Close Vocal Mic EQ"))
    assert not window.has("Vocal Mic EQ")
    assert window.named("Mic 2").x == was
    assert window.named("Vocal Mic EQ panel").checked is False


def test_the_key_at_the_strip_closes_its_panel_too(window):
    opened(window, "Monitors", "dynamics")
    window.click(window.named("Monitors dynamics panel"))
    assert not window.has("Monitors Dynamics")


def test_the_panels_of_one_strip_stand_settings_then_equalizer_then_dynamics():
    with running(width=2400, height=1259) as wide:
        dynamics = opened(wide, "Vocal Mic", "dynamics")
        equalizer = opened(wide, "Vocal Mic", "EQ")
        settings = opened(wide, "Vocal Mic", "settings")
        equalizer, dynamics = wide.named("Vocal Mic EQ"), wide.named("Vocal Mic Dynamics")
        assert settings.x == wide.named("Vocal Mic").right + GAP
        assert equalizer.x == settings.right + GAP
        assert dynamics.x == equalizer.right + GAP
        assert wide.named("Mic 2").x == dynamics.right + GAP


def test_the_equalizer_panel_reads_as_the_example_desk_sets_it(window):
    opened(window, "Vocal Mic", "EQ")
    assert [value(window, "Vocal Mic EQ band %d" % band) for band in (1, 2, 3)] == [
        "120 Hz, \u22122.5 dB, Q 0.7", "2800 Hz, +3.0 dB, Q 1.4", "9500 Hz, +2.0 dB, Q 0.7"]
    assert [value(window, "Vocal Mic EQ band %d type" % band) for band in (1, 2, 3)] == [
        "Low Shelf", "Peak", "High Shelf"]
    assert value(window, "Vocal Mic EQ band 1 gain") == "\u22122.5 dB"
    assert value(window, "Vocal Mic EQ band 2 frequency") == "2800 Hz"
    assert value(window, "Vocal Mic EQ band 3 Q") == "0.7"
    assert value(window, "Vocal Mic low cut frequency") == "90 Hz"
    assert value(window, "Vocal Mic low cut slope") == "18 dB/oct"
    assert value(window, "Vocal Mic low cut in the plot") == "90 Hz"
    assert window.named("Vocal Mic EQ on").checked is True
    assert window.named("Vocal Mic low cut on").checked is True


def test_a_handle_stands_on_its_bands_frequency_in_the_plot(window):
    opened(window, "Vocal Mic", "EQ")
    screen = window.named("Vocal Mic EQ response")
    for band, freq in ((1, 120), (2, 2800), (3, 9500)):
        handle = window.named("Vocal Mic EQ band %d" % band)
        assert handle.centre[0] == pytest.approx(across(screen, freq), abs=0.6)
        assert screen.y <= handle.y
        assert handle.bottom <= screen.bottom


def test_the_wheel_turns_a_panels_knob_and_undo_names_it(window):
    opened(window, "Vocal Mic", "EQ")
    window.scroll(window.named("Vocal Mic EQ band 1 gain"), up=True)
    assert value(window, "Vocal Mic EQ band 1 gain") == "\u22122.0 dB"
    assert value(window, "Vocal Mic EQ band 1") == "120 Hz, \u22122.0 dB, Q 0.7"
    undo = window.named("Undo")
    assert undo.description == "Undo Vocal Mic EQ band 1 gain"
    window.click(undo)
    assert value(window, "Vocal Mic EQ band 1 gain") == "\u22122.5 dB"


def test_a_drag_carries_a_band_to_where_the_hand_goes_as_one_step(window):
    opened(window, "Vocal Mic", "EQ")
    screen = window.named("Vocal Mic EQ response")
    # To 1 kHz and to +6 dB: a third of the way down a plot of 18 dB each way.
    target = across(screen, 1000), screen.y + screen.height / 3.0
    window.drag(window.named("Vocal Mic EQ band 2"), *target)
    handle = window.named("Vocal Mic EQ band 2")
    freq, gain, width = reading(handle.value)
    assert freq == pytest.approx(1000, rel=0.03)
    assert gain == pytest.approx(6.0, abs=0.5)
    assert width == 1.4
    # The handle is under the hand, on the curve.
    assert handle.centre[0] == pytest.approx(target[0], abs=1.0)
    assert handle.centre[1] == pytest.approx(target[1], abs=3.0)
    assert value(window, "Vocal Mic EQ band 2 frequency") == "%d Hz" % freq
    assert window.named("Undo").description == "Undo Vocal Mic EQ band 2"
    window.click(window.named("Undo"))
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.0 dB, Q 1.4"
    assert window.named("Undo").enabled is False


def test_a_handle_taken_beside_its_middle_keeps_its_distance_from_the_hand(window):
    opened(window, "Mic 2", "EQ")
    window.click(window.named("Mic 2 EQ preset"))
    window.click(window.named("Mic 2 EQ preset Warmth"))
    # Band 2 now stands at 500 Hz and a little below 0 dB: some pixels left
    # of the plot's middle and below it, where a press on the plot's
    # middle still takes it.
    screen = window.named("Mic 2 EQ response")
    before = window.named("Mic 2 EQ band 2")
    grip = (screen.centre[0] - before.centre[0], screen.centre[1] - before.centre[1])
    assert 6 < grip[0] < 12
    assert -6 < grip[1] < 0
    target = across(screen, 2000), screen.y + screen.height / 3.0
    window.drag(screen, *target)
    after = window.named("Mic 2 EQ band 2")
    # Had the handle jumped under the hand, it would stand at 2 kHz.
    assert after.centre[0] == pytest.approx(target[0] - grip[0], abs=1.0)
    assert after.centre[1] == pytest.approx(target[1] - grip[1], abs=3.0)
    assert reading(after.value)[0] == pytest.approx(1580, rel=0.03)


def test_a_handle_that_is_taken_does_not_move_and_then_follows_the_keys(window):
    opened(window, "Vocal Mic", "EQ")
    window.click(window.named("Vocal Mic EQ band 2"))
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.0 dB, Q 1.4"
    window.key(UP)
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.5 dB, Q 1.4"
    # One step to the right is a semitone: 2800 Hz times the twelfth root of 2.
    window.key(RIGHT)
    assert value(window, "Vocal Mic EQ band 2") == "2966 Hz, +3.5 dB, Q 1.4"
    window.key(LEFT)
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.5 dB, Q 1.4"


def test_the_wheel_sets_a_bands_width_and_a_double_click_takes_its_gain_away(window):
    opened(window, "Vocal Mic", "EQ")
    window.scroll(window.named("Vocal Mic EQ band 2"), up=True)
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.0 dB, Q 1.7"
    window.scroll(window.named("Vocal Mic EQ band 2"), up=False, shift=True)
    assert value(window, "Vocal Mic EQ band 2") == "2800 Hz, +3.0 dB, Q 1.6"
    window.click(window.named("Vocal Mic EQ band 1"), double=True)
    assert value(window, "Vocal Mic EQ band 1") == "120 Hz, 0.0 dB, Q 0.7"


def test_a_type_key_takes_the_next_type_and_the_middle_band_has_one(window):
    opened(window, "Vocal Mic", "EQ")
    assert window.named("Vocal Mic EQ band 1 gain").enabled is True
    window.click(window.named("Vocal Mic EQ band 1 type"))
    assert value(window, "Vocal Mic EQ band 1 type") == "High Pass"
    # A pass filter has no gain: its knob is out, its reading shorter.
    assert value(window, "Vocal Mic EQ band 1") == "120 Hz, Q 0.7"
    assert window.named("Vocal Mic EQ band 1 gain").enabled is False
    assert window.named("Vocal Mic EQ band 2 type").enabled is False
    window.click(window.named("Vocal Mic EQ band 2 type"))
    assert value(window, "Vocal Mic EQ band 2 type") == "Peak"


def test_the_equalizers_switch_puts_the_lamp_of_its_key_out(window):
    opened(window, "Guitar DI", "EQ")
    assert window.named("Guitar DI EQ panel").description == "on"
    window.click(window.named("Guitar DI EQ on"))
    assert window.named("Guitar DI EQ on").checked is False
    assert window.named("Guitar DI EQ panel").description == "off"


def test_the_low_cut_moves_by_its_tab_and_leaves_the_plot_with_its_switch(window):
    opened(window, "Vocal Mic", "EQ")
    screen = window.named("Vocal Mic EQ response")
    tab = window.named("Vocal Mic low cut in the plot")
    window.drag(tab, across(screen, 200) + (tab.centre[0] - across(screen, 90)), tab.centre[1])
    moved = float(value(window, "Vocal Mic low cut in the plot").removesuffix(" Hz"))
    assert moved == pytest.approx(200, rel=0.03)
    assert value(window, "Vocal Mic low cut frequency") == "%d Hz" % moved
    window.click(window.named("Vocal Mic low cut on"))
    assert window.named("Vocal Mic low cut on").checked is False
    assert not window.has("Vocal Mic low cut in the plot")
    # The equalizer is still on, so the lamp of the key stays lit.
    assert window.named("Vocal Mic EQ panel").description == "on"


def test_a_preset_sets_the_bands_and_switches_the_equalizer_on(window):
    opened(window, "Mic 2", "EQ")
    assert window.named("Mic 2 EQ on").checked is False
    window.click(window.named("Mic 2 EQ preset"))
    window.click(window.named("Mic 2 EQ preset Warmth"))
    assert [value(window, "Mic 2 EQ band %d" % band) for band in (1, 2, 3)] == [
        "150 Hz, +2.0 dB, Q 0.7", "500 Hz, \u22121.0 dB, Q 1.0", "7000 Hz, \u22121.5 dB, Q 0.7"]
    assert window.named("Mic 2 EQ on").checked is True
    assert not window.has("Mic 2 EQ preset Warmth"), "the list closes after the choice"


def test_the_curve_is_drawn_where_the_low_cut_puts_it(window):
    opened(window, "Mic 2", "EQ")
    window.click(window.named("Mic 2 EQ on"))
    window.click(window.named("Mic 2 low cut on"))
    assert value(window, "Mic 2 low cut frequency") == "80 Hz"
    assert value(window, "Mic 2 low cut slope") == "12 dB/oct"
    screen = window.named("Mic 2 EQ response")
    picture = window.picture()

    def line(freq):
        """The row of the curve, the brightest thing in its column."""
        column = round(across(screen, freq))
        return max(range(int(screen.y) + 2, int(screen.bottom) - 2),
                   key=lambda row: sum(picture.pixel(column, row)))

    # Flat where the low cut is far: the middle of the plot, at 3 kHz.
    assert line(3000) == pytest.approx(screen.y + screen.height / 2.0, abs=1.5)
    # An octave below its 80 Hz a low cut of 12 dB an octave, as oscmix-gtk
    # draws it, stands at -8.7 dB: 8.7 of 18 dB below the middle.
    assert line(40) == pytest.approx(screen.y + screen.height * (0.5 + 8.7 / 36.0), abs=2.0)


def test_a_threshold_is_dragged_sideways_and_wheel_and_keys_set_the_rest(window):
    opened(window, "Vocal Mic", "dynamics")
    screen = window.named("Vocal Mic transfer curve")
    assert screen.width == screen.height
    handle = window.named("Vocal Mic compressor in the plot")
    assert handle.value == "\u221222.0 dB, 3.0:1"
    # The plot runs from -60 dB to 0: its middle is -30 dB. The hand also
    # moves down, which a threshold does not follow.
    window.drag(handle, screen.x + screen.width / 2.0, handle.centre[1] + 30)
    assert value(window, "Vocal Mic compressor in the plot") == "\u221230.0 dB, 3.0:1"
    assert value(window, "Vocal Mic compressor threshold") == "\u221230.0 dB"
    assert window.named("Undo").description == "Undo Vocal Mic compressor"
    handle = window.named("Vocal Mic compressor in the plot")
    assert handle.centre[0] == pytest.approx(screen.x + screen.width / 2.0, abs=1.0)
    window.scroll(handle, up=True)
    assert value(window, "Vocal Mic compressor ratio") == "3.2:1"
    window.click(window.named("Vocal Mic expander in the plot"))
    window.key(RIGHT)
    assert value(window, "Vocal Mic expander threshold") == "\u221253.0 dB"
    window.key(UP)
    assert value(window, "Vocal Mic expander in the plot") == "\u221253.0 dB, 2.2:1"


def test_the_dynamics_panel_has_its_switches_and_its_loose_knobs(window):
    opened(window, "Vocal Mic", "dynamics")
    assert window.named("Vocal Mic Dynamics on").checked is True
    assert [value(window, "Vocal Mic %s" % name) for name in (
        "dynamics gain", "attack", "release", "auto level max gain", "auto level headroom",
        "auto level rise time")] == ["+4.0 dB", "8 ms", "160 ms", "+12.0 dB", "+6.0 dB", "1.0 s"]
    window.click(window.named("Vocal Mic Dynamics on"))
    assert window.named("Vocal Mic dynamics panel").description == "off"
    assert window.named("Vocal Mic auto level on").checked is False
    window.click(window.named("Vocal Mic auto level on"))
    assert window.named("Vocal Mic auto level on").checked is True
    window.scroll(window.named("Vocal Mic attack"), up=True)
    assert value(window, "Vocal Mic attack") == "11 ms"
    window.click(window.named("Vocal Mic dynamics gain"), double=True)
    assert value(window, "Vocal Mic dynamics gain") == "0.0 dB"


def test_the_settings_show_the_keys_and_fields_their_channel_has(window):
    opened(window, "Vocal Mic", "settings")
    opened(window, "Guitar DI", "settings")
    assert window.named("Vocal Mic 48V").checked is True
    assert window.named("Vocal Mic AutoSet").checked is True
    assert window.named("Vocal Mic M/S").checked is False
    assert not window.has("Vocal Mic Hi-Z")
    assert not window.has("Vocal Mic reference level")
    assert window.named("Guitar DI Hi-Z").checked is True
    assert not window.has("Guitar DI 48V")
    assert value(window, "Guitar DI reference level") == "+13dBu"
    assert value(window, "Vocal Mic settings gain") == "32 dB"
    assert value(window, "Vocal Mic FX send") == "\u221218.0 dB"
    assert value(window, "Vocal Mic name") == "Vocal Mic"


def test_a_key_of_the_settings_switches_and_the_strip_follows(window):
    opened(window, "Guitar DI", "settings")
    window.click(window.named("Guitar DI Hi-Z"))
    assert window.named("Guitar DI Hi-Z").checked is False
    window.click(window.named("Guitar DI settings phase"))
    assert window.named("Guitar DI settings phase").checked is True
    assert window.named("Guitar DI phase").checked is True
    window.scroll(window.named("Guitar DI settings gain"), up=True)
    assert value(window, "Guitar DI gain") == "19"
    window.click(window.named("Guitar DI reference level"))
    window.click(window.named("Guitar DI reference level +19dBu"))
    assert value(window, "Guitar DI reference level") == "+19dBu"


def test_the_play_track_is_a_knob_of_the_settings_that_stands_in_the_smallest_window():
    with running(width=840, height=672) as small:
        for channel, other in (("Vocal Mic", "FX send"), ("Monitors", "room delay")):
            panel = opened(small, channel, "settings")
            knob = small.named("%s play track" % channel)
            assert value(small, "%s play track" % channel) == "off"
            # In line with the knob above it, one row further down, inside the panel.
            above = small.named("%s %s" % (channel, other))
            assert knob.centre[0] == above.centre[0]
            assert above.bottom < knob.y < knob.bottom < panel.bottom
            small.click(small.named("%s settings panel" % channel))
        opened(small, "Monitors", "settings")
        small.scroll(small.named("Monitors play track"), up=True)
        assert value(small, "Monitors play track") == "1/2"
        small.click(small.named("Monitors play track"), double=True)
        assert value(small, "Monitors play track") == "off"


def test_a_tall_settings_panel_holds_an_outputs_five_knobs_in_one_column():
    # The longest strips there are at full size.
    with running(width=2400, height=1259) as wide:
        panel = opened(wide, "Monitors", "settings")
        knobs = [wide.named("Monitors %s" % name) for name in (
            "volume calibration", "FX return", "settings balance", "room delay", "play track")]
        assert len({knob.centre[0] for knob in knobs}) == 1
        assert [knob.y for knob in knobs] == sorted(knob.y for knob in knobs)
        assert knobs[-1].bottom < panel.bottom


def test_phantom_power_asks_before_it_switches_and_is_no_step_to_undo(window):
    opened(window, "Vocal Mic", "settings")
    question = "Switch 48V phantom power off for Vocal Mic?"
    window.click(window.named("Vocal Mic 48V"))
    assert window.has(question)
    assert window.named("Vocal Mic 48V").checked is True
    window.click(window.named("Leave phantom power as it is"))
    assert not window.has(question)
    assert window.named("Vocal Mic 48V").checked is True
    window.click(window.named("Vocal Mic 48V"))
    window.click(window.named("Switch off phantom power"))
    assert not window.has(question)
    assert window.named("Vocal Mic 48V").checked is False
    assert window.named("Undo").enabled is False
    window.click(window.named("Vocal Mic 48V"))
    assert window.has("Switch 48V phantom power on for Vocal Mic?")


def test_a_typed_name_renames_the_channel_as_far_as_the_device_holds_it(window):
    opened(window, "Mic 2", "settings")
    window.click(window.named("Mic 2 name"))
    window.key(END)
    for _ in "Mic 2":
        window.key(BACKSPACE)
    for sign in "Kick drum inside":
        window.key(sign)
    window.key(RETURN)
    # The device holds eleven characters; the rest is dropped.
    assert value(window, "Kick drum i name") == "Kick drum i"
    assert window.has("Kick drum i select")
    assert window.has("Kick drum i Settings")
    assert not window.has("Mic 2 select")
    assert value(window, "Kick drum i send") == "\u2212\u221e"


def test_the_settings_of_an_output_hold_its_lists_and_its_knobs(window):
    opened(window, "Phones", "settings")
    assert value(window, "Phones crossfeed") == "2"
    window.click(window.named("Phones crossfeed"))
    window.click(window.named("Phones crossfeed 4"))
    assert value(window, "Phones crossfeed") == "4"
    window.click(window.named("Phones reference level"))
    window.click(window.named("Phones reference level High"))
    assert value(window, "Phones reference level") == "High"
    window.scroll(window.named("Phones settings balance"), up=True)
    assert value(window, "Phones balance") == "R5"
    assert value(window, "Phones FX return") == "\u221210.0 dB"
    window.scroll(window.named("Phones volume calibration"), up=False)
    assert value(window, "Phones volume calibration") == "\u22120.45 dB"
    window.click(window.named("Phones loopback"))
    assert window.named("Phones loopback").checked is True
    assert window.named("Undo").description == "Undo Phones loopback"


def test_a_playback_channel_has_its_mute_and_its_name_in_its_settings(window):
    opened(window, "out-34", "settings")
    assert not window.has("out-34 settings phase")
    assert not window.has("out-34 FX send")
    window.click(window.named("out-34 settings mute"))
    assert window.named("out-34 settings mute").checked is True
    assert window.named("out-34 mute").checked is True
    assert value(window, "out-34 name") == "out-34"


def test_a_panel_at_the_end_of_a_row_comes_into_view_and_the_row_moves(window):
    row = window.named("Inputs")
    assert not window.has("Inputs row position")
    panel = opened(window, "ADAT 1/2", "EQ")
    assert row.x <= panel.x
    assert panel.right <= row.right
    assert window.has("Vocal Mic select") is False, "the row has moved to the left"
    bar = window.named("Inputs row position")
    moved = float(bar.value)
    assert moved > 0
    # A wheel that turns sideways moves the row back, and its bar moves it
    # to the start.
    window.stroke(window.named("ADAT 1/2 mute"), 120)
    assert float(value(window, "Inputs row position")) == moved - 120
    window.drag(bar, bar.x - 400, bar.centre[1])
    assert float(value(window, "Inputs row position")) == 0
    assert window.has("Vocal Mic select")
    window.click(window.named("ADAT 1/2 EQ panel"))
    assert not window.has("Inputs row position")


def test_a_knob_is_turned_by_a_drag_in_a_row_that_is_wider_than_its_room(window):
    # A row that can move must not take the drag for itself: the hand is
    # on a knob, and a drag to the right turns it.
    opened(window, "Vocal Mic", "EQ")
    assert window.has("Inputs row position")
    knob = window.named("Mic 2 pan")
    window.drag(knob, knob.centre[0] + 40, knob.centre[1])
    assert value(window, "Mic 2 pan") == "R40"
    assert float(value(window, "Inputs row position")) == 0


def test_the_panels_hold_their_parts_in_the_smallest_window():
    with running(width=1280, height=672) as small:
        for panel in ("EQ", "dynamics", "settings"):
            frame = opened(small, "Vocal Mic", panel)
            knobs = small.of_kind("ParamKnob") + small.of_kind("LooseKnob")
            inside = [element for element in knobs if frame.x <= element.x <= frame.right]
            assert inside, panel
            for knob in inside:
                assert knob.bottom <= frame.bottom, "%s leaves the %s panel" % (knob.label, panel)
                assert knob.y >= frame.y + 25 * 0.875
            small.click(small.named("Close Vocal Mic %s" % frame.label.removeprefix("Vocal Mic ")))


def test_a_plot_keeps_its_shape_and_stops_growing_in_a_tall_window():
    with running(width=1440, height=1259) as tall:
        opened(tall, "Guitar DI", "EQ")
        screen = tall.named("Guitar DI EQ response")
        # Three wide to two high, and no higher than 220 at full size.
        assert (screen.width, screen.height) == (330, 220)
    with running(width=1440, height=900) as usual:
        opened(usual, "Guitar DI", "EQ")
        screen = usual.named("Guitar DI EQ response")
        assert screen.width == pytest.approx(screen.height * 1.5, abs=0.01)
        # It follows the room it has, between its least height and its most.
        assert 80 < screen.height < 220

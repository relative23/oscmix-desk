"""A row that is wider than its room, in the running window: which of its
parts stand and which move, what moves them, and how plain its bar is.

Every bound is written out. The smallest window draws everything at seven
eighths: the strips are 87 px wide with 5 px between them, the panel at the
row's end 192.5 px. From 960 x 926 on they are 100, 6 and 220 px.
"""

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

GAP = 6
SMALL_GAP, SMALL_EDGE = 5, 5.25
ENDS = (("Playback", "Effects", "DAW · main-out", "Playback 19/20"),
        ("Outputs", "Control room", "Monitors", "ADAT 7/8"))


@pytest.fixture
def small():
    with running(width=840, height=672) as shown:
        yield shown


def at(window, title="Inputs"):
    """How far a row has moved to the left."""
    return float(window.named("%s row position" % title).value)


def frame(window, title):
    """A row of the mixer; a strip's tag can wear the same word."""
    found = [element for element in window.of_kind("Row") if element.label == title]
    assert len(found) == 1
    return found[0]


def brightness(window, element):
    """Of the shown part of a row's bar, near its left end."""
    return sum(window.picture().pixel(int(element.x) + 20, int(element.y) + 3))


def test_the_panels_at_the_right_stand_while_the_strips_move_beside_them(small):
    for title, panel, first, last in ENDS:
        tray, before = frame(small, title), small.named(panel)
        assert (before.width, before.right) == (192.5, tray.right - SMALL_EDGE)
        assert small.in_row(title, first).x < before.x
        bar = small.named("%s row position" % title)
        # The bar is as wide as the strips' room and ends where that ends.
        assert bar.right == before.x - SMALL_GAP
        small.drag(bar, bar.right + 400, bar.centre[1])
        # Ten strips need 915 px and have 408.
        assert at(small, title) == 915 - 408
        after = small.named(panel)
        assert (after.x, after.width) == (before.x, before.width)
        assert small.in_row(title, last).right == before.x - SMALL_GAP


def test_a_press_on_a_panel_reaches_it_wherever_the_strips_stand(small):
    bar = small.named("Playback row position")
    small.drag(bar, bar.right + 400, bar.centre[1])
    small.click(small.named("Echo on"))
    assert small.named("Echo on").checked is True
    assert at(small, "Playback") == 507


def test_a_wheel_turned_up_and_down_leaves_a_row_where_it_stands(small):
    key = small.named("Synth mute")
    small.scroll(key, up=False)
    assert at(small) == 0
    small.stroke(key, -120)
    assert at(small) == 120
    small.scroll(key, up=True)
    small.scroll(key, up=False)
    assert at(small) == 120


def test_a_sideways_wheel_and_shift_with_the_wheel_move_a_row(small):
    key = small.named("Synth mute")
    small.stroke(key, -100)
    assert at(small) == 100
    small.scroll(key, up=False, shift=True)
    assert at(small) == 220
    small.scroll(key, up=True, shift=True)
    assert at(small) == 100
    # A stroke on a touchpad is never straight: the larger part counts.
    small.stroke(key, -30, 20)
    assert at(small) == 130
    assert at(small, "Playback") == at(small, "Outputs") == 0


def test_a_wheel_that_moves_the_row_changes_no_level_on_its_way(small):
    level = small.named("Synth send").value
    small.stroke(small.named("Synth send"), -40)
    assert at(small) == 40
    small.scroll(small.named("Synth send"), up=False, shift=True)
    assert at(small) == 160
    small.stroke(small.named("Synth send"), 60, -50)
    assert at(small) == 100
    assert small.named("Synth send").value == level
    assert small.named("Undo").enabled is False
    # Turned up and down it is the fader's, as before.
    small.scroll(small.named("Synth send"), up=False)
    once = small.named("Synth send").value
    assert once != level
    # A finger that goes up and down strays to the side a little.
    small.stroke(small.named("Synth send"), -10, -120)
    assert small.named("Synth send").value not in (level, once)
    assert at(small) == 100


def test_the_knobs_and_the_handles_of_a_panel_leave_a_sideways_wheel_to_the_row(small):
    small.click(small.named("Guitar DI EQ panel"))
    stood = at(small)
    for step, name in enumerate(("Guitar DI EQ band 1 gain", "Guitar DI EQ band 2"), 1):
        value = small.named(name).value
        small.stroke(small.named(name), -20)
        assert small.named(name).value == value, name
        assert at(small) == stood + 20 * step, name
    small.click(small.named("Guitar DI dynamics panel"))
    handle = small.named("Guitar DI compressor in the plot")
    stood = at(small)
    small.stroke(handle, -20)
    assert small.named("Guitar DI compressor in the plot").value == handle.value
    assert at(small) == stood + 20
    assert small.named("Undo").enabled is False


def test_a_cell_of_the_matrix_and_a_handle_of_the_room_keep_their_value_at_a_sideways_wheel():
    with running() as shown:
        shown.click(shown.named("Show the matrix"))
        cell = shown.named("Synth to Monitors")
        shown.stroke(cell, -120, 10)
        assert shown.named("Synth to Monitors").value == cell.value
        shown.click(shown.named("Room EQ window"))
        handle = shown.named("Monitors Room EQ band 2")
        shown.stroke(handle, -120, 10)
        assert shown.named("Monitors Room EQ band 2").value == handle.value
        assert shown.named("Undo").enabled is False


def test_the_bar_is_faint_until_the_pointer_is_over_its_row(small):
    inputs, playback = small.named("Inputs row position"), small.named("Playback row position")
    small.point(20, 20)
    away = brightness(small, inputs)
    # The track beside the shown part, at the bar's right end.
    track = sum(small.picture().pixel(int(inputs.right) - 4, int(inputs.y) + 3))
    other = brightness(small, playback)
    assert track + 40 < away < track + 110
    small.point(*small.named("Synth mute").centre)
    over = brightness(small, inputs)
    assert over > away + 80
    assert brightness(small, playback) == other
    small.point(inputs.x + 20, inputs.y + 3)
    assert brightness(small, inputs) > over + 120
    small.point(20, 20)
    assert brightness(small, inputs) == away
    # A hand on the panel at the row's end is over the row as well.
    small.point(*small.named("Reverb on").centre)
    assert brightness(small, playback) > other + 80


@pytest.mark.parametrize(("kind", "name", "width"), [
    ("settings", "Out 3/4 Settings", 431), ("dynamics", "Out 3/4 Dynamics", 553)])
def test_a_panel_too_wide_for_the_room_beside_the_control_room_is_seen_whole(
        small, kind, name, width):
    room, tray = small.named("Control room"), frame(small, "Outputs")
    strip = small.in_row("Outputs", "Monitors")
    # The strips have 408 px beside the control room: it makes way.
    assert room.x - SMALL_GAP - strip.x == 408
    small.click(small.named("Out 3/4 %s panel" % kind))
    panel = small.named(name)
    assert panel.width == width
    assert strip.x <= panel.x
    assert panel.right <= tray.right - SMALL_EDGE
    # Its strip is in view with it where both have room in 605 px.
    assert small.has("Out 3/4 mute") is (width + SMALL_GAP + strip.width <= 605)
    bar = small.named("Outputs row position")
    # Half of the control room is in view: what lies further right is not
    # drawn beyond the strips' room, on the row's own edge.
    edge = int(tray.right) - 3, int(tray.y) + 60
    ground = small.picture().pixel(*edge)
    small.drag(bar, bar.right + 400, bar.centre[1])
    small.stroke(small.in_row("Outputs", "ADAT 7/8 mute"), 106)
    assert small.named("Control room").right == pytest.approx(
        tray.right - SMALL_EDGE + 106, abs=0.1)
    assert small.picture().pixel(*edge) == ground
    small.drag(small.named("Outputs row position"), bar.right + 400, bar.centre[1])
    last = small.named("Control room")
    assert last.right == pytest.approx(tray.right - SMALL_EDGE, abs=0.1)
    assert small.in_row("Outputs", "ADAT 7/8").right == pytest.approx(last.x - SMALL_GAP, abs=0.1)
    # The effects above have no such panel beside them, and stand.
    assert small.named("Effects").x == room.x
    small.drag(small.named("Outputs row position"), 0, bar.centre[1])
    small.click(small.named("Out 3/4 %s panel" % kind))
    assert small.named("Control room").x == room.x


def test_a_panel_that_has_just_the_room_beside_the_control_room_leaves_it_there(small):
    # An equalizer is 408 px wide, and that is what the strips have here.
    room, strip = small.named("Control room"), small.in_row("Outputs", "Monitors")
    assert room.x - SMALL_GAP - strip.x == 408
    small.click(small.named("Monitors EQ panel"))
    panel = small.named("Monitors EQ")
    assert (panel.x, panel.right) == (strip.x, room.x - SMALL_GAP)
    assert small.named("Control room").x == room.x


def test_a_strip_cut_at_the_left_comes_into_view_with_the_panel_it_opens(small):
    small.stroke(small.named("Synth mute"), -110)
    assert at(small) == 110
    small.click(small.named("Mic 2 EQ panel"))
    # One strip of 92 px stands to its left.
    assert at(small) == 92


@pytest.mark.parametrize(("kind", "width"), [
    ("settings", 492), ("EQ", 556), ("dynamics", 736)])
def test_a_panel_opened_left_of_an_open_one_is_the_one_that_comes_into_view(kind, width):
    def panel(name):
        # "EQ" names the key and the panel as it stands, the others begin
        # with a capital on the panel.
        return window.named("%s %s" % (name, kind[0].upper() + kind[1:]))

    with running() as window:
        strip = window.in_row("Outputs", "Monitors")
        window.click(window.named("Out 3/4 %s panel" % kind))
        first = panel("Out 3/4")
        window.click(window.named("Monitors %s panel" % kind))
        # Both strips and the panel have room beside the control room: the
        # row stands, and what was opened is seen whole.
        assert at(window, "Outputs") == 0
        assert panel("Monitors").x == strip.right + GAP
        assert panel("Monitors").width == pytest.approx(width, abs=0.1)
        # The other is the panel it was, moved to the right by the new one,
        # and it is that again when the new one closes.
        moved = window.element(first.handle)
        assert moved.label == first.label
        assert moved.x == pytest.approx(first.x + width + GAP, abs=0.1)
        window.click(window.named("Monitors %s panel" % kind))
        assert window.element(first.handle).x == first.x
        assert at(window, "Outputs") == 0


def test_the_panels_at_the_right_keep_width_and_place_whatever_is_hidden():
    with running() as window:
        def stand(name):
            panel = window.named(name)
            return panel.x, panel.width

        assert stand("Effects") == stand("Control room") == (1146, 220)
        for hidden in ("Playback 5/6", "Out 3/4"):
            window.click(window.named("%s select" % hidden), right=True)
            window.click(window.named("Channel menu: Hide channel"))
            assert not window.has("%s mute" % hidden)
        assert stand("Effects") == stand("Control room") == (1146, 220)
        window.click(window.named("Two rows: hide the playback row"))
        assert not window.has("Effects")
        assert stand("Control room") == (1146, 220)


@pytest.mark.parametrize(("width", "left_over"), [(1548, 0), (1600, 52), (1727, 179), (1900, 352)])
def test_the_strips_of_the_three_rows_stand_below_each_other_and_a_wider_window_leaves_room(
        width, left_over):
    with running(width=width, height=1000) as window:
        strips = window.of_kind("Strip")
        tops = sorted({strip.y for strip in strips})
        rows = [sorted(strip.x for strip in strips if strip.y == top) for top in tops]
        assert rows == [[34 + 106 * index for index in range(count)] for count in (12, 10, 10)]
        # The last of ten strips ends at 1088.
        for name in ("Effects", "Control room"):
            assert window.named(name).x == 1088 + GAP + left_over
        assert not window.has("Outputs row position")


def test_the_control_room_stays_in_the_window_where_only_the_inputs_fill_it(small):
    small.click(small.named("Out 3/4 select"), right=True)
    small.click(small.named("Channel menu: Hide channel"))
    small.click(small.named("Two rows: hide the playback row"))
    # Twelve inputs are wider than the window, nine outputs are the fewer.
    assert small.named("Control room").right == pytest.approx(
        frame(small, "Outputs").right - SMALL_EDGE, abs=0.01)


def test_the_last_strip_is_seen_whole_beside_the_panel_at_the_right():
    with running(width=1727, height=1000) as window:
        window.click(window.named("Monitors EQ panel"))
        bar, room = window.named("Outputs row position"), window.named("Control room")
        window.drag(bar, bar.right + 400, bar.centre[1])
        assert window.in_row("Outputs", "ADAT 7/8").right == pytest.approx(room.x - GAP, abs=0.1)

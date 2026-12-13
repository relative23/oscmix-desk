"""A row that is wider than its room, in the running window: which of its
parts stand and which move, what moves them, and how plain its bar is.

Every bound is written out: the strips are 88 px wide with 6 px between
them, the panel at the row's end has its least width of 212 px.
"""

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

GAP = 6
ENDS = (("Playback", "Effects", "DAW · main-out", "Playback 19/20"),
        ("Outputs", "Control room", "Monitors", "ADAT 7/8"))


@pytest.fixture
def small():
    with running(width=960, height=768) as shown:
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
        assert (before.width, before.right) == (212, tray.right - GAP)
        assert small.in_row(title, first).x < before.x
        bar = small.named("%s row position" % title)
        # The bar is as wide as the strips' room and ends where that ends.
        assert bar.right == before.x - GAP
        small.drag(bar, bar.right + 400, bar.centre[1])
        # Ten strips need 934 px and have 458.
        assert at(small, title) == 934 - 458
        after = small.named(panel)
        assert (after.x, after.width) == (before.x, before.width)
        assert small.in_row(title, last).right == before.x - GAP


def test_a_press_on_a_panel_reaches_it_wherever_the_strips_stand(small):
    bar = small.named("Playback row position")
    small.drag(bar, bar.right + 400, bar.centre[1])
    small.click(small.named("Echo on"))
    assert small.named("Echo on").checked is True
    assert at(small, "Playback") == 476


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
    ("settings", "Out 3/4 Settings", 492), ("EQ", "Out 3/4 EQ", 466),
    ("dynamics", "Out 3/4 Dynamics", 632)])
def test_a_panel_too_wide_for_the_room_beside_the_control_room_is_seen_whole(
        small, kind, name, width):
    room, tray = small.named("Control room"), frame(small, "Outputs")
    strip = small.in_row("Outputs", "Monitors")
    # The strips have 458 px beside the control room: it makes way.
    assert room.x - GAP - strip.x == 458
    small.click(small.named("Out 3/4 %s panel" % kind))
    panel = small.named(name)
    assert int(panel.width) == width
    assert strip.x <= panel.x
    assert panel.right <= tray.right - GAP
    # Its strip is in view with it where both have room in 676 px.
    assert small.has("Out 3/4 mute") is (width + GAP + strip.width <= 676)
    bar = small.named("Outputs row position")
    # Half of the control room is in view: what lies further right is not
    # drawn beyond the strips' room, on the row's own edge.
    edge = int(tray.right) - 3, int(tray.y) + 60
    ground = small.picture().pixel(*edge)
    small.drag(bar, bar.right + 400, bar.centre[1])
    small.stroke(small.in_row("Outputs", "ADAT 7/8 mute"), 106)
    assert small.named("Control room").right == pytest.approx(tray.right - GAP + 106, abs=0.1)
    assert small.picture().pixel(*edge) == ground
    small.drag(small.named("Outputs row position"), bar.right + 400, bar.centre[1])
    last = small.named("Control room")
    assert last.right == pytest.approx(tray.right - GAP, abs=0.1)
    assert small.in_row("Outputs", "ADAT 7/8").right == pytest.approx(last.x - GAP, abs=0.1)
    # The effects above have no such panel beside them, and stand.
    assert small.named("Effects").x == room.x
    small.drag(small.named("Outputs row position"), 0, bar.centre[1])
    small.click(small.named("Out 3/4 %s panel" % kind))
    assert small.named("Control room").x == room.x


def test_a_panel_that_has_just_the_room_beside_the_control_room_leaves_it_there():
    # An equalizer is 466 px wide, and that is what the strips have here.
    with running(width=968, height=768) as window:
        room, strip = window.named("Control room"), window.in_row("Outputs", "Monitors")
        assert room.x - GAP - strip.x == 466
        window.click(window.named("Monitors EQ panel"))
        panel = window.named("Monitors EQ")
        assert (panel.x, panel.right) == (strip.x, room.x - GAP)
        assert window.named("Control room").x == room.x


def test_a_strip_cut_at_the_left_comes_into_view_with_the_panel_it_opens(small):
    small.stroke(small.named("Synth mute"), -110)
    assert at(small) == 110
    small.click(small.named("Mic 2 EQ panel"))
    # One strip of 94 px stands to its left.
    assert at(small) == 94


@pytest.mark.parametrize(("kind", "width"), [
    ("settings", 492), ("EQ", 505.5), ("dynamics", 702.3)])
def test_a_panel_opened_left_of_an_open_one_is_the_one_that_comes_into_view(kind, width):
    def panel(name):
        # "EQ" names the key and the panel as it stands, the others begin
        # with a capital on the panel.
        return window.named("%s %s" % (name, kind[0].upper() + kind[1:]))

    with running(width=1440, height=900) as window:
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


@pytest.mark.parametrize(("hidden", "title"), [
    ("Playback 5/6", "Outputs"), ("Out 3/4", "Playback")])
def test_the_panels_at_the_right_leave_the_fuller_row_its_room(hidden, title):
    with running(width=1440, height=900) as window:
        window.click(window.named("%s select" % hidden), right=True)
        window.click(window.named("Channel menu: Hide channel"))
        assert not window.has("%s mute" % hidden)
        # Ten strips of 88 px stand in the fuller row and need no bar.
        assert not window.has("%s row position" % title)
        for _, panel, _, _ in ENDS:
            assert window.named(panel).width == 216


@pytest.mark.parametrize(("width", "short", "inputs"), [
    # A strip is 101, 104, 114 and 128 px wide. In the first window the two
    # panels have no pixel to give, in the last the inputs end a strip's
    # leftovers and more before the edge: there the panels stand at it.
    (1570, 0, 8), (1600, 2, 2), (1727, 9, 9), (1900, 0, 14)])
def test_the_three_rows_end_at_one_edge_where_they_fill_the_window(width, short, inputs):
    with running(width=width, height=1000) as window:
        edge = frame(window, "Inputs").right - GAP
        assert window.in_row("Inputs", "ADAT 7/8").right == edge - inputs
        for title, panel, _, last in ENDS:
            found = window.named(panel)
            assert found.right == edge - short
            end = window.named(last) if title == "Playback" else window.in_row(title, last)
            assert found.x == end.right + GAP
            assert not window.has("%s row position" % title)


def test_the_control_room_stays_in_the_window_where_only_the_inputs_fill_it(small):
    small.click(small.named("Out 3/4 select"), right=True)
    small.click(small.named("Channel menu: Hide channel"))
    small.click(small.named("Two rows: hide the playback row"))
    # Twelve inputs are wider than the window, nine outputs are the fewer.
    assert small.named("Control room").right == frame(small, "Outputs").right - GAP


def test_the_last_strip_is_seen_whole_beside_panels_that_end_with_the_inputs():
    with running(width=1727, height=1000) as window:
        window.click(window.named("Monitors EQ panel"))
        bar, room = window.named("Outputs row position"), window.named("Control room")
        window.drag(bar, bar.right + 400, bar.centre[1])
        assert window.in_row("Outputs", "ADAT 7/8").right == pytest.approx(room.x - GAP, abs=0.1)


def test_the_control_room_takes_what_the_outputs_leave_while_the_playback_is_hidden():
    with running(width=1440, height=900) as window:
        window.click(window.named("Out 3/4 select"), right=True)
        window.click(window.named("Channel menu: Hide channel"))
        assert window.named("Control room").width == 216
        window.click(window.named("Two rows: hide the playback row"))
        # The twelve inputs are the fullest row now: a strip is 90 px wide,
        # and the nine outputs leave 292 px, of which the inputs use 282.
        room = window.named("Control room")
        assert room.width == 282
        assert room.x == window.in_row("Outputs", "ADAT 7/8").right + GAP
        assert room.right == window.in_row("Inputs", "ADAT 7/8").right


def test_a_wide_window_holds_the_panels_at_its_right_and_the_strips_at_its_left():
    with running(width=2400, height=1350) as wide:
        for title, panel, _, last in ENDS:
            found = wide.named(panel)
            assert found.right == frame(wide, title).right - GAP
            # Two strips of 128 px, the gap between them, and one strip more.
            assert found.width == 2 * 128 + GAP + 128
            # A strip of playback wears the row's name as its tag.
            end = wide.named(last) if title == "Playback" else wide.in_row(title, last)
            assert end.right < found.x - 300
            assert not wide.has("%s row position" % title)

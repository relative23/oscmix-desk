"""The matrix in the app's window: shown by the toolbar, read and driven
by pointer and key events without a display.

Every test starts from the example desk in a window of its own.
"""

import pytest
from app_window import AVAILABLE, DOWN, LEFT, REASON, RIGHT, UP, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

#: Colours of the window, as its tokens name them.
FG = (235, 239, 243)
ACCENT = (106, 170, 240)
PANEL = (61, 67, 74)
METER_LOW = (56, 224, 124)
METER_GROUND = (13, 16, 19)


@pytest.fixture
def window():
    with running() as shown:
        shown.click(shown.named("Show the matrix"))
        yield shown


def value(window, name):
    return window.named(name).value


def test_the_toolbar_shows_the_mixer_or_the_matrix():
    with running() as shown:
        assert shown.named("Show the mixer").checked is True
        assert shown.named("Show the matrix").checked is False
        assert shown.has("Vocal Mic send")
        assert not shown.has("Matrix")
        shown.click(shown.named("Show the matrix"))
        assert shown.named("Show the matrix").checked is True
        assert shown.named("Show the mixer").checked is False
        assert not shown.has("Vocal Mic send")
        matrix, side = shown.named("Matrix"), shown.named("Side column")
        assert matrix.right <= side.x
        assert matrix.x == 8
        shown.click(shown.named("Show the mixer"))
        assert shown.has("Vocal Mic send")
        assert not shown.has("Matrix")


def test_the_cells_show_the_sends_of_the_example(window):
    assert value(window, "Vocal Mic to Monitors") == "\u22126.0 dB"
    assert value(window, "Vocal Mic to Phones") == "\u22123.0 dB"
    assert value(window, "Mic 2 to Monitors") == "off"
    assert value(window, "stream to Stream") == "0.0 dB"
    assert value(window, "Vocal Mic line") == "Mic"
    assert value(window, "out-34 line") == "3/4"
    # A cell stands under its column and beside its line.
    cell = window.named("Guitar DI to Phones")
    assert cell.x == pytest.approx(window.named("Phones column").x, abs=1.5)
    assert cell.y == window.named("Guitar DI line").y
    assert len([element for element in window._read() if element.role == "Slider"
                and " to " in element.label]) == 220


def test_a_click_chooses_a_cell_and_the_bar_shows_it(window):
    assert window.named("Vocal Mic to Monitors").checked is True
    assert value(window, "Chosen cell") == "Vocal Mic \u2192 Monitors"
    window.click(window.named("Guitar DI to Phones"))
    assert window.named("Guitar DI to Phones").checked is True
    assert window.named("Vocal Mic to Monitors").checked is False
    assert value(window, "Chosen cell") == "Guitar DI \u2192 Phones"
    assert value(window, "Cell level") == "\u221212.0 dB"
    assert value(window, "Cell pan") == "C"
    # Choosing is no change of the mix.
    assert window.named("Undo").enabled is False


def test_the_wheel_steps_a_cell_by_half_a_decibel_and_chooses_it(window):
    window.scroll(window.named("Synth to Monitors"), up=True)
    assert value(window, "Synth to Monitors") == "\u221213.5 dB"
    assert window.named("Synth to Monitors").checked is True
    window.scroll(window.named("Synth to Monitors"), up=True)
    assert value(window, "Synth to Monitors") == "\u221213.0 dB"
    assert window.named("Undo").description == "Undo Synth to Monitors"
    # The clicks of the wheel are one step.
    window.click(window.named("Undo"))
    assert value(window, "Synth to Monitors") == "\u221214.0 dB"
    assert window.named("Undo").enabled is False
    window.scroll(window.named("Mic 2 to AES"), up=True)
    assert value(window, "Mic 2 to AES") == "\u221265.0 dB"
    window.scroll(window.named("Mic 2 to AES"), up=False)
    assert value(window, "Mic 2 to AES") == "off"


def test_a_double_click_switches_a_cell_between_unity_and_off(window):
    window.click(window.named("Mic 2 to Out 3/4"), double=True)
    assert value(window, "Mic 2 to Out 3/4") == "0.0 dB"
    assert window.named("Mic 2 to Out 3/4").checked is True
    window.click(window.named("Vocal Mic to Stream"), double=True)
    assert value(window, "Vocal Mic to Stream") == "off"
    assert window.named("Undo").description == "Undo Vocal Mic to Stream"


def test_the_knobs_of_the_bar_set_the_chosen_cell(window):
    window.click(window.named("Guitar DI to Phones"))
    window.scroll(window.named("Cell level"), up=True)
    assert value(window, "Guitar DI to Phones") == "\u221211.5 dB"
    assert value(window, "Cell level") == "\u221211.5 dB"
    knob = window.named("Cell pan")
    window.drag(knob, knob.centre[0] + 20, knob.centre[1])
    assert value(window, "Cell pan") == "R20"
    assert window.named("Undo").description == "Undo Guitar DI to Phones pan"
    # The pan is the cell's own: another cell of the line keeps its centre.
    window.click(window.named("Guitar DI to Monitors"))
    assert value(window, "Cell pan") == "C"


def test_a_double_click_on_the_level_knob_sets_unity(window):
    window.click(window.named("Line 7/8 to Phones"))
    window.click(window.named("Cell level"), double=True)
    assert value(window, "Line 7/8 to Phones") == "0.0 dB"


def test_the_keys_of_the_bar_act_on_the_chosen_cell(window):
    window.click(window.named("Synth to Speakers B"))
    window.click(window.named("Switch the cell off"))
    assert value(window, "Synth to Speakers B") == "off"
    window.click(window.named("Set the cell to 0 dB"))
    assert value(window, "Synth to Speakers B") == "0.0 dB"
    window.click(window.named("Send the same level to every output"))
    for output in ("Monitors", "Out 3/4", "Phones", "SPDIF", "AES", "Stream", "ADAT 3/4",
                   "ADAT 5/6", "ADAT 7/8"):
        assert value(window, "Synth to %s" % output) == "0.0 dB"
    assert value(window, "Guitar DI to Monitors") == "\u22129.0 dB"
    window.click(window.named("Undo"))
    assert value(window, "Synth to Monitors") == "\u221214.0 dB"
    assert value(window, "Synth to SPDIF") == "off"


def test_the_arrow_keys_move_the_choice_through_the_matrix(window):
    window.click(window.named("Vocal Mic to Monitors"))
    window.key(LEFT)
    window.key(UP)
    assert window.named("Vocal Mic to Monitors").checked is True
    window.key(RIGHT)
    assert window.named("Vocal Mic to Out 3/4").checked is True
    window.key(DOWN)
    assert window.named("Mic 2 to Out 3/4").checked is True
    assert value(window, "Chosen cell") == "Mic 2 \u2192 Out 3/4"
    # The last input is followed by the first playback channel, and the
    # last line and the last column are where the way ends.
    window.click(window.named("Playback 17/18 to ADAT 7/8"))
    window.key(DOWN)
    window.key(RIGHT)
    window.key(DOWN)
    assert window.named("Playback 19/20 to ADAT 7/8").checked is True
    window.click(window.named("ADAT 7/8 to Monitors"))
    window.key(DOWN)
    assert value(window, "Chosen cell") == "DAW \u00b7 main-out \u2192 Monitors"
    assert window.named("Undo").enabled is False


def test_a_click_on_a_columns_head_mixes_for_its_output_in_the_mixer(window):
    assert window.named("Monitors column").checked is True
    assert window.named("Phones column").checked is False
    window.click(window.named("Phones column"))
    assert not window.has("Matrix")
    assert value(window, "Mix for") == "Phones"
    assert value(window, "Vocal Mic send") == "\u22123.0"
    window.click(window.named("Show the matrix"))
    assert window.named("Phones column").checked is True
    assert window.named("Monitors column").checked is False


def test_a_cell_and_a_fader_show_the_same_send(window):
    window.scroll(window.named("Vocal Mic to Monitors"), up=True)
    window.click(window.named("Show the mixer"))
    assert value(window, "Vocal Mic send") == "\u22125.5"
    window.scroll(window.named("Synth send"), up=False)
    window.click(window.named("Show the matrix"))
    assert value(window, "Synth to Monitors") == "\u221214.5 dB"
    # The cell that was chosen is still the chosen one.
    assert window.named("Vocal Mic to Monitors").checked is True


def test_the_matrix_draws_what_is_chosen_what_sends_and_what_sounds(window):
    picture = window.picture()
    chosen, off, on = (window.named("Vocal Mic to Monitors"), window.named("Mic 2 to AES"),
                       window.named("Guitar DI to Phones"))

    def edge(cell):
        return picture.pixel(int(cell.x) + 1, int(cell.y + cell.height / 2))

    def middle(cell):
        return picture.pixel(int(cell.x + cell.width / 2), int(cell.y) + 5)

    # The chosen cell wears a frame; the grid has no keys yet, so it is plain.
    assert edge(chosen) == FG
    assert edge(off) != FG
    # A send that is off leaves its cell empty; one that is on fills it.
    assert middle(off) == PANEL
    assert middle(on) != PANEL
    assert middle(on)[2] > middle(on)[0] + 20
    # The line of a source that carries a signal is lit.
    vocal, silent = window.named("Vocal Mic line"), window.named("Mic 2 line")
    height = int(vocal.y + vocal.height / 2)
    assert picture.pixel(int(vocal.x) + 11, height) == METER_LOW
    assert picture.pixel(int(silent.x) + 11, int(silent.y + silent.height / 2)) == METER_GROUND
    # With the keys in the grid the frame takes the accent.
    window.click(chosen)
    assert window.picture().pixel(int(chosen.x) + 1, int(chosen.y + chosen.height / 2)) == ACCENT


@pytest.mark.parametrize(("width", "height", "scale"), [
    (840, 672, 0.875), (1440, 900, 0.971), (1920, 1080, 1), (2400, 1350, 1.072)])
def test_the_matrix_holds_every_line_and_every_column_at_every_size(width, height, scale):
    with running(width=width, height=height) as shown:
        shown.click(shown.named("Show the matrix"))
        frame, side = shown.named("Matrix"), shown.named("Side column")
        last = shown.named("Playback 19/20 to ADAT 7/8")
        assert last.bottom <= frame.bottom + 0.5
        assert last.bottom <= shown.height
        assert last.right <= frame.right + 0.5 <= side.x + 0.5
        first = shown.named("Vocal Mic to Monitors")
        assert first.height >= 22 * scale
        assert first.width >= 46 * scale
        assert first.x >= shown.named("Vocal Mic line").right - 0.5
        for name in ("Cell level", "Cell pan", "Set the cell to 0 dB", "Switch the cell off",
                     "Send the same level to every output"):
            part = shown.named(name)
            assert frame.x <= part.x, name
            assert part.right <= frame.right, name
            assert part.bottom <= shown.named("Monitors column").y, name


def test_a_row_of_the_mixer_stands_where_it_stood_after_a_look_at_the_matrix():
    with running() as shown:
        # A panel at the end of the row comes into view: the row moves.
        shown.click(shown.named("ADAT 1/2 EQ panel"))
        moved = float(shown.named("Inputs row position").value)
        assert moved > 0
        shown.click(shown.named("Show the matrix"))
        shown.click(shown.named("Show the mixer"))
        assert float(shown.named("Inputs row position").value) == moved
        assert shown.has("ADAT 1/2 EQ")
        # Moved back to its start by hand, it stays there as well: the
        # open panel is not brought into view a second time.
        bar = shown.named("Inputs row position")
        shown.drag(bar, bar.x - 600, bar.centre[1])
        assert float(shown.named("Inputs row position").value) == 0
        shown.click(shown.named("Show the matrix"))
        shown.click(shown.named("Show the mixer"))
        assert float(shown.named("Inputs row position").value) == 0

"""The toolbar and the side column of the app's window, driven by pointer
events without a display.

Every test starts from the example desk in a window of its own, so one
test's presses are not another's starting point.
"""

import itertools

import pytest
from app_window import AVAILABLE, REASON, running

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def value(window, name):
    return window.named(name).value


def test_the_mix_is_made_for_the_output_chosen_in_the_toolbar(window):
    assert value(window, "Mix for") == "Monitors"
    assert value(window, "Vocal Mic send") == "\u22126.0"
    window.click(window.named("Mix for"))
    window.click(window.named("Mix for Phones"))
    assert value(window, "Mix for") == "Phones"
    # The strips now show the sends to the phones; a volume is no send.
    assert value(window, "Vocal Mic send") == "\u22123.0"
    assert value(window, "DAW \u00b7 main-out send") == "\u22124.0"
    assert value(window, "Guitar DI send") == "\u221212.0"
    assert value(window, "Monitors volume") == "\u221212.0"
    assert not window.has("Mix for Phones"), "the list closes after the choice"


def test_a_click_on_an_output_strip_makes_it_the_target_of_the_mix(window):
    window.click(window.named("Stream select"))
    assert value(window, "Mix for") == "Stream"
    assert value(window, "Vocal Mic send") == "0.0"
    assert value(window, "Synth send") == "\u2212\u221e"


def test_undo_and_redo_say_what_they_would_do_and_do_it(window):
    undo = window.named("Undo")
    assert (undo.enabled, undo.description) == (False, "Nothing to undo")
    assert window.named("Redo").enabled is False
    window.scroll(window.named("Out 3/4 volume"), up=True)
    window.click(window.named("Line 7/8 mute"))
    undo = window.named("Undo")
    assert (undo.enabled, undo.description) == (True, "Undo Line 7/8 mute")
    window.click(undo)
    assert window.named("Line 7/8 mute").checked is False
    assert window.named("Undo").description == "Undo Out 3/4 volume"
    assert window.named("Redo").description == "Redo Line 7/8 mute"
    window.click(window.named("Undo"))
    assert value(window, "Out 3/4 volume") == "\u221210.0"
    assert window.named("Undo").enabled is False
    window.click(window.named("Redo"))
    window.click(window.named("Redo"))
    assert value(window, "Out 3/4 volume") == "\u22129.5"
    assert window.named("Line 7/8 mute").checked is True
    assert window.named("Redo").enabled is False


def test_a_drag_is_one_step_of_its_own(window):
    # A click of the wheel and, at once, a drag on the same fader. The hand
    # that takes the cap starts a new step: were the taking not told, the
    # drag would join the wheel's step and one undo would take both back.
    fader = window.named("Line 7/8 send")
    window.scroll(fader, up=True)
    assert value(window, "Line 7/8 send") == "\u221265.0"
    window.drag(fader, fader.centre[0], fader.y + 18)
    assert value(window, "Line 7/8 send") == "+6.0"
    assert window.named("Undo").description == "Undo Line 7/8 send"
    window.click(window.named("Undo"))
    assert value(window, "Line 7/8 send") == "\u221265.0"
    window.click(window.named("Undo"))
    assert value(window, "Line 7/8 send") == "\u2212\u221e"
    assert window.named("Undo").enabled is False


def test_the_faders_of_a_group_move_together(window):
    # The example desk ties Vocal Mic and Guitar DI in fader group 1, which is on.
    assert window.named("Vocal Mic groups").value == "F1"
    window.scroll(window.named("Vocal Mic send"), up=True)
    assert (value(window, "Vocal Mic send"), value(window, "Guitar DI send")) == (
        "\u22125.5", "\u22128.5")
    window.click(window.named("Fader group 1, 2 channels"))
    assert window.named("Fader group 1, 2 channels").checked is False
    window.scroll(window.named("Guitar DI send"), up=False)
    assert (value(window, "Vocal Mic send"), value(window, "Guitar DI send")) == (
        "\u22125.5", "\u22129.0")


def test_a_mute_group_mutes_its_channels_and_gives_them_back(window):
    key = window.named("Mute group 1, 2 channels")
    assert key.checked is False
    window.click(key)
    assert window.named("Mute group 1, 2 channels").checked is True
    assert window.named("DAW \u00b7 main-out mute").checked is True
    assert window.named("Calls \u00b7 phones mute").checked is True
    assert window.named("out-34 mute").checked is False
    window.click(window.named("Mute group 1, 2 channels"))
    assert window.named("DAW \u00b7 main-out mute").checked is False


def test_the_members_of_a_group_are_chosen_by_clicking_strips(window):
    window.click(window.named("Choose a group, then click the strips that belong to it"))
    window.click(window.named("Solo group 3, 0 channels"))
    window.click(window.named("Inst 4 select"))
    window.click(window.named("Synth select"))
    assert window.named("Solo group 3, 2 channels").checked is True     # being edited
    assert window.named("Inst 4 groups").value == "S3"
    # While groups are edited a click on an output does not move the mix.
    window.click(window.named("Phones select"))
    assert value(window, "Mix for") == "Monitors"
    window.click(window.named("Choose a group, then click the strips that belong to it"))
    window.click(window.named("Solo group 3, 3 channels"))
    assert window.named("Inst 4 solo").checked is True
    assert window.named("Synth solo").checked is True
    assert window.named("Phones solo").checked is True
    assert window.named("Mic 2 solo").checked is False


def test_clearing_the_groups_takes_every_badge_away(window):
    window.click(window.named("Empty every group"))
    assert not window.has("Vocal Mic groups")
    assert window.has("Fader group 1, 0 channels")
    assert window.has("Mute group 1, 0 channels")


def test_a_snapshot_recalls_its_mix_and_a_slot_takes_the_present_one(window):
    assert window.named("Snapshot 1: Tracking").checked is True
    window.click(window.named("Snapshot 2: Mixing"))
    assert value(window, "Monitors volume") == "\u22129.0"
    assert window.named("Snapshot 2: Mixing").checked is True
    assert window.named("Undo").description == "Undo Recall snapshot Mixing"
    # An empty slot recalls nothing.
    window.click(window.named("Snapshot 5: Snapshot 5, empty"))
    assert value(window, "Monitors volume") == "\u22129.0"
    # Store: the next slot that is pressed takes the mix.
    window.scroll(window.named("Phones volume"), up=True)
    window.click(window.named("Store the mix in a snapshot"))
    assert window.named("Store the mix in a snapshot").checked is True
    window.click(window.named("Snapshot 5: Snapshot 5, empty"))
    assert window.named("Snapshot 5: Snapshot 5").checked is True
    assert window.named("Store the mix in a snapshot").checked is False
    window.click(window.named("Snapshot 1: Tracking"))
    assert (value(window, "Monitors volume"), value(window, "Phones volume")) == (
        "\u221212.0", "\u221218.0")
    window.click(window.named("Snapshot 5: Snapshot 5"))
    assert (value(window, "Monitors volume"), value(window, "Phones volume")) == (
        "\u22129.0", "\u221217.5")


def test_a_layout_hides_channels_and_show_all_brings_them_back(window):
    assert len(window.of_kind("Strip")) == 32
    window.click(window.named("Layout 2: Tracking"))
    assert len(window.of_kind("Strip")) == 26
    assert not window.has("Mic 2")
    assert window.has("Guitar DI")
    # The shown strips close up: Guitar DI stands where Mic 2 stood.
    vocal, guitar = window.named("Vocal Mic"), window.named("Guitar DI")
    assert vocal.right <= guitar.x <= vocal.right + 8
    window.click(window.named("Show every channel"))
    assert len(window.of_kind("Strip")) == 32
    assert window.named("Layout 1: All channels").checked is True


def test_two_rows_hide_the_playback_row(window):
    assert window.has("Playback")
    tall = window.named("Inputs").height
    window.click(window.named("Two rows: hide the playback row"))
    assert not window.has("Playback")
    assert window.named("Inputs").height > tall * 1.3
    window.click(window.named("Two rows: hide the playback row"))
    assert window.has("Playback")


def test_the_rms_option_takes_the_bright_core_out_of_the_meters(window):
    meter = window.named("Vocal Mic level")
    column = int(meter.x + meter.width / 2)
    low = int(meter.bottom) - 8

    def brightness():
        # The brightest of a few rows: one of them lies on a segment,
        # wherever the meter stands in the window.
        picture = window.picture()
        return max(sum(picture.pixel(column, low - row)) for row in range(6))

    with_rms = brightness()
    window.click(window.named("Show the RMS level in the meters"))
    assert window.named("Show the RMS level in the meters").checked is False
    assert brightness() < with_rms - 60


def test_solo_shows_in_the_toolbar_and_clears_from_there(window):
    assert not window.has("Clear every solo")
    window.click(window.named("Vocal Mic solo"))
    window.click(window.named("Stream solo"))
    assert window.named("Soloed channels").value == "2"
    window.click(window.named("Clear every solo"))
    assert window.named("Vocal Mic solo").checked is False
    assert window.named("Stream solo").checked is False
    assert not window.has("Clear every solo")
    assert window.named("Undo").description == "Undo Clear solo"


def test_the_side_column_stands_right_of_the_rows_and_inside_the_window(window):
    column, rows = window.named("Side column"), window.named("Inputs")
    assert rows.right <= column.x
    assert column.right <= window.width + 0.5
    assert column.bottom <= window.height + 0.5
    sections = [window.named(name) for name in ("Snapshots", "Groups", "Layouts", "Options",
                                                "Recorder")]
    for upper, lower in itertools.pairwise(sections):
        assert upper.bottom <= lower.y
    assert sections[-1].bottom <= column.bottom
    # Every strip of the fullest row fits beside the column: nothing to scroll.
    strips = [s for s in window.of_kind("Strip") if rows.y <= s.y <= rows.bottom]
    assert len(strips) == 12
    assert max(s.right for s in strips) <= rows.right


RECORDER = ("Recorder state", "Recorder position", "Recorder file", "Recorder medium")


def test_the_side_column_says_what_the_interface_says_of_its_recorder(window):
    section = window.named("Recorder")
    assert {name: value(window, name) for name in (*RECORDER, "Recorder time")} == {
        "Recorder state": "Stopped", "Recorder time": "0:00:00", "Recorder position": "0 %",
        "Recorder file": "UCX_0007 · 0:58, 48 kHz · 8 ch",
        "Recorder medium": "29.8 of 32.0 GB free, USB load 4 %"}
    lines = [window.named(name) for name in RECORDER]
    for line in lines:
        assert section.x < line.x < line.right < section.right
    # Under the section's heading and under each other, the last inside the section.
    assert lines[0].y >= section.y + 30
    for upper, lower in itertools.pairwise(lines):
        assert upper.bottom <= lower.y
    assert lines[-1].bottom < section.bottom
    # The time stands at the right end of the state's line.
    clock = window.named("Recorder time")
    assert (clock.y, clock.bottom) == (lines[0].y, lines[0].bottom)
    assert clock.right == lines[0].right
    assert clock.width > 40
    assert clock.x > lines[0].x + lines[0].width / 2


def test_the_recorder_fits_the_smallest_window_under_a_note_of_hidden_channels():
    with running(960, 744) as window:
        window.click(window.named("Layout 2: Tracking"))
        assert window.has("6 channels hidden")
        column, section = window.named("Side column"), window.named("Recorder")
        assert window.named("Options").bottom <= section.y
        # A section too high would push the status bar out of the window.
        assert column.bottom <= window.named("Status bar").y
        assert window.named("Status bar").bottom <= window.height
        assert section.bottom <= column.bottom - 7
        assert window.named("Recorder medium").bottom < section.bottom


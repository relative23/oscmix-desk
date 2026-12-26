"""The record view in the app's window, without a display: its switch in
the recorder's heading and in the View menu, a REC key on every input and
output, the record key that needs a marked channel, and the marks before a
scripted backend that keeps what the app writes."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

SWITCH = "Record view: a REC key on every input and output"
RED, DIM = (255, 95, 85), (169, 177, 187)
UNMARKED = "No channel is marked for recording: mark one in the record view"
CAP = 34


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def worn(window, key, colour):
    """How many places of a key wear a colour now."""
    picture = window.picture()
    return sum(picture.pixel(x, y) == colour
               for y in range(int(key.y), int(key.bottom))
               for x in range(int(key.x), int(key.right)))


def rec_keys(window):
    return [key for key in window.of_kind("Key") if key.label.endswith(" record")]


def three_rows(window):
    """The rows of inputs, playback and outputs, top to bottom."""
    rows = sorted(window.of_kind("Row"), key=lambda row: row.y)
    assert [row.label for row in rows] == ["Inputs", "Playback", "Outputs"]
    return rows


def test_the_switch_stands_in_the_recorder_s_heading_beside_the_files_key(window):
    section, files, switch = (window.named(name) for name in (
        "Recorder", "Recorder files window", SWITCH))
    assert (switch.y, switch.height) == (files.y, files.height)
    assert switch.x - files.right == pytest.approx(4, abs=0.01)
    assert section.x < files.x
    assert switch.right < section.right
    assert switch.checked is False
    assert rec_keys(window) == []


def test_the_view_gives_every_input_and_output_a_rec_key_and_no_playback_channel(window):
    window.click(window.named(SWITCH))
    assert window.named(SWITCH).checked is True
    keys = rec_keys(window)
    rows = {row.label: row for row in three_rows(window)}

    def inside(row):
        return [key.label for key in keys if rows[row].y <= key.y <= rows[row].bottom]

    # The example has twelve input strips and ten output strips.
    assert (len(inside("Inputs")), len(inside("Playback")), len(inside("Outputs"))) == (12, 0, 10)
    assert inside("Inputs")[:3] == ["Vocal Mic record", "Mic 2 record", "Guitar DI record"]
    assert inside("Outputs")[:2] == ["Monitors record", "Out 3/4 record"]
    # The line of the View menu is the same switch.
    window.click(window.named("View menu"))
    assert window.named("View menu: Record view").checked is True
    window.click(window.named("View menu: Record view"))
    assert window.named(SWITCH).checked is False
    assert rec_keys(window) == []


def test_a_rec_key_is_the_line_under_the_keys_of_its_strip(window):
    window.click(window.named(SWITCH))
    for strip in ("Vocal Mic", "Monitors"):
        mute, phase, rec, gear = (window.named("%s %s" % (strip, key)) for key in (
            "mute", "phase", "record", "settings panel"))
        assert (rec.x, rec.right) == (mute.x, pytest.approx(phase.right, abs=0.01))
        assert (rec.y, rec.height) == (mute.bottom + 4, 22)
        assert gear.y == rec.bottom + 4


def test_a_press_marks_the_channel_and_lights_its_key(window):
    window.click(window.named(SWITCH))
    # The example marks its vocal: a lit key is red all over.
    assert window.named("Vocal Mic record").checked is True
    assert worn(window, window.named("Vocal Mic record"), RED) > 1100
    assert window.named("Guitar DI record").checked is False
    assert worn(window, window.named("Guitar DI record"), RED) == 0
    window.click(window.named("Guitar DI record"))
    window.click(window.named("Monitors record"))
    window.click(window.named("Vocal Mic record"))
    assert [key.label for key in rec_keys(window) if key.checked] == [
        "Guitar DI record", "Monitors record"]
    assert worn(window, window.named("Monitors record"), RED) > 1100
    assert worn(window, window.named("Vocal Mic record"), RED) == 0
    # A mark is no step of the mix: nothing can be taken back.
    assert window.named("Undo").enabled is False


def test_a_right_press_on_a_rec_key_opens_the_strip_s_menu_and_marks_nothing(window):
    window.click(window.named(SWITCH))
    window.click(window.named("Guitar DI record"), right=True)
    assert window.has("Channel menu: Rename\u2026")
    assert window.named("Guitar DI select").checked is True
    assert window.named("Guitar DI record").checked is False


def test_the_record_key_stands_dimmed_until_a_channel_is_marked(window):
    window.click(window.named(SWITCH))
    assert worn(window, window.named("Record"), RED) > 20
    window.click(window.named("Vocal Mic record"))
    assert worn(window, window.named("Record"), RED) == 0
    assert worn(window, window.named("Record"), DIM) > 20
    window.click(window.named("Record"))
    assert window.named("Status message").value == UNMARKED
    assert window.named("Recorder state").value == "Stopped"
    window.click(window.named("Out 3/4 record"))
    assert worn(window, window.named("Record"), RED) > 20
    window.click(window.named("Record"))
    assert window.named("Recorder state").value == "Recording"


# The window's size, the scale it draws at in the record view, and whether a strip shows
# its knobs there.
SIZES = [(840, 672, 0.875, False), (1440, 768, 0.875, False), (1440, 900, 0.92, True),
         (1920, 1080, 1, True), (2400, 1350, 1.072, True)]


@pytest.mark.parametrize(("width", "height", "scale", "knobs"), SIZES)
def test_the_faders_of_all_three_rows_keep_their_way_and_one_length(
        width, height, scale, knobs):
    with running(width=width, height=height) as window:
        window.click(window.named(SWITCH))
        faders = [window.named(name) for name in (
            "Vocal Mic send", "DAW · main-out send", "Monitors volume")]
        # The way of the cap's centre: the fader less half a cap and 1 px at each end.
        assert all(fader.height >= (CAP + 2 + CAP) * scale for fader in faders)
        assert ("Vocal Mic gain" in {knob.label for knob in window.of_kind("Knob")}) is knobs
        # The rows of inputs and outputs are a line of keys higher than the
        # playback row, which has none: the faders stay one length.
        rows = three_rows(window)
        more = [row.height - rows[1].height for row in rows]
        assert more == pytest.approx([26 * scale, 0, 26 * scale], abs=0.05)
        assert faders[0].height == pytest.approx(faders[2].height, abs=0.01)
        if not knobs:
            assert faders[1].height == pytest.approx(faders[0].height, abs=0.01)
        rec, gear = window.named("Vocal Mic record"), window.named("Vocal Mic dynamics panel")
        assert rec.bottom < faders[0].y
        assert gear.bottom <= faders[0].bottom


def test_with_two_rows_both_are_one_height_in_the_view():
    with running(width=1440, height=768) as window:
        window.click(window.named(SWITCH))
        window.click(window.named("Two rows: hide the playback row"))
        rows = sorted(window.of_kind("Row"), key=lambda row: row.y)
        assert [row.label for row in rows] == ["Inputs", "Outputs"]
        assert rows[0].height == pytest.approx(rows[1].height, abs=0.01)
        faders = [window.named(name) for name in ("Vocal Mic send", "Monitors volume")]
        assert faders[0].height == pytest.approx(faders[1].height, abs=0.01)
        assert faders[0].height >= (CAP + 2 + CAP) * 0.98


def test_without_the_view_the_three_rows_are_one_height():
    with running(width=1440, height=768) as window:
        rows = three_rows(window)
        assert [row.height - rows[1].height for row in rows] == pytest.approx([0, 0, 0], abs=0.01)


def test_a_rec_key_writes_the_mark_of_every_channel_of_its_strip():
    desk = Desk(short_directory() / "control", reports=(dump(),))
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            window.click(window.named(SWITCH))
            assert [key.label for key in rec_keys(window) if key.checked] == []
            # The third input stands alone, ADAT 7/8 is a pair.
            window.click(window.named("Inst 3 record"))
            wait_for(lambda: len(desk.written()) == 1)
            window.click(window.in_row("Outputs", "ADAT 7/8 record"))
            wait_for(lambda: len(desk.written()) == 3)
            assert desk.written() == [
                ("/input/3/record", "i", (1,)), ("/output/19/record", "i", (1,)),
                ("/output/20/record", "i", (1,))]
            # What the interface reports is shown, by either channel of a pair,
            # and is not written back.
            desk.say("/input/20/record", "i", 1)
            wait_for(lambda: window.in_row("Inputs", "ADAT 7/8 record").checked)
            desk.say("/input/3/record", "i", 0)
            wait_for(lambda: not window.named("Inst 3 record").checked)
            assert len(desk.written()) == 3
            assert window.named("Undo").enabled is False
    finally:
        desk.close()

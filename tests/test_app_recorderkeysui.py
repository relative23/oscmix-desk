"""The recorder's keys in the app's window, without a display: on the
example desk, whose recorder answers by itself, and before a scripted
backend that keeps what the app writes."""

import itertools
import os
import time

import pytest
from app_window import AVAILABLE, REASON, live, running, started
from control_peer import wait_for
from support import fake_proc, short_directory, write_config
from test_app_liveui import Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

KEYS = ("Previous file", "Stop", "Play", "Record", "Next file", "Delete file")
INK, DIM = (235, 239, 243), (169, 177, 187)
GREEN, AMBER, RED = (87, 201, 143), (242, 193, 78), (255, 95, 85)
ACCENT = (106, 170, 240)
OLD = "The running backend cannot command the recorder"
#: A recorder that stands still before two takes, the second chosen.
STOPPED = [("/durec/status", "is", (5, "Stopped")), ("/durec/numfiles", "i", (2,)),
           ("/durec/file", "i", (1,)), ("/durec/name", "is", (0, "TAKE0001")),
           ("/durec/name", "is", (1, "LIVE"))]
COMMANDS = ("/durec/commands", "i", (1,))
#: The first input is marked for the recorder.
MARKED = ("/input/1/record", "i", (1,))


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def worn(window, name, colour):
    """How many places of a key wear a colour now."""
    key, picture = window.named(name), window.picture()
    return sum(picture.pixel(x, y) == colour
               for y in range(int(key.y), int(key.bottom))
               for x in range(int(key.x), int(key.right)))


def said(window):
    return window.named("Status message").value


def test_six_keys_stand_in_a_row_under_what_the_recorder_says(window):
    section, medium = window.named("Recorder"), window.named("Recorder medium")
    keys = [window.named(name) for name in KEYS]
    assert {(key.y, key.height) for key in keys} == {(keys[0].y, 22.0)}
    assert keys[0].y >= medium.bottom
    assert keys[0].bottom < section.bottom
    assert keys[0].x == medium.x
    assert keys[-1].right == pytest.approx(medium.right, abs=0.01)
    for left, right in itertools.pairwise(keys):
        assert right.x - left.right == pytest.approx(4, abs=0.01)
        assert right.width == pytest.approx(left.width, abs=0.01)
    assert keys[0].width > 28


def test_a_key_that_can_act_is_drawn_in_full_ink_and_one_that_cannot_dimmed(window):
    # The example's recorder stands still: stop has nothing to do.
    assert worn(window, "Play", INK) > 10
    assert worn(window, "Play", DIM) == 0
    assert worn(window, "Stop", DIM) > 10
    assert worn(window, "Stop", INK) == 0
    # The record key's disc is red while it can record.
    assert worn(window, "Record", RED) > 20
    window.click(window.named("Play"))
    assert worn(window, "Stop", INK) > 10
    assert worn(window, "Record", RED) == 0
    assert worn(window, "Record", DIM) > 10
    assert worn(window, "Delete file", DIM) > 10


def test_the_keys_of_play_and_record_are_lit_while_the_recorder_is_in_their_state(window):
    assert (window.named("Play").checked, window.named("Record").checked) == (False, False)
    assert worn(window, "Play", GREEN) == 0
    triangle = worn(window, "Play", INK)
    window.click(window.named("Play"))
    assert window.named("Recorder state").value == "Playing"
    # One command plays and pauses: the key says which it does next, in
    # its name and in its sign (two bars cover more than the triangle).
    assert not window.has("Play")
    assert window.named("Pause").checked is True
    assert worn(window, "Pause", INK) > triangle + 4
    assert worn(window, "Pause", GREEN) > 30
    assert said(window) == "Asked the recorder to play"
    window.click(window.named("Pause"))
    assert window.named("Recorder state").value == "Paused"
    assert window.named("Play").checked is True
    assert (worn(window, "Play", AMBER) > 30, worn(window, "Play", GREEN)) == (True, 0)
    assert said(window) == "Asked the recorder to pause"
    assert worn(window, "Play", INK) == triangle
    window.click(window.named("Stop"))
    assert window.named("Recorder state").value == "Stopped"
    assert window.named("Play").checked is False
    window.click(window.named("Record"))
    assert window.named("Recorder state").value == "Recording"
    assert window.named("Record").checked is True
    # Its edge and its disc are red while it records, though it can do nothing more.
    assert worn(window, "Record", RED) > 60


def test_a_key_that_only_has_the_focus_is_not_drawn_as_lit(window):
    # A pressed key keeps the focus. A play key that cannot play wears no green,
    window.click(window.named("Record"))
    window.click(window.named("Play"))
    assert said(window) == "Stop the recording first"
    assert (worn(window, "Play", GREEN), worn(window, "Play", AMBER)) == (0, 0)
    assert worn(window, "Play", ACCENT) > 30
    window.click(window.named("Stop"))
    window.click(window.named("Stop the recording"))
    # and a record key that cannot record wears no red at all.
    window.click(window.named("Play"))
    window.click(window.named("Record"))
    assert said(window) == "Stop the recorder first"
    assert worn(window, "Record", RED) == 0
    assert worn(window, "Record", ACCENT) > 30


def test_a_dimmed_key_says_what_it_lacks_and_changes_nothing(window):
    window.click(window.named("Stop"))
    assert said(window) == "The recorder stands still"
    window.click(window.named("Play"))
    window.click(window.named("Delete file"))
    assert said(window) == "Stop the recorder first"
    assert window.named("Recorder state").value == "Playing"
    assert window.named("Recorder file").value == "UCX_0007 · 0:58, 48 kHz · 8 ch"


def test_the_keys_beside_the_transport_choose_the_file_before_and_after(window):
    window.click(window.named("Previous file"))
    assert window.named("Recorder file").value == "UCX_0006 · 11:05, 48 kHz · 12 ch"
    assert said(window) == "Asked the recorder for UCX_0006"
    window.click(window.named("Next file"))
    assert window.named("Recorder file").value == "UCX_0007 · 0:58, 48 kHz · 8 ch"
    # After the last file comes the first.
    window.click(window.named("Next file"))
    assert window.named("Recorder file").value == "UCX_0005 · 3:42, 48 kHz · 12 ch"


def test_deleting_a_file_is_asked_about_in_the_room_of_the_state_and_the_keys(window):
    section = window.named("Recorder")
    height = section.height
    keys = window.named("Delete file")
    window.click(keys)
    box = window.named("Delete UCX_0007.wav from the medium?")
    assert not window.has("Recorder state")
    assert not window.has("Delete file")
    assert window.named("Recorder").height == height
    assert section.x < box.x < box.right < section.right
    assert section.y + 30 <= box.y < box.bottom < section.bottom
    # The box ends where the keys ended.
    assert box.bottom == pytest.approx(keys.bottom, abs=0.01)
    yes, no = window.named("Delete the file"), window.named("Leave the recorder as it is")
    for key in (yes, no):
        assert box.x < key.x < key.right < box.right
        assert box.y < key.y < key.bottom < box.bottom
    # The two answers stand at the left, side by side, each as wide as its
    # short word ("Delete", not the name a screen reader is told).
    assert yes.x == pytest.approx(box.x + 8, abs=0.01)
    assert no.x - yes.right == pytest.approx(6, abs=0.01)
    assert yes.width < 70
    # The question stands in a red frame.
    picture = window.picture()
    assert picture.pixel(int(box.x + box.width / 2), int(box.y)) == RED
    window.click(no)
    assert window.named("Recorder file").value == "UCX_0007 · 0:58, 48 kHz · 8 ch"
    assert window.named("Recorder").height == height
    window.click(window.named("Delete file"))
    window.click(window.named("Delete the file"))
    assert window.named("Recorder file").value == "UCX_0006 · 11:05, 48 kHz · 12 ch"
    assert said(window) == "Asked the recorder to delete UCX_0007"


def test_ending_a_recording_is_asked_about(window):
    window.click(window.named("Record"))
    window.click(window.named("Stop"))
    assert window.has("Stop the recording?")
    # The answer's key says "Stop": its long name would not fit that width.
    assert window.named("Stop the recording").width < 70
    window.click(window.named("Leave the recorder as it is"))
    assert window.named("Recorder state").value == "Recording"
    window.click(window.named("Stop"))
    window.click(window.named("Stop the recording"))
    assert window.named("Recorder state").value == "Stopped"


def test_a_key_is_pressed_by_the_keyboard_too(window):
    window.click(window.named("Play"))
    window.key(" ")
    assert window.named("Recorder state").value == "Paused"
    window.key("\n")
    assert window.named("Recorder state").value == "Playing"


def backend(*more):
    return Desk(short_directory() / "control", reports=(dump(*STOPPED, *more),))


def test_the_keys_write_the_recorder_s_commands_to_the_interface():
    desk = backend(COMMANDS, MARKED)
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Recorder state", "Stopped")
            window.click(window.named("Play"))
            wait_for(lambda: len(desk.written()) == 1)
            # The app shows what the interface says, not what it asked for.
            assert window.named("Recorder state").value == "Stopped"
            assert said(window) == "Asked the recorder to play"
            desk.say("/durec/status", "is", 10, "Playing")
            reads(window, "Recorder state", "Playing")
            window.click(window.named("Stop"))
            wait_for(lambda: len(desk.written()) == 2)
            desk.say("/durec/status", "is", 5, "Stopped")
            reads(window, "Recorder state", "Stopped")
            window.click(window.named("Previous file"))
            wait_for(lambda: len(desk.written()) == 3)
            window.click(window.named("Record"))
            wait_for(lambda: len(desk.written()) == 4)
            assert desk.written() == [("/durec/play", "", ()), ("/durec/stop", "", ()),
                                      ("/durec/file", "i", (0,)), ("/durec/record", "", ())]
            # Ending a recording is asked about, and a no writes nothing.
            desk.say("/durec/status", "is", 6, "Recording")
            reads(window, "Recorder state", "Recording")
            window.click(window.named("Stop"))
            window.click(window.named("Leave the recorder as it is"))
            window.click(window.named("Stop"))
            window.click(window.named("Stop the recording"))
            wait_for(lambda: len(desk.written()) == 5)
            assert desk.written()[4] == ("/durec/stop", "", ())
            # Nothing of the mix was written, and no key is undone.
            assert window.named("Undo").enabled is False
    finally:
        desk.close()


def test_a_file_is_deleted_by_its_place_only_after_a_yes():
    desk = backend(COMMANDS)
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Recorder file", "LIVE")
            window.click(window.named("Delete file"))
            assert window.has("Delete LIVE.wav from the medium?")
            # Another program chooses the other take meanwhile: the question is over.
            desk.say("/durec/file", "i", 0)
            reads(window, "Recorder file", "TAKE0001")
            assert not window.has("Delete LIVE.wav from the medium?")
            window.click(window.named("Delete file"))
            assert window.has("Delete TAKE0001.wav from the medium?")
            time.sleep(0.3)
            assert desk.written() == []
            window.click(window.named("Delete the file"))
            wait_for(lambda: len(desk.written()) == 1)
            assert desk.written() == [("/durec/delete", "i", (0,))]
            assert said(window) == "Asked the recorder to delete TAKE0001"
    finally:
        desk.close()


def test_before_a_backend_that_does_not_command_only_the_choice_of_a_file_is_offered():
    desk = backend()
    try:
        with live(desk.path, os.getpid()) as window:
            reads(window, "Recorder state", "Stopped")
            for name in ("Play", "Record", "Delete file"):
                assert worn(window, name, DIM) > 10
                window.click(window.named(name))
                assert said(window) == OLD
            assert not window.has("Delete LIVE.wav from the medium?")
            assert worn(window, "Next file", INK) > 10
            window.click(window.named("Next file"))
            wait_for(lambda: len(desk.written()) == 1)
            assert desk.written() == [("/durec/file", "i", (0,))]
            # Once the backend says it commands, the keys take part.
            desk.say(*COMMANDS[:2], *COMMANDS[2])
            wait_for(lambda: worn(window, "Play", INK) > 10)
            window.click(window.named("Play"))
            wait_for(lambda: len(desk.written()) == 2)
            assert desk.written()[1] == ("/durec/play", "", ())
    finally:
        desk.close()


def test_without_an_interface_the_keys_say_so():
    directory = short_directory()
    conf = write_config(directory / "desk.conf", "[device]\nserial=12345678\n")
    environment = {"OSCMIX_CONFIG": str(conf),
                   "OSCMIX_PROC_ROOT": str(fake_proc(directory / "proc")),
                   "XDG_RUNTIME_DIR": str(directory)}
    with started(["-m", "oscmix_desk_app", "--size", "1440x900"], environment) as window:
        reads(window, "Recorder state", "Not reported")
        for name in KEYS:
            assert worn(window, name, DIM) > 10
        window.click(window.named("Record"))
        assert said(window) == "No interface to command"

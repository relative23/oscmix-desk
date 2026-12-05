"""Qualification of the app's window before the actual patched C backend,
using simulated MIDI only: a hand on a control ends as a register on the
MIDI side, a register the interface reports moves the control, and a
desk operation makes the window wait.

Run after building the versioned backend patches:
  OSCMIX_CONTROL_BINARY=/absolute/path/oscmix python -m pytest tests/backend_app.py
Missing binaries fail qualification; these tests never open a hardware
device. They need the window's own test means (slint and slint-dev) and
are skipped without them.
"""

import os
import time
from pathlib import Path

import pytest
from app_window import AVAILABLE, REASON, live
from control_peer import BEGIN, DESK, DEVICE, END, OK, SimulatedMidi, wait_for
from support import short_directory

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

MINUS = "\u2212"
#: The registers of the first three outputs' volume, in tenths of a dB,
#: and of the second input's mute.
VOLUME_1, VOLUME_2, VOLUME_3, MUTE_2 = 0x500, 0x540, 0x580, 0x40
BUSY = "Fireface UCX II: a desk operation is setting it, changes wait"


@pytest.fixture(scope="module")
def midi():
    binary = Path(os.environ["OSCMIX_CONTROL_BINARY"]).resolve()
    assert binary.is_file()
    assert os.access(binary, os.X_OK)
    target = SimulatedMidi(binary, short_directory() / "c.sock")
    try:
        wait_for(lambda: target.path.exists())
        yield target
    finally:
        target.close()


@pytest.fixture(scope="module")
def window(midi):
    with live(midi.path, midi.child.pid) as shown:
        # No interface answers behind simulated MIDI: the app builds its
        # desk from what the backend itself says, after its patience.
        wait_for(lambda: shown.named("Interface").value == "Fireface UCX II", timeout=10)
        yield shown


def words(midi, register):
    return [value for address, value in midi.registers() if address == register]


def reads(window, name, value):
    wait_for(lambda: window.named(name).value == value)
    return window.named(name).value


def test_the_window_stands_before_the_backend_and_has_written_nothing(midi, window):
    assert len(window.of_kind("Strip")) == 32
    assert window.has("Kind of data") is False
    assert words(midi, VOLUME_1) == []


def test_a_hand_on_a_fader_ends_as_a_register_of_the_interface(midi, window):
    fader = window.named("Analog 1/2 volume")
    assert fader.value == MINUS + "\u221e"
    # The first press brings the cap to the hand at the fader's middle,
    # -12 dB; the second makes it a double-click, which sets 0 dB.
    window.click(fader, double=True)
    assert window.named("Analog 1/2 volume").value == "0.0"
    wait_for(lambda: words(midi, VOLUME_2)[-1:] == [0])
    assert words(midi, VOLUME_1)[-1] == 0
    # The output is a pair, and both of its channels were written; of
    # the two values of one gesture only the newest had to go out.
    assert set(words(midi, VOLUME_1)) <= {-120 & 0xffff, 0}
    assert set(words(midi, VOLUME_2)) <= {-120 & 0xffff, 0}


def test_a_register_the_interface_reports_moves_the_control(midi, window):
    midi.inject((VOLUME_3, -200 & 0xffff))
    assert reads(window, "Analog 3/4 volume", MINUS + "20.0")
    assert words(midi, VOLUME_3) == []


def test_a_desk_operation_makes_the_window_wait_and_its_changes_follow(midi, window):
    desk = midi.connect(DESK, DEVICE)
    try:
        assert desk.request(BEGIN)[2] == OK
        assert reads(window, "Interface", BUSY)
        window.click(window.named("Mic 2 mute"))
        assert window.named("Mic 2 mute").checked is True
        time.sleep(0.5)
        assert words(midi, MUTE_2) == []
        assert desk.request(END, token=desk.token)[2] == OK
        assert reads(window, "Interface", "Fireface UCX II")
        wait_for(lambda: words(midi, MUTE_2))
        assert words(midi, MUTE_2) == [1]
        # The interface was read anew after the operation and said nothing
        # of the mute: the key stays as the hand set it.
        time.sleep(0.5)
        assert window.named("Mic 2 mute").checked is True
    finally:
        desk.close()

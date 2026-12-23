"""Qualification of a mixer window's connection against the actual patched
C backend, using simulated MIDI only.

Run after building the versioned backend patches:
  OSCMIX_CONTROL_BINARY=/absolute/path/oscmix python -m pytest tests/backend_gui.py
Missing binaries fail qualification; these tests never open a hardware device.
"""

import os
from pathlib import Path

import pytest
from control_peer import BEGIN, DESK, DEVICE, END, OK, SimulatedMidi, listening, wait_for

from oscmix_desk.guiclient import GuiControl
from oscmix_desk.osc import decode_delivery
from oscmix_desk.protocol import Source

#: The register of the first output's volume, in tenths of a dB.
VOLUME_REGISTER = 0x500


@pytest.fixture(scope='module')
def binary():
    path = Path(os.environ['OSCMIX_CONTROL_BINARY']).resolve()
    assert path.is_file()
    assert os.access(path, os.X_OK)
    return path


@pytest.fixture
def midi(binary, tmp_path):
    target = SimulatedMidi(binary, tmp_path / 'c.sock')
    try:
        wait_for(lambda: listening(target.path))
        yield target
    finally:
        target.close()


@pytest.fixture
def window(midi):
    client = GuiControl(midi.path, midi.child.pid, expected_uid=os.getuid(),
                        sources=Source.DEVICE | Source.DERIVED | Source.METERS)
    try:
        yield client
    finally:
        client.close()


def reports(client, seconds=0.3):
    """Every message the backend delivers within a while, with its origin."""
    found = []
    while True:
        delivery = client.next_delivery(seconds)
        if delivery is None:
            return found
        found += [(delivery.origin, *message) for message in decode_delivery(delivery.payload)]


def words(midi, register):
    return [value for address, value in midi.registers() if address == register]


def test_a_window_writes_to_the_interface_without_a_lease(midi, window):
    assert window.device_name == 'Fireface UCX II (00000000)'
    assert window.lease_held is False
    assert window.write('/output/1/volume', 'f', (-12.5,)) is True
    wait_for(lambda: words(midi, VOLUME_REGISTER))
    assert words(midi, VOLUME_REGISTER) == [-125 & 0xffff]
    with pytest.raises(OSError, match='cannot take the backend operation lease'):
        window.begin()


def test_a_window_is_refused_while_a_desk_owns_the_interface_and_writes_after(midi, window):
    desk = midi.connect(DESK, DEVICE)
    try:
        assert desk.request(BEGIN)[2] == OK
        assert window.write('/output/1/volume', 'f', (-30.0,)) is False
        assert window.lease_held is True
        assert window.refresh() is False
        assert words(midi, VOLUME_REGISTER) == []
        assert desk.request(END, token=desk.token)[2] == OK
        # The backend runs the refresh the window asked for, unasked.
        seen = reports(window)
        assert (Source.DERIVED, '/playback/1/stereo', 'i', (1,)) in seen
        assert window.lease_held is False
        assert window.write('/output/1/volume', 'f', (-30.0,)) is True
        wait_for(lambda: words(midi, VOLUME_REGISTER))
        assert words(midi, VOLUME_REGISTER) == [-300 & 0xffff]
    finally:
        desk.close()


def test_a_window_is_told_what_the_interface_reports(midi, window):
    assert window.refresh() is True
    assert (Source.DERIVED, '/playback/20/stereo', 'i', (1,)) in reports(window)
    midi.inject((VOLUME_REGISTER, -200 & 0xffff))
    assert (Source.DEVICE, '/output/1/volume', 'f', (-20.0,)) in reports(window)
    midi.inject((0x3001, 5))
    assert (Source.DEVICE, '/reverb/type', 'is', (5, 'Attack')) in reports(window)
    # A second refresh inside the window of the first is remembered, not run.
    assert window.refresh() is False


def test_a_message_the_backend_cannot_take_is_refused_as_invalid(midi, window):
    with pytest.raises(ValueError, match=r'refused the write to /refresh \(code 2\)'):
        window.write('/refresh', '', ())
    assert window.write('/output/1/volume', 'f', (-12.5,)) is True
    wait_for(lambda: words(midi, VOLUME_REGISTER))
    assert words(midi, VOLUME_REGISTER) == [-125 & 0xffff]

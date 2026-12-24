"""Qualification of the app's window before the actual patched C backend,
using simulated MIDI only: a hand on a control ends as a register on the
MIDI side, a register the interface reports moves the control, a desk
operation makes the window wait, an app that connects later reads the
recorder the interface reported before, a strip's REC key ends as the mark
of its channels, the recorder's keys end as its command words, a strip's
Stereo key ends as the link of its two channels, an option of the device
window ends as its register and is asked for again, and the desk window's
switch to a profile is the service's own operation, read back and
remembered.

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
from control_peer import (
    BEGIN,
    DESK,
    DEVICE,
    END,
    OK,
    READER,
    SimulatedMidi,
    listening,
    wait_for,
)
from support import control_owner, fake_proc, short_directory

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

MINUS = "\u2212"
#: The registers of the first three outputs' volume, in tenths of a dB,
#: and of the second input's mute.
VOLUME_1, VOLUME_2, VOLUME_3, MUTE_2 = 0x500, 0x540, 0x580, 0x40
BUSY = "Fireface UCX II: a desk operation is setting it, changes wait"
UNMARKED = "No channel is marked for recording: mark one in the record view"
#: The recorder's registers: its state, the time, the load of its USB connection, the
#: medium's whole and free space, the length of the file list, the chosen file, and the
#: description of one file (its place, four words of name, rate and channels, seconds).
STATE, TIME, USB, WHOLE, FREE, FILES, CHOSEN, PLACE, NAME, FORM, SECONDS = (
    0x3580, 0x3581, 0x3583, 0x3584, 0x3585, 0x3586, 0x3587, 0x358A, 0x358B, 0x358F, 0x3590)
#: What an app writes to the interface by connecting: the word that asks for a refresh.
REFRESH = [(0x3E04, 0x67CD)]
#: Where the recorder's commands go: its clock (hour and minute, then the date), the
#: commands, the delete of a file and the choice of one.
CLOCK, DATE, COMMAND, DELETE, CHOICE = 0x3E08, 0x3E09, 0x3E9A, 0x3E9B, 0x3E9C
#: The marks the recorder takes its channels by: of the inputs 19 and 20 (the pair ADAT
#: 7/8, as measured on a UCX II) and of the outputs 3 and 4.
MARK_IN_19, MARK_IN_20, MARK_OUT_3, MARK_OUT_4 = 0x0483, 0x04C3, 0x0585, 0x05C5
RECORD_VIEW = "Record view: a REC key on every input and output"
#: The link and the phase of the inputs 5 and 6.
LINK_IN_5, LINK_IN_6, PHASE_IN_5, PHASE_IN_6 = 0x0102, 0x0142, 0x0107, 0x0147
#: The link of the first output, and the first coefficient of the mix: 0x40 for each output,
#: the playback channels from 0x20. 0 dB is 0x8000 of a level's 0x10000, kept in eighths
#: with the top bit set; half of +6 dB is 0.02 dB below that.
LINK_OUT_1, COEFFICIENT, ZERO_DB, HALF_OF_6_DB = 0x0504, 0x4000, 0x9000, 0x8FF6
#: The clock source and the lock of the keys at the interface's front.
CLOCK_SOURCE, LOCK_KEYS = 0x3064, 0x307E
#: The fifth output's volume, -30 dB as a profile of the desk sets it.
VOLUME_5, MINUS_30 = 0x600, 0xFED4


@pytest.fixture(scope="module")
def midi():
    binary = Path(os.environ["OSCMIX_CONTROL_BINARY"]).resolve()
    assert binary.is_file()
    assert os.access(binary, os.X_OK)
    target = SimulatedMidi(binary, short_directory() / "c.sock")
    try:
        wait_for(lambda: listening(target.path))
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


@pytest.fixture
def spoken():
    """A backend of its own, for an interface that speaks before any app listens."""
    binary = Path(os.environ["OSCMIX_CONTROL_BINARY"]).resolve()
    target = SimulatedMidi(binary, short_directory() / "c.sock")
    try:
        wait_for(lambda: listening(target.path))
        yield target
    finally:
        target.close()


def described(place, name, form, seconds):
    text = name.ljust(8, "\0").encode()
    return [(PLACE, place), *((NAME + k, text[2 * k] | text[2 * k + 1] << 8) for k in range(4)),
            (FORM, form), (SECONDS, seconds)]


def heard(listener, path):
    """Wait until the backend has passed on a report of ``path`` from the interface."""
    while path.encode() + b"\0" not in listener.observation()[4]:
        pass


def words(midi, register):
    return [value for address, value in midi.registers() if address == register]


def reads(window, name, value):
    wait_for(lambda: window.named(name).value == value)
    return window.named(name).value


def stamp(moment):
    """The two words of the interface's clock for a moment of the host's local time."""
    now = time.localtime(moment)
    return (now.tm_hour << 8 | now.tm_min,
            now.tm_year % 100 << 9 | now.tm_mon << 5 | now.tm_mday)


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


def test_an_app_that_connects_later_reads_the_recorder_the_interface_reported(spoken):
    listener = spoken.connect(READER, DEVICE)
    try:
        # A medium of 2009 GB with two takes, standing still, the second one chosen.
        spoken.inject((STATE, 0x0005), (TIME, 0), (USB, 0x0400), (WHOLE, 0x7D90), (FREE, 0x22F0),
                      (FILES, 2))
        spoken.inject(*described(0, "TAKE0001", 0x0202, 61))
        spoken.inject(*described(1, "LIVE", 0x1405, 3600))
        spoken.inject((CHOSEN, 1))
        heard(listener, "/durec/file")
    finally:
        listener.close()
    # The interface says nothing of its recorder again: the backend does, at the refresh
    # the app asks for.
    with live(spoken.path, spoken.child.pid) as window:
        wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
        assert reads(window, "Recorder state", "Stopped")
        assert reads(window, "Recorder time", "0:00:00")
        assert reads(window, "Recorder file", "LIVE \u00b7 1:00:00, 96 kHz \u00b7 20 ch")
        assert reads(window, "Recorder medium", "559 of 2009 GB free, USB load 4 %")
    assert spoken.registers() == REFRESH


def test_the_longest_file_list_reaches_an_app_that_connects_later(spoken):
    listener = spoken.connect(READER, DEVICE)
    try:
        spoken.inject((STATE, 0x0005), (FILES, 1050))
        for place in range(1050):
            spoken.inject(*described(place, "T%07d" % place, 0x0202, place + 1))
            # A listener that did not read would be dropped as a slow consumer.
            heard(listener, "/durec/length")
        spoken.inject((CHOSEN, 1049))
        heard(listener, "/durec/file")
    finally:
        listener.close()
    with live(spoken.path, spoken.child.pid) as window:
        wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
        # The last file of the list arrives in the last of 66 deliveries.
        assert reads(window, "Recorder file", "T0001049 \u00b7 17:30, 48 kHz \u00b7 2 ch")
        assert window.named("Interface").value == "Fireface UCX II"
    assert spoken.child.poll() is None
    assert spoken.registers() == REFRESH


def test_the_recorder_s_keys_end_as_its_command_words(spoken):
    listener = spoken.connect(READER, DEVICE)
    try:
        spoken.inject((STATE, 0x0005), (TIME, 0), (FILES, 2))
        spoken.inject(*described(0, "TAKE0001", 0x0202, 61))
        spoken.inject(*described(1, "LIVE", 0x1405, 3600))
        spoken.inject((CHOSEN, 1))
        heard(listener, "/durec/file")
    finally:
        listener.close()
    with live(spoken.path, spoken.child.pid) as window:
        wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
        assert reads(window, "Recorder state", "Stopped")
        # The interface records the channels that are marked, and the record key waits
        # for one: a strip's REC key ends as the mark of both channels of its pair.
        window.click(window.named("Record"))
        assert reads(window, "Status message", UNMARKED)
        window.click(window.named(RECORD_VIEW))
        window.click(window.in_row("Inputs", "ADAT 7/8 record"))
        wait_for(lambda: (words(spoken, MARK_IN_19), words(spoken, MARK_IN_20)) == ([1], [1]))
        window.click(window.in_row("Outputs", "Analog 3/4 record"))
        wait_for(lambda: (words(spoken, MARK_OUT_3), words(spoken, MARK_OUT_4)) == ([1], [1]))
        assert words(spoken, COMMAND) == []
        # Record: the host's time and date first, then the word.
        before = time.time()
        window.click(window.named("Record"))
        wait_for(lambda: words(spoken, COMMAND) == [0x8122])
        clocks = {stamp(before), stamp(time.time())}
        assert (words(spoken, CLOCK)[0], words(spoken, DATE)[0]) in clocks
        spoken.inject((STATE, 0x0006))
        assert reads(window, "Recorder state", "Recording")
        # A recording ends by its own word, after the question.
        window.click(window.named("Stop"))
        window.click(window.named("Stop the recording"))
        wait_for(lambda: words(spoken, COMMAND) == [0x8122, 0x8120])
        spoken.inject((STATE, 0x0005))
        assert reads(window, "Recorder state", "Stopped")
        # A press on a line of the files window asks for that file.
        window.click(window.named("Recorder files window"))
        window.click(window.named("TAKE0001.wav"))
        wait_for(lambda: words(spoken, CHOICE) == [0x8000])
        spoken.inject((CHOSEN, 0))
        assert reads(window, "Recorder file", "TAKE0001 \u00b7 1:01, 48 kHz \u00b7 2 ch")
        # Play, and the plain stop that ends it.
        window.click(window.named("Play"))
        wait_for(lambda: words(spoken, COMMAND) == [0x8122, 0x8120, 0x8123])
        spoken.inject((STATE, 0x000A))
        assert reads(window, "Recorder state", "Playing")
        window.click(window.named("Stop"))
        wait_for(lambda: words(spoken, COMMAND) == [0x8122, 0x8120, 0x8123, 0x8121])
        spoken.inject((STATE, 0x0005))
        assert reads(window, "Recorder state", "Stopped")
        # Delete names the chosen file by its place, after the question.
        window.click(window.named("Delete file"))
        assert window.has("Delete TAKE0001.wav from the medium?")
        window.click(window.named("Delete the file"))
        wait_for(lambda: words(spoken, DELETE) == [0x8000])
        # The same key takes a mark back.
        window.click(window.in_row("Outputs", "Analog 3/4 record"))
        wait_for(lambda: (words(spoken, MARK_OUT_3), words(spoken, MARK_OUT_4)) == (
            [1, 0], [1, 0]))
    # Nothing else was written: one refresh, the marks, one clock, the six words.
    assert [register for register, _ in spoken.registers()] == [
        0x3E04, MARK_IN_19, MARK_IN_20, MARK_OUT_3, MARK_OUT_4, CLOCK, DATE, COMMAND, COMMAND,
        CHOICE, COMMAND, COMMAND, DELETE, MARK_OUT_3, MARK_OUT_4]


def test_a_strip_s_stereo_key_ends_as_the_link_of_its_two_channels(spoken):
    with live(spoken.path, spoken.child.pid) as window:
        wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
        window.click(window.in_row("Inputs", "Analog 5/6 settings panel"))
        # One side of a pair's phase is the register of that channel alone.
        window.click(window.named("Analog 5/6 settings phase right"))
        wait_for(lambda: words(spoken, PHASE_IN_6) == [1])
        # The link is told to both channels, and then the interface is asked for its state.
        window.click(window.named("Analog 5/6 stereo link"))
        wait_for(lambda: spoken.registers()[-3:] == [(LINK_IN_5, 0), (LINK_IN_6, 0), *REFRESH])
        assert reads(window, "Interface", "Fireface UCX II: reading its state")
        # The interface says that it holds the link: the desk has two channels there.
        spoken.inject((LINK_IN_5, 0), (LINK_IN_6, 0))
        wait_for(lambda: window.named("Status message").value
                 == "Analog 5/6 is two channels now", timeout=10)
        assert window.named("Analog 5 stereo link").checked is False
        assert window.in_row("Inputs", "Analog 6 phase").checked is True
        assert window.in_row("Inputs", "Analog 5 phase").checked is False
        # The link of two playback channels is the backend's own to keep: it has no
        # register, and the backend says it at the refresh the app asks for.
        window.click(window.named("Playback 3/4 settings panel"))
        window.click(window.named("Playback 3/4 stereo link"))
        wait_for(lambda: window.named("Status message").value
                 == "Playback 3/4 is two channels now", timeout=10)
        assert window.has("Playback 4 mute") is True
    # Nothing else was written: a refresh at the connection, the phase, the link and
    # the refresh after it, and the refresh after the playback channels' link.
    assert spoken.registers() == [*REFRESH, (PHASE_IN_6, 1), (LINK_IN_5, 0), (LINK_IN_6, 0),
                                  *REFRESH, *REFRESH]


def machine(root, binary):
    """A desk with two profiles, the interface in the process table and a
    backend at its control socket, as the service finds them; no service
    runs, and the machine's own user manager is never asked."""
    shared = root / "s"
    shared.mkdir(parents=True)
    endpoint = shared / "2a39-3fd9-00000000.control"
    (root / "routing.conf").write_text("[device]\nserial=00000000\n[output:5]\nvolume=-33\n")
    (root / "profiles").mkdir()
    (root / "profiles" / "a.conf").write_text("[output:5]\nvolume=-30\n")
    (root / "profiles" / "broken.conf").write_text("[output:5]\nvolume=loud\n")
    usb = root / "sysfs" / "1-1"
    usb.mkdir(parents=True)
    (usb / "idVendor").write_text("2a39\n")
    (usb / "idProduct").write_text("3fd9\n")
    guard = root / "bin"
    guard.mkdir()
    (guard / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    (guard / "systemctl").chmod(0o755)
    proc = fake_proc(root / "proc", boxes=[(24, "00000000")])
    target = SimulatedMidi(binary, endpoint)
    control_owner(proc, endpoint, target.child.pid, 24)
    for name in ("home", "config", "state"):
        (root / name).mkdir(mode=0o700)
    return target, {
        "OSCMIX_LOCK_DIR": str(shared), "OSCMIX_SYSFS_USB": str(usb.parent),
        "OSCMIX_SYSTEM_CONFIG": str(root / "absent"), "OSCMIX_CONFIG": str(root / "routing.conf"),
        "OSCMIX_SEQ_DEV": str(root / "no-sequencer"), "OSCMIX_NO_NOTIFY": "1",
        "OSCMIX_PROC_ROOT": str(proc), "PATH": str(guard) + ":/usr/bin:/bin",
        "HOME": str(root / "home"), "XDG_CONFIG_HOME": str(root / "config"),
        "XDG_STATE_HOME": str(root / "state")}


def test_an_option_of_the_device_window_ends_as_its_register_and_is_asked_for_again(spoken):
    with live(spoken.path, spoken.child.pid) as window:
        wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
        window.click(window.named("Device window"))
        spoken.inject((CLOCK_SOURCE, 0), (LOCK_KEYS, 0))
        assert reads(window, "Lock keys", "Off")
        window.click(window.named("Lock keys"))
        window.click(window.named("Lock keys All"))
        assert reads(window, "Lock keys", "All")
        wait_for(lambda: spoken.registers() == [*REFRESH, (LOCK_KEYS, 2), *REFRESH], timeout=15)
        # What the interface says then is what the window shows.
        spoken.inject((LOCK_KEYS, 1))
        assert reads(window, "Lock keys", "Keys")
        window.click(window.named("Clock source"))
        window.click(window.named("Clock source Optical"))
        window.click(window.named("Set the option"))
        wait_for(lambda: words(spoken, CLOCK_SOURCE) == [4])
        assert reads(window, "Clock source", "Optical")


def test_playback_1_to_1_ends_as_every_coefficient_of_the_playback_mix(spoken):
    with live(spoken.path, spoken.child.pid, met=False) as window:
        wait_for(lambda: spoken.registers() == REFRESH, timeout=20)
        # The interface links its outputs in pairs, but for the first two.
        spoken.inject(*((LINK_OUT_1 + 0x40 * output, int(output > 1)) for output in range(20)))
        wait_for(lambda: window.has("Analog 1") and window.has("Playback channels"), timeout=20)
        assert spoken.registers() == REFRESH
        window.click(window.named("Playback 1:1"))
        wait_for(lambda: len(dict(spoken.registers())) == len(REFRESH) + 20 * 20, timeout=20)
        sent = dict(spoken.registers()[len(REFRESH):])
    # Output n carries playback channel n at 0 dB and nothing of the others. The two single
    # outputs take a side each of the pair 1/2, at half of the +6 dB a send goes up to.
    assert sent == {
        COEFFICIENT + 0x40 * output + 0x20 + playback:
            0 if output != playback else HALF_OF_6_DB if output < 2 else ZERO_DB
        for output in range(20) for playback in range(20)}


def test_the_desk_window_s_switch_is_the_service_s_operation():
    root = short_directory()
    target, environment = machine(root, Path(os.environ["OSCMIX_CONTROL_BINARY"]).resolve())
    try:
        wait_for(lambda: listening(target.path))
        with live(target.path, target.child.pid, environment=environment) as window:
            wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
            window.click(window.named("Desk window"))
            assert reads(window, "Desk name", "routing.conf")
            # A profile that cannot be read is said, and nothing is asked.
            window.click(window.named("Desk to switch to"))
            window.click(window.named("Desk to switch to broken"))
            window.click(window.named("Switch to the chosen desk"))
            assert reads(window, "Status message", "The desk cannot be read: [output:5] volume: "
                         "'loud' is not a number in dB")
            window.click(window.named("Desk to switch to"))
            window.click(window.named("Desk to switch to a"))
            window.click(window.named("Switch to the chosen desk"))
            assert window.named("Desk operation").value == (
                "Switch to the profile a? The service writes its value and reads it back. "
                "Against the interface now: 0 differ \u00b7 1 missing \u00b7 0 not reported "
                "\u00b7 0 match.")
            assert target.registers() == REFRESH
            window.click(window.named("Switch to a"))
            wait_for(lambda: (VOLUME_5, MINUS_30) in target.registers(), timeout=20)
            # The window's own line waits while its switch holds the interface.
            assert reads(window, "Interface", BUSY)
            assert window.named("Switch to the chosen desk").enabled is False
            # The interface reports what was written until the read-back ended.
            while window.named("Desk operation").value.startswith("The service writes"):
                target.inject((VOLUME_5, -300))
                time.sleep(0.1)
            assert window.named("Desk operation").value == (
                "Applied 'a' and verified it at the device")
            assert (root / "active-profile").read_text() == "a\n"
            assert reads(window, "Desk name", "Profile a")
            # Without a running service, a reload has nothing to ask.
            window.click(window.named("Have the service read its desk again"))
            assert window.named("Desk operation").value.startswith(
                "Have oscmix.service read the profile a again?")
            window.click(window.named("Reload"))
            assert reads(window, "Desk operation",
                         "oscmix.service is not running: there was nothing to reload")
        # The operation wrote the profile's value, and the app nothing of its own but
        # its questions for the interface's state.
        assert [word for word in target.registers() if word not in REFRESH] == [
            (VOLUME_5, MINUS_30)]
    finally:
        target.close()

"""The app's window with an interface behind it, without a display.

The backend is a scripted peer on a socket of its own: it says what an
interface says and keeps what the app writes. The window, the session,
the line and the connection are the app's own, driven by pointer and key
events. The built backend stands behind the same window in backend_app.py.
"""

import contextlib
import json
import os
import signal
import time
import urllib.error

import pytest
from app_window import AVAILABLE, F5, REASON, live, started
from control_peer import DERIVED, DEVICE, GUI, METERS, OBSERVATION, ScriptedControl, wait_for
from support import fake_proc, osc_bundle, short_directory, write_config

from oscmix_desk.osc import decode_osc, encode_osc

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

MINUS = "\u2212"
RECORD_VIEW = "Record view: a REC key on every input and output"


def dump(*more):
    """What the interface says of itself when it is read: the four front
    inputs single, pairs everywhere else, and a few values; ``more`` adds to them."""
    said = [("/%s/%d/stereo" % (row, channel), "i", (int(row != "input" or channel > 4),))
            for row in ("input", "output", "playback") for channel in range(1, 21)]
    said += [("/input/1/gain", "f", (30.0,)), ("/output/1/volume", "f", (-12.0,)),
             ("/output/2/volume", "f", (-12.0,)), ("/mix/1/input/1", "fi", (-6.0, 0)),
             ("/controlroom/mainout", "is", (0, "1/2")), ("/clock/samplerate", "i", (48000,))]
    return osc_bundle([encode_osc(path, tags, *args) for path, tags, args in [*said, *more]])


class Desk:
    """The scripted backend of one test, and what it was asked to write."""

    def __init__(self, path, reports=None):
        self.path = path
        self.peer = ScriptedControl(path, reports=(dump(),) if reports is None else reports)

    def written(self):
        return [decode_osc(payload) for payload in list(self.peer.writes)]

    def say(self, path, tags, *args, origin=DEVICE):
        self.peer.sequence += 1
        self.peer.emit(OBSERVATION, code=origin, sequence=self.peer.sequence,
                       payload=osc_bundle([encode_osc(path, tags, *args)]))

    def close(self):
        self.peer.close()
        assert self.peer.error is None


@pytest.fixture
def desk():
    backend = Desk(short_directory() / "control")
    yield backend
    backend.close()


@pytest.fixture
def window(desk):
    with live(desk.path, os.getpid()) as shown:
        reads(shown, "Interface", "Fireface UCX II \u00b7 48 kHz")
        yield shown


@pytest.fixture
def wide(desk):
    # Tall enough for the tag that says which output is the main one.
    with live(desk.path, os.getpid(), 1920, 1080) as shown:
        reads(shown, "Interface", "Fireface UCX II \u00b7 48 kHz")
        yield shown


def leave(window):
    """Press the key that ends the app; it may be gone before it answers."""
    with contextlib.suppress(urllib.error.URLError, ConnectionError, OSError):
        window.key("q", control=True)
    return window.process.wait(timeout=10)


#: Seconds a part of the window is given to say a value: a bound for a
#: hang, not a measure of speed. A desk's first read takes 1.4 s on a fast
#: machine (the interface says how every channel is linked, then 0.3 s of
#: quiet), and on one of GitHub's shared runners it took more than 3 s.
SAYS = 10


def reads(window, name, value):
    """Wait until a part of the window says a value; what it says at last."""
    wait_for(lambda: window.named(name).value == value, timeout=SAYS)
    return window.named(name).value


def test_the_window_shows_the_interface_it_stands_before_and_writes_nothing(desk, wide):
    window = wide
    # The serial number in the interface's name is no part of the bar.
    assert window.named("Interface").value == "Fireface UCX II \u00b7 48 kHz"
    assert window.has("Kind of data") is False
    assert len(window.of_kind("Strip")) == 32
    assert window.named("Mic 1 gain").value == "30"
    assert window.named("Mic 1 send").value == MINUS + "6.0"
    assert window.named("Mic 2 send").value == MINUS + "\u221e"
    assert window.named("Analog 1/2 volume").value == MINUS + "12.0"
    assert window.named("Analog 1/2 role").value == "MAIN"
    assert window.named("Status message").value == "Ready"
    assert desk.peer.role == GUI
    time.sleep(0.3)
    assert desk.written() == []


def test_a_hand_on_a_control_reaches_the_interface(desk, window):
    # The output is a pair: its volume goes to both of its channels.
    window.scroll(window.named("Analog 1/2 volume"), up=True)
    assert window.named("Analog 1/2 volume").value == MINUS + "11.5"
    wait_for(lambda: len(desk.written()) == 2)
    window.click(window.named("Mic 2 mute"))
    wait_for(lambda: len(desk.written()) == 3)
    assert desk.written() == [("/output/1/volume", "f", (-11.5,)),
                              ("/output/2/volume", "f", (-11.5,)),
                              ("/input/2/mute", "i", (1,))]
    # Undo is a change like any other.
    window.key("z", control=True)
    wait_for(lambda: len(desk.written()) == 4)
    assert desk.written()[3] == ("/input/2/mute", "i", (0,))


def test_what_the_interface_says_moves_the_controls_and_is_not_written_back(desk, window):
    desk.say("/output/1/volume", "f", -30.0)
    assert reads(window, "Analog 1/2 volume", MINUS + "30.0")
    desk.say("/input/1/gain", "f", 45.5)
    assert reads(window, "Mic 1 gain", "46")
    desk.say("/mix/1/input/3", "fi", -9.0, 0, origin=DERIVED)
    assert reads(window, "Inst 3 send", MINUS + "9.0")
    time.sleep(0.3)
    assert desk.written() == []


def test_the_meters_show_what_the_interface_measures(desk, window):
    # A meter spans 60 dB: -6 dBFS stands at 0.9 of its height, -20 at
    # two thirds, -30 at half.
    def stands(read, place):
        wait_for(lambda: abs(float(read().value) - place) < 0.005)

    assert float(window.named("Mic 1 level").value) == 0.0
    desk.say("/input/1/level", "ffffi", -6.0, -12.0, 0.0, 0.0, 0, origin=METERS)
    stands(lambda: window.named("Mic 1 level"), 0.9)
    assert float(window.named("Mic 2 level").value) == 0.0
    # A pair shows the louder of its two channels. An interface names an
    # input and an output alike, so the meter is read inside its row.
    meter = window.in_row("Inputs", "Analog 5/6 level")
    desk.say("/input/5/level", "ffffi", -30.0, -40.0, 0.0, 0.0, 0, origin=METERS)
    stands(lambda: window.element(meter.handle), 0.5)
    desk.say("/input/6/level", "ffffi", -20.0, -30.0, 0.0, 0.0, 0, origin=METERS)
    stands(lambda: window.element(meter.handle), 0.667)
    assert float(window.in_row("Outputs", "Analog 5/6 level").value) == 0.0


def test_channels_the_interface_links_become_one_strip(desk, window):
    window.click(window.named("Mic 2 mute"))
    wait_for(lambda: len(desk.written()) == 1)
    desk.say("/input/1/stereo", "i", 1)
    desk.say("/input/2/stereo", "i", 1)
    assert reads(window, "Status message",
                 "The interface links its channels in another way: the desk was read anew")
    assert len(window.of_kind("Strip")) == 31
    assert window.named("Mic 1/2 gain").value == "30"
    assert window.has("Mic 2 gain") is False
    # The second microphone was muted: the pair is, and its first channel is told so.
    assert window.named("Mic 1/2 mute").checked is True
    wait_for(lambda: desk.written()[1:] == [("/input/1/mute", "i", (1,))])


def test_closing_the_window_takes_back_what_the_app_did_itself(desk, window):
    # A solo is the app's doing: the other channels fall silent in the mix.
    window.click(window.named("Mic 2 solo"))
    wait_for(lambda: len(desk.written()) == 1)
    assert desk.written() == [("/mix/1/input/1", "fi", (-65.0, 0))]
    assert leave(window) == 0
    assert desk.written()[1:] == [("/mix/1/input/1", "fi", (-6.0, 0))]


@pytest.mark.parametrize("request_to_end", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_process_asked_to_end_leaves_the_interface_the_same_way(desk, window, request_to_end):
    window.click(window.named("Mic 2 solo"))
    wait_for(lambda: len(desk.written()) == 1)
    window.process.send_signal(request_to_end)
    assert window.process.wait(timeout=10) == 0
    assert desk.written()[1:] == [("/mix/1/input/1", "fi", (-6.0, 0))]


def test_a_backend_that_goes_and_comes_back_is_said_and_the_desk_stays(desk, window):
    window.click(window.named("Mic 2 mute"))
    wait_for(lambda: len(desk.written()) == 1)
    desk.peer.close()
    # The loss is said, and after the next look what stands in the way now.
    assert reads(window, "Interface", "No interface: Connection refused")
    # A hand goes on meanwhile.
    window.scroll(window.named("Analog 1/2 volume"), up=True)
    desk.path.unlink()
    desk.peer = ScriptedControl(desk.path, reports=(dump(),))
    assert reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
    # The interface says its mute is off again; what the hand changed
    # while it was away goes out.
    assert reads(window, "Analog 1/2 volume", MINUS + "11.5")
    wait_for(lambda: desk.written() == [("/output/1/volume", "f", (-11.5,)),
                                        ("/output/2/volume", "f", (-11.5,))])
    assert window.named("Mic 2 mute").checked is True
    assert ("/input/2/mute", "i", (1,)) not in desk.written()


def lamp(window):
    """The colour in the middle of the lamp beside the interface's name,
    and the colour of its glow, one place to its left."""
    part = window.named("Interface")
    picture, row = window.picture(), int(part.y + part.height / 2)
    return picture.pixel(int(part.x) + 3, row), picture.pixel(int(part.x) - 1, row)


def test_a_pair_with_two_gains_names_the_second_and_a_turn_moves_both():
    # As a UCX II was read: two gains in one linked pair.
    backend = Desk(short_directory() / "control", reports=(dump(
        ("/input/5/gain", "f", (20.0,)), ("/input/6/gain", "f", (3.0,))),))
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            assert window.named("Analog 5/6 gain").value == "20"
            assert window.has("R 3 dB")
            window.scroll(window.named("Analog 5/6 gain"), up=True)
            wait_for(lambda: len(backend.written()) == 2)
            assert backend.written() == [("/input/5/gain", "f", (21.0,)),
                                         ("/input/6/gain", "f", (4.0,))]
            assert window.named("Analog 5/6 gain").value == "21"
            assert window.has("R 4 dB")
    finally:
        backend.close()


def test_the_device_window_follows_what_the_interface_says_of_itself():
    backend = Desk(short_directory() / "control", reports=(dump(
        ("/clock/source", "is", (2, "SPDIF")), ("/clock/wckout", "i", (1,)),
        ("/hardware/ccmix", "is", (0, "TotalMix App")), ("/hardware/dspvers", "i", (36,)),
        ("/hardware/dspload", "i", (27,))),))
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            window.click(window.named("Device window"))
            said = {name: window.named(name).value for name in (
                "Clock source", "Sample rate", "Class-compliant mix",
                "DSP version", "DSP load", "Word clock termination", "Lock keys")}
            assert window.named("Word clock out").checked is True
            # What the interface has not said is not taken for off.
            assert said == {
                "Clock source": "SPDIF", "Sample rate": "48 kHz",
                "Class-compliant mix": "TotalMix App", "DSP version": "36", "DSP load": "27 %",
                "Word clock termination": "Not reported", "Lock keys": "Not reported"}
            backend.say("/hardware/dspload", "i", 31)
            backend.say("/clock/source", "is", 0, "Internal")
            backend.say("/clock/samplerate", "i", 96000)
            assert reads(window, "DSP load", "31 %") == "31 %"
            assert reads(window, "Clock source", "Internal") == "Internal"
            assert reads(window, "Sample rate", "96 kHz") == "96 kHz"
            assert window.named("Interface").value == "Fireface UCX II \u00b7 96 kHz"
            time.sleep(0.3)
            assert backend.written() == []
    finally:
        backend.close()


def test_the_lamp_is_amber_while_the_interface_is_read_and_green_when_it_is_ready():
    # An interface that says nothing of itself is read for as long as the
    # app's patience lasts, and has its desk then.
    backend = Desk(short_directory() / "control", reports=())
    try:
        with live(backend.path, os.getpid()) as window:
            reads(window, "Interface", "Fireface UCX II: reading its state")
            # Nothing a hand sets now would last: the bar does not say Ready.
            assert window.named("Status message").value == ""
            colour, (red, green, blue) = lamp(window)
            assert colour == (242, 193, 78)
            assert red > blue
            assert green > blue
            wait_for(lambda: window.named("Interface").value == "Fireface UCX II", timeout=10)
            colour, (red, green, blue) = lamp(window)
            assert colour == (87, 201, 143)
            assert green > red
            assert green > blue
    finally:
        backend.close()


def test_started_plainly_without_a_backend_the_window_opens_and_says_why():
    directory = short_directory()
    conf = write_config(directory / "desk.conf", "[device]\nserial=12345678\n")
    environment = {"OSCMIX_CONFIG": str(conf),
                   "OSCMIX_PROC_ROOT": str(fake_proc(directory / "proc")),
                   "XDG_RUNTIME_DIR": str(directory)}
    with started(["-m", "oscmix_desk_app", "--size", "1440x900"], environment) as window:
        assert reads(window, "Interface", "No interface: Fireface UCX II not found "
                     "(connected, switched on, class-compliant mode?)")
        # The desk in the window is the one the app assumes, and it says so.
        assert window.named("Kind of data").value == "Not read yet"
        assert window.named("Status message").value == ""
        assert len(window.of_kind("Strip")) == 32
        assert window.named("Mic 1 gain").value == "0"
        # A hand may move what it likes: there is nobody to write to.
        assert window.named("Analog 1/2 volume").value == MINUS + "\u221e"
        window.scroll(window.named("Analog 1/2 volume"), up=True)
        assert window.named("Analog 1/2 volume").value == MINUS + "65.0"
        assert leave(window) == 0


def test_f5_reads_the_interface_again_and_the_window_shows_what_it_holds(desk, window):
    assert window.named("Analog 1/2 volume").value == MINUS + "12.0"
    # The interface holds another level by now and has not said so.
    desk.peer.reports = (dump(("/output/1/volume", "f", (-20.0,)),
                              ("/output/2/volume", "f", (-20.0,))),)
    window.key(F5)
    assert reads(window, "Analog 1/2 volume", MINUS + "20.0")
    assert window.named("Status message").value == "Reading the interface again"
    assert desk.peer.order.count("/refresh") == 2
    assert desk.written() == []


def test_what_a_hand_set_before_the_interface_was_read_is_replaced_and_the_bar_says_so():
    path = short_directory() / "control"
    with live(path, os.getpid()) as window:
        wait_for(lambda: window.named("Interface").value.startswith("No interface: "),
                 timeout=SAYS)
        assert window.named("Kind of data").value == "Not read yet"
        window.scroll(window.named("Analog 1/2 volume"), up=True)
        assert window.named("Analog 1/2 volume").value == MINUS + "65.0"
        # Now the backend comes, and with it the interface's own desk.
        backend = Desk(path)
        try:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            assert window.has("Kind of data") is False
            assert window.named("Analog 1/2 volume").value == MINUS + "12.0"
            assert window.named("Status message").value == (
                "The interface was read: its state took the place of what was set before")
            assert backend.written() == []
        finally:
            backend.close()


def test_an_app_that_ends_properly_with_a_solo_on_leaves_no_note():
    state = short_directory()
    note = state / "oscmix-desk" / "app" / "standins-Fireface-UCX-II-00000000.json"
    backend = Desk(short_directory() / "control")
    try:
        with live(backend.path, os.getpid(), environment={"XDG_STATE_HOME": str(state)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            window.click(window.named("Mic 2 solo"))
            wait_for(lambda: len(backend.written()) == 1)
            assert note.exists()
            assert leave(window) == 0
    finally:
        backend.close()
    assert backend.written()[1:] == [("/mix/1/input/1", "fi", (-6.0, 0))]
    assert note.exists() is False


def test_killed_with_a_solo_on_the_next_start_puts_the_kept_mix_back():
    state = short_directory()
    note = state / "oscmix-desk" / "app" / "standins-Fireface-UCX-II-00000000.json"
    first = Desk(short_directory() / "control")
    try:
        with live(first.path, os.getpid(), environment={"XDG_STATE_HOME": str(state)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            window.click(window.named("Mic 2 solo"))
            wait_for(lambda: first.written() == [("/mix/1/input/1", "fi", (-65.0, 0))])
            assert json.loads(note.read_text())["values"] == {
                "/mix/1/input/1": ["fi", [-6.0, 0], [-65.0, 0]]}
            window.process.send_signal(signal.SIGKILL)
            assert window.process.wait(timeout=10) == -signal.SIGKILL
    finally:
        first.close()
    # The interface holds the solo's silence, and nothing took it back.
    assert first.written() == [("/mix/1/input/1", "fi", (-65.0, 0))]
    assert note.exists()
    second = Desk(short_directory() / "control", reports=(
        dump(("/mix/1/input/1", "fi", (float("-inf"), 0))),))
    try:
        with live(second.path, os.getpid(), environment={"XDG_STATE_HOME": str(state)}) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            wait_for(lambda: second.written() == [("/mix/1/input/1", "fi", (-6.0, 0))])
            assert window.named("Status message").value == (
                "The app last ended while a solo or a control room key was on: "
                "the mix kept under it was put back")
            assert window.named("Mic 2 solo").checked is False
            # The value is back on the interface: the note has done its work.
            wait_for(lambda: not note.exists())
            assert leave(window) == 0
    finally:
        second.close()
    assert second.written() == [("/mix/1/input/1", "fi", (-6.0, 0))]


def test_what_the_preferences_were_set_to_is_there_at_the_next_start():
    config = short_directory()
    kept = config / "oscmix-desk" / "app" / "preferences.json"
    environment = {"XDG_CONFIG_HOME": str(config)}
    first = Desk(short_directory() / "control")
    try:
        with live(first.path, os.getpid(), environment=environment) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            assert window.named(RECORD_VIEW).checked is False
            window.click(window.named("Preferences window"))
            assert window.named("Peak hold 2 s").checked is True
            phones = window.inside(window.named("Preferences"), "Phones output")
            assert phones.value == "None"
            assert "hold_seconds" not in kept.read_text()
            window.click(window.named(RECORD_VIEW))
            window.click(window.named("Peak hold 10 s"))
            window.click(window.named("Show the RMS level with the peak"))
            window.click(phones)
            window.click(window.named("Phones output Phones 7/8 (7/8)"))
            assert window.element(phones.handle).value == "Phones 7/8 (7/8)"
            assert leave(window) == 0
    finally:
        first.close()
    assert json.loads(kept.read_text()) == {
        "version": 1, "view": {"show_rms": False, "two_rows": False, "record_view": True,
                               "check_for_updates": True, "hold_seconds": 10.0},
        "interfaces": {"Fireface UCX II (00000000)": {
            "phones": 7, "speakerbout": None, "extsource": None, "talksource": None,
            "extgain": 0.0, "talkdim": 0.0, "desk": {"playback": "keep"}}}}
    second = Desk(short_directory() / "control")
    try:
        with live(second.path, os.getpid(), environment=environment) as window:
            reads(window, "Interface", "Fireface UCX II \u00b7 48 kHz")
            assert window.named(RECORD_VIEW).checked is True
            assert window.has("Mic 1 record")
            window.click(window.named("Preferences window"))
            assert window.named("Peak hold 10 s").checked is True
            assert window.named("Show the RMS level with the peak").checked is False
            phones = window.inside(window.named("Preferences"), "Phones output")
            assert phones.value == "Phones 7/8 (7/8)"
            assert leave(window) == 0
    finally:
        second.close()
    assert first.written() == second.written() == []


def test_the_stereo_key_writes_the_link_and_the_desk_follows_what_the_interface_says(
        desk, window):
    window.click(window.in_row("Inputs", "Analog 5/6 settings panel"))
    # What the interface says once it has the link: two channels, each with its send.
    desk.peer.reports = (dump(
        ("/input/5/stereo", "i", (0,)), ("/input/6/stereo", "i", (0,)),
        ("/mix/1/input/5", "fi", (-20.0, -100)), ("/mix/1/input/6", "fi", (-20.0, 100))),)
    window.click(window.named("Analog 5/6 stereo link"))
    assert reads(window, "Status message", "Analog 5/6 is two channels now")
    # The link went out, then the interface was asked for its state; nothing else.
    assert desk.written() == [("/input/5/stereo", "i", (0,))]
    assert desk.peer.order == ["/refresh", "/input/5/stereo", "/refresh"]
    assert window.has("Analog 5/6 send") is False
    assert (window.named("Analog 5 send").value, window.named("Analog 5 pan").value) == (
        MINUS + "20.0", "L100")
    assert (window.named("Analog 6 send").value, window.named("Analog 6 pan").value) == (
        MINUS + "20.0", "R100")
    assert window.named("Analog 5 stereo link").checked is False


def test_a_link_the_interface_does_not_take_is_said_and_the_desk_stays(desk, window):
    window.click(window.named("Inst 3 settings panel"))
    window.click(window.named("Inst 3 stereo link"))
    assert reads(window, "Status message", "The interface did not take the link")
    assert desk.written() == [("/input/3/stereo", "i", (1,))]
    assert (window.has("Inst 3 send"), window.has("Inst 4 send")) == (True, True)
    assert window.named("Inst 3 stereo link").checked is False


def test_a_side_of_a_pairs_phase_is_written_for_its_channel_alone(desk, window):
    window.click(window.in_row("Inputs", "Analog 5/6 settings panel"))
    window.click(window.named("Analog 5/6 settings phase right"))
    wait_for(lambda: desk.written() == [("/input/6/phase", "i", (1,))])
    # The pair's key at the strip turns off whichever side is on.
    window.click(window.in_row("Inputs", "Analog 5/6 phase"))
    wait_for(lambda: desk.written()[1:] == [("/input/6/phase", "i", (0,))])
    window.click(window.named("Analog 5/6 settings phase left"))
    wait_for(lambda: desk.written()[2:] == [("/input/5/phase", "i", (1,))])


def test_direct_monitor_only_writes_a_centered_headphone_send(desk, window):
    for count, db in enumerate((-12., -65.), 1):
        window.click(window.named("Mic 1 select"), right=True)
        key = window.named("Channel menu: Monitor on Phones 7/8")
        assert key.checked == (count == 2)
        window.click(key)
        wait_for(lambda count=count: len(desk.written()) == count)
        assert desk.written()[-1] == ("/mix/7/input/1", "fi", (db, 0))
    assert window.named("Mix for").value == "Phones 7/8"

"""Qualification of the OSC remote control against the actual patched C backend, using
simulated MIDI only.

Run after building the versioned backend patches:
  OSCMIX_CONTROL_BINARY=/absolute/path/oscmix python -m pytest tests/backend_remote.py
Missing binaries fail qualification; these tests never open a hardware device, and the
packets stay on this machine.
"""

import os
import select
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from control_peer import (
    BEGIN,
    DESK,
    DEVICE,
    END,
    OK,
    SimulatedMidi,
    listening,
    sysex,
    wait_for,
)
from support import free_udp_port
from test_session_integration import SESSION_BIN, make_env, terminate, wait_for_line

from oscmix_desk import remote as remote_module
from oscmix_desk.guiclient import GuiControl
from oscmix_desk.journal import read_journal
from oscmix_desk.model import Remote
from oscmix_desk.osc import decode_osc, encode_osc, iter_osc_messages
from oscmix_desk.remotecommands import joined

#: Registers: the first output's volume in tenths of a dB, the first input's mute and 48V.
VOLUME, MUTE, PHANTOM = 0x500, 0x0, 0x9
#: The word that asks the interface for all it holds.
REFRESH = 0x3e04
#: The first of a channel's six name registers; the next channel's begin eight later.
NAMES = 0x3200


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


class Tablet:
    """A control surface: sends from any port, hears at the one the desk names."""

    def __init__(self):
        self.port = free_udp_port()
        self.ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.ear.bind(('127.0.0.1', self.port))
        self.ear.settimeout(0.05)
        self.mouth = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.heard = []
        self.longest = 0

    def send(self, server, path, tags='', *args):
        self.mouth.sendto(encode_osc(path, tags, *args), ('127.0.0.1', server))

    def listen(self, seconds=0.3):
        """Everything heard until nothing came for a while."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                packet = self.ear.recv(65535)
            except TimeoutError:
                continue
            self.longest = max(self.longest, len(packet))
            assert packet.startswith(b'#bundle\0')
            self.heard += [decode_osc(raw) for raw in iter_osc_messages(packet)]
            end = time.monotonic() + seconds
        return self.heard

    def close(self):
        self.ear.close()
        self.mouth.close()


@pytest.fixture
def tablet():
    client = Tablet()
    yield client
    client.close()


@pytest.fixture
def remote(midi, tablet, monkeypatch):
    """Start the remote control for the tablet; every one started ends with the test."""
    monkeypatch.setattr(remote_module, 'RETRY', 0.1)
    over = threading.Event()
    started = []

    def connect(sources, _stop):
        return GuiControl(midi.path, midi.child.pid, expected_uid=os.getuid(), sources=sources)

    def start(**settings):
        port = free_udp_port()
        control = remote_module.RemoteControl(connect, 'Fireface UCX II', over.is_set,
                                              lambda: None)
        control.follow(Remote(('127.0.0.1', port), (('127.0.0.1', tablet.port),), **settings))
        started.append(control)
        # Its first read is over once the backend has said its own view of the playback links.
        wait_for(lambda: ('/playback/20/stereo', 'i', (1,)) in tablet.listen(0.1))
        return port

    yield start
    over.set()
    for control in started:
        control.follow(None)


def words(midi, register):
    return [value for address, value in midi.registers() if address == register]


@pytest.mark.parametrize('silent', [False, True])
def test_a_send_that_comes_without_a_pan_keeps_the_one_the_notes_say(midi, tablet, remote, silent):
    """What the backend makes of a level alone is what `joined` writes into the notes."""
    port, send = remote(), '/mix/3/playback/5'

    def sent(tags, *args):
        before = len(midi.registers())
        tablet.send(port, send, tags, *args)
        wait_for(lambda: len(midi.registers()) > before)
        tablet.listen(0.1)
        return midi.registers()[before:]

    earlier = 'fi', (-65.0 if silent else -12.0, -30), ''
    later = joined(send, earlier, ('f', (-6.0,), ''))
    assert later[1] == (-6.0, 0 if silent else -30)
    sent(*earlier[:1], *earlier[1])
    alone = sent('f', -6.0)
    sent(*earlier[:1], *earlier[1])
    assert sent(later[0], *later[1]) == alone


def test_a_clients_values_reach_the_interface_and_nothing_else_does(midi, tablet, remote):
    port = remote()
    before = len(midi.registers())
    tablet.send(port, '/output/1/volume', 'f', 127.0)  # above the fader's end: refused
    tablet.send(port, '/output/1/volume', 'f', -12.5)
    tablet.send(port, '/input/1/mute', 'f', 1.0)  # a key's float: the register takes an int
    tablet.send(port, '/input/1/48v', 'i', 1)
    tablet.send(port, '/hardware/ccmix', 'i', 1)
    tablet.send(port, '/output/2/volume', 'f', -20.0)
    wait_for(lambda: words(midi, VOLUME + 0x40))
    assert midi.registers()[before:] == [
        (VOLUME, -125 & 0xffff), (MUTE, 1), (VOLUME + 0x40, -200 & 0xffff)]


def test_phantom_power_is_switched_where_the_desk_allows_it(midi, tablet, remote):
    port = remote(phantom=True)
    tablet.send(port, '/input/1/48v', 'i', 1)
    wait_for(lambda: words(midi, PHANTOM))
    assert words(midi, PHANTOM) == [1]


def test_a_client_is_told_what_the_interface_reports(midi, tablet, remote):
    remote()
    midi.inject((VOLUME, -200 & 0xffff), (0x3001, 5))
    heard = tablet.listen()
    assert ('/output/1/volume', 'f', (-20.0,)) in heard
    assert ('/reverb/type', 'is', (5, 'Attack')) in heard
    assert tablet.longest <= 1500 - 28  # one Ethernet frame less the IP and UDP headers


def test_a_value_waits_for_a_desk_operation_and_goes_out_after_it(midi, tablet, remote):
    port = remote()
    desk = midi.connect(DESK, DEVICE)
    try:
        assert desk.request(BEGIN)[2] == OK
        for level in (-40.0, -30.0):
            tablet.send(port, '/output/1/volume', 'f', level)
        time.sleep(0.5)
        assert words(midi, VOLUME) == []
        assert desk.request(END, token=desk.token)[2] == OK
        wait_for(lambda: words(midi, VOLUME))
        time.sleep(0.2)
        assert words(midi, VOLUME) == [-300 & 0xffff]  # the last word alone
    finally:
        desk.close()


def test_a_client_asks_for_a_read_of_the_interface(midi, tablet, remote):
    port = remote()
    asked = len(words(midi, REFRESH))
    assert asked == 1
    time.sleep(10.5)  # the backend asks the interface at most every ten seconds
    tablet.send(port, '/refresh')
    wait_for(lambda: len(words(midi, REFRESH)) == 2)


#: In the place of alsaseqio: the real backend with its MIDI on two named pipes, and beside it
#: the /proc entries a session finds a backend by, written once it listens.
BRIDGE = """\
#!%s
import os, sys, time
from pathlib import Path
root, endpoint = Path(os.environ['STUB_DIR']), Path(sys.argv[5])
session, backend = os.getppid(), os.getpid()
if os.fork() == 0:
    sys.path[:0] = [os.environ['STUB_TESTS_DIR'], os.environ['STUB_SOURCE_DIR']]
    from control_peer import listening
    from support import control_owner
    while not listening(endpoint) and os.getppid() == backend:
        time.sleep(0.02)
    control_owner(Path(os.environ['OSCMIX_PROC_ROOT']), endpoint, backend, 42, parent=session)
    os._exit(0)
for name, fd in (('to-backend', 6), ('from-backend', 7)):
    os.dup2(os.open(root / name, os.O_RDWR), fd)
os.execv(os.environ['BRIDGED'], [os.environ['BRIDGED'], '-l', '-p',
                                 'Fireface UCX II (00000000)', '-c', str(endpoint)])
"""


class Interface:
    """The far end of the two pipes: keeps every register word, says its volume when asked."""

    def __init__(self, root):
        for name in ('to-backend', 'from-backend'):
            os.mkfifo(root / name)
        self.ear = os.open(root / 'from-backend', os.O_RDWR)
        self.mouth = os.open(root / 'to-backend', os.O_RDWR)
        self.words = []
        self.over = threading.Event()
        self.thread = threading.Thread(target=self.live, daemon=True)
        self.thread.start()

    def live(self):
        data = b''
        while not self.over.is_set():
            if select.select([self.ear], [], [], 0.05)[0]:
                *packets, data = (data + os.read(self.ear, 65536)).split(b'\xf7')
                for packet in packets:
                    self.take(packet.partition(b'\xf0\x00\x20\x0d\x10\x00')[2])

    def take(self, body):
        for start in range(0, len(body) - 4, 5):
            word = sum(value << 7 * at for at, value in enumerate(body[start:start + 5]))
            self.words.append((word >> 16 & 0x7fff, word & 0xffff))
            if self.words[-1][0] == REFRESH:
                os.write(self.mouth, sysex([(VOLUME + 0x80, -300 & 0xffff)]))

    def close(self):
        self.over.set()
        self.thread.join(timeout=2)
        os.close(self.ear)
        os.close(self.mouth)


def test_a_whole_session_opens_the_port_and_a_reload_closes_it(binary, tablet, tmp_path):
    """The command a unit runs, the real backend, one packet, and SIGHUP with the line on."""
    env, root, _backend = make_env(tmp_path, with_client=True, with_usb=True)
    (root / 'alsaseqio').write_text(BRIDGE % sys.executable)
    env['BRIDGED'] = str(binary)
    interface = Interface(root)
    server = ('127.0.0.1', free_udp_port())
    config, log = tmp_path / 'routing.conf', tmp_path / 'session.log'
    desk = '[pin]\noutput.volume = pin\n[output:3]\nvolume = -30.0\n'
    config.write_text(desk + '[remote]\nenabled = true\nlisten = %s:%d\nclients = 127.0.0.1:%d\n'
                      % (*server, tablet.port))
    with log.open('wb') as out:
        session = subprocess.Popen([sys.executable, str(SESSION_BIN), '--config', str(config)],
                                   env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        assert wait_for_line(log, 'remote: taking OSC at %s:%d' % server), log.read_text()
        tablet.send(server[1], '/output/1/volume', 'f', -12.5)
        wait_for(lambda: (VOLUME, -125 & 0xffff) in interface.words, timeout=20)
        tablet.send(server[1], '/input/3/name', 's', 'Bass')
        wait_for(lambda: (NAMES + 16, int.from_bytes(b'Ba', 'little')) in interface.words,
                 timeout=20)
        config.write_text(desk)
        before = len(interface.words)
        session.send_signal(signal.SIGHUP)
        assert wait_for_line(log, 'remote: OSC remote control ended'), log.read_text()
        # The reload sets the pinned volume again: the line left the backend free for it.
        wait_for(lambda: (VOLUME + 0x80, -300 & 0xffff) in interface.words[before:], timeout=20)
        # The interface never says a name: the session noted it for the app and a capture.
        [journal] = Path(env['OSCMIX_LOCK_DIR']).glob('*.remote.*.json')
        assert read_journal(journal)['/input/3/name'][:2] == ('s', ('Bass',))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
            free.bind(server)
        # Not while the reload still writes its log: the stop is not what is tried here.
        wait_for(lambda: log.read_text().count('INFO: channel state:') == 2)
        time.sleep(0.5)
        session.send_signal(signal.SIGTERM)
        assert session.wait(timeout=10) == 0
    finally:
        terminate(session)
        interface.close()
    assert 'Traceback' not in log.read_text(), log.read_text()

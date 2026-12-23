"""The OSC remote control between real UDP sockets on this machine and a scripted backend.

Whatever the network or the backend does, a value goes out once, as the client said it last,
and nothing of it ends the thread. The built backend is qualified in backend_remote.py.
"""

import contextlib
import logging
import os
import socket
import struct
import time

import pytest
from control_peer import (
    BUSY,
    DERIVED,
    DEVICE,
    EVENT,
    GUI,
    HELLO,
    INVALID,
    METERS,
    OBSERVATION,
    OK,
    REFRESH,
    WRITE,
    ScriptedControl,
    wait_for,
)
from support import free_udp_port, signed

from oscmix_desk import remote as remote_module
from oscmix_desk.errors import BackendControlError
from oscmix_desk.guiclient import GuiControl
from oscmix_desk.model import Config, Remote
from oscmix_desk.osc import decode_osc, encode_osc, iter_osc_messages
from oscmix_desk.remote import RemoteControl, packets

HOME = "127.0.0.1"
LEVEL = encode_osc("/input/1/level", "ffffi", -12.0, -18.0, -12.0, -18.0, 0)
DYNAMICS = encode_osc("/input/1/dynamics/meter", "i", 3)
VOLUME = encode_osc("/output/1/volume", "f", -20.0)


class Client:
    """A control surface at an address of its own of this machine."""

    def __init__(self, host=HOME):
        self.address = (host, free_udp_port())
        self.ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.ear.bind(self.address)
        self.ear.settimeout(3)
        self.mouth = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.mouth.bind((host, 0))

    def send(self, server, path, tags="", *args):
        self.mouth.sendto(encode_osc(path, tags, *args), server)

    def hear(self):
        """The messages of the next packet."""
        return [decode_osc(raw) for raw in iter_osc_messages(self.ear.recv(65535))]

    def silent(self, seconds=0.15):
        self.ear.settimeout(seconds)
        try:
            return not self.ear.recv(65535)
        except TimeoutError:
            return True
        finally:
            self.ear.settimeout(3)

    def close(self):
        self.ear.close()
        self.mouth.close()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A backend, clients and remote controls that all end with the test."""
    monkeypatch.setattr(remote_module, "RETRY", 0.02)
    monkeypatch.setattr(remote_module, "SLICE", 0.02)

    class World:
        def __init__(self):
            self.over = False
            self.connections = []
            self.desk = None
            self.closing = []
            self.failures = []

        def backend(self, **options):
            self.peer = ScriptedControl(tmp_path / ("b%d.sock" % len(self.closing)), **options)
            self.closing.append(self.peer)
            return self.peer

        def client(self, host=HOME):
            client = Client(host)
            self.closing.append(client)
            return client

        def connect(self, sources, should_stop):
            self.connections.append((sources, should_stop))
            if self.failures:
                raise self.failures.pop(0)
            return GuiControl(self.peer.path, os.getpid(), expected_uid=os.getuid(),
                              sources=sources, should_stop=should_stop)

        def start(self, *clients, listen=None, device="Fireface UCX II", **settings):
            listen = listen or (HOME, free_udp_port())
            self.control = RemoteControl(self.connect, device, lambda: self.over,
                                         lambda: self.desk)
            self.settings = Remote(listen, tuple(client.address for client in clients), **settings)
            self.control.follow(self.settings)
            return listen

        def written(self):
            return [decode_osc(message) for message in self.peer.writes]

    found = World()
    yield found
    found.over = True
    if hasattr(found, "control"):
        found.control.follow(None)
    for thing in reversed(found.closing):
        thing.close()


def lines(caplog):
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]


def test_it_joins_as_a_window_does_reads_once_and_passes_a_value_on(world):
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests == [HELLO, REFRESH])
    assert backend.role == GUI
    assert backend.wire[0][4] == struct.pack(">I", DEVICE | DERIVED | METERS)
    tablet.send(server, "/output/1/mute", "f", 1.0)
    wait_for(lambda: backend.writes)
    time.sleep(0.1)  # nothing is asked twice while nothing happens
    assert world.written() == [("/output/1/mute", "i", (1,))]
    assert backend.requests == [HELLO, REFRESH, WRITE]


def test_every_client_hears_every_report_and_the_meters(world):
    world.backend(derived=(encode_osc("/playback/1/stereo", "i", 1),), reports=(VOLUME, LEVEL))
    one, two = world.client(), world.client()
    world.start(one, two)
    for client in (one, two):
        heard = client.hear() + client.hear() + client.hear()
        assert [path for path, _tags, _args in heard] == [
            "/playback/1/stereo", "/output/1/volume", "/input/1/level"]
        assert heard[1] == ("/output/1/volume", "f", (-20.0,))


def test_without_meters_neither_kind_is_sent(world):
    both = (b"#bundle\0" + struct.pack(">Q", 1)
            + b"".join(struct.pack(">i", len(one)) + one for one in (DYNAMICS, VOLUME)))
    backend = world.backend(reports=(DYNAMICS, both))
    tablet = world.client()
    world.start(tablet, meters=False)
    assert tablet.hear() == [("/output/1/volume", "f", (-20.0,))]
    assert tablet.silent()
    assert backend.wire[0][4] == struct.pack(">I", DEVICE | DERIVED)


def test_a_faders_way_leaves_its_last_place_alone(world):
    """While an operation has the interface nothing goes out; after it, the newest does."""
    backend = world.backend(after_hello=((EVENT, BUSY, 1, b""),))
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests)
    for level in (-30.0, -20.0, -10.0):
        tablet.send(server, "/output/1/volume", "f", level)
    tablet.send(server, "/output/2/volume", "f", -5.0)
    tablet.send(server, "/output/1/volume", "f", -9.0)
    time.sleep(0.2)
    assert backend.requests == [HELLO]
    backend.emit(EVENT, code=OK, sequence=2)
    wait_for(lambda: len(backend.writes) == 2)
    time.sleep(0.05)
    assert world.written() == [("/output/1/volume", "f", (-9.0,)),
                               ("/output/2/volume", "f", (-5.0,))]
    assert backend.requests == [HELLO, REFRESH, WRITE, WRITE]


def test_a_value_the_backend_was_too_busy_for_goes_out_later(world):
    backend = world.backend(refuse_write=BUSY)
    tablet = world.client()
    server = world.start(tablet)
    tablet.send(server, "/output/1/volume", "f", -9.0)
    wait_for(lambda: backend.requests.count(WRITE) >= 1)
    assert backend.writes == []
    backend.refuse_write = 0
    backend.emit(EVENT, code=OK, sequence=2)
    wait_for(lambda: backend.writes)
    assert world.written() == [("/output/1/volume", "f", (-9.0,))]


def test_the_recorders_keys_are_not_made_up_for_after_an_operation(world, caplog):
    backend = world.backend(after_hello=((EVENT, BUSY, 1, b""),))
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests)
    tablet.send(server, "/durec/record")
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: any("/durec/record" in line for line in lines(caplog)))
    backend.emit(EVENT, code=OK, sequence=2)
    wait_for(lambda: backend.writes)
    tablet.send(server, "/durec/stop")
    wait_for(lambda: len(backend.writes) == 2)
    assert world.written() == [("/output/1/mute", "i", (1,)), ("/durec/stop", "", ())]


def test_a_client_asks_for_a_read_and_the_backend_runs_it(world):
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests == [HELLO, REFRESH])
    tablet.send(server, "/refresh")
    wait_for(lambda: backend.requests == [HELLO, REFRESH, REFRESH])
    assert backend.writes == []


def test_a_value_is_news_to_the_other_clients_and_not_to_the_one_who_sent_it(world):
    world.backend()
    left, right = world.client("127.0.0.2"), world.client("127.0.0.3")
    server = world.start(left, right)
    left.send(server, "/output/1/volume", "f", -9.0)
    assert right.hear() == [("/output/1/volume", "f", (-9.0,))]
    assert left.silent()


def test_two_programs_of_one_machine_both_hear_what_either_sets(world):
    world.backend()
    one, two, far = world.client(), world.client(), world.client("127.0.0.2")
    server = world.start(one, two, far)
    one.send(server, "/output/1/volume", "f", -9.0)
    for client in (one, two, far):
        assert client.hear() == [("/output/1/volume", "f", (-9.0,))]


def test_a_stranger_moves_nothing_and_is_named_once(world, caplog):
    backend = world.backend()
    tablet, stranger = world.client(), world.client("127.0.0.9")
    server = world.start(tablet)
    for _ in range(3):
        stranger.send(server, "/output/1/volume", "f", 6.0)
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: backend.writes)
    assert world.written() == [("/output/1/mute", "i", (1,))]
    assert len([line for line in lines(caplog) if "127.0.0.9" in line]) == 1


def test_a_refusal_and_a_broken_packet_are_said_once_and_hold_nothing_up(world, caplog):
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    for level in (70.0, 80.0, 90.0):
        tablet.send(server, "/output/1/volume", "f", level)
        tablet.mouth.sendto(b"nonsense", server)
        tablet.mouth.sendto(b"", server)
    tablet.send(server, "/output/2/volume", "f", 70.0)
    tablet.send(server, "/output/1/volume", "f", -9.0)
    wait_for(lambda: backend.writes)
    assert world.written() == [("/output/1/volume", "f", (-9.0,))]
    said = lines(caplog)
    assert len([line for line in said if "'/output/1/volume' from 127.0.0.1" in line]) == 1
    assert len([line for line in said if "'/output/2/volume' from 127.0.0.1" in line]) == 1
    assert len([line for line in said if "no OSC" in line]) == 1


def test_the_log_takes_a_bounded_part_of_what_a_client_sends(world, caplog, monkeypatch):
    monkeypatch.setattr(remote_module, "SAID_MAX", 5)
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    for number in range(20):
        tablet.send(server, "/nowhere/%d/%s" % (number, "\n" * 5000), "i", 1)
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: backend.writes)
    said = lines(caplog)
    assert len(said) == 5
    assert all(len(line) < 400 and "\n" not in line for line in said)


def test_a_message_the_backend_calls_invalid_is_given_up(world, caplog):
    backend = world.backend(refuse_write=INVALID)
    tablet = world.client()
    server = world.start(tablet)
    tablet.send(server, "/output/1/volume", "f", -9.0)
    wait_for(lambda: any("/output/1/volume" in line for line in lines(caplog)))
    time.sleep(0.05)
    assert backend.requests.count(WRITE) == 1


def test_a_lost_backend_is_joined_again_without_what_waited(world, caplog):
    backend = world.backend(after_hello=((EVENT, BUSY, 1, b""),))
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests == [HELLO])
    tablet.send(server, "/output/1/volume", "f", -9.0)
    time.sleep(0.1)
    backend.after_hello = ()
    backend.peer.shutdown(socket.SHUT_RDWR)
    wait_for(lambda: backend.requests[-2:] == [HELLO, REFRESH])
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: backend.writes)
    assert world.written() == [("/output/1/mute", "i", (1,))]
    assert any("ended" in line for line in lines(caplog))


def test_an_unreachable_backend_is_tried_again_and_said_once(world, caplog):
    backend = world.backend()
    tablet = world.client()
    world.failures = [OSError(111, "not there"), BackendControlError("not yet"),
                      OSError(111, "not there")]
    server = world.start(tablet)
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: backend.writes)
    assert len(world.connections) == 4
    assert len([line for line in lines(caplog) if "not there" in line or "not yet" in line]) == 1


def test_a_port_in_use_is_taken_once_it_is_free(world, caplog):
    backend = world.backend()
    tablet = world.client()
    holder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    holder.bind((HOME, 0))
    world.start(tablet, listen=holder.getsockname())
    wait_for(lambda: lines(caplog))
    time.sleep(0.1)
    assert len(lines(caplog)) == 1
    assert "%s:%d" % holder.getsockname() in lines(caplog)[0]
    assert backend.requests == []
    server = holder.getsockname()
    holder.close()
    wait_for(lambda: backend.requests == [HELLO, REFRESH])
    tablet.send(server, "/output/1/mute", "i", 1)
    wait_for(lambda: backend.writes)


def test_a_client_out_of_reach_costs_the_others_nothing(world, caplog, monkeypatch):
    world.backend(reports=(VOLUME, VOLUME))
    tablet = world.client()
    far = type("Far", (), {"address": ("127.0.0.77", 1)})()
    listen = remote_module.Line._listen

    class Port:
        """A port whose way to one client is down."""

        def __init__(self, real):
            self.real = real

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            self.real.close()

        def fileno(self):
            return self.real.fileno()

        def recvfrom(self, size):
            return self.real.recvfrom(size)

        def sendto(self, packet, client):
            if client == far.address:
                raise OSError(101, "Network is unreachable")
            return self.real.sendto(packet, client)

    monkeypatch.setattr(remote_module.Line, "_listen", lambda self: Port(listen(self)))
    world.start(far, tablet)
    assert tablet.hear() == tablet.hear() == [("/output/1/volume", "f", (-20.0,))]
    assert len([line for line in lines(caplog) if "127.0.0.77:1" in line]) == 1


def test_an_interface_that_never_pauses_keeps_no_hand_waiting(world):
    """A UCX II with sound on it reports some three hundred times a second."""
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests == [HELLO, REFRESH])
    end = time.monotonic() + 3
    sent = None
    number = 0
    while time.monotonic() < end and not backend.writes:
        number += 1
        backend.emit(OBSERVATION, code=METERS, sequence=number, payload=LEVEL)
        if number == 100:
            tablet.send(server, "/output/1/volume", "f", -9.0)
            sent = time.monotonic()
        with contextlib.suppress(TimeoutError):
            tablet.ear.settimeout(0.001)
            tablet.ear.recv(65535)
    assert world.written() == [("/output/1/volume", "f", (-9.0,))]
    assert time.monotonic() - sent < 1.0


def test_an_interface_nobody_modelled_keeps_the_port_closed(world, caplog):
    tablet = world.client()
    server = world.start(tablet, device="Fireface 9000")
    wait_for(lambda: any("no register model" in line for line in lines(caplog)))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
        free.bind(server)
    assert world.connections == []


def running(world):
    """Whether something listens where the settings say."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.bind(world.settings.listen)
        except OSError:
            return True
    return False


def test_a_reload_opens_moves_and_closes_the_port(world):
    backend = world.backend()
    tablet = world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests == [HELLO, REFRESH])

    world.desk = Config(remote=world.settings)  # as it was: the line is left alone
    world.control.reread()
    world.desk = None  # a file that does not load changes nothing
    world.control.reread()
    time.sleep(0.05)
    assert backend.requests == [HELLO, REFRESH]
    assert running(world)

    world.desk = Config(remote=world.settings._replace(phantom=True))
    world.control.reread()
    wait_for(lambda: backend.requests == [HELLO, REFRESH] * 2)
    tablet.send(server, "/input/1/48v", "i", 1)
    wait_for(lambda: backend.writes)
    assert world.written() == [("/input/1/48v", "i", (1,))]

    world.desk = Config()
    world.control.reread()
    assert not running(world)


def test_it_ends_with_the_session(world):
    backend = world.backend()
    world.start(world.client())
    wait_for(lambda: backend.requests == [HELLO, REFRESH])
    assert running(world)
    assert world.connections[0][1]() is False
    world.over = True
    assert world.connections[0][1]() is True
    wait_for(lambda: not running(world))


def test_the_line_to_the_backend_is_a_windows_to_the_child_the_session_started(monkeypatch):
    calls = []

    def connect(config, config_path=None, *, sources, should_stop=None, expected_pid=None):
        calls.append((config, config_path, sources, should_stop, expected_pid))

    monkeypatch.setattr(remote_module, "connect_gui", connect)
    desk, stop = Config(), signed(lambda: None, False)
    remote_module.gui_line(desk, None, 4242)(3, stop)
    assert calls == [(desk, None, 3, stop, 4242)]


def test_a_report_longer_than_a_packet_is_split_between_its_messages():
    small = [encode_osc("/output/%d/volume" % number, "f", -20.0) for number in range(1, 21)] * 8
    told = list(packets(small))
    assert len(told) > 1
    assert all(len(packet) <= 1400 for packet in told)
    assert len(told[0]) > 1300  # each is filled before the next is begun
    assert [raw for packet in told for raw in iter_osc_messages(packet)] == small
    assert all(packet[:16] == b"#bundle\0" + b"\0" * 7 + b"\1" for packet in told)


def test_a_message_too_long_for_a_packet_goes_alone():
    long = encode_osc("/input/1/name", "s", "x" * 2000)
    assert [list(iter_osc_messages(packet)) for packet in packets([VOLUME, long, VOLUME])] == [
        [VOLUME], [long], [VOLUME]]
    assert list(packets([])) == []

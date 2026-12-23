"""A mixer window's connection: it writes without the lease, takes a busy
interface as a refusal and not as a failure, and asks for a refresh the
backend may run later. The peer is scripted; the built backend is
qualified with the same client in backend_gui.py.
"""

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
)

from oscmix_desk import backend, guiclient
from oscmix_desk.diagnostics import BackendStatus
from oscmix_desk.discovery import Device
from oscmix_desk.errors import BackendControlError
from oscmix_desk.guiclient import GuiControl
from oscmix_desk.model import Config
from oscmix_desk.osc import encode_osc
from oscmix_desk.protocol import Source

VOLUME = ('/output/1/volume', 'f', (-20.0,))


@pytest.fixture
def peer(tmp_path):
    active = []

    def start(**options):
        server = ScriptedControl(tmp_path / ('c%d.sock' % len(active)), **options)
        active.append(server)
        return server

    yield start
    for server in active:
        server.close()


@pytest.fixture
def connect(peer):
    clients = []

    def start(**options):
        server = peer(**options)
        clients.append(GuiControl(server.path, os.getpid(), expected_uid=os.getuid(),
                                  sources=Source.DEVICE | Source.DERIVED | Source.METERS))
        return server, clients[-1]

    yield start
    for client in clients:
        client.close()


def tokens(server, kind):
    return [token for sent, _request, _code, token, _payload in server.wire if sent == kind]


def test_a_window_says_that_it_is_one_and_takes_no_lease(connect):
    server, client = connect()
    assert server.role == GUI
    assert server.wire[0][4] == struct.pack('>I', DEVICE | DERIVED | METERS)
    assert client.write(*VOLUME) is True
    assert server.writes == [encode_osc('/output/1/volume', 'f', -20.0)]
    assert server.requests == [HELLO, WRITE]
    with pytest.raises(OSError, match='cannot take the backend operation lease'):
        client.begin()


def test_a_write_carries_the_generation_the_backend_said_last(connect):
    server, client = connect(after_hello=((EVENT, OK, 1, b''),))
    assert client.write(*VOLUME) is True
    # A desk took the interface and left it: the generation moved on twice.
    server.emit(EVENT, code=BUSY, sequence=2)
    server.emit(EVENT, code=OK, sequence=3)
    client.wait(0.05)
    assert client.lease_held is False
    assert client.write('/output/1/pan', 'i', (-30,)) is True
    assert tokens(server, WRITE) == [1, 3]


def test_a_busy_interface_refuses_a_write_and_keeps_the_connection(connect):
    server, client = connect(refuse_write=BUSY)
    written = []
    client.on_written = lambda *message: written.append(message)
    assert client.write(*VOLUME) is False
    assert (server.writes, written) == ([], [])
    server.refuse_write = 0
    assert client.write(*VOLUME) is True
    assert server.writes == [encode_osc('/output/1/volume', 'f', -20.0)]
    assert written == [VOLUME]


def test_a_write_the_backend_calls_invalid_is_an_error_and_no_retry(connect):
    server, client = connect(refuse_write=INVALID)
    with pytest.raises(ValueError, match=r'refused the write to /output/1/volume \(code 2\)'):
        client.write(*VOLUME)
    server.refuse_write = 0
    assert client.write(*VOLUME) is True


def test_two_writes_are_never_closer_than_the_pace(connect, monkeypatch):
    monkeypatch.setattr(guiclient, 'WRITE_PACE', 0.05)
    _server, client = connect()
    started = time.monotonic()
    for level in (-10.0, -11.0, -12.0):
        assert client.write('/output/1/volume', 'f', (level,)) is True
    assert time.monotonic() - started >= 0.1
    # A refused write did not go out and holds nothing up.
    _server.refuse_write = BUSY
    started = time.monotonic()
    time.sleep(0.06)
    assert client.write(*VOLUME) is False
    assert client.write(*VOLUME) is False
    assert time.monotonic() - started < 0.1


def test_a_refresh_the_backend_cannot_run_now_is_no_failure(connect):
    server, client = connect(refresh_busy=True)
    assert client.refresh() is False
    assert client.write(*VOLUME) is True
    assert server.requests == [HELLO, REFRESH, WRITE]


def test_a_refresh_discards_nothing_that_was_reported_before(connect):
    earlier = encode_osc('/output/1/mute', 'i', 1)
    dump = encode_osc('/output/1/volume', 'f', -20.0)
    server, client = connect(after_hello=((OBSERVATION, DEVICE, 1, earlier),), reports=(dump,))
    server.sequence = 1
    assert client.refresh() is True
    first, second = client.next_delivery(1.0), client.next_delivery(1.0)
    assert (first.origin, first.payload) == (Source.DEVICE, earlier)
    assert (second.origin, second.payload) == (Source.DEVICE, dump)
    assert client.next_delivery(0.05) is None


def test_the_meters_arrive_as_their_own_kind_of_delivery(connect):
    level = encode_osc('/input/1/level', 'ffffi', -12.0, -18.0, -12.0, -18.0, 0)
    _server, client = connect(after_hello=((OBSERVATION, METERS, 1, level),))
    delivery = client.next_delivery(1.0)
    assert (delivery.origin, delivery.payload) == (Source.METERS, level)


@pytest.mark.parametrize('lost', [WRITE, REFRESH])
def test_a_lost_connection_is_an_error_of_whatever_was_asked(connect, lost):
    _server, client = connect(lose_reply=lost)
    ask = (lambda: client.write(*VOLUME)) if lost == WRITE else client.refresh
    with pytest.raises(BackendControlError, match='disconnected'):
        ask()
    with pytest.raises(BackendControlError, match='no longer valid'):
        client.write(*VOLUME)


def test_a_wait_for_the_backend_or_another_socket_says_whether_it_was_the_backend(connect):
    level = encode_osc('/input/1/level', 'ffffi', -12.0, -18.0, -12.0, -18.0, 0)
    server, client = connect()
    other, far = socket.socketpair()
    with other, far:
        started = time.monotonic()
        assert client.wait_for(other, 0.05) is False
        assert 0.04 < time.monotonic() - started < 1.0
        far.send(b'x')
        assert client.wait_for(other, 5.0) is False
        other.recv(1)
        server.emit(OBSERVATION, code=METERS, sequence=1, payload=level)
        assert client.wait_for(other, 5.0) is True
        # Taken off the socket beside a reply, it lies in the queue and is news all the same.
        assert client.write(*VOLUME) is True
        assert client.wait_for(other, 0.0) is True
        assert client.next_delivery(0.001).payload == level
        assert client.wait_for(other, 0.0) is False
        client.close()
        with pytest.raises(BackendControlError):
            client.wait_for(other, 0.0)


def ready(server):
    return BackendStatus('ready', 'checked', Device('2a39:3fd9', '00000000', 24),
                         os.getpid(), str(server.path), os.getuid(), os.getgid())


def test_a_window_connects_to_the_checked_backend_only(peer, monkeypatch):
    server = peer()
    monkeypatch.setattr(backend, 'backend_status', lambda *_a: ready(server))
    client = guiclient.connect_gui(Config(serial='00000000'))
    try:
        assert type(client) is GuiControl
        assert server.role == GUI
        assert server.wire[0][4] == struct.pack('>I', DEVICE | DERIVED | METERS)
        assert client.device_name == 'Fireface UCX II (00000000)'
    finally:
        client.close()
    absent = BackendStatus('absent', 'no backend runs', None, None, None)
    monkeypatch.setattr(backend, 'backend_status', lambda *_a: absent)
    with pytest.raises(OSError, match='no backend runs'):
        guiclient.connect_gui(Config())
    monkeypatch.setattr(backend, 'backend_status', lambda *_a: ready(peer()))
    with pytest.raises(OSError, match='not owned by the started backend'):
        guiclient.connect_gui(Config(serial='00000000'), expected_pid=1)
    other = peer()
    moved = iter([ready(other), BackendStatus('ready', 'checked',
                                              Device('2a39:3fd9', '99999999', 24), os.getpid(),
                                              str(other.path), os.getuid(), os.getgid())])
    monkeypatch.setattr(backend, 'backend_status', lambda *_a: next(moved))
    with pytest.raises(OSError, match='identity changed'):
        guiclient.connect_gui(Config())

"""How long the control client waits, on a clock of the test's own.

test_control_client.py runs the client before a scripted peer in real time, where a deadline
met exactly or a wait that is a little too long cannot be told apart. Here the clock moves only
as far as the client asked to wait.
"""

import errno
import os
from types import SimpleNamespace

import pytest
from control_peer import (
    BUSY,
    DEVICE,
    EVENT,
    HELLO,
    KEEPALIVE,
    OBSERVATION,
    ScriptedControl,
)

from oscmix_desk import backend
from oscmix_desk.osc import encode_osc
from oscmix_desk.protocol import HELLO_REPLY, PAYLOAD, Request, Status


@pytest.fixture
def peer(tmp_path):
    active = []

    def start(**options):
        active.append(ScriptedControl(tmp_path / ("c%d.sock" % len(active)), **options))
        return active[-1]

    yield start
    for server in active:
        server.close()


@pytest.fixture
def clocked(peer, monkeypatch):
    """A connected client before a silent backend, the clock it reads, and what it waited."""
    client = backend.Control(peer().path, os.getpid())
    clock = SimpleNamespace(now=1000.0, waited=[], asked=[])
    monkeypatch.setattr(backend, "time", SimpleNamespace(monotonic=lambda: clock.now))

    def silent(timeout):
        assert len(clock.waited) < 50, "the client waits past its deadline"
        clock.waited.append(timeout)
        clock.now += timeout

    def busy(kind, code=0, payload=b"", token=None):
        assert len(clock.asked) < 50, "the client asks past its deadline"
        clock.asked.append(kind)
        return Status.BUSY, client._generation, b""

    monkeypatch.setattr(client, "_receive", silent)
    yield client, clock, lambda: monkeypatch.setattr(client, "_request", busy)
    client.close()


def test_a_stop_is_noticed_within_a_quarter_second_wherever_the_client_waits(clocked):
    """Each wait is cut into pieces, because the stop is looked at before each of them."""
    client, clock, _busy = clocked
    client.wait(0.625)
    assert clock.waited == [0.25, 0.25, 0.125]
    clock.waited.clear()
    assert client.next_delivery(0.625) is None
    assert clock.waited == [0.25, 0.25, 0.125]
    clock.waited.clear()
    with pytest.raises(OSError, match="timed out") as late:
        client._acknowledgement(Request.WRITE, 7)
    assert late.value.errno == errno.ETIMEDOUT
    assert clock.waited == [0.25] * 8, "the two seconds of CONTROL_ACK_TIMEOUT, and no more"


@pytest.mark.parametrize("ask", ["begin", "request_dump"])
def test_a_busy_backend_is_asked_again_until_the_deadline_and_not_after_it(clocked, ask):
    client, clock, busy = clocked
    busy()
    with pytest.raises(OSError, match=r"lease|refresh window"):
        getattr(client, ask)(timeout=0.0625)
    assert clock.waited == [0.0625], "the last wait ends at the deadline"
    assert len(clock.asked) == 2, "once at the start and once at the deadline"


@pytest.mark.parametrize("ask", ["begin", "request_dump"])
def test_a_busy_backend_is_asked_ten_times_a_second(clocked, ask):
    client, clock, busy = clocked
    busy()
    with pytest.raises(OSError, match=r"lease|refresh window"):
        getattr(client, ask)(timeout=0.25)
    assert clock.waited == pytest.approx([0.1, 0.1, 0.05])


def test_the_lease_is_renewed_once_a_heartbeat_is_due(clocked, monkeypatch):
    client, clock, _busy = clocked
    renewed = []

    def alive(kind, code=0, payload=b"", token=None):
        renewed.append((kind, clock.now))
        return 0, client._lease, b""

    monkeypatch.setattr(client, "_request", alive)
    client._lease, client._last_heartbeat = client._generation, clock.now
    client.wait(2.0)
    assert renewed == [(KEEPALIVE, 1001.0), (KEEPALIVE, 1002.0)]


def test_an_observation_before_the_handshake_belongs_to_no_epoch(peer, monkeypatch):
    """The answer to HELLO names the epoch; a report ahead of it cannot be ordered."""
    server, report = peer(), encode_osc("/output/5/volume", "f", 0.0)
    emit = server.emit

    def early(kind, request=0, code=0, sequence=None, payload=b""):
        emit(OBSERVATION, code=DEVICE, sequence=1, payload=report)
        emit(kind, request, code, sequence, payload)

    monkeypatch.setattr(server, "emit", early)
    with pytest.raises(OSError, match="invalid observation") as refused:
        backend.Control(server.path, os.getpid())
    assert refused.value.errno == errno.EPROTO
    assert server.requests == [HELLO]


def test_a_handshake_longer_than_the_protocol_allows_is_refused(peer):
    """By one byte: the frame still fits the client's buffer, so nothing marks it as cut."""
    head = HELLO_REPLY.pack(bytes(range(16)), os.getpid(), 1)
    fits = head + b"n" * (PAYLOAD - len(head) - 1) + b"\0"
    server = peer(handshake=fits)
    client = backend.Control(server.path, os.getpid())
    assert client.device_name == "n" * (PAYLOAD - len(head) - 1)
    client.close()
    server = peer(handshake=fits[:-1] + b"n\0")
    with pytest.raises(OSError, match="packet size") as refused:
        backend.Control(server.path, os.getpid())
    assert refused.value.errno == errno.EPROTO


def test_a_lease_word_of_an_operation_before_it_changes_nothing(clocked):
    """A second look at the same generation is the state, not an event of its own."""
    client, _clock, _busy = clocked
    client._event((EVENT, 0, BUSY, client._generation, b""))
    assert client.lease_held
    client._event((EVENT, 0, 0, client._generation, b""))
    assert not client.lease_held

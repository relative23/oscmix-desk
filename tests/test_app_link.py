"""The app's line to the interface: a thread that keeps the connection,
hands on reports, writes what is asked and looks for the backend again
when it is gone. The connection is a double here; the built backend is
behind the same line in backend_gui.py. No window is involved.
"""

import errno
import queue
import threading
import time
from pathlib import Path

import pytest
from control_peer import wait_for
from support import fake_proc, osc_bundle, short_directory, signed, write_config

from oscmix_desk.backend import Delivery
from oscmix_desk.config import load_config
from oscmix_desk.diagnostics import BackendStatus, backend_status
from oscmix_desk.errors import BackendControlError, ConfigError
from oscmix_desk.osc import encode_osc
from oscmix_desk.protocol import Source
from oscmix_desk_app import link
from oscmix_desk_app.link import Event, Link

NAME = "Fireface UCX II (12345678)"
A1 = ("/output/1/volume", "f", (-20.0,))
A2 = ("/output/1/volume", "f", (-10.0,))
B = ("/output/1/pan", "i", (30,))
C = ("/input/1/gain", "f", (30.0,))


class Connection:
    """A connection as the service's GuiControl behaves."""

    device_name = NAME

    def __init__(self):
        self.lease_held = False
        self.deliveries = queue.SimpleQueue()
        self.written = []
        self.refreshes = 0
        self.closed = False
        self.invalid = set()
        self.lost = False
        #: How many writes the backend still answers BUSY to.
        self.busy_answers = 0
        #: An interface that never pauses: called with the number of the
        #: wait for news, it gives the news that ends this wait.
        self.stream = None
        self.waits = 0
        self.waits_when_written = []
        #: Set while a write is under way, and held until it may end.
        self.writing = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def write(self, path, tags, args):
        if self.lost:
            raise BackendControlError(errno.ECONNRESET, "backend disconnected")
        if path in self.invalid:
            raise ValueError("backend refused the write to %s (code 2)" % path)
        if self.lease_held or self.busy_answers:
            self.busy_answers = max(0, self.busy_answers - 1)
            return False
        self.writing.set()
        assert self.release.wait(3)
        self.written.append((path, tags, args))
        self.waits_when_written.append(self.waits)
        return True

    def refresh(self):
        self.refreshes += 1
        return not self.lease_held

    def next_delivery(self, timeout):
        if self.lost:
            raise BackendControlError(errno.ECONNRESET, "backend disconnected")
        if self.stream is not None and timeout > 0:
            self.waits += 1
            return self.stream(self.waits)
        try:
            return self.deliveries.get(timeout=max(timeout, 0.001))
        except queue.Empty:
            return None

    def close(self):
        self.closed = True

    def say(self, origin, *messages):
        """One delivery: a bundle of messages, as the backend sends a batch."""
        payload = osc_bundle([encode_osc(path, tags, *args) for path, tags, args in messages])
        self.deliveries.put(Delivery(origin, 1, b"e" * 16, payload))


class Backend:
    """What a look for the backend finds: a refusal, or connections one after another."""

    def __init__(self):
        self.reason = None
        self.connections = []
        self.looks = 0

    def __call__(self, _should_stop):
        self.looks += 1
        if self.reason is not None:
            # As the service refuses: a number of the system's, and the words.
            raise OSError(errno.ENOTCONN, self.reason)
        self.connections.append(Connection())
        return self.connections[-1]


@pytest.fixture
def backend():
    return Backend()


@pytest.fixture
def line(backend):
    started = Link(backend, retry=0.01)
    started.start()
    try:
        yield started
    finally:
        started.stop(0.0)


def events(line, count, kept):
    """Take events until ``count`` are there."""
    def enough():
        kept.extend(line.take())
        return len(kept) >= count
    wait_for(enough)
    return kept


def connected(line, backend):
    assert events(line, 1, []) == [Event("connected", NAME)]
    return backend.connections[-1]


def test_a_backend_that_is_not_there_is_said_once_and_looked_for_again(backend, request):
    backend.reason = "no backend runs for this desk"
    line = Link(backend, retry=0.01)
    line.start()
    request.addfinalizer(lambda: line.stop(0.0))
    assert events(line, 1, []) == [Event("absent", "no backend runs for this desk")]
    wait_for(lambda: backend.looks >= 4)
    assert line.take() == []
    backend.reason = "the interface is not connected"
    assert events(line, 1, []) == [Event("absent", "the interface is not connected")]
    backend.reason = None
    assert events(line, 1, []) == [Event("connected", NAME)]


def test_the_interface_is_read_as_soon_as_the_line_stands(backend, line):
    connection = connected(line, backend)
    wait_for(lambda: connection.refreshes == 1)
    time.sleep(0.05)
    assert connection.refreshes == 1


def test_what_the_interface_reports_is_handed_on_in_order(backend, line):
    connection = connected(line, backend)
    connection.say(Source.DEVICE, ("/output/1/volume", "f", (-20.0,)),
                   ("/reverb/type", "is", (5, "Attack")))
    connection.say(Source.DERIVED, ("/playback/1/stereo", "i", (1,)))
    assert events(line, 3, []) == [
        Event("report", "/output/1/volume", (-20.0,)),
        Event("report", "/reverb/type", (5, "Attack")),
        Event("report", "/playback/1/stereo", (1,))]


def test_the_meters_are_kept_as_their_last_word_and_are_no_events(backend, line):
    connection = connected(line, backend)
    assert line.level("/input/1/level") is None
    connection.say(Source.METERS, ("/input/1/level", "ffffi", (-12.0, -18.0, -30.0, -36.0, 0)),
                   ("/output/2/level", "ffffi", (float("-inf"), float("-inf"), 0.0, 0.0, 1)),
                   ("/input/1/dynamics/meter", "i", (3,)),
                   # Neither is a channel's level: another meter of two
                   # numbers, and a level that says no two numbers.
                   ("/input/2/autolevel/meter", "ff", (1.5, 2.5)),
                   ("/input/3/level", "i", (0,)))
    connection.say(Source.METERS, ("/input/1/level", "ffffi", (-6.0, -9.0, -30.0, -36.0, 0)))
    wait_for(lambda: line.level("/input/1/level") == (-6.0, -9.0))
    assert line.level("/output/2/level") == (float("-inf"), float("-inf"))
    for other in ("/input/1/dynamics/meter", "/input/2/autolevel/meter", "/input/3/level"):
        assert line.level(other) is None
    assert line.take() == []


def test_values_go_out_in_the_order_asked_and_each_is_said(backend, line):
    connection = connected(line, backend)
    for message in (A1, B, C):
        line.write(*message)
    assert events(line, 3, []) == [Event("wrote", A1[0], A1[2]), Event("wrote", B[0], B[2]),
                                   Event("wrote", C[0], C[2])]
    assert connection.written == [A1, B, C]


def test_a_busy_interface_makes_the_writes_wait_and_only_the_newest_goes(backend, line):
    connection = connected(line, backend)
    wait_for(lambda: connection.refreshes == 1)
    connection.lease_held = True
    assert events(line, 1, []) == [Event("busy")]
    for message in (A1, B, A2):
        line.write(*message)
    time.sleep(0.1)
    assert connection.written == []
    connection.lease_held = False
    assert events(line, 3, []) == [Event("free"), Event("wrote", A2[0], A2[2]),
                                   Event("wrote", B[0], B[2])]
    assert connection.written == [A2, B]
    # What the operation left is read when it is over.
    assert connection.refreshes == 2


def test_a_write_the_backend_answers_busy_stays_and_goes_at_the_next_turn(backend, line):
    # An operation took the interface and left it between the last word
    # about the lease and the write: nothing was written, and nothing is said.
    connection = connected(line, backend)
    connection.busy_answers = 2
    line.write(*A1)
    assert events(line, 1, []) == [Event("wrote", A1[0], A1[2])]
    assert (connection.written, connection.busy_answers) == ([A1], 0)


def test_a_value_asked_before_an_interface_that_never_pauses_goes_at_once(backend, line):
    # A real interface reports without a pause, so every wait for news ends
    # with news. A value asked during the fifth wait goes out after it, and
    # not after the batch of 64 the line takes in one go.
    connection = connected(line, backend)
    wait_for(lambda: connection.refreshes == 1)
    meter = Delivery(Source.METERS, 1, b"e" * 16, osc_bundle(
        [encode_osc("/input/1/level", "ffffi", -12.0, -18.0, 0.0, 0.0, 0)]))

    def never_pausing(wait):
        if wait == 5:
            line.write(*A1)
        time.sleep(0.001)
        return meter

    connection.stream = never_pausing
    assert events(line, 1, []) == [Event("wrote", A1[0], A1[2])]
    assert connection.waits_when_written == [5]


def test_a_newer_value_asked_while_the_older_goes_out_still_goes(backend, line):
    connection = connected(line, backend)
    connection.release.clear()
    line.write(*A1)
    assert connection.writing.wait(3)
    line.write(*A2)
    connection.release.set()
    assert events(line, 2, []) == [Event("wrote", A1[0], A1[2]), Event("wrote", A2[0], A2[2])]
    assert connection.written == [A1, A2]


def test_a_value_the_backend_refuses_is_said_and_not_tried_again(backend, line):
    connection = connected(line, backend)
    connection.invalid = {A1[0]}
    line.write(*A1)
    line.write(*B)
    assert events(line, 2, []) == [
        Event("refused", A1[0], ("backend refused the write to /output/1/volume (code 2)",)),
        Event("wrote", B[0], B[2])]
    time.sleep(0.05)
    assert connection.written == [B]


def test_a_lost_connection_is_said_closed_and_looked_for_again(backend, line):
    first = connected(line, backend)
    first.say(Source.METERS, ("/input/1/level", "ffffi", (-12.0, -18.0, 0.0, 0.0, 0)))
    wait_for(lambda: line.level("/input/1/level") is not None)
    first.lease_held = True
    assert events(line, 1, []) == [Event("busy")]
    line.write(*A1)
    first.lost = True
    assert events(line, 2, []) == [
        Event("absent", "the connection to the backend was lost: backend disconnected"),
        Event("connected", NAME)]
    assert first.closed is True
    second = backend.connections[-1]
    assert second is not first
    # What waited belonged to the state before the loss, and so did the meters.
    time.sleep(0.05)
    assert (second.written, line.level("/input/1/level")) == ([], None)
    wait_for(lambda: second.refreshes == 1)


def test_what_is_no_osc_ends_the_connection(backend, line):
    connection = connected(line, backend)
    connection.deliveries.put(Delivery(Source.DEVICE, 1, b"e" * 16, b"not osc"))
    told = events(line, 2, [])
    assert told[0].kind == "absent"
    assert told[0].path.startswith("the connection to the backend was lost: "
                                   "the backend sent what is no OSC")
    assert told[1] == Event("connected", NAME)
    assert connection.closed is True


def test_the_values_that_wait_go_out_before_the_line_ends(backend):
    line = Link(backend, retry=0.01)
    line.start()
    connection = connected(line, backend)
    for message in (A1, B, C):
        line.write(*message)
    line.stop(2.0)
    assert connection.written == [A1, B, C]
    assert connection.closed is True
    assert backend.looks == 1


def test_a_line_that_ends_does_not_wait_for_a_busy_interface_for_ever(backend):
    line = Link(backend, retry=0.01)
    line.start()
    connection = connected(line, backend)
    connection.lease_held = True
    assert events(line, 1, []) == [Event("busy")]
    line.write(*A1)
    started = time.monotonic()
    line.stop(0.2)
    assert 0.15 <= time.monotonic() - started < 2.0
    assert (connection.written, connection.closed) == ([], True)


def test_a_line_that_never_found_a_backend_ends_at_once(backend):
    backend.reason = "no backend runs for this desk"
    line = Link(backend, retry=5.0)
    line.start()
    assert events(line, 1, []) == [Event("absent", "no backend runs for this desk")]
    started = time.monotonic()
    line.stop()
    assert time.monotonic() - started < 1.0


def test_the_backend_is_the_one_of_the_users_desk(monkeypatch, tmp_path):
    asked = []
    config = object()
    monkeypatch.setattr(link, "discover_config_path", lambda: tmp_path / "routing.conf")
    monkeypatch.setattr(link, "load_config", lambda path: asked.append(path) or config)
    monkeypatch.setattr(link, "backend_status",
                        signed(backend_status, BackendStatus("ready", "")))
    monkeypatch.setattr(link, "connect_gui",
                        lambda *given, **named: asked.append((given, named)) or "connection")

    def stop():
        return False

    assert link.backend(stop) == "connection"
    assert asked == [tmp_path / "routing.conf",
                     ((config, tmp_path / "routing.conf"), {"should_stop": stop})]

    def broken(path):
        raise ConfigError("line 3: no such output")

    monkeypatch.setattr(link, "load_config", broken)
    with pytest.raises(OSError, match="the desk's configuration cannot be read: line 3"):
        link.backend(stop)


def test_the_everyday_reasons_for_no_backend_are_said_in_a_users_words(monkeypatch):
    directory = short_directory()
    conf = write_config(directory / "desk.conf", "[device]\nserial=12345678\n")
    monkeypatch.setenv("OSCMIX_CONFIG", str(conf))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(directory))

    # The machine's own user manager is not asked: its service is not this test's.
    monkeypatch.setattr(link, "startable", signed(link.startable, False))

    def said(proc):
        monkeypatch.setenv("OSCMIX_PROC_ROOT", str(proc))
        with pytest.raises(OSError) as failure:  # noqa: PT011 -- the words are compared below
            link.backend(lambda: False)
        return failure.value.strerror or str(failure.value)

    # No interface on the machine, then one without a backend.
    assert said(fake_proc(directory / "none")) == (
        "Fireface UCX II not found (connected, switched on, class-compliant mode?)")
    there = fake_proc(directory / "one", boxes=((24, "12345678"),))
    assert said(there) == "Fireface UCX II found, but oscmix.service is not running"
    # Whether the app may start that service is the check's word.
    monkeypatch.setattr(link, "startable", signed(link.startable, True))
    with pytest.raises(link.NotRunning) as stopped:
        link.backend(lambda: False)
    assert stopped.value.startable is True
    monkeypatch.setattr(link, "startable", signed(link.startable, False))
    # Any other reason is the service's own: here a file that is no socket
    # stands where the backend's endpoint would.
    endpoint = Path(backend_status(load_config(conf), there, conf).endpoint)
    endpoint.parent.mkdir(parents=True, exist_ok=True)
    endpoint.write_text("")
    assert said(there) == "control endpoint is not a real socket"


def test_the_interface_is_read_once_more_when_asked(backend, line):
    connection = connected(line, backend)
    wait_for(lambda: connection.refreshes == 1)
    line.read()
    wait_for(lambda: connection.refreshes == 2)
    time.sleep(0.05)
    assert connection.refreshes == 2


def test_a_service_the_app_may_start_is_told_with_the_absence_and_started_at_once(request):
    looks, starts = [], []
    words = "Fireface UCX II found, but oscmix.service is not running"
    may = [True]

    def connect(_should_stop):
        looks.append(True)
        raise link.NotRunning(words, may[0])

    line = Link(connect, retry=60.0, starter=lambda: starts.append(True) or True)
    line.start()
    request.addfinalizer(lambda: line.stop(0.0))
    assert events(line, 1, []) == [Event("absent", words, (1,))]
    assert line.start_service() is True
    assert starts == [True]
    # The line looks for the backend at once, not after a minute; the same
    # words with the same answer are not said again, another answer is.
    wait_for(lambda: len(looks) == 2)
    assert line.take() == []
    may[0] = False
    assert line.start_service() is True
    assert events(line, 1, []) == [Event("absent", words)]


def test_what_the_backend_took_is_kept_as_the_service_s_journal_keeps_a_write(backend):
    seconds = iter([1000.0, 2000.0])
    line = Link(backend, retry=0.01, wall=lambda: next(seconds))
    line.start()
    try:
        connection = connected(line, backend)
        connection.invalid = {C[0]}
        line.write(*A1)
        line.write(*C)
        assert events(line, 2, []) == [
            Event("wrote", A1[0], A1[2]),
            Event("refused", C[0], ("backend refused the write to /input/1/gain (code 2)",))]
        line.write(*A2)
        assert events(line, 1, []) == [Event("wrote", A2[0], A2[2])]
        assert line.took() == {A1[0]: ("f", (-10.0,), "1970-01-01T00:33:20.000000Z")}
    finally:
        line.stop(0.0)


def test_what_was_taken_stays_with_its_interface(backend, line, monkeypatch):
    first = connected(line, backend)
    line.write(*A1)
    assert events(line, 1, []) == [Event("wrote", A1[0], A1[2])]
    first.lost = True
    assert events(line, 2, [])[1] == Event("connected", NAME)
    assert list(line.took()) == [A1[0]], "the same interface still holds it"
    monkeypatch.setattr(Connection, "device_name", "Fireface UCX II (87654321)")
    backend.connections[-1].lost = True
    assert events(line, 2, [])[1] == Event("connected", "Fireface UCX II (87654321)")
    assert line.took() == {}

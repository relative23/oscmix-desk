"""The app's line to the interface.

A thread of its own keeps one connection to the backend that owns the
interface. It finds the backend, asks it to read the interface, hands on
what the interface reports, and writes what the app asks for: one value
at a time at the pace the backend's client keeps, and of a path that was
asked twice only the newer value. While a desk operation owns the
interface the writes wait. When the connection is lost it says so and
looks for the backend again.

The window never waits for any of this: it asks with ``write``, takes
what happened with ``take`` and reads the meters with ``level``. This is
the one module of the app that uses the service, and it uses the
service's own checked connection: there is no second implementation of
the protocol. Nothing here knows the toolkit.
"""

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple, Protocol

from oscmix_desk.backend import Delivery
from oscmix_desk.config import load_config
from oscmix_desk.constants import SERVICE_UNIT, __version__
from oscmix_desk.diagnostics import backend_status, service_start_problem, service_status
from oscmix_desk.errors import ConfigError
from oscmix_desk.guiclient import connect_gui
from oscmix_desk.journal import stamp
from oscmix_desk.osc import decode_delivery
from oscmix_desk.paths import discover_config_path
from oscmix_desk.process import start_service
from oscmix_desk.protocol import Source

Args = tuple[float | int | str, ...]

#: The app's version: the service's, whose build it is a part of.
VERSION = __version__
#: The user's service that runs the backend, which the app may start.
SERVICE = SERVICE_UNIT

#: Seconds between two looks for a backend that is not there.
RETRY = 1.0
#: Seconds a look at the connection waits for news when nothing is to be written.
IDLE = 0.05
#: Deliveries taken in one go before the next write gets its turn.
BATCH = 64
#: Seconds the writes still waiting are given when the app closes.
LAST_WRITES = 2.0
#: What the path of a channel's meter ends in; it carries peak and RMS first.
METER = "/level"


class Event(NamedTuple):
    """Something the line has to tell.

    ``kind`` is "absent" (``path`` says why; ``args`` is ``(1,)`` where
    the interface is there and the app may start its stopped service),
    "connected" (``path`` is
    the interface's name), "busy" or "free" (a desk operation took or
    left the interface), "report" (the interface says a value), "wrote"
    (a value the app asked for went out) or "refused" (the backend did
    not take it; ``args`` holds the reason).
    """

    kind: str
    path: str = ""
    args: Args = ()


class Line(Protocol):
    """What a session needs of the line to the interface: the Link."""

    def write(self, path: str, tags: str, args: Args) -> None: ...

    def read(self) -> None: ...

    def take(self) -> list[Event]: ...

    def level(self, path: str) -> tuple[float, float] | None: ...

    def start_service(self) -> bool: ...


class Connection(Protocol):
    """What the line needs of a connection: the service's GuiControl."""

    device_name: str
    lease_held: bool

    def write(self, path: str, tags: str, args: Args) -> bool: ...

    def refresh(self) -> bool: ...

    def next_delivery(self, timeout: float) -> Delivery | None: ...

    def close(self) -> None: ...


Connect = Callable[[Callable[[], bool]], Connection]


class NotRunning(OSError):
    """The interface is there and its service does not run; whether the
    app may start that service."""

    def __init__(self, text: str, startable: bool) -> None:
        super().__init__(text)
        self.startable = startable


def startable(config_path: Path | None) -> bool:
    """Whether the app may start the service: an enabled default session
    of this desk under systemd. A supervisor of OpenRC or runit starts its
    own service again."""
    service = service_status()
    return (service.get("manager") not in ("openrc", "runit")
            and service_start_problem(config_path, service) is None)


def backend(should_stop: Callable[[], bool]) -> Connection:
    """Connect to the backend of the desk this user has set up.

    The two everyday reasons for there being none are said in a user's
    words: the interface is not there, or it is and its service does not
    run. Any other reason is the service's own.
    """
    path = discover_config_path()
    try:
        config = load_config(path)
    except ConfigError as exc:
        raise OSError("the desk's configuration cannot be read: %s" % exc) from exc
    found = backend_status(config, Path(os.environ.get("OSCMIX_PROC_ROOT", "/proc")), path)
    if found.state == "absent":
        if getattr(found.device, "client", None) is None:
            raise OSError("%s not found (connected, switched on, class-compliant mode?)"
                          % config.device_name)
        raise NotRunning("%s found, but %s is not running" % (config.device_name, SERVICE_UNIT),
                         startable(path))
    return connect_gui(config, path, should_stop=should_stop)


def _reason(failure: OSError) -> str:
    """Why a connection failed, in words alone: without the number the
    system gives the failure."""
    return failure.strerror or str(failure)


class Link:
    """One line to the interface, kept by a thread of its own."""

    def __init__(self, connect: Connect = backend, retry: float = RETRY,
                 starter: Callable[[], bool] = start_service,
                 wall: Callable[[], float] = time.time) -> None:
        self._connect = connect
        self._retry = retry
        self._starter = starter
        self._wall = wall
        #: Set to look for the backend at once, as after a start.
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._events: list[Event] = []
        self._pending: dict[str, tuple[str, Args]] = {}
        #: The interface the line last stood at, and the last value of every
        #: path the backend took from the app there, with when, as the
        #: service's journal keeps a write.
        self._at = ""
        self._took: dict[str, tuple[str, Args, str]] = {}
        self._levels: dict[str, tuple[float, float]] = {}
        self._asked = False
        self._stopping = threading.Event()
        self._deadline = 0.0
        self._thread: threading.Thread | None = None

    # -- what the window asks ------------------------------------------

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="interface", daemon=True)
            self._thread.start()

    def stop(self, last_writes: float = LAST_WRITES) -> None:
        """End the line. Writes that still wait go out first, as far as
        the time allows and the interface takes them."""
        self._deadline = time.monotonic() + last_writes
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(last_writes + 3.0)
            self._thread = None

    def start_service(self) -> bool:
        """Start the service whose backend is missing and look for the
        backend at once: whether systemd took the job."""
        started = self._starter()
        self._wake.set()
        return started

    def read(self) -> None:
        """Ask the interface for its state once more."""
        with self._lock:
            self._asked = True

    def write(self, path: str, tags: str, args: Args) -> None:
        """Ask for a value to be written. A value of the same path that
        still waits is replaced and keeps its turn."""
        with self._lock:
            self._pending[path] = (tags, args)

    def take(self) -> list[Event]:
        """What happened since the last call, in order."""
        with self._lock:
            events, self._events = self._events, []
        return events

    def level(self, path: str) -> tuple[float, float] | None:
        """The peak and the RMS level a meter of the interface said last
        (``/input/3/level``), or None where it has said none."""
        return self._levels.get(path)

    def took(self) -> dict[str, tuple[str, Args, str]]:
        """What the backend took from the app at the interface it stands
        at, as the journal of the service keeps it: per path the tags, the
        last value and when (UTC)."""
        with self._lock:
            return dict(self._took)

    # -- the thread -----------------------------------------------------

    def _tell(self, kind: str, path: str = "", args: Args = ()) -> None:
        with self._lock:
            self._events.append(Event(kind, path, args))

    def _over(self) -> bool:
        """Whether the thread is to end: asked to, and nothing left that
        could still go out in time."""
        if not self._stopping.is_set():
            return False
        return not self._pending or time.monotonic() >= self._deadline

    def _run(self) -> None:
        said: tuple[str, bool] | None = None
        while not self._stopping.is_set():
            try:
                # The connection ends itself only when nothing is left to write.
                connection = self._connect(self._over)
            except OSError as exc:
                told = (_reason(exc), getattr(exc, "startable", False) is True)
                if told != said:
                    said = told
                    self._tell("absent", told[0], (1,) if told[1] else ())
                self._wake.wait(self._retry)
                self._wake.clear()
                continue
            said = None
            try:
                self._serve(connection)
            except OSError as exc:
                if not self._stopping.is_set():
                    said = ("the connection to the backend was lost: %s" % _reason(exc), False)
                    self._tell("absent", said[0])
            finally:
                connection.close()
                # What waited belongs to the state before the loss.
                self._levels.clear()
                with self._lock:
                    self._pending.clear()

    def _serve(self, connection: Connection) -> None:
        with self._lock:
            # Another interface holds nothing the app wrote to the last one.
            if connection.device_name != self._at:
                self._at, self._took = connection.device_name, {}
        self._tell("connected", connection.device_name)
        busy = False
        with self._lock:
            self._asked = True
        while not self._over():
            if connection.lease_held != busy:
                busy = connection.lease_held
                self._tell("busy" if busy else "free")
                if not busy:
                    # What the operation left is read once it is over.
                    self._asked = True
            if self._asked and not self._stopping.is_set():
                with self._lock:
                    self._asked = False
                connection.refresh()
            write = None if busy else self._next()
            for _ in range(BATCH):
                delivery = connection.next_delivery(0.0 if write else IDLE)
                if delivery is None:
                    break
                self._deliver(delivery)
                if self._pending:
                    # A value waits. An interface that never pauses would
                    # keep it waiting for the whole batch.
                    break
            if write is not None:
                self._send(connection, *write)

    def _next(self) -> tuple[str, str, Args] | None:
        with self._lock:
            for path, (tags, args) in self._pending.items():
                return path, tags, args
        return None

    def _send(self, connection: Connection, path: str, tags: str, args: Args) -> None:
        try:
            written = connection.write(path, tags, args)
        except ValueError as exc:
            with self._lock:
                if self._pending.get(path) == (tags, args):
                    del self._pending[path]
            self._tell("refused", path, (str(exc),))
            return
        if not written:
            return
        with self._lock:
            # A newer value asked for meanwhile still waits.
            if self._pending.get(path) == (tags, args):
                del self._pending[path]
            self._took[path] = (tags, args, stamp(self._wall()))
        self._tell("wrote", path, args)

    def _deliver(self, delivery: Delivery) -> None:
        try:
            messages = decode_delivery(delivery.payload)
        except ValueError as exc:
            raise OSError("the backend sent what is no OSC: %s" % exc) from exc
        if delivery.origin != Source.METERS:
            for path, _tags, args in messages:
                self._tell("report", path, tuple(args))
            return
        for path, tags, args in messages:
            if path.endswith(METER) and tags.startswith("ff"):
                self._levels[path] = (float(args[0]), float(args[1]))

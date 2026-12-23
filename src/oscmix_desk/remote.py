"""OSC over UDP for a control surface or a program of one's own, while the session runs.

Upstream oscmix takes OSC over UDP itself, from whoever reaches its port, and its writes know
nothing of a desk operation. Here a thread of the session takes the same addresses, judges
them (``remotecommands``) and passes them on over a connection in the GUI role, as the desktop
app does: a desk operation keeps its lease and the client's values wait for it.

- What the interface reports goes to every client as the backend says it, in bundles that fit
  one packet. The interface does not report a value written to it, so a client's value goes
  to the other clients from here; the desktop app learns it at its next read. One that no read
  brings either (a name, loopback, the playback mix) is kept in a journal beside the desk's.
- Of a path asked twice only the newer value goes out, at the pace of the backend's client: a
  fader moved over a network asks faster than the MIDI line carries.
- A packet from an address the desk does not name is dropped, and said once.
- Losing the port, the network or the backend never ends the session. The thread says so and
  tries again.
"""

from __future__ import annotations

import socket
import struct
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from .devices import device_for_name
from .discovery import lock_key
from .errors import BackendControlError
from .guiclient import GuiControl, connect_gui
from .journal import REMOTE, Journal, journal_path, noted_beside, record_entries, stamp
from .log import log
from .model import Address, Config, Remote
from .osc import Message, encode_osc, iter_osc_messages
from .protocol import Source
from .registers import REESTABLISHED, WRITE_ONLY, verify_class
from .remotecommands import REFRESH, SILENT, TRANSPORT, Asked, joined, read_commands, surface

#: Seconds one wait for news lasts; how soon a stop is seen.
SLICE = 0.25
#: Seconds between two tries for the port or the backend.
RETRY = 2.0
#: Seconds the loop gives a delivery that has begun to arrive.
TAKE = 0.001
#: Seconds between two writes of the journal.
PAUSE = 1.0
#: Packets, or deliveries, taken in one go before the others get their turn.
BATCH = 64
#: Seconds a stopped line is given to let go of its port.
STOP_GRACE = 3.0
#: Bytes of OSC in one packet: what an Ethernet or Wi-Fi frame carries without a split.
PACKET = 1400
DATAGRAM_MAX = 65535
#: Different lines the log takes of one line's life: a wrong fader asks a hundred times a second.
SAID_MAX = 200
#: Characters of one such line: an address may be as long as a packet.
LINE_MAX = 300
#: What a bundle begins with; the time tag 1 means at once.
BUNDLE = b"#bundle\0" + struct.pack(">Q", 1)
#: The last part of a dynamics or AutoLevel meter's path. The interface reports these, some
#: 270 a second, among its registers.
METER = b"/meter"

Connect = Callable[[Source, Callable[[], bool]], GuiControl]


def gui_line(config: Config, config_path: Path | None, expected_pid: int) -> Connect:
    """Connections to the started backend in the desktop app's role."""
    return lambda sources, stop: connect_gui(config, config_path, sources=sources,
                                             should_stop=stop, expected_pid=expected_pid)


def own_journal(config: Config, config_path: Path | None) -> Path | None:
    """Where a session keeps what its clients wrote; None where the interface has no serial."""
    if not config.serial:
        return None
    return journal_path(config_path, lock_key(config.usb_id, config.serial), kind=REMOTE)


def packets(messages: Iterable[bytes]) -> Iterator[bytes]:
    """OSC messages as bundles, each as large as one packet carries."""
    bundle = BUNDLE
    for message in messages:
        element = struct.pack(">i", len(message)) + message
        if len(bundle) > len(BUNDLE) and len(bundle) + len(element) > PACKET:
            yield bundle
            bundle = BUNDLE
        bundle += element
    if len(bundle) > len(BUNDLE):
        yield bundle


def _spelled(address: Address) -> str:
    return "%s:%d" % address


class Line:
    """One listening port with its clients, kept by a thread of its own."""

    def __init__(self, settings: Remote, connect: Connect, device_name: str,
                 should_stop: Callable[[], bool], journal: Path | None = None) -> None:
        self.settings = settings
        self._journal = journal
        self._connect = connect
        self._should_stop = should_stop
        device = device_for_name(device_name)
        self._device = None if device is None else surface(device)
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self.run, name="remote", daemon=True)
        #: What a client asked and the interface has not taken: path -> tags, values, client.
        self._pending: dict[str, Asked] = {}
        #: What went out, no read brings back and the journal lacks, and when it was written last.
        self._unsaid: Journal = {}
        self._kept = float("-inf")
        self._said: set[tuple[object, ...]] = set()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._thread.join(STOP_GRACE)

    def _over(self) -> bool:
        return self._stopping.is_set() or self._should_stop()

    def _once(self, about: tuple[object, ...], text: str, *values: object) -> None:
        """Say something about ``about`` that the next packet would say again."""
        if about not in self._said and len(self._said) < SAID_MAX:
            self._said.add(about)
            log.warning("remote: %s", (text % values)[:LINE_MAX])

    # -- the port and the backend ---------------------------------------

    def run(self) -> None:
        if self._device is None:
            log.warning("remote: no register model for this interface; OSC remote control "
                        "stays off")
            return
        while not self._over():
            try:
                with self._listen() as port:
                    self._attend(port)
            except OSError as exc:
                self._once(("port", exc.errno), "cannot listen at %s (%s); trying again every "
                           "%.0f s", _spelled(self.settings.listen), exc.strerror or exc, RETRY)
                self._stopping.wait(RETRY)
        log.info("remote: OSC remote control ended")

    def _listen(self) -> socket.socket:
        port = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            port.setblocking(False)
            port.bind(self.settings.listen)
        except OSError:
            port.close()
            raise
        log.info("remote: taking OSC at %s from %s", _spelled(self.settings.listen),
                 ", ".join(_spelled(client) for client in self.settings.clients))
        return port

    def _attend(self, port: socket.socket) -> None:
        """Serve this port, over one backend connection after another."""
        sources = Source.DEVICE | Source.DERIVED
        if self.settings.meters:
            sources |= Source.METERS
        while not self._over():
            try:
                control = self._connect(sources, self._over)
            except OSError as exc:
                self._once(("backend",), "no connection to the backend (%s)", exc)
                self._stopping.wait(RETRY)
                continue
            try:
                self._serve(control, port)
            except BackendControlError as exc:
                if not self._over():
                    log.warning("remote: the connection to the backend ended (%s)", exc)
                    self._stopping.wait(SLICE)
            finally:
                control.close()
                self._keep(0.0)
                # What waited was asked of the state before the loss.
                self._pending.clear()

    def _serve(self, control: GuiControl, port: socket.socket) -> None:
        control.wait(TAKE)  # the backend's first word: whether an operation is on
        owned = True
        while not self._over():
            if owned and not control.lease_held:
                # The first read, and after every operation what it left.
                control.refresh()
            owned = control.lease_held
            if self._pending and not owned:
                self._write(control, port)
                heard = control.wait_for(port, 0.0)
            else:
                heard = control.wait_for(port, SLICE)
            self._take(control, port)
            if heard:
                self._report(control, port)
            self._keep(PAUSE)

    # -- from the clients to the interface --------------------------------

    def _take(self, control: GuiControl, port: socket.socket) -> None:
        """Read what the clients sent; a value asked twice keeps its first turn."""
        read = False
        for _ in range(BATCH):
            try:
                datagram, (host, _sender) = port.recvfrom(DATAGRAM_MAX)
            except BlockingIOError:
                break
            for path, tags, args in self._judged(datagram, host):
                if path == REFRESH:
                    read = True
                elif path in TRANSPORT and control.lease_held:
                    self._once((path, host), "%s from %s dropped: a desk operation has the "
                               "interface", path, host)
                else:
                    self._pending[path] = joined(path, self._pending.get(path),
                                                 (tags, args, host))
        if read:
            control.refresh()

    def _judged(self, datagram: bytes, host: str) -> tuple[Message, ...]:
        """What the backend may be told of one packet; the rest is said and dropped."""
        assert self._device is not None  # noqa: S101 -- run() ends before without one
        if host not in {client for client, _port in self.settings.clients}:
            self._once((host,), "a packet from %s was dropped; [remote] clients does not name it",
                       host)
            return ()
        try:
            commands = read_commands(datagram, self._device, phantom=self.settings.phantom)
        except ValueError as exc:
            self._once(("packet", host), "a packet from %s is no OSC message (%s)", host, exc)
            return ()
        for path, why in commands.refused:
            self._once((path, host), "%s from %s refused: %s", ascii(path), host, why)
        return commands.accepted

    def _write(self, control: GuiControl, port: socket.socket) -> None:
        """Pass on the value that waits longest; it goes on waiting where an operation began."""
        path, (tags, args, host) = next(iter(self._pending.items()))
        try:
            written = control.write(path, tags, args)
        except ValueError as exc:
            self._once((path, host), "%s", exc)
        else:
            if not written:
                return
            if verify_class(self._device, path) in (REESTABLISHED, WRITE_ONLY):
                self._unsaid[path] = joined(path, self._unsaid.get(path),
                                            (tags, args, stamp(time.time())))
            self._send(port, [encode_osc(path, tags, *args)], self._others(host))
        del self._pending[path]

    def _keep(self, pause: float) -> None:
        """Add to the journal what the interface never says, ``pause`` seconds after the last."""
        if self._unsaid and time.monotonic() - self._kept >= pause:
            if self._journal is not None:
                noted = noted_beside(self._journal)
                record_entries(self._journal, {
                    path: joined(path, noted.get(path, SILENT), entry)
                    for path, entry in self._unsaid.items()})
            self._unsaid, self._kept = {}, time.monotonic()

    def _others(self, host: str) -> tuple[Address, ...]:
        """Whom a value from ``host`` is news to: everyone where two clients share the address."""
        clients = self.settings.clients
        if sum(client == host for client, _port in clients) > 1:
            return clients
        return tuple(client for client in clients if client[0] != host)

    # -- from the interface to the clients --------------------------------

    def _report(self, control: GuiControl, port: socket.socket) -> None:
        for _ in range(BATCH):
            delivery = control.next_delivery(TAKE)
            if delivery is None:
                return
            messages = list(iter_osc_messages(delivery.payload))
            if not self.settings.meters:
                messages = [message for message in messages
                            if not message.partition(b"\0")[0].endswith(METER)]
            self._send(port, messages, self.settings.clients)
            if self._pending and not control.lease_held:
                return  # an interface that never pauses must not keep a hand waiting

    def _send(self, port: socket.socket, messages: Iterable[bytes],
              clients: Iterable[Address]) -> None:
        """Tell the clients; one that is not there, or a network that is down, misses it."""
        told = tuple(packets(messages))
        for client in clients:
            try:
                for packet in told:
                    port.sendto(packet, client)
            except OSError as exc:
                self._once((client,), "cannot reach %s (%s)", _spelled(client),
                           exc.strerror or exc)


class RemoteControl:
    """The session's OSC remote control: one line at most, for the settings in effect."""

    def __init__(self, connect: Connect, device_name: str, should_stop: Callable[[], bool],
                 desk: Callable[[], Config | None], journal: Path | None = None) -> None:
        self._journal = journal
        self._connect = connect
        self._device_name = device_name
        self._should_stop = should_stop
        self._desk = desk
        self._line: Line | None = None

    def follow(self, settings: Remote | None) -> None:
        """Listen as ``settings`` say, or not at all; what is as asked goes on undisturbed."""
        if settings == (self._line.settings if self._line else None):
            return
        if self._line is not None:
            self._line.stop()
            self._line = None
        if settings is not None:
            self._line = Line(settings, self._connect, self._device_name, self._should_stop,
                              self._journal)
            self._line.start()

    def reread(self) -> None:
        """After a reload: what the desk's file says now, or as before where it is unusable."""
        desk = self._desk()
        if desk is not None:
            self.follow(desk.remote)

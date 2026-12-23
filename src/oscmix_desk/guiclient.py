"""The backend connection of a mixer window, and of the OSC remote control.

A window is the third kind of client beside the desk and a reader: it
writes single values while no operation owns the interface and never
takes the lease. The backend lets such a connection write with the
current generation as its token; while a desk operation runs it answers
BUSY, and that refusal leaves the connection usable. A refresh the
backend cannot run at once is remembered there and run as soon as it
can, so a window is told the interface's state after every operation
without asking again.

Identity is pinned as for every other connection (``connect_backend``).
A backend reply is processing acknowledgement, not device confirmation.
"""

from __future__ import annotations

import select
import socket
import time
from collections.abc import Callable
from pathlib import Path

from .backend import WRITE_PACE, Control, connect_backend
from .model import Config
from .osc import Args, encode_osc
from .protocol import Request, Role, Source, Status


class GuiControl(Control):
    """One checked connection in the GUI role.

    Driven from one thread, like every connection. ``next_delivery`` and
    ``wait`` of the base class read what the backend sends; a lost
    connection raises BackendControlError from whatever was called.
    """

    role = Role.GUI

    def write(self, path: str, tags: str, args: Args) -> bool:
        """Write one value, no sooner than WRITE_PACE after the last.

        False when an operation owns the interface, or took and left it
        since the last word about the lease: nothing was written, and the
        same write may be tried again. A message the backend calls
        invalid raises ValueError and is not to be repeated.
        """
        gap = WRITE_PACE - (time.monotonic() - self._last_write)
        if gap > 0:
            self.wait(gap)
        code, _generation, _ = self._request(Request.WRITE,
                                             payload=encode_osc(path, tags, *args))
        if code == Status.BUSY:
            return False
        if code != Status.OK:
            raise ValueError("backend refused the write to %s (code %d)" % (path, code))
        self._last_write = time.monotonic()
        if self.on_written is not None:
            self.on_written(path, tags, tuple(args))
        return True

    def wait_for(self, other: socket.socket, seconds: float) -> bool:
        """Wait until the backend or ``other`` has something to read.

        Whether the backend has: a delivery that came with an earlier reply counts, so
        nothing is left lying while the socket is silent.
        """
        self._check()
        if self._queue:
            return True
        readable, _, _ = select.select([self._sock, other], [], [], seconds)
        return self._sock in readable

    def refresh(self) -> bool:
        """Ask the backend to read the whole interface anew.

        False when it cannot now, during an operation or within the
        window of the last refresh: the backend then runs one for this
        connection as soon as it can. The reports arrive as deliveries
        either way; nothing queued is discarded.
        """
        code, _generation, _ = self._request(Request.REFRESH)
        return code == Status.OK


def connect_gui(config: Config, config_path: Path | None = None, *,
                sources: Source = Source.DEVICE | Source.DERIVED | Source.METERS,
                should_stop: Callable[[], bool] | None = None,
                expected_pid: int | None = None) -> GuiControl:
    """Connect a window to the checked backend; it takes the meters too."""
    connection = connect_backend(config, config_path, sources=sources, should_stop=should_stop,
                                 expected_pid=expected_pid, client=GuiControl)
    if not isinstance(connection, GuiControl):  # pragma: no cover -- the factory above
        connection.close()
        raise TypeError("connect_backend built another kind of connection")
    return connection

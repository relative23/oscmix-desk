"""What was written last where the interface never says what it holds.

The interface says nothing of a channel's name, of an output's loopback
and of what the playback channels do and send (``wire.never_said``).
Whoever wrote such a value last knows it. The service keeps a journal of
what its operations wrote beside the interface's lock and one of what
came over OSC, and the app keeps one of its own there, in the same form
(``journal``, of the kind ``app``). ``Written`` reads them, puts what the
backend took from the app since the line stands beside them, and says per
register the later write.
What the app writes itself goes into its own journal, once a second at
most and when the app ends.

The journals tell of the time since the computer started. A value that
the front panel or another program set since is not in them, and without
a journal the app assumes what it always did. Nothing here writes to the
interface, and nothing knows the toolkit.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from oscmix_desk.config import load_config
from oscmix_desk.discovery import lock_key, serial_in
from oscmix_desk.errors import ConfigError
from oscmix_desk.journal import (
    APP,
    KINDS,
    Journal,
    journal_path,
    latest,
    read_journals,
    record_entries,
)
from oscmix_desk.paths import discover_config_path

from .wire import never_said

#: Seconds between two writes of the app's journal.
PAUSE = 1.0


def _silent(entries: Mapping[str, tuple[str, tuple[float | int | str, ...], str]]) -> Journal:
    """The writes of registers the interface never speaks of."""
    return {path: entry for path, entry in entries.items() if never_said(path)}


class Written:
    """The last writes of one interface's unreported registers."""

    def __init__(self, took: Callable[[], Journal],
                 find: Callable[[], Path | None] = discover_config_path) -> None:
        self._took = took
        self._find = find
        #: What the journals said when they were read last.
        self._read: Journal = {}
        #: What the app's journal holds of this run, whether something was
        #: written since, and when the journal was written.
        self._kept: Journal = {}
        self._waits = False
        self._at = float("-inf")

    def _place(self, interface: str) -> tuple[Path | None, str]:
        """The configuration's path and the interface's key, by which the
        service names its journal; no key where there can be none."""
        path, serial = self._find(), serial_in(interface)
        if path is None or serial is None:
            return path, ""
        try:
            return path, lock_key(load_config(path).usb_id, serial)
        except ConfigError:
            return path, ""

    def read(self, interface: str) -> Journal:
        """Read the journals of an interface anew: when it is read, and
        once an operation of the desk is over."""
        path, key = self._place(interface)
        self._read = _silent(latest(
            read_journals(path, key, kind) for kind in KINDS)) if key else {}
        return self.known()

    def known(self) -> Journal:
        """The last write of every such register, as far as anyone kept it."""
        return latest([self._read, _silent(self._took())])

    def went(self, path: str) -> None:
        """The backend took a value from the app."""
        self._waits = self._waits or never_said(path)

    def keep(self, interface: str, now: float) -> None:
        """Add what the app wrote to its journal, where something waits and
        the last time was long enough ago. A journal that cannot be
        written costs a warning in the log and nothing else."""
        if not self._waits or now - self._at < PAUSE:
            return
        self._waits, self._at = False, now
        took = _silent(self._took())
        fresh = {path: entry for path, entry in took.items() if self._kept.get(path) != entry}
        path, key = self._place(interface)
        if key and record_entries(journal_path(path, key, kind=APP), fresh):
            self._kept = took

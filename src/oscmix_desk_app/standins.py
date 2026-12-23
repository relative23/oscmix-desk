"""What stands on the interface in the kept mix's place, noted on disk.

A solo and the control room's keys reach the interface as levels of the
mix, and the mix as a hand set it is kept in the app alone. An app that
ends properly writes the kept mix back (``Session.leave``). An app that
is killed cannot: the interface keeps the solo's silence, and the kept
levels are gone with the process. So before a value goes out in the
mix's place the app notes here what it stands for, and takes the note
away once the kept value is back on the interface. The next start finds
a note that was left and puts those values back.

There is one note for each interface, in the user's state folder. The
app that holds the note's lock is the one that keeps it: a second window
of the app neither notes nor puts back. Nothing here knows the toolkit,
the mixer or the line.
"""

import fcntl
import json
import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import IO, NamedTuple

Args = tuple[float | int | str, ...]

#: The format of a note.
VERSION = 1


class Standin(NamedTuple):
    """One value of the interface: the types of its arguments, what the
    mix keeps there, and what the app put in its place."""

    tags: str
    kept: Args
    standing: Args


def directory(environment: Mapping[str, str]) -> Path:
    """Where the notes are: the user's state folder. A relative
    XDG_STATE_HOME is no folder to rely on and is passed over."""
    state = environment.get("XDG_STATE_HOME", "")
    base = Path(state) if os.path.isabs(state) else Path.home() / ".local" / "state"
    return base / "oscmix-desk" / "app"


def left_standing(left: Mapping[str, Standin], seen: Mapping[str, Args],
                  same: Callable[[str, Args, Args], bool]) -> dict[str, Standin]:
    """What of a note an app left is to be put back: where the interface
    still holds what the app put there, and where it never says the
    value. Where it says another, somebody has set it since; and when it
    says another everywhere it can be asked, nothing is put back at all."""
    said = {path for path in left if path in seen}
    stands = {path for path in said if same(path, left[path].standing, seen[path])}
    return {path: entry for path, entry in left.items()
            if path in stands or (path not in said and (stands or not said))}


def _args(said: object) -> Args:
    if not isinstance(said, list):
        raise TypeError("arguments are a list")
    for value in said:
        if isinstance(value, bool) or not isinstance(value, float | int | str):
            raise TypeError("an argument is a number or a word")
    return tuple(said)


class Notes:
    """The notes of one user, a file for each interface."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._locks: dict[str, IO[str]] = {}

    def _file(self, interface: str, ending: str) -> Path:
        name = re.sub(r"[^A-Za-z0-9]+", "-", interface).strip("-")
        return self._folder / ("standins-%s.%s" % (name, ending))

    def claim(self, interface: str) -> bool:
        """Take an interface's note for this app, for as long as the app
        runs. False when another window of the app has it."""
        if interface in self._locks:
            return True
        self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = self._file(interface, "lock").open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            return False
        self._locks[interface] = lock
        return True

    def load(self, interface: str) -> dict[str, Standin]:
        """What an app before this one left noted. A note that cannot be
        read, or is of another format, says nothing."""
        try:
            said = json.loads(self._file(interface, "json").read_text())
            if said["version"] != VERSION:
                return {}
            return {str(path): Standin(str(tags), _args(kept), _args(standing))
                    for path, (tags, kept, standing) in said["values"].items()}
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return {}

    def store(self, interface: str, standins: Mapping[str, Standin]) -> None:
        """Note what stands on the interface now; with nothing standing
        there the note goes. The note is whole or the one before: it is
        written beside and put in place."""
        path = self._file(interface, "json")
        if not standins:
            path.unlink(missing_ok=True)
            return
        beside = self._file(interface, "new")
        beside.write_text(json.dumps({
            "version": VERSION, "interface": interface,
            "values": {place: [entry.tags, list(entry.kept), list(entry.standing)]
                       for place, entry in standins.items()}}))
        os.replace(beside, path)

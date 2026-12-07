"""What the app keeps between two runs.

Two things. How its window shows the desk is the app's own: whether the
meters show the RMS level, how long they hold a peak, and whether the
playback row is hidden. The places the control room's own doing works on
belong to an interface, because they name channels: the output that
carries the phones, the second pair of speakers, the input that is the
external input and the one that speaks as talkback, with the external
input's gain and how far talkback lowers the rest. The four switches
themselves are not kept: an app starts with none of them on.

A place is kept as the channel its strip begins at, so it holds when the
interface links its channels another way; where no strip begins there
any more it is none.

One file in the user's configuration folder. A file that cannot be read,
and a value in it that the app could not have written, is passed over:
the app starts with what it would start with anyway. Nothing here knows
the toolkit, the line or the service.
"""

import json
import os
from collections.abc import Mapping
from pathlib import Path

from . import controlroom, knobs
from .board import Board
from .boardparts import HOLD_CHOICES
from .mixer import Mixer

#: The format of the file.
VERSION = 1
#: The places that are kept, and the row each of them is in.
PLACES = {"phones": "output", "speakerbout": "output", "extsource": "input",
          "talksource": "input"}
#: The settings kept beside them.
LEVELS = ("extgain", "talkdim")
#: What the window shows, by the board's own names.
SWITCHES = ("show_rms", "two_rows", "record_view")


def location(environment: Mapping[str, str]) -> Path:
    """The file: in the user's configuration folder. A relative
    XDG_CONFIG_HOME is no folder to rely on and is passed over."""
    said = environment.get("XDG_CONFIG_HOME", "")
    base = Path(said) if os.path.isabs(said) else Path.home() / ".config"
    return base / "oscmix-desk" / "app" / "preferences.json"


def view(board: Board) -> dict[str, object]:
    """How the window shows the desk now."""
    return {"show_rms": board.show_rms, "two_rows": board.two_rows,
            "record_view": board.record_view, "hold_seconds": board.hold_seconds}


def show(board: Board, said: object) -> None:
    """Take what was kept of the window's look, value by value."""
    if not isinstance(said, dict):
        return
    for name in SWITCHES:
        if isinstance(said.get(name), bool):
            setattr(board, name, said[name])
    hold = said.get("hold_seconds")
    if not isinstance(hold, bool) and hold in HOLD_CHOICES:
        board.hold_seconds = float(hold)


def room(mixer: Mixer) -> dict[str, object]:
    """The places and settings of the control room's own doing now: a
    place as the channel its strip begins at."""
    kept: dict[str, object] = {}
    for name, row in PLACES.items():
        place = getattr(mixer.room, name)
        strips = mixer.row(row)
        kept[name] = strips[place].first if place is not None and place < len(strips) else None
    for name in LEVELS:
        kept[name] = getattr(mixer.room, name)
    return kept


def place(mixer: Mixer, said: object) -> None:
    """Take what was kept for this interface, value by value."""
    if not isinstance(said, dict):
        return
    for name, row in PLACES.items():
        if name not in said:
            continue
        channel = said[name]
        begins = {strip.first: strip.index for strip in mixer.row(row)}
        if channel is not None and (isinstance(channel, bool) or not isinstance(channel, int)):
            continue
        at = None if channel is None else begins.get(channel)
        if name == "phones":
            controlroom.choose_phones(mixer, at)
        else:
            controlroom.assign(mixer, name, at)
    for name in LEVELS:
        level, spec = said.get(name), controlroom.PARAMETERS[name]
        if (isinstance(level, int | float) and not isinstance(level, bool)
                and spec.low <= level <= spec.high):
            knobs.write(mixer, spec, float(level))


class Preferences:
    """The file, and what it holds."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._view: object = None
        self._rooms: dict[str, object] = {}
        try:
            said = json.loads(path.read_text())
            if said["version"] == VERSION and isinstance(said["interfaces"], dict):
                self._view, self._rooms = said["view"], said["interfaces"]
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def apply_view(self, board: Board) -> None:
        """Give a board the look that was kept. What it shows then is
        what the file is taken to hold: only a change is written."""
        show(board, self._view)
        self._view = view(board)

    def apply_room(self, mixer: Mixer, interface: str) -> None:
        """Give the desk of an interface the places that were kept for it."""
        place(mixer, self._rooms.get(interface))
        self._rooms = {**self._rooms, interface: room(mixer)}

    def keep(self, board: Board, interface: str = "") -> None:
        """Write the file where the board says something else than it
        holds: the window's look, and for the interface named the
        control room's places."""
        rooms = {**self._rooms, interface: room(board.mixer)} if interface else self._rooms
        if (view(board), rooms) == (self._view, self._rooms):
            return
        self._view, self._rooms = view(board), rooms
        self._path.parent.mkdir(parents=True, exist_ok=True)
        beside = self._path.with_suffix(".new")
        beside.write_text(json.dumps(
            {"version": VERSION, "view": self._view, "interfaces": rooms}, indent=1) + "\n")
        os.replace(beside, self._path)

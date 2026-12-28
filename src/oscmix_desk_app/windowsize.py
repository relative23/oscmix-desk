"""The size a hand gave the window, from one run to the next.

The window opens in a size that fits the screen (``screens``). Once a hand
has made it another size or maximized it, the next one opens as this one
was left. Only what changed after the window stood is a hand's: a desktop
may give a new window a size of its own.

A window that is maximized or fills the screen does not say what size it
goes back to, so the last one before that is kept. Hyprland calls every
window maximized, whatever its size: the word counts only in a run that asked
for it, or once the window has stood without it.

One file in the user's state folder, beside the notes. A file that cannot
be read, and a value in it that the app could not have written, is passed
over. Nothing here knows the toolkit or the desktop.
"""

import json
import os
from collections.abc import Collection
from pathlib import Path

from .screens import Left

#: The file, and the format of it.
FILE = "window.json"
VERSION = 1
#: No desktop has a window larger than this.
MOST = 32767
#: A size counts once the window has kept it this many seconds: one that is
#: being maximized may tell its new size a moment before it tells the reason.
SETTLED = 0.5

Size = tuple[int, int]


def kept(path: Path) -> Left:
    """How the window was left, as far as the file says it."""
    try:
        said = json.loads(path.read_text())
        if said["version"] != VERSION:
            return Left()
        return Left(_size(said["size"]), said["maximized"] is True)
    except (OSError, ValueError, TypeError, KeyError):
        return Left()


def keep(path: Path, left: Left) -> None:
    """Write how the window was left. Where that cannot be written, the
    next window opens as this one did."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        beside = path.with_suffix(".new")
        beside.write_text(json.dumps({"version": VERSION, "size": left.size,
                                      "maximized": left.maximized}) + "\n")
        os.replace(beside, path)
    except OSError:
        pass


def _size(said: object) -> Size | None:
    if not isinstance(said, list) or len(said) != 2:
        return None
    width, height = said
    if type(width) is not int or type(height) is not int:
        return None
    return (width, height) if min(said) > 0 and max(said) <= MOST else None


class Watch:
    """Follows how the window stands while it is open. ``pixel`` is how many
    of the desktop's pixels one of the window's is. On X11 the toolkit does not
    say when the desktop itself has a window fill the screen, so a size that is
    a ``whole`` screen's counts as that."""

    def __init__(self, left: Left, pixel: float = 1.0,
                 whole: Collection[tuple[float, float]] = ()) -> None:
        self._left, self._pixel, self._whole = left, pixel, whole
        #: The first size the window stood at without filling the screen, and
        #: the last.
        self._first: Size | None = None
        self._last: Size | None = None
        #: The size it has now, and since when.
        self._seen: Size | None = None
        self._since = 0.0
        #: Whether it was maximized when it first stood, and whether it is.
        self._was: bool | None = None
        self._maximized = False
        #: Whether the desktop's word "maximized" tells one state from another.
        self._telling = left.maximized

    def look(self, size: Size, maximized: bool, full_screen: bool, now: float) -> None:
        """One look at the window that stands."""
        if full_screen or self._fills(size):
            self._seen = None
            return
        if not maximized and not self._telling:
            # The sizes until now were a maximized window's after all.
            self._telling, self._first, self._last, self._seen = True, None, None, None
        maximized = maximized and self._telling
        if self._was is None:
            self._was = maximized
        self._maximized = maximized
        if maximized:
            self._seen = None
        elif size != self._seen:
            self._seen, self._since = size, now
        elif now - self._since >= SETTLED:
            self._take(size)

    def _fills(self, size: Size) -> bool:
        width, height = self._told(size)
        return any(abs(width - across) <= 1 and abs(height - down) <= 1
                   for across, down in self._whole)

    def _told(self, size: Size) -> Size:
        """A size of the window's in the desktop's pixels."""
        return round(size[0] * self._pixel), round(size[1] * self._pixel)

    def _take(self, size: Size) -> None:
        self._first = self._first or size
        self._last = size

    def left(self) -> Left:
        """How the window is left: what a hand changed, and the rest as it
        was kept before."""
        if self._seen:
            self._take(self._seen)
        size, maximized = self._left.size, self._left.maximized
        if self._last and self._last != self._first:
            size = self._told(self._last)
        if self._was is not None and self._maximized != self._was:
            maximized = self._maximized
        return Left(size, maximized)

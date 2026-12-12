"""The desk against the interface: the board's part for its window.

While the window is open the board looks at the desk in effect and at
what the interface said, at most once a second, and holds how the
interface holds each declared register; the window lists them under a
filter from a first line. Nothing here writes.
"""

from collections.abc import Callable, Mapping

from . import deskstate, deskview
from .boardparts import Part
from .deskstate import Found
from .wire import Args

#: How long a look at the desk stands before the next.
LOOK_SECONDS = 1.0


def _no_desk() -> Found:
    return Found(None, "", "", "No desk is known to this window")


class DeskRequests(Part):
    """The desk against the interface, as its window lists it."""

    #: Where the desk in effect comes from, and what the interface said.
    desk_source: Callable[[], Found]
    desk_said: Callable[[], Mapping[str, Args]]
    #: The desk as last looked at, how the interface holds each of its
    #: registers, and when it was looked at (None while the window is shut).
    found: Found
    judged: tuple[deskstate.Judged, ...]
    desk_looked: float | None
    #: The filter's key and the first line the list shows.
    desk_filter: str
    desk_first: int
    heard: Mapping[str, Args]
    example: bool
    unread: bool
    presence: str
    windows: list[str]

    def start_desk(self) -> None:
        """Nothing known of a desk yet; the interface's word is what the
        session says it is."""
        self.heard = {}
        self.desk_source = _no_desk
        self.desk_said = lambda: self.heard
        self.found, self.judged, self.desk_looked = Found(None, "", ""), (), None
        self.desk_filter, self.desk_first = "all", 0

    def desk_read(self) -> bool:
        """Whether what the interface said is a read of it: the example's
        always, a real one's once it was read and while it is there."""
        return self.example or (not self.unread and self.presence != "absent")

    def watch_desk(self, now: float) -> bool:
        """Look at the desk again while its window is open, when it opens
        and then once a second; True when what the window shows changed."""
        if "desk" not in self.windows:
            self.desk_looked = None
            return False
        if self.desk_looked is not None and now - self.desk_looked < LOOK_SECONDS:
            return False
        self.desk_looked = now
        before = (self.found, self.judged, self.desk_first)
        self.look_at_desk(self.desk_source(), self.desk_said(), self.desk_read())
        return (self.found, self.judged, self.desk_first) != before

    def look_at_desk(self, found: Found, said: Mapping[str, Args], read: bool) -> None:
        """Hold the desk in effect against what the interface said; before
        the interface is read, nothing is known of it."""
        self.found = found
        self.judged = () if found.config is None else deskstate.judge(
            found.config, said, read=read)
        self.put_desk(self.desk_first)

    def filter_desk(self, which: int) -> None:
        """A filter key, by its place: the list keeps the lines it asks
        for, from its top."""
        self.desk_filter, self.desk_first = deskview.FILTERS[which][0], 0

    def move_desk(self, lines: int) -> None:
        """Move the list by some lines, as the wheel does."""
        self.put_desk(self.desk_first + lines)

    def put_desk(self, first: int) -> None:
        """Begin the list at a line, as its bar does; it stops at its ends."""
        self.desk_first = min(max(first, 0), deskview.furthest(self.judged, self.desk_filter))

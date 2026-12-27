"""What this app wrote and the interface has not said since.

The interface passes on what a hand changes at its front panel and says
nothing of a value a program wrote, until it is read. Whatever holds the
desk's file against the interface, or writes the interface's values into
it, would go by the value from before. So the session asks for a read once
the last written value has settled, while something looks at the desk or
waits for a value to be confirmed. The backend reads the interface at most
every ten seconds and keeps a request that comes sooner.
"""

from dataclasses import dataclass, field

from .wire import Args, never_said

#: Seconds after a value went out in which a report of it may be older.
HOLD = 0.5
#: Seconds after which a value the interface did not say at a read is not
#: waited for any longer: more than the backend's pause and a read.
GIVEN_UP = 20.0


@dataclass
class News:
    """What one look at the line found: the reports the desk does not hold yet, whether the
    interface links its channels another way, and whether the board was told something."""

    fresh: list[tuple[str, Args]] = field(default_factory=list)
    reshaped: bool = False
    told: bool = False


class ReadBack:
    """The written values that wait for the interface's word."""

    def __init__(self) -> None:
        #: When each of them went out, and when a read was asked for last.
        self.waits: dict[str, float] = {}
        self._asked = 0.0

    def wrote(self, path: str, now: float) -> None:
        """A value went out. For one the interface never says nobody waits."""
        if not never_said(path):
            self.waits[path] = now

    def said(self, path: str, now: float) -> None:
        """The interface said what a path holds."""
        if now - self.waits.get(path, now) >= HOLD:
            del self.waits[path]

    def due(self, now: float) -> bool:
        """Whether to ask for a read now: once for the values that wait,
        when the last of them has settled."""
        if not self.waits:
            return False
        last = max(self.waits.values())
        if self._asked > last:
            if now - self._asked >= GIVEN_UP:
                self.waits.clear()
            return False
        if now - last < HOLD:
            return False
        self._asked = now
        return True

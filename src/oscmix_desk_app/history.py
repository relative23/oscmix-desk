"""What was done to the mix, to take back and to do again.

Every change is one step: the mix before and the mix after. A gesture
that sends many requests (a drag, a run of wheel clicks) is one step,
not many. Nothing here knows the toolkit.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

from .mixer import State

#: Requests on one control that follow each other within this time are one
#: step of the history: the clicks of a wheel, the repeats of an arrow key.
MERGE_SECONDS = 0.65


@dataclass
class Step:
    """One step of the history: what was done, and the mix before and after."""

    label: str
    control: object
    before: State
    after: State
    at: float


class History:
    """What was done, to take back and to do again."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._done: list[Step] = []
        self._undone: list[Step] = []
        self._held = False
        #: The step of the gesture in hand, once it has changed something.
        self._gesture: Step | None = None

    def clear(self) -> None:
        """Forget every step: the mix they led to and from is no longer
        the one that stands."""
        self._done.clear()
        self._undone.clear()
        self._gesture = None

    def hold(self, held: bool) -> None:
        """A hand takes a control or lets it go.

        Whatever one hold changes on one control is one step. A step that
        was held never grows afterwards: the next gesture is a new one.
        """
        self._held = held
        self._gesture = None
        if self._done:
            self._done[-1].at = float("-inf")

    def record(self, label: str, control: object, before: State, after: State) -> None:
        if before == after:
            return
        now = self._clock()
        last = self._done[-1] if self._done else None
        if self._held:
            grows = last is not None and last is self._gesture and last.control == control
        else:
            grows = (last is not None and control is not None and last.control == control
                     and now - last.at <= MERGE_SECONDS)
        if grows and last is not None:
            last.after, last.at = after, now
            if last.before == last.after:
                self._done.pop()
        else:
            step = Step(label, control, before, after, now)
            self._done.append(step)
            if self._held:
                self._gesture = step
        self._undone.clear()

    def undo(self) -> State | None:
        if not self._done:
            return None
        step = self._done.pop()
        self._undone.append(step)
        return step.before

    def redo(self) -> State | None:
        if not self._undone:
            return None
        step = self._undone.pop()
        step.at = float("-inf")
        self._done.append(step)
        return step.after

    @property
    def undo_label(self) -> str:
        return self._done[-1].label if self._done else ""

    @property
    def redo_label(self) -> str:
        return self._undone[-1].label if self._undone else ""

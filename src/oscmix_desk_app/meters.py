"""The meters, frame by frame: what every channel's meter shows now.

A source gives the peak and the RMS level of a channel at a moment; this
module keeps each meter's held peak between the frames and lets it fall
after the time the preferences set. Nothing here knows the toolkit.
"""

import time
from collections.abc import Callable

from .board import Board
from .mixer import ROWS, Hold, level_view

#: The levels of a channel at a moment: (row, index, seconds) -> peak, rms.
Levels = Callable[[str, int, float], tuple[float, float]]


class Meters:
    """Every meter of the desk, with its held peak."""

    def __init__(self, board: Board, levels: Levels,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._board = board
        self._levels = levels
        self._clock = clock
        self._last = clock()
        #: The held peaks, and the desk they are of.
        self._holds: dict[str, list[Hold]] = {}
        self._desk: object = None

    def frame(self) -> dict[str, list[dict[str, object]]]:
        """What the meters of each row show at this moment. The time
        since the last frame ages the held peaks."""
        now = self._clock()
        passed, self._last = now - self._last, now
        hold = self._board.hold_seconds
        shown: dict[str, list[dict[str, object]]] = {}
        mixer = self._board.mixer
        if mixer is not self._desk:
            # Another desk was loaded: its meters start anew.
            self._desk = mixer
            self._holds = {row: [Hold() for _ in mixer.row(row)] for row in ROWS}
        for row in ROWS:
            views = []
            for index, kept in enumerate(self._holds[row]):
                peak, rms = self._levels(row, index, now)
                views.append(level_view(peak, rms, kept.update(peak, passed, hold)))
            shown[row] = views
        return shown

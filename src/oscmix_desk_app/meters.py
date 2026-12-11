"""The meters, frame by frame: what every channel's meter shows now.

A source gives the peak and the RMS level of a strip's channels at a
moment; this module keeps each meter's held peak between the frames and
lets it fall after the time the preferences set. A pair has a bar for
each of its channels and one held peak, the higher. Nothing here knows
the toolkit.
"""

import time
from collections.abc import Callable, Sequence

from . import values
from .board import Board
from .mixer import ROWS
from .values import SILENT

#: The levels of a strip at a moment: (row, index, seconds) -> peak, rms,
#: and behind them the peak and the RMS level of a pair's second channel
#: where the source knows them.
Levels = Callable[[str, int, float], tuple[float, ...]]

#: How long a meter holds its highest peak before the line falls, and how
#: fast it falls then, in dB per second.
HOLD_SECONDS = 1.5
HOLD_FALL = 20.0


class Hold:
    """The highest peak of a meter, held for a moment and then let fall."""

    def __init__(self) -> None:
        self.level = SILENT
        self._age = 0.0

    def update(self, peak: float, seconds: float, hold: float = HOLD_SECONDS) -> float:
        """Take the next peak after ``seconds``; return the level to draw.
        ``hold`` is how long the highest peak stays before it falls."""
        if peak >= self.level:
            self.level = peak
            self._age = 0.0
            return self.level
        self._age += seconds
        if self._age > hold:
            self.level = max(peak, self.level - HOLD_FALL * seconds)
            if self.level < values.METER_FLOOR:
                # Under the scale no line is left to fall: the hold joins the signal.
                self.level = peak
        return self.level


def level_view(peak: float, rms: float, hold: float,
               right: Sequence[float] | None = None) -> dict[str, object]:
    """What a meter shows for the levels of one channel, all in dBFS.
    ``right`` is the peak and the RMS level of a pair's second channel,
    which has a bar of its own; ``hold`` is the strip's."""
    return {
        "peak": values.meter_position(peak),
        "rms": values.meter_position(rms),
        "pair": right is not None,
        "peak_right": values.meter_position(right[0]) if right else 0.0,
        "rms_right": values.meter_position(right[1]) if right else 0.0,
        "hold": values.meter_position(hold),
        "over": hold >= 0.0,
        # Five places are the room above a meter: from -100 dB on, whole numbers.
        "text": values.format_level(hold, 0 if hold <= -99.95 else 1),
    }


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
            for index, (strip, kept) in enumerate(zip(mixer.row(row), self._holds[row],
                                                      strict=True)):
                said = self._levels(row, index, now)
                # A pair's second bar shows its second channel; a source that
                # knows one level for the strip shows that on both.
                right = (said[2:4] or said[:2]) if strip.width == 2 else None
                peak = max(said[0], right[0]) if right else said[0]
                views.append(level_view(said[0], said[1], kept.update(peak, passed, hold), right))
            shown[row] = views
        return shown

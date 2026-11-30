"""The one module that knows the toolkit.

It loads the window from the ``.slint`` files, fills it from the mixer,
passes every request of a control on to the mixer and writes the answer
back. Nothing is decided here; Slint's Python API is a beta, and an
update of it should touch this file and no other.
"""

import datetime
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import slint

from .mixer import ROWS, Hold, Mixer, level_view, scale_marks, strip_view

#: The directory of the window's files; its project file names the main one.
UI = Path(__file__).parent / "ui"
#: The window's properties that hold a row's strips and a row's levels.
_STRIPS = {"input": "inputs", "playback": "playback", "output": "outputs"}
_LEVELS = {"input": "input_levels", "playback": "playback_levels",
           "output": "output_levels"}
#: Meters are redrawn sixty times a second.
FRAME = datetime.timedelta(milliseconds=16)

#: The levels of a channel at a moment: (row, index, seconds) -> peak, rms.
Levels = Callable[[str, int, float], tuple[float, float]]


class MixerWindow:
    """The main window, bound to a mixer and to a source of levels."""

    def __init__(self, mixer: Mixer, levels: Levels,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._ui = slint.load_file(UI)
        self.window: Any = self._ui.AppWindow()
        self._mixer = mixer
        self._levels = levels
        self._clock = clock
        self._last = clock()
        self._strips: dict[str, Any] = {}
        self._meters: dict[str, Any] = {}
        self._holds = {row: [Hold() for _ in mixer.row(row)] for row in ROWS}
        self._shown: dict[tuple[str, int], dict[str, object]] = {}
        self.window.marks = slint.ListModel(
            [self._ui.ScaleMark(**mark) for mark in scale_marks()])
        for row in ROWS:
            self._strips[row] = slint.ListModel(
                [self._ui.StripData(**strip_view(channel)) for channel in mixer.row(row)])
            self._meters[row] = slint.ListModel(
                [self._ui.Level(**level_view(*self._measure(row, index, 0.0)))
                 for index in range(len(mixer.row(row)))])
            setattr(self.window, _STRIPS[row], self._strips[row])
            setattr(self.window, _LEVELS[row], self._meters[row])
        self._bind()
        self._timer = slint.Timer()
        self._timer.start(slint.TimerMode.Repeated, FRAME, self._tick)

    def _bind(self) -> None:
        """Answer every request of a control with the strip's new reading."""
        mixer = self._mixer
        requests: dict[str, Callable[..., None]] = {
            "fader_moved": lambda row, index, place: self._show(
                mixer.move_fader(row, index, place)),
            "fader_stepped": lambda row, index, steps: self._show(
                mixer.step_fader(row, index, steps)),
            "fader_reset": lambda row, index: self._show(mixer.reset_fader(row, index)),
            "knob_turned": lambda row, index, knob, place: self._show(
                mixer.turn(row, index, knob, place)),
            "knob_stepped": lambda row, index, knob, steps, fine: self._show(
                mixer.step_knob(row, index, knob, steps, fine)),
            "knob_reset": lambda row, index, knob: self._show(
                mixer.reset_knob(row, index, knob)),
            "key_pressed": lambda row, index, key: self._show(mixer.press(row, index, key)),
            "chosen": self._choose,
        }
        for name, answer in requests.items():
            setattr(self.window.Desk, name, answer)

    def _show(self, channel: Any) -> None:
        """Write one strip again after its channel changed."""
        selected = self._mixer.selected == (channel.row, channel.index)
        self._strips[channel.row][channel.index] = self._ui.StripData(
            **strip_view(channel, selected))

    def _choose(self, row: str, index: int) -> None:
        before = self._mixer.selected
        self._mixer.select(row, index)
        if before is not None and before != (row, index):
            self._show(self._mixer.channel(*before))
        self._show(self._mixer.channel(row, index))

    def _measure(self, row: str, index: int, passed: float) -> tuple[float, float, float]:
        peak, rms = self._levels(row, index, self._clock())
        return peak, rms, self._holds[row][index].update(peak, passed)

    def _tick(self) -> None:
        """One frame: every meter whose picture changed is written again."""
        now = self._clock()
        passed, self._last = now - self._last, now
        for row in ROWS:
            for index in range(len(self._mixer.row(row))):
                view = level_view(*self._measure(row, index, passed))
                if self._shown.get((row, index)) != view:
                    self._shown[row, index] = view
                    self._meters[row][index] = self._ui.Level(**view)

    def open_at(self, width: int, height: int) -> None:
        """Set the size the window opens with; of no effect once it is shown."""
        self.window.start_width = width
        self.window.start_height = height

    def run(self) -> None:
        self.window.run()

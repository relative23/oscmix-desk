"""Parts of the board: what a hand asks of the effects, of the control
room, of the matrix and of the windows.

Each part is a class the board inherits from, so every request is still
a method of the one object the window talks to. A part works on the
mixer and makes each change one step of the history; the board gives it
both. Nothing here knows the toolkit.
"""

from collections.abc import Callable

from . import controlroom, effects, knobs, matrix
from .mixer import Channel, Mixer

#: What the window shows left of the side column.
VIEWS = ("mixer", "matrix")
#: The windows that open over the mixer, in the order their keys stand.
WINDOWS = ("effects", "roomeq", "device", "preferences")
#: How long a meter may hold its highest peak, in seconds.
HOLD_CHOICES = (1.0, 2.0, 5.0, 10.0)


class Part:
    """What a part finds on the board."""

    mixer: Mixer

    def _step(self, label: str, control: object, change: Callable[[], object]) -> None:
        raise NotImplementedError

    def _set_fader(self, lead: Channel, level: float) -> None:
        raise NotImplementedError


class EffectRequests(Part):
    """The reverb and the echo."""

    def turn_effect(self, knob: str, place: float) -> None:
        spec = _effect(knob)
        self._step(effects.name(knob), ("effect", knob),
                   lambda: knobs.turn(self.mixer, spec, place))

    def step_effect(self, knob: str, steps: int, fine: bool) -> None:
        spec = _effect(knob)
        self._step(effects.name(knob), ("effect", knob),
                   lambda: knobs.step(self.mixer, spec, steps, fine))

    def switch_effect(self, effect: str) -> None:
        self._step(effects.name(effect), None, lambda: effects.switch(self.mixer, effect))

    def pick_effect(self, what: str, choice: int) -> None:
        """Take one of an effect's lists: a type, the echo's high cut."""
        self._step(effects.name(what), None,
                   lambda: effects.choose(self.mixer, what, choice))


class RoomRequests(Part):
    """The control room."""

    def press_room(self, key: str) -> None:
        """A key of the control room. Recall is no switch: it sets the main
        out to the recall volume, and the faders grouped with it follow."""
        if key != "recall":
            self._step(controlroom.SWITCHES.get(key, key), None,
                       lambda: controlroom.switch(self.mixer, key))
            return
        main = self.mixer.main_out()
        if main is not None:
            self._step("Recall %s volume" % main.name, None,
                       lambda: self._set_fader(main, self.mixer.room.recallvolume))

    def pick_main(self, choice: int) -> None:
        """Make an output the main out; the choice after the last output
        is none of them."""
        self._step("Main out", None, lambda: controlroom.choose_main(
            self.mixer, self._output(choice)))

    def pick_phones(self, choice: int) -> None:
        """Say which output carries the phones; the choice after the last
        output is none of them."""
        self._step("Phones output", None, lambda: controlroom.choose_phones(
            self.mixer, self._output(choice)))

    def turn_room(self, knob: str, place: float) -> None:
        """A setting of the control room: how far Dim reduces, or the
        volume Recall returns to."""
        spec = _room(knob)
        self._step(controlroom.NAMES[knob], ("room", knob),
                   lambda: knobs.turn(self.mixer, spec, place))

    def step_room(self, knob: str, steps: int, fine: bool) -> None:
        spec = _room(knob)
        self._step(controlroom.NAMES[knob], ("room", knob),
                   lambda: knobs.step(self.mixer, spec, steps, fine))

    def _output(self, choice: int) -> int | None:
        return choice if 0 <= choice < len(self.mixer.row("output")) else None


class MatrixRequests(Part):
    """The matrix: every send in a cell of its own."""

    view: str
    #: The cell of the matrix that is chosen, once one was.
    cell: matrix.Cell | None

    def show(self, view: str) -> None:
        """Show the mixer or the matrix."""
        if view not in VIEWS:
            raise ValueError("no such view: %s" % view)
        self.view = view

    def choose_column(self, column: int) -> None:
        """A click on a column's head: make the mix for that output and
        show it in the mixer."""
        self.mixer.mix_for(column)
        self.view = "mixer"

    def chosen_cell(self) -> matrix.Cell | None:
        """The cell the bar above the matrix shows: the one that was
        chosen, or the first source's send to the output mixed for."""
        if self.cell is None and matrix.sources(self.mixer) and self.mixer.row("output"):
            return matrix.at(self.mixer, 0, self.mixer.submix)
        return self.cell

    def choose_cell(self, line: int, column: int) -> None:
        self.cell = matrix.at(self.mixer, line, column)

    def step_cell(self, line: int, column: int, steps: int) -> None:
        """The wheel on a cell: it becomes the chosen one and moves."""
        self.choose_cell(line, column)
        self._cell_step("level", lambda cell: matrix.step(self.mixer, cell, steps), joins=True)

    def toggle_cell(self, line: int, column: int) -> None:
        """A double-click on a cell: 0 dB where it was off, off otherwise."""
        self.choose_cell(line, column)
        self._cell_step("level", lambda cell: matrix.toggle(self.mixer, cell))

    def turn_cell(self, knob: str, place: float) -> None:
        self._cell_step(knob, lambda cell: matrix.turn(self.mixer, cell, knob, place),
                        joins=True)

    def step_cell_knob(self, knob: str, steps: int, fine: bool) -> None:
        self._cell_step(knob, lambda cell: matrix.step_knob(self.mixer, cell, knob, steps, fine),
                        joins=True)

    def reset_cell_knob(self, knob: str) -> None:
        self._cell_step(knob, lambda cell: matrix.reset(self.mixer, cell, knob))

    def press_cell(self, key: str) -> None:
        """A key of the bar above the matrix, for the chosen cell."""
        self._cell_step("level", lambda cell: matrix.press(self.mixer, cell, key))

    def _cell_step(self, knob: str, change: Callable[[matrix.Cell], None],
                   joins: bool = False) -> None:
        """One step of the history for the chosen cell. The requests of a
        wheel or a drag on one knob of one cell join; a key or a
        double-click stands alone."""
        cell = self.chosen_cell()
        if cell is None:
            return
        label = matrix.name(self.mixer, cell) + (" pan" if knob == "pan" else "")
        self._step(label, ("cell", cell, knob) if joins else None, lambda: change(cell))


class WindowRequests:
    """The windows over the mixer, and what the preferences keep. None of
    it is part of the mix: no step of the history."""

    mixer: Mixer
    #: The open windows, the one in front last.
    windows: list[str]
    #: How long a meter holds its highest peak.
    hold_seconds: float
    #: The output whose room correction its window shows.
    room_output: int

    def toggle_window(self, name: str) -> None:
        """A window's key: open the window in front of the others; bring
        it there if it stands behind one; close it if it is in front."""
        _window(name)
        in_front = bool(self.windows) and self.windows[-1] == name
        if name in self.windows:
            self.windows.remove(name)
        if not in_front:
            self.windows.append(name)

    def raise_window(self, name: str) -> None:
        """Bring an open window in front of the others."""
        if _window(name) in self.windows:
            self.windows.remove(name)
            self.windows.append(name)

    def close_window(self, name: str) -> None:
        if _window(name) in self.windows:
            self.windows.remove(name)

    def choose_room_output(self, output: int) -> None:
        """Show another output's room correction in its window."""
        self.mixer.channel("output", output)
        if output < 0:
            raise IndexError("no such output: %d" % output)
        self.room_output = output

    def pick_hold(self, choice: int) -> None:
        """Take one of the times a meter may hold its peak."""
        self.hold_seconds = HOLD_CHOICES[max(0, min(len(HOLD_CHOICES) - 1, choice))]


def _effect(knob: str) -> knobs.Parameter:
    spec = effects.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such knob: %s" % knob)
    return spec


def _room(knob: str) -> knobs.Parameter:
    spec = controlroom.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such setting of the control room: %s" % knob)
    return spec


def _window(name: str) -> str:
    if name not in WINDOWS:
        raise ValueError("no such window: %s" % name)
    return name

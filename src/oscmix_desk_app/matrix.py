"""The matrix: every send of every source to every output, one cell each.

The sources are the inputs and, after them, the playback channels; a
cell is named by its source's row and place and by its output. What a
strip shows of a send in the mixer is the same value: the matrix is
another view of it, not a second store.

A cell is one send and nothing else. Fader groups tie faders together in
the mixer; here a change stays in its cell. Nothing here knows the
toolkit.
"""

from . import values
from .mixer import PAN_FINE, PAN_LIMIT, PAN_STEP, Channel, Mixer
from .values import SILENT

#: The rows whose channels send, in the order the matrix lists them.
SOURCE_ROWS = ("input", "playback")

#: A cell: the source's row, its place in that row, the output's place.
Cell = tuple[str, int, int]


def sources(mixer: Mixer) -> list[Channel]:
    """The channels that send, as the matrix lists them."""
    return [channel for row in SOURCE_ROWS for channel in mixer.row(row)]


def at(mixer: Mixer, line: int, column: int) -> Cell:
    """The cell in a line and a column of the matrix."""
    listed = sources(mixer)
    if not 0 <= line < len(listed):
        raise ValueError("no such line of the matrix: %d" % line)
    if not 0 <= column < len(mixer.row("output")):
        raise ValueError("no such column of the matrix: %d" % column)
    return listed[line].row, listed[line].index, column


def line_of(mixer: Mixer, cell: Cell) -> int:
    """The line a cell stands in."""
    row, index, _ = cell
    return index if row == "input" else len(mixer.row("input")) + index


def name(mixer: Mixer, cell: Cell) -> str:
    """What a cell is called: its source and its output."""
    row, index, output = cell
    return "%s to %s" % (mixer.channel(row, index).name, mixer.channel("output", output).name)


def step(mixer: Mixer, cell: Cell, steps: int) -> None:
    """Move a cell's level by steps of the wheel, as a fader moves."""
    level, _ = mixer.send(*cell)
    mixer.set_send(*cell, level=values.step_fader(level, steps))


def toggle(mixer: Mixer, cell: Cell) -> None:
    """A double-click on a cell: a send that is off goes to 0 dB, any
    other goes off."""
    level, _ = mixer.send(*cell)
    mixer.set_send(*cell, level=0.0 if level == SILENT else SILENT)


def turn(mixer: Mixer, cell: Cell, knob: str, place: float) -> None:
    """Set a knob of a cell from its position, 0 at the left end to 1."""
    place = max(0.0, min(1.0, place))
    if knob == "level":
        mixer.set_send(*cell, level=values.fader_level(place))
    elif knob == "pan":
        mixer.set_send(*cell, pan=round((place * 2.0 - 1.0) * PAN_LIMIT))
    else:
        raise ValueError("no such knob of a cell: %s" % knob)


def typed(knob: str, text: str) -> float | None:
    """The value a typed text means for a knob of a cell, or None where
    it names none."""
    if knob == "level":
        return values.typed_level(text)
    if knob == "pan":
        return values.typed_pan(text)
    raise ValueError("no such knob of a cell: %s" % knob)


def put(mixer: Mixer, cell: Cell, knob: str, value: float) -> None:
    """Set a knob of a cell to a value, inside its range."""
    if knob == "level":
        mixer.set_send(*cell, level=value)
    else:
        mixer.set_send(*cell, pan=round(max(-PAN_LIMIT, min(PAN_LIMIT, value))))


def step_knob(mixer: Mixer, cell: Cell, knob: str, steps: int, fine: bool) -> None:
    """Move a knob of a cell by steps of the wheel or of an arrow key."""
    level, pan = mixer.send(*cell)
    if knob == "level":
        mixer.set_send(*cell, level=values.step_fader(level, steps))
    elif knob == "pan":
        moved = pan + steps * (PAN_FINE if fine else PAN_STEP)
        mixer.set_send(*cell, pan=max(-PAN_LIMIT, min(PAN_LIMIT, moved)))
    else:
        raise ValueError("no such knob of a cell: %s" % knob)


def reset(mixer: Mixer, cell: Cell, knob: str) -> None:
    """A double-click on a knob of a cell: unity gain, or the centre."""
    if knob == "level":
        mixer.set_send(*cell, level=0.0)
    elif knob == "pan":
        mixer.set_send(*cell, pan=0)
    else:
        raise ValueError("no such knob of a cell: %s" % knob)


def press(mixer: Mixer, cell: Cell, key: str) -> None:
    """A key beside the knobs: the cell to 0 dB, the cell off, or the
    cell's level to every output of its source."""
    row, index, output = cell
    if key == "zero":
        mixer.set_send(row, index, output, level=0.0)
    elif key == "off":
        mixer.set_send(row, index, output, level=SILENT)
    elif key == "all":
        level, _ = mixer.send(row, index, output)
        for other in range(len(mixer.row("output"))):
            mixer.set_send(row, index, other, level=level)
    else:
        raise ValueError("no such key of a cell: %s" % key)

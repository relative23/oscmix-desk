"""A knob's law: where its value lives, its range, its steps and how it
reads.

Every knob of the app that is not a fader's twin is one ``Parameter``.
What holds the value is any object with an attribute per family, each a
value that never changes: turning a knob puts a new one in its place.
The channel's panels and the effects share these laws, so a knob turns,
steps and reads the same wherever it stands. Nothing here knows the
toolkit.
"""

import math
from dataclasses import dataclass, replace

from . import values
from .values import SILENT


@dataclass(frozen=True)
class Parameter:
    """One knob: where its value lives, its range and how it reads."""

    family: str
    field: str
    low: float
    high: float
    step: float
    unit: str = ""
    digits: int = 0
    #: The value a double-click returns to, where there is one.
    neutral: float | None = None
    #: A frequency: the knob's way is even in octaves, not in hertz.
    octaves: bool = False
    #: The band of the equalizer the value belongs to, from 0.
    band: int | None = None
    #: A level with a sign, such as a gain.
    signed: bool = False
    #: At its lower end the knob is off: silence, not a level.
    off_at_low: bool = False
    #: What the value reads as where it is an index, one word per index.
    words: tuple[str, ...] = ()


def read(holder: object, spec: Parameter) -> float:
    """The value of a knob."""
    family = getattr(holder, spec.family)
    if spec.band is not None:
        family = family.bands[spec.band]
    return float(getattr(family, spec.field))


def write(holder: object, spec: Parameter, value: float) -> None:
    """Set a knob to a value: clamped to its range and laid on its steps."""
    if value != SILENT:
        value = max(spec.low, min(spec.high, value))
        value = round(round(value / spec.step) * spec.step, 4)
    if spec.off_at_low and value <= spec.low:
        value = SILENT
    family = getattr(holder, spec.family)
    kept: float | int = round(value) if float(spec.step).is_integer() else value
    if spec.band is None:
        setattr(holder, spec.family, replace(family, **{spec.field: kept}))
        return
    bands = list(family.bands)
    bands[spec.band] = replace(bands[spec.band], **{spec.field: kept})
    setattr(holder, spec.family, replace(family, bands=tuple(bands)))


def position(holder: object, spec: Parameter) -> float:
    """Where a knob stands on its way, from 0 to 1."""
    value = read(holder, spec)
    if value == SILENT:
        return 0.0
    if spec.octaves:
        return math.log(value / spec.low) / math.log(spec.high / spec.low)
    return (value - spec.low) / (spec.high - spec.low)


def turn(holder: object, spec: Parameter, place: float) -> None:
    """Set a knob from its position, 0 at the left end to 1."""
    place = max(0.0, min(1.0, place))
    if spec.octaves:
        write(holder, spec, spec.low * math.pow(spec.high / spec.low, place))
    else:
        write(holder, spec, spec.low + place * (spec.high - spec.low))


def step(holder: object, spec: Parameter, steps: int, fine: bool) -> None:
    """Move a knob by steps of the wheel or of an arrow key.

    One step is about a sixtieth of the way; a fine one is the smallest
    the value can take. A frequency moves by a twelfth of an octave, and
    by a forty-eighth when fine, and always by at least one of its steps.
    """
    value = read(holder, spec)
    if spec.octaves:
        moved = float(round(value * math.pow(2.0, steps / (48.0 if fine else 12.0))))
        if abs(moved - value) < spec.step:
            moved = value + math.copysign(spec.step, steps)
        write(holder, spec, moved)
        return
    one = spec.step
    if not fine:
        one *= max(1, round((spec.high - spec.low) / spec.step / 60.0))
    # A knob that is off stands at its lower end: the first step up leaves it.
    start = spec.low if value == SILENT else value
    write(holder, spec, start + steps * one)


def reset(holder: object, spec: Parameter) -> None:
    """A double-click on a knob: its neutral value, where it has one."""
    if spec.neutral is not None:
        write(holder, spec, spec.neutral)


def typed(spec: Parameter, said: str) -> float | None:
    """The value a typed text means for a knob, read as the knob writes
    its own: a number, silence for a knob that can be off, and for a knob
    of words the number one of its words begins with. None where the
    text names no value of the knob; ``write`` lays the value on the
    knob's range and steps."""
    number = values.typed_number(said)
    if number is None:
        return None
    if spec.words:
        starts = [values.typed_number(word) for word in spec.words]
        return float(starts.index(number)) if number in starts else None
    if number == SILENT and not spec.off_at_low:
        return None
    return number


def text(holder: object, spec: Parameter) -> str:
    """A knob's value as it reads on its disc, without its unit."""
    value = read(holder, spec)
    if spec.words:
        return spec.words[round(value)]
    if spec.octaves:
        return format_frequency(value)
    if spec.signed:
        return values.format_level(value, spec.digits)
    shown = "%.*f" % (spec.digits, value)
    return shown + spec.unit if spec.unit == ":1" else shown


def spoken(holder: object, spec: Parameter) -> str:
    """A knob's value with its unit, as a screen reader says it."""
    if spec.octaves:
        return "%d Hz" % read(holder, spec)
    shown = text(holder, spec)
    if spec.unit in ("", ":1"):
        return shown
    return "%s %s" % (shown, spec.unit)


def format_frequency(freq: float) -> str:
    """A frequency as a plot's scale writes it: 120, 2.8k, 12.5k."""
    if freq < 1000:
        return "%d" % round(freq)
    shown = "%.*f" % (1 if freq >= 10000 else 2, freq / 1000.0)
    return shown.rstrip("0").rstrip(".") + "k"

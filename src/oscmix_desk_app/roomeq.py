"""The room correction of an output: nine bands that set the room right
in which the speakers stand.

The bands are equalizer bands with the same ranges, those the service
declares for the Fireface UCX II (``oscmix_desk/devices.py``); the first
band and the last two offer other types than a peak, as the interface
has it. Whether the correction is on, and its delay, are settings of the
channel. The interface runs it on sixteen output channels at most
(``oscmix_desk/limits.py``). Nothing here knows the toolkit.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from . import curves, knobs
from .knobs import Parameter
from .processing import Band

#: The types each band offers, in the order its key steps through them.
_LOW = (curves.PEAK, curves.LOW_SHELF, curves.HIGH_PASS, curves.LOW_PASS)
_HIGH = (curves.PEAK, curves.HIGH_SHELF, curves.LOW_PASS, curves.HIGH_PASS)
KINDS = (_LOW, *[(curves.PEAK,)] * 6, _HIGH, _HIGH)
#: The type keys of the bands and their handles in the plot.
KEYS = tuple("roomband%dtype" % number for number in range(1, 10))
HANDLES = tuple("room%d" % number for number in range(1, 10))
#: The plot shows this many dB above and below its middle.
RANGE = 15.0
#: The output channels the interface corrects at once, at most.
CHANNELS = 16
#: One step of a band's width at its handle, and a fine one.
Q_STEP = 0.3
Q_FINE = 0.1


def _flat() -> tuple[Band, ...]:
    """The bands a correction starts from: a shelf at either end, peaks
    between them an octave apart, all flat."""
    centres = (40, 80, 160, 320, 640, 1250, 2500, 5000, 10000)
    kinds = (curves.LOW_SHELF, *[curves.PEAK] * 6, curves.HIGH_SHELF, curves.HIGH_SHELF)
    return tuple(Band(kind, freq, q=2.0 if kind == curves.PEAK else 0.7)
                 for kind, freq in zip(kinds, centres, strict=True))


@dataclass(frozen=True)
class RoomEq:
    """The nine bands of an output's room correction."""

    bands: tuple[Band, ...] = _flat()


class Holder(Protocol):
    """What carries a room correction: an output of the mixer."""

    roomeq: RoomEq | None


def _table() -> dict[str, Parameter]:
    table = {}
    for band in range(len(KINDS)):
        name = "roomeq.band%d" % (band + 1)
        table[name + "gain"] = Parameter("roomeq", "gain", -20.0, 20.0, 0.5, "dB", 1, 0.0,
                                         band=band, signed=True)
        table[name + "freq"] = Parameter("roomeq", "freq", 20, 20000, 1, "Hz", octaves=True,
                                         band=band)
        table[name + "q"] = Parameter("roomeq", "q", 0.4, 9.9, 0.1, "", 1, band=band)
    return table


#: The knobs of the nine bands: a gain, a frequency and a width each.
PARAMETERS = _table()
_WORDS = {"gain": "gain", "freq": "frequency", "q": "Q"}


def name(what: str) -> str:
    """What a knob, a type key or a handle of a band is called."""
    if what in PARAMETERS:
        return "Room EQ band %s %s" % (what[11], _WORDS[what[12:]])
    if what in KEYS:
        return "Room EQ band %s type" % what[8]
    if what in HANDLES:
        return "Room EQ band %s" % what[4]
    raise ValueError("no such part of the room correction: %s" % what)


def _passes(kind: str) -> bool:
    return kind in (curves.LOW_PASS, curves.HIGH_PASS)


def _knob(band: int, field: str) -> Parameter:
    return PARAMETERS["roomeq.band%d%s" % (band + 1, field)]


def response(room: RoomEq, at: float) -> float:
    """What the nine bands together do at a frequency, in dB. A band acts
    when it has a gain or is a pass filter."""
    return sum(curves.band_gain(band.kind, band.freq, band.gain, band.q, at)
               for band in room.bands if band.gain != 0.0 or _passes(band.kind))


def gain_for(room: RoomEq, band: int, target: float) -> float:
    """The gain of a band that puts the whole curve at ``target`` dB at
    the band's frequency, in the gain's steps. A pass filter has no gain
    and keeps what it has."""
    chosen = room.bands[band]
    if _passes(chosen.kind):
        return chosen.gain
    spec = _knob(band, "gain")
    low, high = spec.low, spec.high
    for _ in range(24):
        middle = (low + high) / 2.0
        bands = list(room.bands)
        bands[band] = replace(chosen, gain=middle)
        if response(RoomEq(tuple(bands)), chosen.freq) < target:
            low = middle
        else:
            high = middle
    return round((low + high) / 2.0 / spec.step) * spec.step


def next_kind(holder: Holder, band: int) -> None:
    """The type key of a band: the next of the types the band offers."""
    room = _room(holder)
    kinds = KINDS[band]
    bands = list(room.bands)
    following = kinds[(kinds.index(bands[band].kind) + 1) % len(kinds)]
    bands[band] = replace(bands[band], kind=following)
    holder.roomeq = RoomEq(tuple(bands))


def move(holder: Holder, band: int, x: float, y: float) -> None:
    """Put a band's handle at a place of the plot, 0, 0 its top left
    corner and 1, 1 its bottom right one: where it stands sets the band's
    frequency, and its gain is the one that brings the curve to that
    height. A place outside the plot ends at the knobs' ranges."""
    knobs.write(holder, _knob(band, "freq"), curves.place_frequency(x))
    gain = gain_for(_room(holder), band, (0.5 - y) * 2.0 * RANGE)
    knobs.write(holder, _knob(band, "gain"), gain)


def step(holder: Holder, band: int, axis: str, steps: int, fine: bool) -> None:
    """Move a band's handle by keys or by the wheel: "x" its frequency,
    "y" its gain, "z" its width."""
    if axis == "x":
        knobs.step(holder, _knob(band, "freq"), steps, fine)
    elif axis == "y":
        if not _passes(_room(holder).bands[band].kind):
            spec = _knob(band, "gain")
            knobs.write(holder, spec, knobs.read(holder, spec) + steps * 0.5)
    else:
        spec = _knob(band, "q")
        knobs.write(holder, spec,
                    knobs.read(holder, spec) + steps * (Q_FINE if fine else Q_STEP))


def reset(holder: Holder, band: int) -> None:
    """A double-click on a band's handle: its gain back to 0 dB."""
    if not _passes(_room(holder).bands[band].kind):
        knobs.write(holder, _knob(band, "gain"), 0.0)


def _room(holder: Holder) -> RoomEq:
    if holder.roomeq is None:
        raise ValueError("the channel has no room correction")
    return holder.roomeq

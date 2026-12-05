"""The handles in the plots: what a hand does to a band's handle on the
equalizer's curve, to the low cut's tab, to the two thresholds on the
dynamics' curve, and to a band of an output's room correction.

A handle is a second way to the same values the knobs set. A band's
handle sits on the summed curve: where the hand puts it sets the band's
frequency, and its gain is the one that brings the curve to that height.
The low cut's tab and the thresholds move sideways only.
"""

from dataclasses import replace
from typing import Protocol

from . import curves, processing, roomeq


class Holder(processing.Holder, roomeq.Holder, Protocol):
    """What carries the plots a handle stands in: a channel of the mixer."""


BANDS = ("band1", "band2", "band3")
LOW_CUT = "lowcut"
THRESHOLDS = {"comp": "dynamics.compthres", "exp": "dynamics.expthres"}
RATIOS = {"comp": "dynamics.compratio", "exp": "dynamics.expratio"}

#: The equalizer's plot shows this many dB above and below its middle.
EQ_RANGE = 18.0
#: The dynamics' plot runs from this level to full scale, both ways.
DYNAMICS_FLOOR = -60.0
#: One step of a band's width at its handle, and a fine one.
Q_STEP = 0.3
Q_FINE = 0.1
#: One step of the low cut's tab in hertz, and a fine one.
CUT_STEP = 5
CUT_FINE = 1

_NAMES = {"band1": "EQ band 1", "band2": "EQ band 2", "band3": "EQ band 3",
          "lowcut": "low cut", "comp": "compressor", "exp": "expander"}


def name(handle: str) -> str:
    """What a handle is called."""
    if handle in roomeq.HANDLES:
        return roomeq.name(handle)
    return _NAMES[handle]


def exists(holder: Holder, handle: str) -> bool:
    """Whether the channel has the plot this handle stands in."""
    if handle in roomeq.HANDLES:
        return holder.roomeq is not None
    if handle not in _NAMES:
        raise ValueError("no such handle: %s" % handle)
    if handle in THRESHOLDS:
        return holder.dynamics is not None
    if handle == LOW_CUT:
        return holder.lowcut is not None
    return holder.eq is not None


def move(holder: Holder, handle: str, x: float, y: float) -> None:
    """Put a handle at a place of its plot: 0, 0 is the top left corner
    and 1, 1 the bottom right one."""
    x = max(0.0, min(1.0, x))
    y = max(0.0, min(1.0, y))
    if handle in roomeq.HANDLES:
        roomeq.move(holder, roomeq.HANDLES.index(handle), x, y)
    elif handle in THRESHOLDS:
        processing.write(holder, THRESHOLDS[handle], DYNAMICS_FLOOR * (1.0 - x))
    elif handle == LOW_CUT:
        processing.write(holder, "lowcut.freq", curves.place_frequency(x))
    else:
        band = BANDS.index(handle)
        processing.write(holder, "eq.band%dfreq" % (band + 1), curves.place_frequency(x))
        eq = holder.eq
        if eq is None:
            return
        # Moving a band means hearing it: the equalizer comes on.
        eq = replace(eq, on=True)
        gain = processing.gain_for(eq, holder.lowcut, band, (0.5 - y) * 2.0 * EQ_RANGE)
        holder.eq = eq
        processing.write(holder, "eq.band%dgain" % (band + 1), gain)


def step(holder: Holder, handle: str, axis: str, steps: int, fine: bool) -> None:
    """Move a handle by keys or by the wheel.

    ``axis`` is "x" for the arrow keys left and right, "y" for up and
    down, and "z" for the wheel and the page keys: a band's width, a
    threshold's ratio, the low cut's frequency.
    """
    if handle in roomeq.HANDLES:
        roomeq.step(holder, roomeq.HANDLES.index(handle), axis, steps, fine)
    elif handle in THRESHOLDS:
        path = THRESHOLDS[handle] if axis == "x" else RATIOS[handle]
        processing.step(holder, path, steps, fine)
    elif handle == LOW_CUT:
        freq = processing.read(holder, "lowcut.freq")
        processing.write(holder, "lowcut.freq", freq + steps * (CUT_FINE if fine else CUT_STEP))
    else:
        band = BANDS.index(handle) + 1
        if axis == "x":
            processing.step(holder, "eq.band%dfreq" % band, steps, fine)
        elif axis == "y":
            if _has_gain(holder, band - 1):
                gain = processing.read(holder, "eq.band%dgain" % band)
                processing.write(holder, "eq.band%dgain" % band, gain + steps * 0.5)
        else:
            width = processing.read(holder, "eq.band%dq" % band)
            processing.write(holder, "eq.band%dq" % band,
                             width + steps * (Q_FINE if fine else Q_STEP))


def reset(holder: Holder, handle: str) -> None:
    """A double-click on a band's handle: its gain back to 0 dB. A pass
    filter has no gain to return to, and the other handles no neutral place."""
    if handle in roomeq.HANDLES:
        roomeq.reset(holder, roomeq.HANDLES.index(handle))
    elif handle in BANDS and _has_gain(holder, BANDS.index(handle)):
        processing.write(holder, "eq.band%dgain" % (BANDS.index(handle) + 1), 0.0)


def _has_gain(holder: Holder, band: int) -> bool:
    eq = holder.eq
    return eq is not None and eq.bands[band].kind not in (curves.LOW_PASS, curves.HIGH_PASS)

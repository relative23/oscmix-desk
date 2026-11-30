"""The curves the channel panels draw: what an equalizer band, a low cut
and a compressor do to a signal.

The equalizer's formulas are those oscmix-gtk draws its curve with: the
magnitude of each filter over frequency, independent of the sample rate.
The device does the filtering; these curves only show what was set, so
they are a picture of the settings, not a measurement of the sound.
Nothing here knows the toolkit or the mixer.
"""

import math

PEAK = "Peak"
LOW_SHELF = "Low Shelf"
HIGH_SHELF = "High Shelf"
LOW_PASS = "Low Pass"  # noqa: S105 -- a type of filter
HIGH_PASS = "High Pass"  # noqa: S105 -- a type of filter

#: A plot of the equalizer runs over three decades.
LOWEST = 20.0
HIGHEST = 20000.0

#: What sets the corner of a low cut of each steepness, so that every one
#: of them lets through half the power at its frequency.
_CUT_CORNERS = (1.0, 0.655, 0.528, 0.457)


def band_gain(kind: str, freq: float, gain: float, q: float, at: float) -> float:
    """What one band does to the level at a frequency, in dB.

    A pass filter has no gain of its own: ``gain`` is ignored for it.
    """
    amount = math.pow(10.0, gain / 40.0)
    width = 1.0 / (q * q)
    centre, here = freq * freq, at * at
    low, high = centre * centre, here * here
    if kind == PEAK:
        above = low + (width * amount * amount - 2.0) * centre * here + high
        below = low + (width / (amount * amount) - 2.0) * centre * here + high
    elif kind == LOW_PASS:
        above = low
        below = low + (width - 2.0) * centre * here + high
    elif kind == HIGH_PASS:
        above = high
        below = low + (width - 2.0) * centre * here + high
    elif kind == LOW_SHELF:
        above = amount * amount * low + amount * (width - 2.0) * centre * here + high
        below = low / (amount * amount) + (width - 2.0) / amount * centre * here + high
    elif kind == HIGH_SHELF:
        square = amount * amount
        above = (square * low + square * amount * (width - 2.0) * centre * here
                 + square * square * high)
        below = square * low + amount * (width - 2.0) * centre * here + high
    else:
        raise ValueError("no such band type: %s" % kind)
    return 10.0 * math.log10(above / below)


def low_cut_gain(freq: float, slope: int, at: float) -> float:
    """What a low cut does to the level at a frequency, in dB.

    ``slope`` is the device's index from 0 to 3, drawn as 6, 12, 18 and
    24 dB per octave as oscmix-gtk draws it.
    """
    order = slope + 1
    corner = _CUT_CORNERS[slope] * freq
    part = at * at / (at * at + corner * corner)
    return 10.0 * order * math.log10(part)


def frequency_place(freq: float) -> float:
    """Where a frequency stands on a plot's width: 0 at 20 Hz, 1 at 20 kHz."""
    return math.log10(freq / LOWEST) / math.log10(HIGHEST / LOWEST)


def place_frequency(place: float) -> float:
    """The frequency at a place on a plot's width."""
    place = max(0.0, min(1.0, place))
    return LOWEST * math.pow(HIGHEST / LOWEST, place)


def transfer(level: float, compthres: float, compratio: float, expthres: float,
             expratio: float, gain: float) -> float:
    """The level that leaves the dynamics for a level that enters, in dB.

    Above the compressor's threshold the level rises by one part in
    ``compratio``; below the expander's it falls ``expratio`` times as
    fast; ``gain`` is added to all of it.
    """
    out = level
    if level > compthres:
        out = compthres + (level - compthres) / compratio
    if level < expthres:
        out = expthres + (level - expthres) * expratio
    return out + gain

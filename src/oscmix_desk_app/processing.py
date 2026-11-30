"""What a channel does to its signal and how it is set up: the equalizer,
the low cut, the dynamics, the auto level and the channel's own settings.

Each of them is a value that never changes; a control that asks for a
change gets a new one. So an undo step or a snapshot keeps a channel's
whole state by holding on to these values, and two states are the same
exactly when they compare equal.

Every knob of a panel is a row of ``PARAMETERS``: its range, its steps,
how it reads. The ranges are those the service declares for the
Fireface UCX II (``oscmix_desk/devices.py``), and the names are the
service's option names, so a panel and a desk file speak of one thing in
one word. Nothing here knows the toolkit.
"""

import math
from dataclasses import dataclass, replace
from typing import Protocol

from . import curves, values
from .values import SILENT

#: The types each of the three bands offers, in the order its key steps
#: through them. The middle band is a peak filter and nothing else.
BAND_KINDS = (
    (curves.PEAK, curves.LOW_SHELF, curves.HIGH_PASS, curves.LOW_PASS),
    (curves.PEAK,),
    (curves.PEAK, curves.HIGH_SHELF, curves.LOW_PASS, curves.HIGH_PASS),
)
#: Settings of the equalizer to start from: a gain and a frequency per band.
PRESETS = {
    "Flat": ((0.0, 100), (0.0, 1000), (0.0, 8000)),
    "Vocal presence": ((-2.5, 120), (3.0, 2800), (2.0, 9500)),
    "Guitar DI": ((1.5, 90), (-3.5, 650), (1.0, 6000)),
    "Warmth": ((2.0, 150), (-1.0, 500), (-1.5, 7000)),
}
#: The steepness a low cut's index is drawn with, in dB per octave.
SLOPES = (6, 12, 18, 24)
CROSSFEEDS = ("off", "1", "2", "3", "4", "5")
#: The FX send and return end at -65 dB; at that end they are off.
FX_FLOOR = -65.0


@dataclass(frozen=True)
class Band:
    kind: str
    freq: int
    gain: float = 0.0
    q: float = 0.7


@dataclass(frozen=True)
class Eq:
    on: bool = False
    bands: tuple[Band, Band, Band] = (
        Band(curves.LOW_SHELF, 100), Band(curves.PEAK, 1000, q=1.0),
        Band(curves.HIGH_SHELF, 8000))


@dataclass(frozen=True)
class LowCut:
    on: bool = False
    freq: int = 80
    slope: int = 1


@dataclass(frozen=True)
class Dynamics:
    on: bool = False
    gain: float = 0.0
    attack: int = 10
    release: int = 200
    compthres: float = -18.0
    compratio: float = 3.0
    expthres: float = -60.0
    expratio: float = 1.5


@dataclass(frozen=True)
class AutoLevel:
    on: bool = False
    maxgain: float = 12.0
    headroom: float = 6.0
    risetime: float = 1.0


@dataclass(frozen=True)
class Settings:
    """A channel's own settings. A switch that is None does not exist on
    the channel; ``reflevels`` names the reference levels it offers."""

    fx: float = SILENT
    autoset: bool | None = None
    hiz: bool | None = None
    msproc: bool = False
    loopback: bool = False
    roomeq: bool = False
    roomdelay: float = 0.0
    volumecal: float = 0.0
    crossfeed: int = 0
    reflevel: str = ""
    reflevels: tuple[str, ...] = ()


class Holder(Protocol):
    """What carries a channel's processing: the mixer's channel."""

    settings: Settings
    eq: Eq | None
    lowcut: LowCut | None
    dynamics: Dynamics | None
    autolevel: AutoLevel | None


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


def _table() -> dict[str, Parameter]:
    table = {
        "fx": Parameter("settings", "fx", FX_FLOOR, 0.0, 0.1, "dB", 1, SILENT, signed=True),
        "volumecal": Parameter("settings", "volumecal", -24.0, 3.0, 0.05, "dB", 2, 0.0,
                               signed=True),
        "roomdelay": Parameter("settings", "roomdelay", 0.0, 42.0, 0.05, "ms", 2, 0.0),
        "lowcut.freq": Parameter("lowcut", "freq", 20, 500, 1, "Hz"),
        "lowcut.slope": Parameter("lowcut", "slope", 0, 3, 1, "dB/oct"),
        "dynamics.gain": Parameter("dynamics", "gain", -30.0, 30.0, 0.5, "dB", 1, 0.0,
                                   signed=True),
        "dynamics.attack": Parameter("dynamics", "attack", 0, 200, 1, "ms"),
        "dynamics.release": Parameter("dynamics", "release", 100, 999, 1, "ms"),
        "dynamics.compthres": Parameter("dynamics", "compthres", -60.0, 0.0, 0.5, "dB", 1,
                                        signed=True),
        "dynamics.compratio": Parameter("dynamics", "compratio", 1.0, 10.0, 0.1, ":1", 1),
        "dynamics.expthres": Parameter("dynamics", "expthres", -99.0, 20.0, 1.0, "dB", 1,
                                       signed=True),
        "dynamics.expratio": Parameter("dynamics", "expratio", 1.0, 10.0, 0.1, ":1", 1),
        "autolevel.maxgain": Parameter("autolevel", "maxgain", 0.0, 18.0, 0.5, "dB", 1,
                                       signed=True),
        "autolevel.headroom": Parameter("autolevel", "headroom", 3.0, 12.0, 0.5, "dB", 1,
                                        signed=True),
        "autolevel.risetime": Parameter("autolevel", "risetime", 0.1, 9.9, 0.1, "s", 1),
    }
    for band in range(3):
        name = "eq.band%d" % (band + 1)
        table[name + "gain"] = Parameter("eq", "gain", -20.0, 20.0, 0.5, "dB", 1, 0.0,
                                         band=band, signed=True)
        table[name + "freq"] = Parameter("eq", "freq", 20, 20000, 1, "Hz", octaves=True,
                                         band=band)
        table[name + "q"] = Parameter("eq", "q", 0.4, 9.9, 0.1, "", 1, band=band)
    return table


PARAMETERS = _table()
#: The switches of a panel, by the name a key sends: where each one lives.
SWITCHES = {
    "eq": ("eq", "on"), "lowcut": ("lowcut", "on"), "dynamics": ("dynamics", "on"),
    "autolevel": ("autolevel", "on"), "autoset": ("settings", "autoset"),
    "hi-z": ("settings", "hiz"), "msproc": ("settings", "msproc"),
    "loopback": ("settings", "loopback"), "roomeq": ("settings", "roomeq"),
}


#: What each knob and each switch is called: in a step of the history, and
#: by a screen reader after the channel's name.
_NAMES = {
    "volumecal": "volume calibration", "roomdelay": "room delay",
    "lowcut.freq": "low cut frequency", "lowcut.slope": "low cut slope",
    "dynamics.gain": "dynamics gain", "dynamics.attack": "attack",
    "dynamics.release": "release", "dynamics.compthres": "compressor threshold",
    "dynamics.compratio": "compressor ratio", "dynamics.expthres": "expander threshold",
    "dynamics.expratio": "expander ratio", "autolevel.maxgain": "auto level max gain",
    "autolevel.headroom": "auto level headroom", "autolevel.risetime": "auto level rise time",
    "eq": "EQ", "lowcut": "low cut", "dynamics": "dynamics", "autolevel": "auto level",
    "autoset": "AutoSet", "hi-z": "Hi-Z", "msproc": "M/S", "loopback": "loopback",
    "roomeq": "Room EQ", "reflevel": "reference level", "crossfeed": "crossfeed",
    "preset": "EQ preset",
}
_BAND_WORDS = {"gain": "gain", "freq": "frequency", "q": "Q", "type": "type"}


def name(what: str, row: str = "input") -> str:
    """What a knob, a switch or a choice is called. The FX knob is a send
    on an input and a return on an output."""
    if what == "fx":
        return "FX return" if row == "output" else "FX send"
    if what.startswith("eq.band"):
        return "EQ band %s %s" % (what[7], _BAND_WORDS[what[8:]])
    if what.startswith("band") and what.endswith("type"):
        return "EQ band %s type" % what[4]
    return _NAMES[what]


def read(holder: Holder, path: str) -> float:
    """The value of a knob."""
    spec = PARAMETERS[path]
    family = getattr(holder, spec.family)
    if spec.band is not None:
        family = family.bands[spec.band]
    return float(getattr(family, spec.field))


def write(holder: Holder, path: str, value: float) -> None:
    """Set a knob to a value: clamped to its range and laid on its steps."""
    spec = PARAMETERS[path]
    if value != SILENT:
        value = max(spec.low, min(spec.high, value))
        value = round(round(value / spec.step) * spec.step, 4)
    if path == "fx" and value <= FX_FLOOR:
        value = SILENT
    family = getattr(holder, spec.family)
    kept: float | int = round(value) if spec.step == 1 else value
    if spec.band is None:
        setattr(holder, spec.family, replace(family, **{spec.field: kept}))
        return
    bands = list(family.bands)
    bands[spec.band] = replace(bands[spec.band], **{spec.field: kept})
    setattr(holder, spec.family, replace(family, bands=tuple(bands)))


def position(holder: Holder, path: str) -> float:
    """Where a knob stands on its way, from 0 to 1."""
    spec = PARAMETERS[path]
    value = read(holder, path)
    if value == SILENT:
        return 0.0
    if spec.octaves:
        return math.log(value / spec.low) / math.log(spec.high / spec.low)
    return (value - spec.low) / (spec.high - spec.low)


def turn(holder: Holder, path: str, place: float) -> None:
    """Set a knob from its position, 0 at the left end to 1."""
    spec = PARAMETERS[path]
    place = max(0.0, min(1.0, place))
    if spec.octaves:
        write(holder, path, spec.low * math.pow(spec.high / spec.low, place))
    else:
        write(holder, path, spec.low + place * (spec.high - spec.low))


def step(holder: Holder, path: str, steps: int, fine: bool) -> None:
    """Move a knob by steps of the wheel or of an arrow key.

    One step is about a sixtieth of the way; a fine one is the smallest
    the value can take. A frequency moves by a twelfth of an octave, and
    by a forty-eighth when fine, and always by at least one hertz.
    """
    spec = PARAMETERS[path]
    value = read(holder, path)
    if spec.octaves:
        moved = float(round(value * math.pow(2.0, steps / (48.0 if fine else 12.0))))
        if moved == value:
            moved = value + (1 if steps > 0 else -1)
        write(holder, path, moved)
        return
    one = spec.step
    if not fine:
        one *= max(1, round((spec.high - spec.low) / spec.step / 60.0))
    # A knob that is off stands at its lower end: the first step up leaves it.
    start = spec.low if value == SILENT else value
    write(holder, path, start + steps * one)


def reset(holder: Holder, path: str) -> None:
    """A double-click on a knob: its neutral value, where it has one."""
    spec = PARAMETERS[path]
    if spec.neutral is not None:
        write(holder, path, spec.neutral)


def text(holder: Holder, path: str) -> str:
    """A knob's value as it reads on its disc, without its unit."""
    spec = PARAMETERS[path]
    value = read(holder, path)
    if path == "lowcut.slope":
        # The device takes an index; which steepness each index means was
        # not measured on the hardware, so the number carries a question mark.
        return "%d?" % SLOPES[round(value)]
    if spec.octaves:
        return format_frequency(value)
    if spec.signed:
        return values.format_level(value, spec.digits)
    shown = "%.*f" % (spec.digits, value)
    return shown + spec.unit if spec.unit == ":1" else shown


def spoken(holder: Holder, path: str) -> str:
    """A knob's value with its unit, as a screen reader says it."""
    spec = PARAMETERS[path]
    if spec.octaves:
        return "%d Hz" % read(holder, path)
    shown = text(holder, path)
    if spec.unit in ("", ":1"):
        return shown
    return "%s %s" % (shown, spec.unit)


def format_frequency(freq: float) -> str:
    """A frequency as a plot's scale writes it: 120, 2.8k, 12.5k."""
    if freq < 1000:
        return "%d" % round(freq)
    shown = "%.*f" % (1 if freq >= 10000 else 2, freq / 1000.0)
    return shown.rstrip("0").rstrip(".") + "k"


def switch(holder: Holder, name: str) -> None:
    """Press a switch of a panel: on becomes off and off on."""
    family, field = SWITCHES[name]
    part = getattr(holder, family)
    if part is None or getattr(part, field) is None:
        raise ValueError("no such switch on this channel: %s" % name)
    setattr(holder, family, replace(part, **{field: not getattr(part, field)}))


def next_kind(holder: Holder, band: int) -> None:
    """The type key of a band: the next of the types the band offers."""
    eq = holder.eq
    if eq is None:
        raise ValueError("the channel has no equalizer")
    kinds = BAND_KINDS[band]
    bands = list(eq.bands)
    following = kinds[(kinds.index(bands[band].kind) + 1) % len(kinds)]
    bands[band] = replace(bands[band], kind=following)
    holder.eq = replace(eq, bands=(bands[0], bands[1], bands[2]))


def apply_preset(holder: Holder, name: str) -> None:
    """Set the bands' gains and frequencies from a preset and switch the
    equalizer on; types and widths stay as they are."""
    eq = holder.eq
    if eq is None:
        raise ValueError("the channel has no equalizer")
    first, second, third = (replace(band, gain=gain, freq=freq) for band, (gain, freq)
                            in zip(eq.bands, PRESETS[name], strict=True))
    holder.eq = Eq(True, (first, second, third))


def choose(holder: Holder, what: str, choice: int) -> None:
    """Take one of a list: a reference level or a crossfeed."""
    settings = holder.settings
    if what == "reflevel":
        holder.settings = replace(settings, reflevel=settings.reflevels[choice])
    elif what == "crossfeed":
        holder.settings = replace(settings, crossfeed=max(0, min(len(CROSSFEEDS) - 1, choice)))
    else:
        raise ValueError("no such choice: %s" % what)


def response(eq: Eq, lowcut: LowCut | None, at: float) -> float:
    """What equalizer and low cut together do at a frequency, in dB.

    A band acts when it has a gain or is a pass filter; while the
    equalizer is off only the low cut is left.
    """
    level = 0.0
    if eq.on:
        for band in eq.bands:
            if band.gain != 0.0 or band.kind in (curves.LOW_PASS, curves.HIGH_PASS):
                level += curves.band_gain(band.kind, band.freq, band.gain, band.q, at)
    if lowcut is not None and lowcut.on:
        level += curves.low_cut_gain(lowcut.freq, lowcut.slope, at)
    return level


def gain_for(eq: Eq, lowcut: LowCut | None, band: int, target: float) -> float:
    """The gain of a band that puts the whole curve at ``target`` dB at the
    band's frequency, in the gain's steps.

    A handle in the plot sits on the summed curve, so dragging it asks for
    this. A shelf reaches half its gain at its corner and moves twice as
    far; a pass filter has no gain and keeps what it has.
    """
    chosen = eq.bands[band]
    if chosen.kind in (curves.LOW_PASS, curves.HIGH_PASS):
        return chosen.gain
    spec = PARAMETERS["eq.band1gain"]
    low, high = spec.low, spec.high
    for _ in range(24):
        middle = (low + high) / 2.0
        bands = list(eq.bands)
        bands[band] = replace(chosen, gain=middle)
        tried = Eq(True, (bands[0], bands[1], bands[2]))
        if response(tried, lowcut, chosen.freq) < target:
            low = middle
        else:
            high = middle
    return round((low + high) / 2.0 / spec.step) * spec.step

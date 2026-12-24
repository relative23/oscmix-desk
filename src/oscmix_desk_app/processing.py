"""What a channel does to its signal and how it is set up: the equalizer,
the low cut, the dynamics, the auto level and the channel's own settings.

Each of them is a value that never changes; a control that asks for a
change gets a new one. So an undo step or a snapshot keeps a channel's
whole state by holding on to these values, and two states are the same
exactly when they compare equal.

Every knob of a panel is a row of ``PARAMETERS``: its range, its steps,
how it reads; ``knobs`` holds the laws a row follows. The ranges are
those the service declares for the Fireface UCX II
(``oscmix_desk/devices.py``), and the names are the service's option
names, so a panel and a desk file speak of one thing in one word.
Nothing here knows the toolkit.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from . import curves, knobs
from .knobs import Parameter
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
#: The steepness of a low cut by the device's index, in dB per octave,
#: as measured on the UCX II (``_LOWCUT_OPTIONS`` in ``oscmix_desk/devices.py``).
SLOPES = (6, 12, 18, 24)
CROSSFEEDS = ("off", "1", "2", "3", "4", "5")
#: How many tracks of a take a channel can be given one of.
TRACKS = 60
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


@dataclass(frozen=True)
class Play:
    """The tracks of a take the interface's recorder plays on a strip, one
    for each of its channels; 0 plays none. A single channel has the first."""

    first: int = 0
    second: int = 0

    def text(self, width: int) -> str:
        """How the tracks read: "off", "5", and "5/6" for a pair."""
        said = (self.first, self.second)[:width]
        if not any(said):
            return "off"
        return "/".join(str(track) if track else "-" for track in said)

    def following(self, width: int) -> "Play":
        """The tracks once a hand has set the first: a pair's second
        channel plays the one after it."""
        first = min(self.first, TRACKS + 1 - width)
        return Play(first, first + 1 if first and width == 2 else 0)


class Holder(Protocol):
    """What carries a channel's processing: the mixer's channel."""

    settings: Settings
    eq: Eq | None
    lowcut: LowCut | None
    dynamics: Dynamics | None
    autolevel: AutoLevel | None
    play: Play | None


def _table() -> dict[str, Parameter]:
    table = {
        "fx": Parameter("settings", "fx", FX_FLOOR, 0.0, 0.1, "dB", 1, SILENT, signed=True,
                        off_at_low=True),
        "volumecal": Parameter("settings", "volumecal", -24.0, 3.0, 0.05, "dB", 2, 0.0,
                               signed=True),
        "roomdelay": Parameter("settings", "roomdelay", 0.0, 42.0, 0.05, "ms", 2, 0.0),
        "playchan": Parameter("play", "first", 0, TRACKS, 1, neutral=0),
        "lowcut.freq": Parameter("lowcut", "freq", 20, 500, 1, "Hz"),
        "lowcut.slope": Parameter("lowcut", "slope", 0, 3, 1, "dB/oct",
                                  words=tuple(str(slope) for slope in SLOPES)),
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
    "volumecal": "volume calibration", "roomdelay": "room delay", "playchan": "play track",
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
    return knobs.read(holder, PARAMETERS[path])


def write(holder: Holder, path: str, value: float) -> None:
    """Set a knob to a value: clamped to its range and laid on its steps."""
    knobs.write(holder, PARAMETERS[path], value)


def position(holder: Holder, path: str) -> float:
    """Where a knob stands on its way, from 0 to 1."""
    return knobs.position(holder, PARAMETERS[path])


def turn(holder: Holder, path: str, place: float) -> None:
    """Set a knob from its position, 0 at the left end to 1."""
    knobs.turn(holder, PARAMETERS[path], place)


def step(holder: Holder, path: str, steps: int, fine: bool) -> None:
    """Move a knob by steps of the wheel or of an arrow key."""
    knobs.step(holder, PARAMETERS[path], steps, fine)


def reset(holder: Holder, path: str) -> None:
    """A double-click on a knob: its neutral value, where it has one."""
    knobs.reset(holder, PARAMETERS[path])


def text(holder: Holder, path: str) -> str:
    """A knob's value as it reads on its disc, without its unit."""
    return knobs.text(holder, PARAMETERS[path])


def spoken(holder: Holder, path: str) -> str:
    """A knob's value with its unit, as a screen reader says it."""
    return knobs.spoken(holder, PARAMETERS[path])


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

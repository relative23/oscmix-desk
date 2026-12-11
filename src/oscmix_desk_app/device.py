"""What the interface says of itself.

Its clock, the options of the box and its DSP are no part of the mix.
They describe an installation: the desk's file sets them, the interface
reports them, and the app shows what was reported and writes none of
them. A value the interface has not said is not known, which is not the
same as off. Nothing here knows the toolkit, the mixer or the line.
"""

from collections.abc import Mapping
from typing import NamedTuple

Args = tuple[float | int | str, ...]

#: How a value reads that the interface has not said, or has said in a
#: way that is none of its path's.
UNKNOWN = "Not reported"


class Fact(NamedTuple):
    """One thing the interface says of itself: its path, the word before
    it in its card, and how its value reads: the words of a list by their
    place, or "switch", "rate", "percent" or "number". ``name`` is what
    it is called where the word alone does not say it."""

    path: str
    label: str
    reads: tuple[str, ...] | str
    name: str = ""


_RATE = Fact("/clock/samplerate", "Sample rate", "rate")
#: The cards of the device window, and what each holds, in order.
CARDS: dict[str, tuple[Fact, ...]] = {
    "clock": (
        Fact("/clock/source", "Source", ("Internal", "Word Clock", "SPDIF", "AES", "Optical"),
             "Clock source"),
        _RATE,
        Fact("/clock/wckout", "Word clock out", "switch"),
        Fact("/clock/wckterm", "Word clock termination", "switch"),
        Fact("/clock/wcksingle", "Word clock single speed", "switch"),
    ),
    "hardware": (
        Fact("/hardware/opticalout", "Optical out", ("ADAT", "SPDIF")),
        Fact("/hardware/spdifout", "SPDIF format", ("Consumer", "Professional")),
        Fact("/hardware/ccmode", "Class-compliant mode", "switch"),
        Fact("/hardware/ccmix", "Class-compliant mix",
             ("TotalMix App", "6ch + phones", "8ch", "20ch")),
        Fact("/hardware/standalonearc", "Standalone ARC", ("Volume", "1s Op", "Normal")),
        Fact("/hardware/standalonemidi", "Standalone MIDI", "switch"),
        Fact("/hardware/lockkeys", "Lock keys", ("Off", "Keys", "All")),
        Fact("/hardware/remapkeys", "Remap keys", "switch"),
    ),
    "dsp": (
        Fact("/hardware/dspvers", "Version", "number", "DSP version"),
        Fact("/hardware/dspload", "Load", "percent", "DSP load"),
    ),
}


def said(seen: Mapping[str, Args]) -> dict[str, Args]:
    """Of everything an interface reported, what it says of itself."""
    return {fact.path: seen[fact.path]
            for facts in CARDS.values() for fact in facts if fact.path in seen}


def text(fact: Fact, known: Mapping[str, Args]) -> str:
    """How a fact reads in the window."""
    args = known.get(fact.path)
    value = args[0] if args else None
    if not isinstance(value, int):
        return UNKNOWN
    if isinstance(fact.reads, tuple):
        return fact.reads[value] if 0 <= value < len(fact.reads) else UNKNOWN
    if fact.reads == "switch":
        return "On" if value else "Off"
    if fact.reads == "rate":
        return "%g kHz" % (value / 1000.0) if value > 0 else UNKNOWN
    return "%d %%" % value if fact.reads == "percent" else str(value)


def rate(known: Mapping[str, Args]) -> str:
    """The sample rate as the status bar says it (48 kHz, 44.1 kHz), or
    nothing where it is not known."""
    words = text(_RATE, known)
    return "" if words == UNKNOWN else words

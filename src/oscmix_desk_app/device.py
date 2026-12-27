"""What the interface says of itself.

Its clock, the options of the box and its DSP are no part of the mix.
They describe an installation: the interface reports them, and the desk's
file or a hand in the device window sets those that can be set. A value
the interface has not said is not known, which is not the same as off.
Nothing here knows the toolkit, the mixer or the line.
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
FACTS = {fact.path: fact for facts in CARDS.values() for fact in facts}
#: What the interface only says: the rate follows the clock and the stream,
#: the mode is a choice at its front panel.
TOLD = ("/clock/samplerate", "/hardware/ccmode", "/hardware/dspvers", "/hardware/dspload")
SETTABLE = tuple(path for path in FACTS if path not in TOLD)

#: What is asked before a value that can stop or change the sound, with a
#: place for the value, and what to know then. A value that goes back to
#: the first of its list is set without a word.
_ASKED = {
    "/clock/source": "Take the clock from %s?",
    "/hardware/opticalout": "Send %s at the optical output?",
    "/hardware/ccmix": "Play by the preset %s?",
}
_CAUTIONS = {
    "/clock/source": "Without a clock at that input the sound stops or crackles until another "
                     "source is chosen.",
    "/hardware/opticalout": "What is connected there has to take that format.",
    "/hardware/ccmix": "The interface then maps the playback channels by itself, and the playback "
                       "sends set here may not act.",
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


def words(path: str) -> tuple[str, ...]:
    """The values an option takes, in the order of their places."""
    reads = FACTS[path].reads
    return reads if isinstance(reads, tuple) else ("Off", "On")


def lacks(path: str, place: int, known: Mapping[str, Args]) -> str:
    """Why a value cannot be set, or nothing."""
    if path not in SETTABLE or not 0 <= place < len(words(path)):
        return "The interface has no such value"
    fact = FACTS[path]
    if text(fact, known) == UNKNOWN:
        return "%s: the interface has not reported it" % (fact.name or fact.label)
    return ""


def caution(path: str, place: int) -> str:
    """What to know before a value is set, or nothing."""
    return _CAUTIONS.get(path, "") if place else ""


def question(path: str, place: int) -> str:
    """What is asked before a value is set, or nothing."""
    known = caution(path, place)
    return "%s %s" % (_ASKED[path] % words(path)[place], known) if known else ""


def reported(path: str, place: int) -> Args:
    """A value as the interface reports it: a list's place with its word."""
    reads = FACTS[path].reads
    return (place, reads[place]) if isinstance(reads, tuple) else (place,)


def done(path: str, place: int) -> str:
    """What the app says once it has asked for a value."""
    fact = FACTS[path]
    return "%s: %s" % (fact.name or fact.label, words(path)[place])


def standing(name: str, state: str, busy: bool, known: Mapping[str, Args]) -> str:
    """What the status bar says of an interface that is there."""
    if state == "reading":
        return "%s: reading its state" % name
    if busy:
        return "%s: a desk operation is setting it, changes wait" % name
    speed = rate(known)
    return "%s \u00b7 %s" % (name, speed) if speed else name


def rate(known: Mapping[str, Args]) -> str:
    """The sample rate as the status bar says it (48 kHz, 44.1 kHz), or
    nothing where it is not known."""
    words = text(_RATE, known)
    return "" if words == UNKNOWN else words

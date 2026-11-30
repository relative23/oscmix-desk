"""The interface's two effects: one reverb and one echo for the whole desk.

Inputs send to them with their FX send, outputs take them back with
their FX return. Each effect is a value that never changes; a control
that asks for a change gets a new one, as with a channel's processing.

The names are the service's option names. Where the service declares a
range (``oscmix_desk/devices.py``: the echo's delay and volume, both
widths, the reverb's smoothness) it is that range. For the other values
the backend names no bounds; their ranges are those the controls of
both upstream interfaces have (oscmix 89ed835, ``gtk/oscmix.ui`` and
``web/index.html``), read from the sources and not measured on the
interface. Nothing here knows the toolkit.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from .knobs import Parameter

REVERB_TYPES = ("Small Room", "Medium Room", "Large Room", "Walls", "Shorty", "Attack",
                "Swagger", "Old School", "Echoistic", "8plus9", "Grand Wide", "Thicker",
                "Envelope", "Gated", "Space")
ECHO_TYPES = ("Stereo Echo", "Stereo Cross", "Pong Echo")
ECHO_HIGHCUTS = ("Off", "16kHz", "12kHz", "8kHz", "4kHz", "2kHz")

#: The reverb's values in the order a short panel takes them: what shapes
#: the room first, the filters after it.
QUICK = ("roomscale", "time", "attack", "hold", "release", "predelay", "lowcut",
         "highcut", "highdamp", "smooth", "width")
#: How many of them a panel shows beside the volume.
QUICK_COUNT = 5


@dataclass(frozen=True)
class Reverb:
    on: bool = False
    kind: str = REVERB_TYPES[0]
    predelay: int = 0
    lowcut: int = 20
    highcut: int = 20000
    highdamp: int = 20000
    attack: int = 5
    hold: int = 5
    release: int = 5
    smooth: int = 0
    roomscale: float = 1.0
    time: float = 0.1
    width: float = 1.0
    volume: float = 0.0


@dataclass(frozen=True)
class Echo:
    on: bool = False
    kind: str = ECHO_TYPES[0]
    delay: float = 0.0
    feedback: int = 0
    highcut: str = ECHO_HIGHCUTS[0]
    width: float = 1.0
    volume: float = 0.0


class Holder(Protocol):
    """What carries the effects: the mixer."""

    reverb: Reverb
    echo: Echo


def _table() -> dict[str, Parameter]:
    table = {
        "reverb.predelay": Parameter("reverb", "predelay", 0, 999, 1, "ms"),
        "reverb.lowcut": Parameter("reverb", "lowcut", 20, 500, 1, "Hz"),
        # The backend holds both in whole hertz; the knob moves in the
        # hundreds both upstream interfaces step by.
        "reverb.highcut": Parameter("reverb", "highcut", 2000, 20000, 100, "Hz", octaves=True),
        "reverb.highdamp": Parameter("reverb", "highdamp", 2000, 20000, 100, "Hz",
                                     octaves=True),
        "reverb.attack": Parameter("reverb", "attack", 5, 400, 1, "ms"),
        "reverb.hold": Parameter("reverb", "hold", 5, 400, 1, "ms"),
        "reverb.release": Parameter("reverb", "release", 5, 400, 1, "ms"),
        "reverb.smooth": Parameter("reverb", "smooth", 0, 100, 1),
        "reverb.roomscale": Parameter("reverb", "roomscale", 0.5, 3.0, 0.01, "", 2),
        "reverb.time": Parameter("reverb", "time", 0.1, 4.9, 0.1, "s", 1),
        "reverb.width": Parameter("reverb", "width", 0.0, 1.0, 0.01, "", 2),
        "echo.delay": Parameter("echo", "delay", 0.0, 2.0, 0.001, "s", 3),
        "echo.feedback": Parameter("echo", "feedback", 0, 100, 1),
        "echo.width": Parameter("echo", "width", 0.0, 1.0, 0.01, "", 2),
    }
    # A volume ends at -65 dB and is never silence: the control socket
    # refuses a level that is not finite.
    for effect in ("reverb", "echo"):
        table[effect + ".volume"] = Parameter(effect, "volume", -65.0, 6.0, 0.1, "dB", 1,
                                              signed=True)
    return table


PARAMETERS = _table()
#: What a list of an effect sets, and the choices it offers.
CHOICES = {
    "reverb.type": ("reverb", "kind", REVERB_TYPES),
    "echo.type": ("echo", "kind", ECHO_TYPES),
    "echo.highcut": ("echo", "highcut", ECHO_HIGHCUTS),
}
_CAPTIONS = {
    "predelay": "Pre-delay", "lowcut": "Low cut", "highcut": "High cut",
    "highdamp": "High damp", "attack": "Attack", "hold": "Hold", "release": "Release",
    "smooth": "Smooth", "roomscale": "Room scale", "time": "Time", "width": "Width",
    "volume": "Volume", "delay": "Delay", "feedback": "Feedback", "type": "Type",
}


def caption(path: str) -> str:
    """What stands below a knob: Pre-delay, Room scale."""
    return _CAPTIONS[path.split(".")[1]]


def name(path: str) -> str:
    """What a knob, a switch or a list is called in a step of the history
    and by a screen reader: Reverb pre-delay, Echo type, Reverb."""
    effect, _, part = path.partition(".")
    if not part:
        return effect.capitalize()
    return "%s %s" % (effect.capitalize(), _CAPTIONS[part].lower())


def uses(kind: str, field: str) -> bool:
    """Whether a type of reverb uses a value. Both upstream interfaces
    switch the others off: the room's scale belongs to the twelve rooms,
    the attack to Envelope, hold and release to Envelope and Gated, time
    and high damp to Space."""
    if field == "roomscale":
        return kind in REVERB_TYPES[:12]
    if field == "attack":
        return kind == "Envelope"
    if field in ("hold", "release"):
        return kind in ("Envelope", "Gated")
    if field in ("time", "highdamp"):
        return kind == "Space"
    return True


def quick(kind: str) -> tuple[str, ...]:
    """The reverb's knobs a panel shows beside the volume for a type: the
    first of ``QUICK`` the type uses."""
    used = [field for field in QUICK if uses(kind, field)]
    return tuple("reverb." + field for field in used[:QUICK_COUNT])


def switch(holder: Holder, effect: str) -> None:
    """Switch an effect on or off."""
    if effect == "reverb":
        holder.reverb = replace(holder.reverb, on=not holder.reverb.on)
    elif effect == "echo":
        holder.echo = replace(holder.echo, on=not holder.echo.on)
    else:
        raise ValueError("no such effect: %s" % effect)


def choose(holder: Holder, what: str, choice: int) -> None:
    """Take one of a list: a type, or the echo's high cut."""
    if what not in CHOICES:
        raise ValueError("no such choice: %s" % what)
    effect, field, choices = CHOICES[what]
    setattr(holder, effect, replace(getattr(holder, effect), **{field: choices[choice]}))

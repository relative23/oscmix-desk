"""The control room: the output the room listens on, the one the phones
hang on, and what the interface does to the main out.

Dim, mono and mute enable are switches the interface itself holds, with
the reduction of Dim and the volume Recall returns to. The names are the
service's option names (``oscmix_desk/devices.py``, the ``controlroom``
section). Which output carries the phones is the app's own knowledge:
the interface has no such setting. Nothing here knows the toolkit.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from .values import FADER_FLOOR


@dataclass(frozen=True)
class ControlRoom:
    """``mainout`` and ``phones`` are places in the output row, or None.

    Until an interface or an example says otherwise there is no main
    out, Dim reduces by nothing and Recall returns to the quietest
    volume: the side on which nothing gets loud.
    """

    mainout: int | None = None
    phones: int | None = None
    dim: bool = False
    dimreduction: float = 0.0
    recallvolume: float = FADER_FLOOR
    mono: bool = False
    muteenable: bool = True


class Holder(Protocol):
    """What carries the control room: the mixer."""

    room: ControlRoom


#: The switches the interface holds, and what each is called in a step of
#: the history.
SWITCHES = {"dim": "Dim", "mono": "Main mono", "muteenable": "Mute enable"}


def switch(holder: Holder, key: str) -> None:
    """Press a switch of the control room: on becomes off and off on."""
    if key not in SWITCHES:
        raise ValueError("no such key of the control room: %s" % key)
    holder.room = replace(holder.room, **{key: not getattr(holder.room, key)})


def choose_main(holder: Holder, output: int | None) -> None:
    """Make an output the main out, or none of them."""
    holder.room = replace(holder.room, mainout=output)


def pair(index: int) -> str:
    """The two channels of an output pair as the interface counts them:
    1/2 for the first pair, 19/20 for the tenth."""
    return "%d/%d" % (2 * index + 1, 2 * index + 2)

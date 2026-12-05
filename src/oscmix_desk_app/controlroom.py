"""The control room: the output the room listens on, the one the phones
hang on, what the interface does to the main out, and what the app does
itself.

Dim, mono and mute enable are switches the interface itself holds, with
the reduction of Dim and the volume Recall returns to. The names are the
service's option names (``oscmix_desk/devices.py``, the ``controlroom``
section). Speaker B, the external input, Mute FX and talkback the
interface does not have: the app does them through the mixer
(``monitoring.py``); their switches and what each is given are kept
here. Which output carries the phones is the app's own knowledge too.
Nothing here knows the toolkit.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from .knobs import Parameter
from .values import FADER_FLOOR, FADER_TOP


@dataclass(frozen=True)
class ControlRoom:
    """``mainout``, ``phones`` and ``speakerbout`` are places in the
    output row, ``extsource`` and ``talksource`` places in the input row,
    or None.

    Until an interface or an example says otherwise there is no main
    out, Dim reduces by nothing and Recall returns to the quietest
    volume: the side on which nothing gets loud. The four the app does
    itself are off and have no place to work on.
    """

    mainout: int | None = None
    phones: int | None = None
    dim: bool = False
    dimreduction: float = 0.0
    recallvolume: float = FADER_FLOOR
    mono: bool = False
    muteenable: bool = True
    #: Speaker B: the second pair of speakers and whether it plays.
    speakerb: bool = False
    speakerbout: int | None = None
    #: The external input: the input that takes the main mix's place, and
    #: the level it arrives with.
    extinput: bool = False
    extsource: int | None = None
    extgain: float = 0.0
    mutefx: bool = False
    #: Talkback: the input that speaks to the phones, and how far
    #: everything else there is lowered meanwhile.
    talkback: bool = False
    talksource: int | None = None
    talkdim: float = 0.0


class Holder(Protocol):
    """What carries the control room: the mixer."""

    room: ControlRoom


#: The switches of the control room, and what each is called in a step of
#: the history: the three the interface holds, then the four the app does
#: itself.
SWITCHES = {"dim": "Dim", "mono": "Main mono", "muteenable": "Mute enable",
            "speakerb": "Speaker B", "extinput": "Ext. input", "mutefx": "Mute FX",
            "talkback": "Talkback"}


#: The settings a knob sets: how far Dim reduces and the volume Recall
#: returns to, both ending at 0 dB as the service declares them (a
#: reduction and a volume to come back to, never a boost); then the two
#: of the app, in a fader's steps: the gain of the external input, which
#: is a send, and how far talkback lowers the rest.
PARAMETERS = {
    "dimreduction": Parameter("room", "dimreduction", FADER_FLOOR, 0.0, 0.1, "dB", 1,
                              signed=True),
    "recallvolume": Parameter("room", "recallvolume", FADER_FLOOR, 0.0, 0.1, "dB", 1,
                              signed=True),
    "extgain": Parameter("room", "extgain", FADER_FLOOR, FADER_TOP, 0.5, "dB", 1,
                         signed=True),
    "talkdim": Parameter("room", "talkdim", FADER_FLOOR, 0.0, 0.5, "dB", 1, signed=True),
}
#: What each of them is called.
NAMES = {"dimreduction": "Dim reduction", "recallvolume": "Recall volume",
         "extgain": "Ext. input gain", "talkdim": "Talkback dim"}

#: The places the app's own four are given, and what each is called.
PLACES = {"speakerbout": "Speaker B output", "extsource": "Ext. input source",
          "talksource": "Talkback input"}


def switch(holder: Holder, key: str) -> None:
    """Press a switch of the control room: on becomes off and off on."""
    if key not in SWITCHES:
        raise ValueError("no such key of the control room: %s" % key)
    holder.room = replace(holder.room, **{key: not getattr(holder.room, key)})


def choose_main(holder: Holder, output: int | None) -> None:
    """Make an output the main out, or none of them."""
    holder.room = replace(holder.room, mainout=output)


def choose_phones(holder: Holder, output: int | None) -> None:
    """Say which output carries the phones, or none of them."""
    holder.room = replace(holder.room, phones=output)


def assign(holder: Holder, what: str, place: int | None) -> None:
    """Give one of the app's four its place: an output to Speaker B, an
    input to the external input or to talkback, or none."""
    if what == "speakerbout":
        holder.room = replace(holder.room, speakerbout=place)
    elif what == "extsource":
        holder.room = replace(holder.room, extsource=place)
    elif what == "talksource":
        holder.room = replace(holder.room, talksource=place)
    else:
        raise ValueError("no such place of the control room: %s" % what)


def pair(index: int) -> str:
    """The two channels of an output pair as the interface counts them:
    1/2 for the first pair, 19/20 for the tenth."""
    return "%d/%d" % (2 * index + 1, 2 * index + 2)

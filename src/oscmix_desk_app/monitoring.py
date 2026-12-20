"""What the app does itself in the control room, through the mixer.

The interface holds Dim, mono and mute enable. Speaker B, the external
input, Mute FX and talkback it does not have: TotalMix FX does them on
its side, and so does this app. The mix a hand has set stays as it is;
this module says what every output is to carry while one of the four is
on. That, and not the mix as it is kept, is what an interface is told.
Nothing here knows the toolkit.
"""

from typing import NamedTuple

from .controlroom import SWITCHES
from .mixer import Channel, Mixer
from .values import FADER_FLOOR, SILENT

#: The four, in the order their keys stand.
KEYS = ("speakerb", "extinput", "mutefx", "talkback")
#: The rows whose channels send to the outputs.
SENDING = ("input", "playback")


def headphone_pair(mixer: Mixer) -> Channel | None:
    """Find the UCX II headphone jack by channel, even after a link change."""
    return next((out for out in mixer.row("output") if out.first == 7 and out.width == 2), None)


def direct_level(mixer: Mixer, mic: Channel) -> float | None:
    """The independent input's active headphone send, if any."""
    phones = headphone_pair(mixer)
    if phones is None or mic.row != "input" or mic.width != 1:
        return None
    level, _ = mixer.send("input", mic.index, phones.index)
    return None if level == SILENT else level


def toggle_direct(mixer: Mixer, mic: Channel, phones: Channel, levels: dict[int, float]) -> None:
    """Center one send, remembering quieter levels by physical input."""
    level = direct_level(mixer, mic)
    if level is not None:
        levels[mic.first] = min(level, -12.0)
    send = SILENT if level is not None else levels.get(mic.first, -12.0)
    mixer.set_send("input", mic.index, phones.index, send, 0)


class Source(NamedTuple):
    """A channel that reaches an output: its row, its place there, its
    level and its pan."""

    row: str
    at: int
    level: float
    pan: int


class Feed(NamedTuple):
    """What one output carries: the channels that reach it and the level
    of the effects' return. With neither it is silent."""

    sources: tuple[Source, ...] = ()
    fx: float = SILENT


def needs(mixer: Mixer, key: str) -> str:
    """What one of the four lacks before it can do anything, as a
    sentence for the hand that pressed its key; empty where it is ready."""
    if key not in KEYS:
        raise ValueError("the app does no such thing: %s" % key)
    room = mixer.room
    if key == "talkback":
        if mixer.phones_out() is None:
            return "Talkback needs a phones output of its own: choose it in the preferences"
        if _input(mixer, room.talksource) is None:
            return "Talkback needs its input: choose it in the Device window"
        return ""
    if mixer.main_out() is None:
        return "%s needs a main out" % SWITCHES[key]
    if key == "speakerb":
        if room.speakerbout is None or not 0 <= room.speakerbout < len(mixer.row("output")):
            return "Speaker B needs its output: choose it in the Device window"
        if room.speakerbout == room.mainout:
            return "Speaker B needs an output other than the main out"
    if key == "extinput" and _input(mixer, room.extsource) is None:
        return "Ext. input needs its input: choose it in the Device window"
    return ""


def on(mixer: Mixer, key: str) -> bool:
    """Whether one of the four is at work: switched on, and with all it
    needs."""
    return bool(getattr(mixer.room, key)) and not needs(mixer, key)


def second_pair(mixer: Mixer) -> Channel | None:
    """The output of Speaker B, once it and a main out are chosen."""
    place = mixer.room.speakerbout
    if place is None or needs(mixer, "speakerb"):
        return None
    return mixer.channel("output", place)


def silenced(mixer: Mixer) -> Channel | None:
    """The one of the two speaker pairs that carries nothing now: the
    main out while Speaker B plays, else the output of Speaker B."""
    second = second_pair(mixer)
    if second is None:
        return None
    return mixer.main_out() if mixer.room.speakerb else second


def second_pair_note(mixer: Mixer) -> str:
    """What a hand should know that mixes for the second pair of
    speakers; empty where there is none."""
    second = second_pair(mixer)
    if second is None:
        return ""
    return ("%s is the second pair of speakers: it plays the main mix, and its own mix is "
            "not heard" % second.name)


def kept(mixer: Mixer) -> list[Feed]:
    """What every output would carry with nothing switched: the mix as
    it is kept, in the order of the output row."""
    return [_kept(mixer, output) for output in range(len(mixer.row("output")))]


def feeds(mixer: Mixer) -> list[Feed]:
    """What every output carries now, in the order of the output row."""
    room = mixer.room
    carried = kept(mixer)
    if any(channel.solo for row in SENDING for channel in mixer.row(row)):
        # With a solo anywhere only the soloed channels are heard.
        carried = [feed._replace(sources=tuple(
            source for source in feed.sources if mixer.channel(source.row, source.at).solo))
            for feed in carried]
    main, second = mixer.main_out(), second_pair(mixer)
    if main is not None:
        mix = carried[main.index]
        source = _input(mixer, room.extsource)
        if on(mixer, "extinput") and source is not None:
            # The mix gives way to the one input, effects and all.
            mix = Feed((Source("input", source.index, room.extgain, 0),))
        elif on(mixer, "mutefx"):
            mix = mix._replace(fx=SILENT)
        carried[main.index] = mix
        if second is not None:
            # One pair of speakers plays the main mix, the other nothing.
            plays, rests = (second, main) if room.speakerb else (main, second)
            carried[plays.index], carried[rests.index] = mix, Feed()
    phones, mic = mixer.phones_out(), _input(mixer, room.talksource)
    if on(mixer, "talkback") and phones is not None and mic is not None:
        heard = carried[phones.index]
        rest = tuple(dimmed for dimmed in (
            source._replace(level=_lowered(source.level, room.talkdim))
            for source in heard.sources if (source.row, source.at) != ("input", mic.index))
            if dimmed.level != SILENT)
        # The voice is to be understood: the effects' return gives way to
        # it, as it does in TotalMix FX.
        carried[phones.index] = Feed((*rest, Source("input", mic.index, 0.0, 0)), SILENT)
    return carried


def told(mixer: Mixer, key: str) -> str:
    """What one of the four does now, in a sentence: said when its key
    has switched it."""
    room = mixer.room
    main, second = mixer.main_out(), second_pair(mixer)
    if key == "speakerb" and main is not None and second is not None:
        plays, rests = (second, main) if room.speakerb else (main, second)
        return "Speaker B %s: %s plays the main mix, %s is silent" % (
            "on" if room.speakerb else "off", plays.name, rests.name)
    if key == "extinput":
        source = _input(mixer, room.extsource)
        if room.extinput and source is not None:
            return "Ext. input on: the main out plays %s alone" % source.name
        return "Ext. input off: the main out plays its mix"
    if key == "mutefx":
        if room.mutefx:
            return "Mute FX on: no reverb and no echo on the main out"
        return "Mute FX off: reverb and echo are back on the main out"
    mic, phones = _input(mixer, room.talksource), mixer.phones_out()
    if room.talkback and mic is not None and phones is not None:
        lower = ", the rest %g dB lower" % -room.talkdim if room.talkdim else ""
        return "Talkback on: %s speaks to %s%s" % (mic.name, phones.name, lower)
    return "Talkback off"


def _kept(mixer: Mixer, output: int) -> Feed:
    """An output's mix as it is kept: every send to it that is not silent."""
    sources = tuple(Source(row, index, level, pan)
                    for row, index, level, pan in mixer.mix(output) if level != SILENT)
    return Feed(sources, mixer.channel("output", output).settings.fx)


def _input(mixer: Mixer, place: int | None) -> Channel | None:
    inputs = mixer.row("input")
    return inputs[place] if place is not None and 0 <= place < len(inputs) else None


def _lowered(level: float, by: float) -> float:
    """A level some dB lower; below a fader's lowest it is silence."""
    return level + by if level + by >= FADER_FLOOR else SILENT

"""The desk as the interface holds it: every value of the mixer as a path
with its arguments.

oscmix names each value of the interface by a path and counts single
channels. The app knows strips: a strip is one channel or a linked pair.
A pair's values are said for both of its channels: the interface keeps
them per channel, and it carries a write over to the partner for some
values and not for others (measured for an output's volume, mute and
processing; gain, reference level and phase gave no sign of it). An
input gain and a phase are each channel's own: the second channel's gain
is said where the strip's ``gain_offset`` puts it, its phase as
``phase_right`` has it. So is the track the recorder plays on it. A
pair's name is its first channel's, and a pair has one cell in the mix,
at its first channel, where oscmix keeps it. ``strips`` builds the
strips an interface has, ``render`` says what the mixer holds in the
interface's words; ``reports.py`` takes the interface's reports in.

What goes out is what the outputs carry (``monitoring.feeds``): a solo
and the four keys of the control room reach the interface as levels of
the mix while the kept mix stays. ``render`` with ``plain`` says the
same without them, which tells a report of the app's own doing from
news.

The channels, what each of them has, and every path, type and range are
the service's (``oscmix_desk/devices.py``); a test holds them against
that table. Nothing here knows the toolkit, and nothing here sends.
"""

from collections.abc import Mapping
from typing import NamedTuple

from . import effects, monitoring, processing, roomeq
from .mixer import ROWS, Channel, Mixer, second_gain
from .processing import AutoLevel, Band, Dynamics, Eq, LowCut, Play, Settings
from .roomeq import RoomEq
from .values import SILENT

Args = tuple[float | int | str, ...]


class Value(NamedTuple):
    """What a path holds: the types of its arguments and the arguments."""

    tags: str
    args: Args


#: The channels of each row of the interface.
CHANNELS = 20
#: The level at which a send, a volume or an effects level is off. The
#: control socket takes no level that is not finite, so silence goes out
#: as this.
FLOOR = -65.0
#: The inputs with a gain and how far each kind goes, in dB.
MIC, INST, LINE = (1, 2), (3, 4), (5, 6, 7, 8)
MIC_GAIN, LINE_GAIN = 75, 24
INPUT_REFLEVELS = ("+13dBu", "+19dBu")
OUTPUT_REFLEVELS = ("+4dBu", "+13dBu", "+19dBu")
PHONES_REFLEVELS = ("Low", "High")
#: The outputs with a reference level; the last two are the phones.
ANALOG_OUT, PHONES = (1, 2, 3, 4, 5, 6), (7, 8)

_DIGITAL = ("SPDIF L", "SPDIF R", "AES L", "AES R", *("ADAT %d" % n for n in range(1, 9)))
_NAMES = {
    "input": ("Mic 1", "Mic 2", "Inst 3", "Inst 4", "Analog 5", "Analog 6", "Analog 7",
              "Analog 8", *_DIGITAL),
    "playback": tuple("Playback %d" % n for n in range(1, CHANNELS + 1)),
    "output": (*("Analog %d" % n for n in range(1, 7)), "Phones 7", "Phones 8", *_DIGITAL),
}
#: The values of the two effects and of the control room that are plain
#: numbers: the name of each and the type the interface takes it as.
REVERB = (("predelay", "i"), ("lowcut", "i"), ("highcut", "i"), ("highdamp", "i"),
           ("attack", "i"), ("hold", "i"), ("release", "i"), ("smooth", "i"),
           ("roomscale", "f"), ("time", "f"), ("volume", "f"), ("width", "f"))
ECHO = (("delay", "f"), ("feedback", "i"), ("volume", "f"), ("width", "f"))
ROOM = (("dim", "dim"), ("mainmono", "mono"), ("muteenable", "muteenable"))
ROOM_LEVELS = ("dimreduction", "recallvolume")
#: A channel's processing: each part, its numbers and their types.
PARTS = {
    "lowcut": (("freq", "i"), ("slope", "i")),
    "dynamics": (("gain", "f"), ("attack", "i"), ("release", "i"), ("compthres", "f"),
                 ("compratio", "f"), ("expthres", "f"), ("expratio", "f")),
    "autolevel": (("maxgain", "f"), ("headroom", "f"), ("risetime", "f")),
}
_BAND = (("freq", "i"), ("gain", "f"), ("q", "f"))
#: The room delay is kept in milliseconds; the interface counts tens of them.
DELAY_UNIT = 10.0


def _kind(row: str, channel: int) -> str:
    if row == "playback":
        return "Playback"
    name = _NAMES[row][channel - 1].split()[0]
    if row == "input" and channel in LINE:
        return "Line"
    return name


def _pair_name(first: str, second: str) -> str:
    """Two channels' names as one: "Analog 5/6", and "SPDIF" for its two sides."""
    word, number = first.rsplit(" ", 1)
    return "%s %s/%s" % (word, number, second.rsplit(" ", 1)[1]) if number.isdigit() else word


def strip_name(row: str, channel: int, width: int) -> str:
    """What a strip of so many channels is called until it is given a name."""
    names = _NAMES[row]
    return names[channel - 1] if width == 1 else _pair_name(*names[channel - 1:channel + 1])


def _strip(row: str, index: int, channel: int, width: int) -> Channel:
    """A strip as the interface has it at a channel, with nothing set."""
    kind, called = _kind(row, channel), strip_name(row, channel, width)
    if row == "playback":
        return Channel(row, index, called, kind, width=width)
    if row == "output":
        levels = (OUTPUT_REFLEVELS if channel in ANALOG_OUT
                  else PHONES_REFLEVELS if channel in PHONES else ())
        return Channel(row, index, called, kind, width=width, eq=Eq(), lowcut=LowCut(),
                       dynamics=Dynamics(), autolevel=AutoLevel(), roomeq=RoomEq(), play=Play(),
                       settings=Settings(reflevel=levels[0] if levels else "",
                                         reflevels=levels))
    gained = channel in MIC + INST + LINE
    levels = INPUT_REFLEVELS if channel in INST + LINE else ()
    settings = Settings(autoset=False if channel in MIC + INST else None,
                        hiz=False if channel in INST else None,
                        reflevel=levels[0] if levels else "", reflevels=levels)
    return Channel(row, index, called, kind, width=width, gain=0 if gained else None,
                   gain_max=(MIC_GAIN if channel in MIC else LINE_GAIN) if gained else 0,
                   settings=settings, eq=Eq(), lowcut=LowCut(), dynamics=Dynamics(),
                   autolevel=AutoLevel(), play=Play(),
                   phantom=False if channel in MIC else None)


def _linked(seen: Mapping[str, Args], row: str, channel: int) -> bool:
    """Whether an odd channel and the next are one pair. Where the
    interface has not said, the four front inputs are single and all
    else pairs."""
    told = seen.get("/%s/%d/stereo" % (row, channel))
    if told:
        return bool(told[0])
    return not (row == "input" and channel in MIC + INST)


def strips(seen: Mapping[str, Args]) -> list[Channel]:
    """The strips of an interface that reports ``seen``, as its channels
    are linked, with nothing set on them. Only an odd channel and the
    one after it can be a pair."""
    channels = []
    for row in ROWS:
        index = 0
        for channel in range(1, CHANNELS + 1, 2):
            widths = (2,) if _linked(seen, row, channel) else (1, 1)
            for offset, width in enumerate(widths):
                channels.append(_strip(row, index, channel + offset, width))
                index += 1
    return channels


def at(mixer: Mixer, row: str, channel: int) -> Channel | None:
    """The strip a channel of the interface belongs to."""
    for strip in mixer.row(row):
        if strip.first <= channel < strip.first + strip.width:
            return strip
    return None


def _flag(on: object) -> Value:
    return Value("i", (int(bool(on)),))


def _db(level: float) -> float:
    return FLOOR if level == SILENT or level < FLOOR else float(level)


def _number(tag: str, value: float) -> Value:
    return Value(tag, (float(value) if tag == "f" else round(value),))


def _bands(out: dict[str, Value], base: str, bands: tuple[Band, ...],
           kinds: tuple[tuple[str, ...], ...]) -> None:
    for number, (band, offered) in enumerate(zip(bands, kinds, strict=True), 1):
        for field, tag in _BAND:
            out["%s/band%d%s" % (base, number, field)] = _number(tag, getattr(band, field))
        if len(offered) > 1:
            out["%s/band%dtype" % (base, number)] = Value("i", (offered.index(band.kind),))


def _processing(out: dict[str, Value], base: str, strip: Channel) -> None:
    if strip.eq is not None:
        out[base + "/eq"] = _flag(strip.eq.on)
        _bands(out, base + "/eq", strip.eq.bands, processing.BAND_KINDS)
    for part, fields in PARTS.items():
        held = getattr(strip, part)
        if held is not None:
            out["%s/%s" % (base, part)] = _flag(held.on)
            for field, tag in fields:
                out["%s/%s/%s" % (base, part, field)] = _number(tag, getattr(held, field))


def _reflevel(out: dict[str, Value], base: str, settings: Settings) -> None:
    if settings.reflevel in settings.reflevels:
        out[base + "/reflevel"] = Value("i", (settings.reflevels.index(settings.reflevel),))


def _phase(strip: Channel, second: bool) -> Value:
    return _flag(strip.phase_right if second else strip.phase)


def _recorder(out: dict[str, Value], base: str, strip: Channel, second: bool) -> None:
    """What the recorder takes from a channel and what it plays there."""
    out[base + "/record"] = _flag(strip.record)
    if strip.play is not None:
        out[base + "/playchan"] = Value("i", (strip.play.second if second
                                              else strip.play.first,))


def _input(out: dict[str, Value], base: str, strip: Channel, second: bool) -> None:
    settings = strip.settings
    out[base + "/mute"], out[base + "/phase"] = _flag(strip.mute), _phase(strip, second)
    _recorder(out, base, strip, second)
    out[base + "/fx"] = Value("f", (_db(settings.fx),))
    out[base + "/msproc"] = _flag(settings.msproc)
    out[base + "/name"] = Value("s", (strip.name,))
    if strip.gain is not None:
        out[base + "/gain"] = Value("f", (float(second_gain(strip) if second else strip.gain),))
    if strip.phantom is not None:
        out[base + "/48v"] = _flag(strip.phantom)
    if settings.autoset is not None:
        out[base + "/autoset"] = _flag(settings.autoset)
    if settings.hiz is not None:
        out[base + "/hi-z"] = _flag(settings.hiz)
    _reflevel(out, base, settings)
    _processing(out, base, strip)


def _output(out: dict[str, Value], base: str, strip: Channel, second: bool) -> None:
    settings = strip.settings
    out[base + "/volume"] = Value("f", (_db(strip.level),))
    out[base + "/pan"] = Value("i", (int(strip.pan),))
    out[base + "/mute"], out[base + "/phase"] = _flag(strip.mute), _phase(strip, second)
    _recorder(out, base, strip, second)
    out[base + "/name"] = Value("s", (strip.name,))
    out[base + "/crossfeed"] = Value("i", (int(settings.crossfeed),))
    out[base + "/volumecal"] = Value("f", (float(settings.volumecal),))
    out[base + "/loopback"] = _flag(settings.loopback)
    _reflevel(out, base, settings)
    _processing(out, base, strip)
    if strip.roomeq is not None:
        out[base + "/roomeq"] = _flag(settings.roomeq)
        out[base + "/roomeq/delay"] = Value("f", (settings.roomdelay / DELAY_UNIT,))
        _bands(out, base + "/roomeq", strip.roomeq.bands, roomeq.KINDS)


def _desk(out: dict[str, Value], mixer: Mixer) -> None:
    """The two effects and the control room."""
    reverb, echo, room = mixer.reverb, mixer.echo, mixer.room
    out["/reverb"] = _flag(reverb.on)
    out["/reverb/type"] = Value("i", (effects.REVERB_TYPES.index(reverb.kind),))
    for field, tag in REVERB:
        out["/reverb/" + field] = _number(tag, getattr(reverb, field))
    out["/echo"] = _flag(echo.on)
    out["/echo/type"] = Value("i", (effects.ECHO_TYPES.index(echo.kind),))
    out["/echo/highcut"] = Value("i", (effects.ECHO_HIGHCUTS.index(echo.highcut),))
    for field, tag in ECHO:
        out["/echo/" + field] = _number(tag, getattr(echo, field))
    main = mixer.main_out()
    pair = -1 if main is None else (main.first - 1) // 2
    out["/controlroom/mainout"] = Value("i", (pair,))
    for name, field in ROOM:
        out["/controlroom/" + name] = _flag(getattr(room, field))
    for field in ROOM_LEVELS:
        out["/controlroom/" + field] = Value("f", (_db(getattr(room, field)),))


def never_said(path: str) -> bool:
    """Whether the interface never says what a register holds: what the
    playback channels do and send, a channel's name, an output's loopback."""
    return "/playback/" in path or path.endswith(("/name", "/loopback"))


def given_names(mixer: Mixer) -> dict[str, Value]:
    """The names a hand or a desk gave to channels, as they are written."""
    return {"/%s/%d/name" % (strip.row, strip.first): Value("s", (strip.name,))
            for strip in (*mixer.row("input"), *mixer.row("output"))
            if strip.name != strip_name(strip.row, strip.first, strip.width)}


def _channels(strip: Channel) -> range:
    """The channels of the interface a strip stands for."""
    return range(strip.first, strip.first + strip.width)


def _one_name(out: dict[str, Value], base: str, strip: Channel, channel: int) -> None:
    """A pair's name is its first channel's: the second keeps its own."""
    if channel != strip.first:
        del out[base + "/name"]


def render(mixer: Mixer, plain: bool = False) -> dict[str, Value]:
    """Everything the mixer holds that the interface has a value for.

    The mix and the effects' returns are what the outputs carry now;
    with ``plain`` they are the mix as it is kept.
    """
    out: dict[str, Value] = {}
    for strip in mixer.row("input"):
        for channel in _channels(strip):
            _input(out, "/input/%d" % channel, strip, channel != strip.first)
            _one_name(out, "/input/%d" % channel, strip, channel)
    for strip in mixer.row("playback"):
        for channel in _channels(strip):
            out["/playback/%d/mute" % channel] = _flag(strip.mute)
    carried = monitoring.kept(mixer) if plain else monitoring.feeds(mixer)
    for strip, feed in zip(mixer.row("output"), carried, strict=True):
        for channel in _channels(strip):
            _output(out, "/output/%d" % channel, strip, channel != strip.first)
            _one_name(out, "/output/%d" % channel, strip, channel)
            out["/output/%d/fx" % channel] = Value("f", (_db(feed.fx),))
        out.update(_cells(mixer, strip, feed))
    _desk(out, mixer)
    return out


def _cells(mixer: Mixer, strip: Channel, feed: monitoring.Feed) -> dict[str, Value]:
    """An output's cells of the mix, as it carries them."""
    out = {}
    heard = {(source.row, source.at): source for source in feed.sources}
    for row, index, _level, pan in mixer.mix(strip.index):
        source = heard.get((row, index))
        level = FLOOR if source is None else _db(source.level)
        path = "/mix/%d/%s/%d" % (strip.first, row, mixer.channel(row, index).first)
        out[path] = Value("fi", (level, pan if source is None else source.pan))
    return out


def instead(mixer: Mixer) -> dict[str, tuple[Value, Value]]:
    """Where the outputs carry something else than the mix as it is
    kept: by path, the kept value and the one that stands in its place."""
    out = {}
    for strip, kept, feed in zip(mixer.row("output"), monitoring.kept(mixer),
                                 monitoring.feeds(mixer), strict=True):
        was, now = _cells(mixer, strip, kept), _cells(mixer, strip, feed)
        for channel in _channels(strip):
            was["/output/%d/fx" % channel] = Value("f", (_db(kept.fx),))
            now["/output/%d/fx" % channel] = Value("f", (_db(feed.fx),))
        out.update({path: (was[path], value) for path, value in now.items()
                    if was[path] != value})
    return out

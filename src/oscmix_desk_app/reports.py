"""The interface's reports, taken into the mixer.

``absorb`` puts one report where the mixer keeps that value, ``desk``
builds the mixer of an interface from everything it has reported, and
``reshapes`` tells a report that links or parts two channels, after
which the strips are no longer the interface's; ``carry`` takes what the
interface never says over to the desk that is built then. A report is the
interface's word, not the app's: one the app cannot place changes
nothing. What the interface never says is taken in the same way, from
whoever wrote it last (``written``). A report of either channel of a pair is the strip's (the
interface tells a change of a pair by its partner channel); where the
two say different things at once, ``fill`` lets the first channel speak.
An input gain and a phase are the exception:
each channel of a pair keeps its own. ``same`` tells a report that says what is known already.
The paths and their values are those ``wire.py`` writes. Nothing here
knows the toolkit.
"""

from collections.abc import Collection, Mapping
from dataclasses import replace
from typing import Any

from . import effects, processing, roomeq
from .controlroom import ControlRoom
from .mixer import ROWS, Channel, Mixer, fitted, second_gain
from .values import SILENT
from .wire import (
    DELAY_UNIT,
    ECHO,
    FLOOR,
    PARTS,
    REVERB,
    ROOM,
    ROOM_LEVELS,
    Args,
    Value,
    at,
    render,
    strip_name,
    strips,
)

#: How far a reported level of the mix may lie from the one written and
#: still be the same: the interface keeps a cell as tenths of a dB per
#: side, and a pan as a whole number that the two sides give back.
MIX_LEVEL, MIX_PAN = 0.051, 1
#: The same for every other number, which arrives as a 32-bit float.
FLOAT = 0.0005


def desk(seen: Mapping[str, Args]) -> Mixer:
    """The mixer of an interface that reports ``seen``: its strips as
    the channels are linked, and every reported value taken in."""
    mixer = Mixer(strips(seen))
    fill(mixer, seen)
    return mixer


def fill(mixer: Mixer, said: Mapping[str, Args]) -> None:
    """Take many values in at once. Where the two channels of a pair
    say different things the strip takes the first channel's."""
    leading = []
    for path, args in said.items():
        absorb(mixer, path, args)
        parts = path.split("/")
        if len(parts) > 3 and parts[1] in ROWS and parts[2].isdigit():
            strip = _beginning(mixer, parts[1], int(parts[2]))
            if strip is not None and strip.width == 2:
                leading.append((path, args))
    for path, args in leading:
        absorb(mixer, path, args)


def carry(old: Mixer, new: Mixer) -> None:
    """Take over from a desk the interface had before what it never
    says: the names, and the playback channels' mutes and sends, wherever
    a strip is still the same channels; a name that was given, where a
    strip begins at the channel the named one began at; and the places
    and levels of the control room's own doing."""
    same: dict[tuple[str, int], Channel] = {}
    for row in ROWS:
        was = {(strip.first, strip.width): strip for strip in old.row(row)}
        began = {strip.first: strip for strip in old.row(row)}
        for strip in new.row(row):
            before, named = was.get((strip.first, strip.width)), began.get(strip.first)
            if before is not None:
                same[row, before.index] = strip
                strip.name = before.name
            elif named is not None and named.name != strip_name(row, named.first, named.width):
                strip.name = named.name
    _carry_room(old, new)
    for (row, index), strip in same.items():
        if row != "playback":
            continue
        strip.mute = old.channel(row, index).mute
        for output in old.row("output"):
            target = same.get(("output", output.index))
            if target is not None:
                level, pan = old.send(row, index, output.index)
                new.set_send(row, strip.index, target.index, level=level, pan=pan)


def again(old: Mixer, seen: Mapping[str, Args], wrote: Collection[str],
          sent: Mapping[str, Value], under: Mapping[str, Args]
          ) -> tuple[Mixer, dict[str, Value]]:
    """The desk of an interface that links its channels in another way than
    the ``old`` one's, and what the interface holds of it. The old desk
    hands on what the interface never says and what the app ``wrote``; of
    that the interface holds what was ``sent``, and a value that never went
    out it does not hold. ``under`` is the kept mix under what stands in
    its place."""
    mixer = desk(seen)
    carry(old, mixer)
    held = {path: sent.get(path, value) if path in wrote else value
            for path, value in render(mixer, plain=True).items()
            if path not in wrote or path in sent}
    # The names went over with their strips: one a strip had by itself does not.
    fill(mixer, {path: value.args for path, value in render(old, plain=True).items()
                 if path in wrote and not path.endswith("/name")})
    fill(mixer, under)
    return mixer, held


def _carry_room(old: Mixer, new: Mixer) -> None:
    """The places of the control room's own doing, each at the strip
    that has its channel now, and its levels."""
    def now(place: int | None, row: str) -> int | None:
        strips = old.row(row)
        if place is None or not 0 <= place < len(strips):
            return None
        strip = at(new, row, strips[place].first)
        return None if strip is None else strip.index
    room = old.room
    new.room = replace(
        new.room, phones=now(room.phones, "output"), speakerbout=now(room.speakerbout, "output"),
        extsource=now(room.extsource, "input"), talksource=now(room.talksource, "input"),
        extgain=room.extgain, talkdim=room.talkdim)


def same(path: str, known: Args, said: Args) -> bool:
    """Whether a report says what is known already. A list's choice is
    reported with its word after it, and silence in the mix as minus
    infinity."""
    mix = path.startswith("/mix/")
    for place, (mine, theirs) in enumerate(zip(known, said, strict=False)):
        if isinstance(mine, str) or isinstance(theirs, str):
            if mine != theirs:
                return False
            continue
        heard = max(float(theirs), FLOOR) if mix and place == 0 else float(theirs)
        if mix:
            allowed = MIX_PAN if place else MIX_LEVEL
        else:
            allowed = FLOAT if isinstance(mine, float) else 0.0
        if abs(float(mine) - heard) > allowed:
            return False
    return True


def reshapes(mixer: Mixer, path: str, args: Args) -> bool:
    """Whether a report links or parts two channels in a way the strips
    do not show. Then the desk is to be built anew."""
    parts = path.split("/")
    if len(parts) != 4 or parts[3] != "stereo" or parts[1] not in ROWS or not args:
        return False
    channel = int(parts[2]) if parts[2].isdigit() else 0
    strip = at(mixer, parts[1], channel)
    return strip is not None and (strip.width == 2) != bool(args[0])


def _beginning(mixer: Mixer, row: str, channel: int) -> Channel | None:
    """The strip that begins at a channel: a pair's second channel has
    no cell of its own in the mix."""
    strip = at(mixer, row, channel)
    return strip if strip is not None and strip.first == channel else None


def _float(value: object) -> float:
    """A reported number. A word where a number belongs is no value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("not a number: %r" % (value,))
    return float(value)


def _whole(value: object) -> int:
    """A reported count, switch or place in a list."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("not a whole number: %r" % (value,))
    return value


def _choice(words: tuple[str, ...], value: object) -> str:
    """The word at a reported place of a list. A place before the list's
    first is none: Python would count it from the end."""
    place = _whole(value)
    if place < 0:
        raise LookupError("no such choice: %d" % place)
    return words[place]


def _heard(level: object) -> float:
    """A level as it arrives: at the floor and below it is silence."""
    value = _float(level)
    return SILENT if value <= FLOOR else round(value, 1)


def _like(held: object, value: object) -> float | int:
    """A reported number in the form the kept one has."""
    number = _float(value)
    return round(number) if isinstance(held, int) else round(number, 3)


def _take(holder: object, part: str, field: str, value: object) -> bool:
    """Put a number into one of a strip's or the desk's parts."""
    held = getattr(holder, part)
    if held is None:
        return False
    if field == "on":
        setattr(holder, part, replace(held, on=bool(_whole(value))))
    else:
        setattr(holder, part, replace(held, **{field: _like(getattr(held, field), value)}))
    return True


def _band(strip: Channel, part: str, kinds: tuple[tuple[str, ...], ...], word: str,
          value: object) -> bool:
    """A value of one band of the equalizer or of the room correction:
    ``word`` is such as "band2gain"."""
    held = getattr(strip, part)
    number, field = int(word[4]) - 1, word[5:]
    if held is None or not word.startswith("band") or not 0 <= number < len(held.bands):
        return False
    bands = list(held.bands)
    if field == "type":
        bands[number] = replace(bands[number], kind=_choice(kinds[number], value))
    elif field in ("freq", "gain", "q"):
        bands[number] = replace(bands[number], **{
            field: _like(getattr(bands[number], field), value)})
    else:
        return False
    setattr(strip, part, replace(held, bands=tuple(bands)))
    return True


def _setting(strip: Channel, **changes: Any) -> bool:
    strip.settings = replace(strip.settings, **changes)
    return True


def _channel(strip: Channel, what: list[str], args: Args, second: bool) -> bool:
    """A report of one channel's value. ``what`` is the path after the
    channel, in its parts; ``second`` tells a pair's second channel."""
    if len(what) == 2:
        return _part_value(strip, what[0], what[1], args[0])
    return len(what) == 1 and _own_value(strip, what[0], args[0], second)


def _part_value(strip: Channel, head: str, field: str, value: object) -> bool:
    """A value of a channel's equalizer, Room EQ or dynamics."""
    if head == "eq":
        return _band(strip, "eq", processing.BAND_KINDS, field, value)
    if head == "roomeq" and field == "delay":
        return _setting(strip, roomdelay=round(_float(value) * DELAY_UNIT, 2))
    if head == "roomeq":
        return _band(strip, "roomeq", roomeq.KINDS, field, value)
    return head in PARTS and field in dict(PARTS[head]) and _take(strip, head, field, value)


def _own_value(strip: Channel, head: str, value: object, second: bool) -> bool:
    if head == "phase" and second:
        strip.phase_right = bool(_whole(value))
    elif head in ("mute", "phase"):
        setattr(strip, head, bool(_whole(value)))
    elif head == "eq" or head in PARTS:
        return _take(strip, head, "on", value)
    elif strip.row == "playback":
        return False
    elif head == "record":
        strip.record = bool(_whole(value))
    elif head == "playchan" and strip.play is not None:
        strip.play = processing.Play(_whole(value))
    elif head == "name":
        # A pair's name is its first channel's.
        if second or not isinstance(value, str) or not fitted(value):
            return False
        strip.name = fitted(value)
    else:
        return _routed_value(strip, head, value, second)
    return True


def _routed_value(strip: Channel, head: str, value: object, second: bool) -> bool:
    """A value only an input or an output has."""
    if head == "fx":
        return _setting(strip, fx=_heard(value))
    if head == "reflevel":
        return _setting(strip, reflevel=_choice(strip.settings.reflevels, value))
    if strip.row == "input":
        return _input_value(strip, head, value, second)
    return _output_value(strip, head, value)


def _input_value(strip: Channel, head: str, value: object, second: bool) -> bool:
    settings = strip.settings
    if head == "gain" and strip.gain is not None:
        # The interface has tenths of a dB, the strip whole ones. A pair's
        # channels keep a gain each: one's word leaves the other's alone.
        said, other = int(_float(value) + 0.5), second_gain(strip)
        if strip.width == 1:
            strip.gain = said
        elif second:
            strip.gain_offset = said - strip.gain
        else:
            strip.gain, strip.gain_offset = said, other - said
    elif head == "48v" and strip.phantom is not None:
        strip.phantom = bool(_whole(value))
    elif head == "autoset" and settings.autoset is not None:
        return _setting(strip, autoset=bool(_whole(value)))
    elif head == "hi-z" and settings.hiz is not None:
        return _setting(strip, hiz=bool(_whole(value)))
    elif head == "msproc":
        return _setting(strip, msproc=bool(_whole(value)))
    else:
        return False
    return True


def _output_value(strip: Channel, head: str, value: object) -> bool:
    if head == "volume":
        strip.level = _heard(value)
    elif head == "pan":
        strip.pan = _whole(value)
    elif head == "crossfeed":
        return _setting(strip, crossfeed=_whole(value))
    elif head == "volumecal":
        return _setting(strip, volumecal=round(_float(value), 2))
    elif head in ("roomeq", "loopback"):
        return _setting(strip, **{head: bool(_whole(value))})
    else:
        return False
    return True


def _global(mixer: Mixer, head: str, what: list[str], args: Args) -> bool:
    """A report of an effect's or the control room's value."""
    value = args[0]
    if head in ("reverb", "echo"):
        if not what:
            return _take(mixer, head, "on", value)
        if what == ["type"]:
            kinds = effects.REVERB_TYPES if head == "reverb" else effects.ECHO_TYPES
            setattr(mixer, head, replace(getattr(mixer, head), kind=_choice(kinds, value)))
            return True
        if head == "echo" and what == ["highcut"]:
            mixer.echo = replace(mixer.echo, highcut=_choice(effects.ECHO_HIGHCUTS, value))
            return True
        return (len(what) == 1 and what[0] in dict(REVERB if head == "reverb" else ECHO)
                and _take(mixer, head, what[0], value))
    if head != "controlroom" or len(what) != 1:
        return False
    name = what[0]
    if name == "mainout":
        pair = _whole(value)
        main = None if pair == -1 else at(mixer, "output", 2 * pair + 1)
        if pair < -1 or (pair >= 0 and main is None):
            return False
        mixer.room = replace(mixer.room, mainout=None if main is None else main.index)
    elif name in dict(ROOM):
        mixer.room = _room(mixer, **{dict(ROOM)[name]: bool(_whole(value))})
    elif name in ROOM_LEVELS:
        mixer.room = _room(mixer, **{name: round(max(FLOOR, _float(value)), 1)})
    else:
        return False
    return True


def _room(mixer: Mixer, **changes: Any) -> ControlRoom:
    return replace(mixer.room, **changes)


def _absorb(mixer: Mixer, parts: list[str], args: Args) -> bool:
    head = parts[0]
    if head == "mix" and len(parts) == 4 and len(args) == 2:
        # A row that does not send has no place: the mixer refuses it.
        output = _beginning(mixer, "output", int(parts[1]))
        source = _beginning(mixer, parts[2], int(parts[3]))
        if output is None or source is None:
            return False
        mixer.set_send(source.row, source.index, output.index, level=_heard(args[0]),
                       pan=max(-100, min(100, _whole(args[1]))))
        return True
    if not args:
        return False
    if head in ROWS and len(parts) >= 3:
        strip = at(mixer, head, int(parts[1]))
        return strip is not None and _channel(
            strip, parts[2:], args, int(parts[1]) != strip.first)
    return _global(mixer, head, parts[1:], args)


def absorb(mixer: Mixer, path: str, args: Args) -> bool:
    """Take one report of the interface into the mixer.

    False for a path the app keeps no value of and for a value that is
    none of the path's: a report is the interface's word, not the app's,
    and one the app cannot place changes nothing.
    """
    try:
        return _absorb(mixer, path.split("/")[1:], args)
    except (LookupError, TypeError, ValueError):
        return False

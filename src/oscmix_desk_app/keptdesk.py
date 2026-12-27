"""What the app keeps of an interface's desk between two runs.

The interface does not hold everything the app's desk has: the names given
to its channels, their colours, which channels are hidden and the six layouts
that hide them, the members of the groups and the snapshots are the app's own. The
preferences file keeps them for each interface beside the control room's
places (``preferences.py``), and the session gives them back to the desk
when the interface is first read. A kept name is taken as the
interface's own: the run that gave it wrote it, and the interface never
says its names, so the app writes nothing for it at the connection.

A channel is kept as its row and the channel its strip begins at, as a
place of the control room is, so a name, a group or a layout holds when
the interface links its channels another way; where no strip begins there
any more, it is passed over. A name is kept only where it is not the one
the strip has anyway, and given back only where the app could have given
it. A group keeps its members; whether it is on is not kept, as the
control room's switches are not: an app starts with none of them on.

A snapshot is a mix of one desk, a value for every strip in its order. It
is kept with that desk's strips and given back only to a desk that has the
same, as a link ends the snapshots while the app runs. The snapshots are
kept with the digest of their text and given back only with it, so a
snapshot holds the values the app wrote and no others; each is checked
for its kinds of values as it is read, and one that fails stays empty.

Nothing here knows the toolkit, the line or the service.
"""

import hashlib
import json
import math
import types
import typing
from dataclasses import fields, is_dataclass
from typing import NamedTuple

from .board import GROUP_KINDS, GROUPS_PER_KIND, LAYOUT_NAMES, SNAPSHOT_NAMES, Board
from .colours import CHOICES, Choice
from .mixer import ROWS, Mixer, State, fitted
from .playbackmix import ANSWERS
from .wire import strip_name

#: A channel as it is kept: its row and the channel its strip begins at.
Place = tuple[str, int]


class Held(NamedTuple):
    """The desk's part that is kept, as plain values to compare."""

    names: tuple[tuple[str, int, str], ...]
    #: A row, a first channel, the colour a hand chose and what the desk's
    #: file said of the channel then.
    colours: tuple[tuple[str, int, str, str], ...]
    hidden: frozenset[Place]
    layout: int
    layouts: tuple[frozenset[Place], ...]
    groups: tuple[tuple[frozenset[Place], ...], ...]
    snapshots: tuple[State | None, ...]
    strips: dict[str, list[list[int]]]
    #: How the question about the playback channels was answered, or nothing.
    playback: str


def strips(mixer: Mixer) -> dict[str, list[list[int]]]:
    """A desk's strips, row by row, as their first channel and width."""
    return {row: [[strip.first, strip.width] for strip in mixer.row(row)] for row in ROWS}


def held(board: Board) -> Held:
    """What of the board's desk is kept, as it stands now."""
    mixer = board.mixer

    def places(members: set[tuple[str, int]]) -> frozenset[Place]:
        return frozenset((row, mixer.channel(row, index).first) for row, index in members)
    names = tuple((row, strip.first, strip.name) for row in ROWS for strip in mixer.row(row)
                  if strip.name != strip_name(row, strip.first, strip.width))
    groups = tuple(tuple(places(group) for group in board.groups.members[kind])
                   for kind in GROUP_KINDS)
    colours = tuple((*place, *choice) for place, choice in sorted(board.chosen.items()))
    return Held(names, colours, places(board.hidden), board.layout_selected,
                tuple(places(layout) for layout in board.layouts), groups,
                tuple(board.snapshots), strips(mixer), board.playback_answer)


def plain(kept: Held) -> dict[str, object]:
    """The text of what is kept: only what is not as a desk starts."""
    def listed(found: frozenset[Place]) -> list[list[object]]:
        return [[row, first] for row, first in sorted(found)]
    said: dict[str, object] = {}
    if kept.names:
        said["names"] = [list(name) for name in kept.names]
    if kept.colours:
        said["colours"] = [list(colour) for colour in kept.colours]
    if kept.playback:
        said["playback"] = kept.playback
    if kept.hidden:
        said["hidden"] = listed(kept.hidden)
    if kept.layout:
        said["layout"] = kept.layout
    if any(kept.layouts):
        said["layouts"] = [listed(layout) for layout in kept.layouts]
    if any(any(groups) for groups in kept.groups):
        said["groups"] = {kind: [listed(group) for group in groups]
                          for kind, groups in zip(GROUP_KINDS, kept.groups, strict=True)}
    if any(snapshot is not None for snapshot in kept.snapshots):
        slots = [None if snapshot is None else _plain(snapshot) for snapshot in kept.snapshots]
        said["snapshots"] = {"strips": kept.strips, "slots": slots, "sha256": _digest(slots)}
    return said


def rename(mixer: Mixer, said: object) -> None:
    """Give the desk's strips the names that were kept for them."""
    begins = _begins(mixer)
    for item in _items(said.get("names") if isinstance(said, dict) else None, len(begins)):
        if isinstance(item, list) and len(item) == 3 and _whole(item[1]):
            at, name = begins.get((item[0], item[1])), item[2]
            if at is not None and isinstance(name, str) and name and fitted(name) == name:
                mixer.rename(item[0], at, name)


def colours(said: object) -> dict[tuple[str, int], Choice]:
    """The colours that were kept. One of a channel no strip begins at
    waits until one does again: a colour is not the desk's shape."""
    found = {}
    for item in said if isinstance(said, list) else ():
        if (isinstance(item, list) and len(item) == 4 and item[0] in ROWS and _whole(item[1])
                and item[2] in CHOICES and item[3] in CHOICES):
            found[item[0], item[1]] = Choice(item[2], item[3])
    return found


def _members(listed: object, begins: dict[Place, int]) -> set[tuple[str, int]]:
    """The strips of a kept list, by row and index; a channel no strip begins at is left out."""
    found = set()
    for item in listed if isinstance(listed, list) else ():
        if isinstance(item, list) and len(item) == 2 and _whole(item[1]):
            at = begins.get((item[0], item[1]))
            if at is not None:
                found.add((item[0], at))
    return found


def give(board: Board, said: object) -> None:
    """Give the board what was kept of its desk, part by part; the names
    are given before (``rename``), as somebody may have written others
    since."""
    board.chosen = colours(said.get("colours") if isinstance(said, dict) else None)
    if not isinstance(said, dict):
        return
    if said.get("playback") in ANSWERS:
        board.playback_answer = str(said["playback"])
    begins = _begins(board.mixer)
    board.hidden = _members(said.get("hidden"), begins)
    layouts = said.get("layouts")
    if isinstance(layouts, list) and len(layouts) == len(LAYOUT_NAMES):
        board.layouts = [_members(layout, begins) for layout in layouts]
    layout = said.get("layout")
    if _whole(layout) and 0 <= layout < len(LAYOUT_NAMES):
        board.layout_selected = layout
    groups = said.get("groups")
    for kind in GROUP_KINDS:
        listed = groups.get(kind) if isinstance(groups, dict) else None
        if isinstance(listed, list) and len(listed) == GROUPS_PER_KIND:
            board.groups.members[kind] = [_members(group, begins) for group in listed]
    board.snapshots = snapshots(board.mixer, said.get("snapshots"))


def snapshots(mixer: Mixer, said: object) -> list[State | None]:
    """The snapshots kept for a desk with the same strips, with their digest."""
    found: list[State | None] = [None] * len(SNAPSHOT_NAMES)
    if not isinstance(said, dict) or said.get("strips") != strips(mixer):
        return found
    slots = said.get("slots")
    if (not isinstance(slots, list) or len(slots) != len(found)
            or said.get("sha256") != _digest(slots)):
        return found
    for number, slot in enumerate(slots):
        try:
            found[number] = None if slot is None else typing.cast(State, _built(State, slot))
        except (TypeError, ValueError):
            found[number] = None
    return found


def _begins(mixer: Mixer) -> dict[Place, int]:
    """Each strip by the place it is kept as."""
    return {(row, strip.first): strip.index for row in ROWS for strip in mixer.row(row)}


def _items(said: object, most: int) -> list[object]:
    return said[:most] if isinstance(said, list) else []


def _whole(said: object) -> typing.TypeGuard[int]:
    return isinstance(said, int) and not isinstance(said, bool)


def _number(said: object) -> typing.TypeGuard[int | float]:
    return isinstance(said, int | float) and not isinstance(said, bool)


def _digest(slots: list[object]) -> str:
    text = json.dumps(slots, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _plain(value: object) -> object:
    """A kept mix as the values of a text: a record by its fields."""
    if is_dataclass(value) and not isinstance(value, type):
        return {part.name: _plain(getattr(value, part.name)) for part in fields(value)}
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {name: _plain(part) for name, part in zip(value._fields, value, strict=True)}
    if isinstance(value, tuple):
        return [_plain(part) for part in value]
    return value


def _built(kind: object, said: object) -> object:
    """A value of a kept mix from its text, by the kind its field names.
    A value of another kind raises ValueError."""
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin in (typing.Union, types.UnionType):
        for choice in args:
            try:
                return _built(choice, said)
            except ValueError:
                continue
    elif kind is type(None) and said is None:
        return None
    elif kind in (bool, int, str) and isinstance(said, typing.cast(type, kind)) and (
            kind is not int or not isinstance(said, bool)):
        return said
    elif kind is float and _number(said) and not math.isnan(said) and said != math.inf:
        # A knob with whole steps leaves a whole number; silence is the one
        # value that is not finite.
        return float(said)
    elif origin is tuple and isinstance(said, list):
        kinds = (args[0],) * len(said) if args[1:] == (Ellipsis,) else args
        # A record of another length raises ValueError here.
        return tuple(_built(part_kind, part) for part_kind, part in zip(kinds, said, strict=True))
    elif isinstance(kind, type) and isinstance(said, dict):
        hints = typing.get_type_hints(kind)
        names = [part.name for part in fields(kind)] if is_dataclass(kind) else list(
            getattr(kind, "_fields", ()))
        if names and sorted(names) == sorted(said):
            return kind(**{name: _built(hints[name], said[name]) for name in names})
    raise ValueError("not a value the app keeps: %r" % (said,))

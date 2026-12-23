"""Two channels linked to a pair, and a pair parted.

The interface links an odd channel with the one after it. A strip's
Stereo key asks for that link or for its end: ``change`` says what the
key asks of the interface, or why it asks nothing. The app does not
reshape its desk by itself. The link is written, the interface is read
anew, and the desk is built from what it says then (``session.py``): a
cell of the mix that the two channels have means something else once
they are linked another way (a pair has one cell where two channels have
two), and what the interface holds there is its own to say. ``stale``
names those cells, of which the app knows nothing until they are said
again. Where the app has put something in the mix's place there (the
second pair of speakers rests while the first plays), the interface says
what stands there and not the mix as it is kept: ``forget`` hands those
kept values on, as the example would read them after the change.

``places`` tells where the strips of a desk stand on the desk after it,
for what the board keeps by strip. The example desk has no interface:
``answered`` is the desk it has after a change, with a pair's send given
to both of its channels and the louder of two sends given to their pair.
Nothing here knows the toolkit.
"""

from collections.abc import Iterable
from typing import NamedTuple

from . import reports, wire
from .mixer import ROWS, Channel, Mixer

Member = tuple[str, int]

NO_PARTNER = "%s has no single channel beside it to link with"
STANDS_IN = "A link is changed with no solo and no key of the control room on"
ROOMS_PAIR = "%s stays a pair while the control room works on it"
NOT_READY = "No interface that is ready to link channels on"
NOT_TAKEN = "The interface did not take the link"
MEANWHILE = ": what was set meanwhile is not kept"
SNAPSHOTS = "; the snapshots were of the desk before"


class Change(NamedTuple):
    """A link asked of the interface: the row, the pair's first channel
    and whether the two are to be one; what the app says when it asks,
    and when the desk shows it."""

    row: str
    channel: int
    linked: bool
    asking: str
    done: str

    @property
    def path(self) -> str:
        return "/%s/%d/stereo" % (self.row, self.channel)


def _beside(mixer: Mixer, strip: Channel) -> Channel | None:
    """The single channel a single channel links with: the one after an
    odd channel, the one before an even one."""
    first = strip.first + 1 if strip.first % 2 else strip.first - 1
    found = wire.at(mixer, strip.row, first)
    return found if found is not None and found.width == 1 else None


def change(mixer: Mixer, row: str, index: int) -> tuple[str, Change | None]:
    """What a strip's Stereo key asks: why nothing, or the change."""
    strip = mixer.channel(row, index)
    if strip.width == 2:
        return "", Change(row, strip.first, False, "Parting %s" % strip.name,
                          "%s is two channels now" % strip.name)
    other = _beside(mixer, strip)
    if other is None:
        return NO_PARTNER % strip.name, None
    left, right = sorted((strip, other), key=lambda channel: channel.first)
    both = "%s and %s" % (left.name, right.name)
    return "", Change(row, left.first, True, "Linking %s" % both, "%s are one pair now" % both)


def stale(asked: Change, paths: Iterable[str]) -> set[str]:
    """Of some paths, the cells of the mix that the two channels of a
    change have: ``/mix/<output>/<row>/<channel>``."""
    channels = (asked.channel, asked.channel + 1)
    found = set()
    for path in paths:
        parts = path.split("/")
        numbered = len(parts) == 5 and parts[2].isdigit() and parts[4].isdigit()
        if not numbered or parts[1] != "mix":
            continue
        if asked.row == "output":
            if int(parts[2]) in channels:
                found.add(path)
        elif parts[3] == asked.row and int(parts[4]) in channels:
            found.add(path)
    return found


def forget(asked: Change, mixer: Mixer, wrote: set[str]) -> dict[str, wire.Args]:
    """Drop the cells of a change from the paths the app wrote: the
    values it wrote there are of the desk before. What comes back is the
    kept mix of the outputs that carry something else at those cells, as
    it reads after the change: the app alone knows it."""
    standing = {path.split("/")[2] for path in stale(asked, wire.instead(mixer))}
    kept = {path: value.args for path, value in wire.render(mixer, plain=True).items()}
    _cells(kept, mixer, asked)
    wrote -= stale(asked, wrote)
    return {path: kept[path] for path in stale(asked, kept) if path.split("/")[2] in standing}


def places(old: Mixer, new: Mixer) -> dict[Member, list[Member]]:
    """Where each strip of a desk stands on the desk after it: the strips
    that have its channels now, in their order."""
    found: dict[Member, list[Member]] = {}
    for row in ROWS:
        for strip in old.row(row):
            now = [wire.at(new, row, strip.first + side) for side in range(strip.width)]
            found[row, strip.index] = list(dict.fromkeys(
                (row, channel.index) for channel in now if channel is not None))
    return found


def _said(mixer: Mixer) -> dict[str, wire.Args]:
    """What an interface with this desk would report: no name."""
    seen = {path: value.args for path, value in wire.render(mixer, plain=True).items()
            if not path.endswith("/name")}
    for strip in mixer.channels():
        for side in range(strip.width):
            seen["/%s/%d/stereo" % (strip.row, strip.first + side)] = (int(strip.width == 2),)
    return seen


def _cells(seen: dict[str, wire.Args], mixer: Mixer, asked: Change) -> None:
    """The cells of the mix after a change, as the example has them: a
    pair's send goes to both of its channels, hard left and right into a
    pair of outputs, and of two channels' sends the louder is the pair's,
    in the middle. An output's sends go with its first channel."""
    first, second = asked.channel, asked.channel + 1
    if asked.row == "output":
        for path in stale(asked, list(seen)):
            if int(path.split("/")[2]) == second:
                del seen[path]
        for path in stale(asked, list(seen)) if not asked.linked else ():
            seen[path.replace("/mix/%d/" % first, "/mix/%d/" % second, 1)] = seen[path]
        return
    for output in mixer.row("output"):
        left = "/mix/%d/%s/%d" % (output.first, asked.row, first)
        right = "/mix/%d/%s/%d" % (output.first, asked.row, second)
        if asked.linked:
            seen[left] = (max(float(seen[left][0]), float(seen[right][0])), 0)
            del seen[right]
        else:
            level = seen[left][0]
            wide = output.width == 2
            seen[left], seen[right] = (level, -100 if wide else 0), (level, 100 if wide else 0)


def answered(mixer: Mixer, asked: Change) -> Mixer:
    """The example desk after a change: what an interface would say of
    it then, built as an interface's desk is. A pair is told by its
    first channel."""
    seen = _said(mixer)
    seen[asked.path] = (int(asked.linked),)
    _cells(seen, mixer, asked)
    new = reports.desk(seen)
    reports.carry(mixer, new)
    return new

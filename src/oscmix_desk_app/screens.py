"""The size the window opens with, taken from the screen it opens on.

A desktop gives a new window the size the window asks for, so a size
written down once is too small on one screen and cut off on the next. The
window asks for a share of its screen instead: at least what the rows of a
desk of pairs need with all their parts, and never more than the screen has
free.

The window sets the size of its parts by its height (``ui/scale.slint``), down
to seven eighths. Where a screen has less than they need then, such as a small
laptop's, the whole picture is drawn smaller, so that nothing of it is cut off.
"""

import math
from dataclasses import dataclass, replace

#: The smallest window the parts fit in (``min-width`` and ``min-height``).
SMALLEST = (840, 672)
#: The size asked for where no screen could be asked.
UNKNOWN = (1700, 1000)
#: The share of the screen the window takes, between a least size, at which
#: every knob stands above a fader with a long way, and a largest, which
#: leaves the rest of a large screen to others.
SHARE = (0.72, 0.77)
LEAST = (1700, 1000)
LARGEST = (1940, 1300)
#: What stays free on every screen: the edges of the window, and its title.
EDGES = 40
TITLE = 48
#: What the desktop's own bars may take of a screen that is named as a whole.
BARS = 48
#: A window this wide shows the rows of a desk of pairs from end to end. One
#: that is lower than this draws its parts smaller by itself, down to a share,
#: and then needs less width for the rows.
WHOLE_ROWS = 1548
FULL_SIZE = 926
OWN_SHARE = 0.875
#: All is drawn smaller for whole rows down to this share; on a narrower
#: screen the rows are moved by their bar, as in any such window.
WORTH_IT = 0.84
#: The picture is never drawn smaller than this, or with the window's own
#: share its texts could not be read.
SMALLEST_PICTURE = 0.685


@dataclass(frozen=True)
class Room:
    """What a screen has for a window, in the desktop's pixels.

    ``scale`` is how many pixels of the panel the toolkit takes for one of
    the desktop's, and ``first_scale`` the one it counts with while it
    creates the window. ``bars`` says that the desktop's bars may lie in it:
    a desktop that names the whole screen may have none, or not say so, or,
    just after the login, be about to show them. ``whole`` is the size of every
    screen, named where a window that fills one does not say so.
    """

    width: float
    height: float
    scale: float = 1.0
    first_scale: float = 1.0
    bars: bool = False
    whole: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class Opening:
    """How the window opens: its size in its own pixels, and the scale the
    toolkit is told to draw at, or None to leave it the desktop's. A size
    that is ``held`` is also the smallest until the window is there, because
    some desktops give a new window a size of their own. One that a person
    chose is the largest until then, too: ``most``, in the window's pixels once
    it stands. ``pixel`` is how many of the desktop's pixels one of those is,
    and ``whole`` the room's."""

    width: int
    height: int
    scale: float | None = None
    held: bool = True
    most: tuple[int, int] | None = None
    pixel: float = 1.0
    maximized: bool = False
    whole: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class Left:
    """How a hand left the window: the size it gave it, in the desktop's
    pixels, or None while it gave none, and whether it is maximized."""

    size: tuple[int, int] | None = None
    maximized: bool = False


def unknown() -> Opening:
    """The opening where no screen answers. It is not held: the screen may
    be smaller."""
    return Opening(*UNKNOWN, held=False)


def asked(size: tuple[int, int]) -> Opening:
    """The opening with a size the command line names."""
    width, height = max(size[0], SMALLEST[0]), max(size[1], SMALLEST[1])
    return Opening(width, height, most=(width, height))


def again(opening: Opening, left: Left, room: Room | None = None) -> Opening:
    """An opening as a hand left the window before: no larger than the screen
    has room for, and drawn as large as the screen's own opening is."""
    opening = replace(opening, maximized=left.maximized, whole=room.whole if room else ())
    if not left.size:
        return opening
    free = _free(room) if room else (math.inf, math.inf)
    drawn = opening.scale / room.first_scale if room and opening.scale else 1.0
    width, height = (
        min(max(size, least * opening.pixel), most)
        for size, most, least in zip(left.size, free, SMALLEST, strict=True))
    return replace(opening, width=math.ceil(width / drawn), height=math.ceil(height / drawn),
                   most=(math.ceil(width / opening.pixel), math.ceil(height / opening.pixel)))


def _free(room: Room) -> tuple[float, float]:
    """What a screen has for the window beside its edges, title and bars."""
    return room.width - EDGES, room.height - TITLE - (BARS if room.bars else 0)


def fitted(room: Room) -> Opening:
    """The opening that fits a screen."""
    free = _free(room)
    width, height = (
        min(max(whole * share, least), largest, most)
        for whole, share, least, largest, most in zip(
            (room.width, room.height), SHARE, LEAST, LARGEST, free, strict=True))
    picture = min(width / SMALLEST[0], height / SMALLEST[1])
    rows = width / WHOLE_ROWS
    if WORTH_IT <= rows < max(OWN_SHARE, min(1, height / FULL_SIZE)):
        # The window's own share is part of it where the window stays low.
        picture = min(picture, rows if height / rows >= FULL_SIZE else rows / OWN_SHARE)
    if picture >= 1:
        return Opening(round(width), round(height))
    # Rounded down, or the parts would miss a pixel of the height they need.
    scale = math.floor(room.scale * max(picture, SMALLEST_PICTURE) * 1000) / 1000
    drawn = scale / room.first_scale
    return Opening(math.ceil(width / drawn), math.ceil(height / drawn), scale,
                   pixel=scale / room.scale)

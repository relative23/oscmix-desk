"""The colour a channel is marked by, on its strip.

The interface has no register for a colour, so it is no part of the mix, of
a snapshot or of the history. It comes from two sides: a hand chooses one in
the strip's menu, which the app keeps for the interface (``keptdesk``), and
the desk's file can state one (``colour =``). A hand's choice holds as long
as the file says of the channel what it said when the hand chose: once the
file says another colour, that one is worn, and when the file goes back to
its word, as a switch between two desks does, the choice is worn again.

A colour belongs to the channel a strip begins at, as a kept name does, so
it stays where it is when the interface links its channels another way.
"""

from collections.abc import Mapping
from typing import NamedTuple

from oscmix_desk.colours import COLOURS

from .boardparts import Part
from .deskkeys import LOOK_SECONDS, Desks
from .mixer import Channel

#: What a strip can wear, in the order of the menu's swatches: none first.
CHOICES = ("", *COLOURS)


class Choice(NamedTuple):
    """A colour a hand chose, and what the desk's file said then."""

    colour: str
    over: str


class ColourRequests(Part):
    """The strips' colours, a hand's and the file's."""

    desks: Desks
    #: What a hand chose and what the file states, by row and first channel.
    chosen: dict[tuple[str, int], Choice]
    stated: Mapping[tuple[str, int], str]

    def start_colours(self) -> None:
        self.chosen, self.stated, self._coloured = {}, {}, None

    #: When the desk's file was looked at last.
    _coloured: float | None

    def colour(self, channel: Channel) -> str:
        """What a strip wears: a name of ``CHOICES``."""
        place = (channel.row, channel.first)
        stated, choice = self.stated.get(place, ""), self.chosen.get(place)
        return choice.colour if choice is not None and choice.over == stated else stated

    def wear(self, which: int) -> None:
        """Give the selected channel one of the menu's colours."""
        if self.mixer.selected is None:
            return
        channel = self.mixer.channel(*self.mixer.selected)
        place = (channel.row, channel.first)
        stated = self.stated.get(place, "")
        self.chosen[place] = Choice(CHOICES[which], stated)
        if CHOICES[which] == stated:
            del self.chosen[place]

    def look_at_colours(self, now: float) -> bool:
        """Read once a second what the desk in effect states; True when it
        states something else. A file that cannot be read says nothing
        new: a file is often unreadable while somebody writes in it."""
        if self._coloured is not None and now - self._coloured < LOOK_SECONDS:
            return False
        self._coloured = now
        config = self.desks.current().config
        if config is None or config.colours == self.stated:
            return False
        self.stated = config.colours
        return True

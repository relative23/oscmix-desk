"""What a hand asks of the recorder: the board's part for the recorder's
keys, for the list of its files and for the marks it records by."""

from . import recorderfiles, transport
from .boardparts import Part


class RecorderRequests(Part):
    """The recorder's keys. A command is no step of the history: the
    interface cannot take one back."""

    recorder: dict[str, tuple[float | int | str, ...]]
    example: bool
    presence: str
    #: The key whose question waits for its answer, with the command the
    #: answer would send; and the commands that wait to go out.
    asking: tuple[str, transport.Order] | None
    orders: list[transport.Order]
    #: The first line the list of files shows, where a hand moved it; none
    #: while the list follows the chosen file.
    files_first: int | None

    def recorder_line(self) -> str:
        """Why nothing can be asked of the interface now; nothing where
        something can."""
        if self.example or self.presence == "ready":
            return ""
        return "No interface to command" if self.presence == "absent" else (
            "The interface is not ready yet")

    def marked(self) -> bool:
        """Whether a channel is marked for the recorder."""
        return any(channel.record for channel in self.mixer.channels())

    def mark(self, row: str, index: int) -> None:
        """A strip's REC key: mark the channel for the recorder, or take
        the mark back. A mark is no step of the history and no part of a
        kept mix: what is recorded does not follow an undo or a snapshot."""
        self.mixer.press(row, index, "record")

    def _lacks(self, key: str) -> str:
        return transport.lacks(self.recorder, key, self.recorder_line(), self.marked())

    def recorder_asked(self) -> str:
        """The key whose question still stands: what it asks about is as
        it was when the key was pressed."""
        if self.asking is None:
            return ""
        key, order = self.asking
        stands = (not self._lacks(key)
                  and transport.question(self.recorder, key)[0] != ""
                  and transport.order(self.recorder, key) == order)
        return key if stands else ""

    def press_recorder(self, key: str) -> None:
        """A key of the recorder: it says what it lacks, asks first where
        a recording would end or a file be lost, or sends its command."""
        self.asking = None
        lacks = self._lacks(key)
        if lacks:
            self.say(lacks)
        elif transport.question(self.recorder, key)[0]:
            self.asking = (key, transport.order(self.recorder, key))
        else:
            if key in ("previous", "next"):
                # The list of files follows the chosen one again.
                self.files_first = None
            self._command(transport.order(self.recorder, key))

    def answer_recorder(self, yes: bool) -> None:
        """The answer to the recorder's question. The command goes out
        only while it is still the one that was asked about; where it is
        not, the key says what it lacks now, or that the recorder changed."""
        stands, asked, self.asking = self.recorder_asked(), self.asking, None
        if asked is None or not yes:
            return
        if stands:
            self._command(asked[1])
        else:
            self.say(self._lacks(asked[0]) or transport.CHANGED)

    def choose_file(self, place: int) -> None:
        """A press on a file of the list: ask the recorder for it, or say
        why nothing is asked. A question that waited is over."""
        self.asking = None
        words, order = transport.choice(self.recorder, place, self.recorder_line())
        if order is None:
            self.say(words)
        else:
            self._command(order)

    def move_files(self, lines: int) -> None:
        """Move the list of files by some lines, as the wheel does."""
        self.put_files(recorderfiles.first(self.recorder, self.files_first) + lines)

    def put_files(self, first: int) -> None:
        """Begin the list of files at a line, as its bar does; it stops
        at its ends."""
        self.files_first = min(max(first, 0), recorderfiles.furthest(self.recorder))

    def _command(self, order: transport.Order) -> None:
        """Ask the interface, or on the example desk its stand-in."""
        if self.example:
            self.recorder = transport.answered(self.recorder, order)
        else:
            self.orders.append(order)
        self.say(order.words)

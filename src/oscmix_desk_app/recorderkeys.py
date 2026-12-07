"""What a hand asks of the recorder: the board's part for the recorder's keys."""

from . import transport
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

    def recorder_line(self) -> str:
        """Why nothing can be asked of the interface now; nothing where
        something can."""
        if self.example or self.presence == "ready":
            return ""
        return "No interface to command" if self.presence == "absent" else (
            "The interface is not ready yet")

    def recorder_asked(self) -> str:
        """The key whose question still stands: what it asks about is as
        it was when the key was pressed."""
        if self.asking is None:
            return ""
        key, order = self.asking
        stands = (not transport.lacks(self.recorder, key, self.recorder_line())
                  and transport.question(self.recorder, key)[0] != ""
                  and transport.order(self.recorder, key) == order)
        return key if stands else ""

    def press_recorder(self, key: str) -> None:
        """A key of the recorder: it says what it lacks, asks first where
        a recording would end or a file be lost, or sends its command."""
        self.asking = None
        lacks = transport.lacks(self.recorder, key, self.recorder_line())
        if lacks:
            self.say(lacks)
        elif transport.question(self.recorder, key)[0]:
            self.asking = (key, transport.order(self.recorder, key))
        else:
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
            self.say(transport.lacks(self.recorder, asked[0], self.recorder_line())
                     or transport.CHANGED)

    def _command(self, order: transport.Order) -> None:
        """Ask the interface, or on the example desk its stand-in."""
        if self.example:
            self.recorder = transport.answered(self.recorder, order)
        else:
            self.orders.append(order)
        self.say(order.words)

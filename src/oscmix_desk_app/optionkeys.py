"""What a hand sets of the interface itself: the board's part for the
clock and the hardware options in the device window.

They are no part of the mix, so a change is no step of the history and in
no snapshot. It goes out at once or not at all, as the recorder's commands
do, and the interface is read afterwards: what the window shows then is the
interface's own word. Where the sound may stop, the window asks first.
"""

from . import device
from .deskline import used_option
from .deskops import OK, Done
from .recorderkeys import RecorderRequests
from .transport import Order
from .wire import Args


class OptionRequests(RecorderRequests):
    """The clock and the hardware options."""

    device: dict[str, Args]
    desk_done: Done | None
    #: The option whose question waits for its answer, and the place of
    #: the value it asks about; None while nothing is asked.
    option_asked: tuple[str, int] | None

    def pick_option(self, path: str, place: int) -> None:
        """A control of the device window: set the value, ask first, or say
        why nothing can be set."""
        self.option_asked = None
        lacks = self.recorder_line() or device.lacks(path, place, self.device)
        if lacks:
            self.say(lacks)
        elif self.device[path][0] != place:
            if device.question(path, place):
                self.option_asked = (path, place)
            else:
                self.set_option(path, place)

    def option_question(self) -> str:
        """The question that still stands, or nothing: another program may
        have set the value meanwhile, or the interface is gone."""
        if self.option_asked is None or self.recorder_line():
            return ""
        path, place = self.option_asked
        held = self.device.get(path)
        return device.question(path, place) if held and held[0] != place else ""

    def answer_option(self, yes: bool) -> None:
        """The answer to it."""
        stands, asked, self.option_asked = self.option_question(), self.option_asked, None
        if yes and stands and asked is not None:
            self.set_option(*asked)

    def set_option(self, path: str, place: int) -> None:
        """Send a value, or have the example desk take it."""
        words = device.done(path, place)
        if self.example:
            self.device = {**self.device, path: device.reported(path, place)}
        else:
            self.orders.append(Order(path, "i", (place,), words))
        self.say(words)

    def use_option(self, path: str, args: Args, desk: str) -> None:
        """The desk's value of a clock or hardware option, from the Desk
        window, which has asked already."""
        if self.recorder_line():
            self.say(self.recorder_line())
            return
        self.set_option(path, int(args[0]))
        self.desk_done = Done(used_option(path, desk), OK)

"""What the playback channels send, where nobody knows it: the app asks.

An interface plays what its playback mix says and never reports that mix.
What was written to it last is noted by the service, the app and a program
that uses the OSC remote control, until the computer is switched off. Where
no note names the send of a playback channel, the app would show them all as
off, whatever the interface plays. So once an interface is read it asks what
the playback channels shall do: stay as they are, play 1:1, each on the
output of the same number, or be off.

It asks once for an interface: the answer is kept with the interface's desk
(``keptdesk``). A question that was closed without an answer comes again at
the next start. The window can be opened from the Device menu at any time.
Nothing is written before a hand has answered. An answer that sets the sends
writes every one of them, also one the app took to be so already. Where the
sends before were not known, no step of the history leads back to them.
"""

from collections.abc import Iterable, Mapping
from typing import TypeVar

from .boardparts import Part
from .history import History
from .mixer import Channel, Mixer
from .values import FADER_TOP, SILENT

#: The answers, as they are kept.
KEEP, STRAIGHT, OFF = ANSWERS = ("keep", "straight", "off")
#: The step of the history for an answer that sets the sends.
LABELS = {STRAIGHT: "Playback 1:1", OFF: "Playback off"}
SAID = {KEEP: "The playback channels stay as they are",
        STRAIGHT: "Playback 1:1: each playback channel plays on the output of the same number",
        OFF: "Playback off: no playback channel is sent to an output"}
NOT_READY = "No interface that is ready to take the playback mix"
#: The window that asks.
WINDOW = "playback"

Held = TypeVar("Held")


def is_send(path: str) -> bool:
    """Whether a path is the send of a playback channel to an output."""
    return path.startswith("/mix/") and "/playback/" in path


def straight(source: Channel, output: Channel) -> tuple[float, int]:
    """The level and the pan at which the channels of a playback strip play
    on the outputs of the same numbers and on no other. Where one of the two
    is a pair and the other is not, the pan takes the one side; a single
    output carries a side of a pair at half its level, which 6 dB make up for."""
    if source.first == output.first and source.width == output.width:
        return 0.0, 0
    if source.width > output.width and 0 <= output.first - source.first < source.width:
        return FADER_TOP, -100 if output.first == source.first else 100
    if output.width > source.width and 0 <= source.first - output.first < output.width:
        return 0.0, -100 if source.first == output.first else 100
    return SILENT, 0


def lay(mixer: Mixer, answer: str) -> None:
    """Set every send of the playback channels as an answer says."""
    for source in mixer.row("playback"):
        for output in mixer.row("output"):
            level, pan = straight(source, output) if answer == STRAIGHT else (SILENT, 0)
            mixer.set_send("playback", source.index, output.index, level=level, pan=pan)


class PlaybackRequests(Part):
    """The question and its answers."""

    example: bool
    presence: str
    history: History
    windows: list[str]
    #: How the question was answered for this interface; empty until then.
    playback_answer: str
    #: Whether a note names what the playback channels send.
    playback_known: bool

    def start_playback(self) -> None:
        self.playback_answer = ""
        self.playback_known = False
        #: Whether the app has asked since it started, and whether every
        #: send is to be written at the next chance.
        self._playback_asked = self._playback_laid = False

    def meet_playback(self, written: Iterable[str]) -> bool:
        """The interface has been read, or an operation of the desk on it is
        over; ``written`` are the paths somebody noted. Ask, or take the
        question back where the sends are known by now. True where the
        window came or went."""
        if any(map(is_send, written)):
            self.playback_known = True
            if self._playback_asked and not self.playback_answer and WINDOW in self.windows:
                self.windows.remove(WINDOW)
                return True
            return False
        if self._playback_asked or self.playback_answer or self.playback_known:
            return False
        self._playback_asked = True
        if WINDOW not in self.windows:
            self.windows.append(WINDOW)
        return True

    def answer_playback(self, answer: str) -> None:
        """A key of the window."""
        if answer not in ANSWERS:
            raise ValueError("no answer about the playback channels: %s" % answer)
        if not self.example and self.presence != "ready":
            self.say(NOT_READY)
            return
        if answer != KEEP:
            if self.example or self.playback_known:
                self._step(LABELS[answer], None, lambda: lay(self.mixer, answer))
            else:
                lay(self.mixer, answer)
                self.history.clear()
            self.playback_known = self._playback_laid = True
        self.playback_answer = answer
        if WINDOW in self.windows:
            self.windows.remove(WINDOW)
        self.say(SAID[answer])

    def still_held(self, sent: Mapping[str, Held]) -> dict[str, Held]:
        """Of what the interface is taken to hold, what may stay out of the
        next writes: after an answer that set them no playback send."""
        laid, self._playback_laid = self._playback_laid, False
        return {path: value for path, value in sent.items() if not (laid and is_send(path))}

"""The interface as a new profile of the desk: the board's part for the
Desk window's key "Save as profile…".

The key asks for a name and proposes a free one; Save keeps what the
interface holds as ``profiles/NAME.conf`` beside routing.conf, the
profile ``oscmix-session --capture NAME`` makes (``deskops.captured``):
of what the interface said to this app, with what the service and this
app wrote last where the interface never says anything. A name
the service refuses keeps the field open with its reason. Nothing is
written to the interface and no desk is switched; the chooser then shows
the new profile, for a switch to it.
"""

from collections.abc import Callable, Mapping
from datetime import date

from . import deskops, wire
from .deskkeys import BUSY, UNHEARD, DeskRequests
from .deskops import Heard, Took
from .wire import Args

CAPTURED_IN = ("The interface is saved as a profile with no solo and no key of the control "
               "room on")
NOT_READ = "The interface is saved as a profile once it was read"
SETTING = "The interface is saved as a profile once the operation that sets it is over"
QUESTION = ("Save what the interface holds as profiles/%s.conf: every value it reports, the "
            "playback sends and names written last, AutoSet's gains as comments. No file is "
            "replaced.")
NAMELESS = "Give the profile a name: letters, digits, dot, dash and underscore"


def proposed(names: list[str], today: date) -> str:
    """A name no desk has: "captured" and the day, and a number from the
    second one of a day on."""
    first = "captured-%s" % today.isoformat()
    number = 2
    name = first
    while name in names:
        name, number = "%s-%d" % (first, number), number + 1
    return name


class CaptureRequests(DeskRequests):
    """The key that keeps the interface as a profile, and its name field."""

    #: What the backend took from the app, what was written last where the
    #: interface never says it, and the interface's name.
    desk_took: Callable[[], Took]
    desk_written: Callable[[], Took]
    heard_from: str
    #: The name in the field (None while no name is asked for), and why
    #: the last one was refused ("" for none).
    capture_name: str | None
    capture_note: str

    def start_desk(self) -> None:
        super().start_desk()
        self.desk_took, self.heard_from = dict, ""
        self.desk_written = dict
        self.unconfirmed: set[str] = set()
        self.capture_name, self.capture_note = None, ""

    def desk_heard(self) -> Heard:
        """What the app knows of the interface now. A name that a strip of
        the app has and nobody noted was given before the computer started."""
        given: Took = {path: (value.tags, value.args, "")
                       for path, value in wire.given_names(self.mixer).items()}
        return Heard(dict(self.desk_said()), self.heard_from,
                     {**given, **self.desk_written()})

    def held(self) -> Mapping[str, Args]:
        return deskops.held(self.desk_heard())

    def capture_refusal(self) -> str:
        """Why the interface cannot be kept as a profile now ("" when it can)."""
        if self.desk_job is not None:
            return BUSY
        if not self.desk_read():
            return NOT_READ
        if self.presence == "waiting":
            return SETTING
        if self._standing():
            # The interface holds stand-ins in the mix's place.
            return CAPTURED_IN
        if self.unconfirmed:
            sends = any(path.startswith("/mix/") for path in self.unconfirmed)
            return "Waiting for %s. Use Read again if needed." % (
                "Phones 7/8 sends" if sends else "the interface to confirm an option")
        return ""

    def ask_capture(self) -> None:
        """The key: a field with a free name, or why not. Another question
        that waits gives way to it."""
        why = self.capture_refusal()
        if why:
            self.say(why)
            return
        self.desk_asked, self.desk_question = None, ""
        self.capture_name, self.capture_note = proposed(self.desks.names(), date.today()), ""

    def name_capture(self, text: str) -> None:
        """What the field holds now; a reason given for the last name goes."""
        if self.capture_name is not None:
            self.capture_name, self.capture_note = text, ""

    def answer_capture(self, yes: bool) -> None:
        """Save or Cancel. A save the service refuses keeps the field and
        says why; one that is done closes it, and the chooser shows the
        new profile."""
        name = self.capture_name
        if name is None:
            return
        if not yes:
            self.capture_name, self.capture_note = None, ""
            return
        why = self.capture_refusal()
        if why:
            self.capture_name, self.capture_note = None, ""
            self.say(why)
            return
        if self.unheard:
            self.capture_note = UNHEARD
            return
        done = self.desks.capture(name, self.desk_heard())
        self.say(done.words)
        if done.tone == deskops.BAD:
            self.capture_note = done.words
            return
        self.capture_name, self.capture_note, self.desk_done = None, "", done
        self.desk_choice, self.desk_looked = name, None

    def ask_desk(self, what: str) -> None:
        """A question of another key takes the field's place."""
        self.capture_name, self.capture_note = None, ""
        super().ask_desk(what)

    def desk_view(self) -> dict[str, object]:
        naming = self.capture_name is not None
        return super().desk_view() | {
            "naming": naming,
            "profile-name": self.capture_name or "",
            "capture-note": self.capture_note or (
                QUESTION % (self.capture_name or "NAME") if self.capture_name else NAMELESS)
            if naming else "",
            "capture-bad": bool(self.capture_note),
            "capture-ok": not self.capture_refusal()}

"""The desk against the interface: the board's part for its window.

While the window is open the board looks at the desk in effect and at
what the interface said, at most once a second, and holds how the
interface holds each declared register; the window lists them under a
filter from a first line. A hand may use another desk or have the service
read its desk again: the board asks first, with what the interface holds
now, and on a yes runs the service's operation off the window's thread
and keeps what it came to.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from . import deskops, deskstate, deskview, monitoring
from .boardparts import Part
from .deskops import Done, Job
from .deskstate import Found
from .mixer import Mixer
from .wire import Args

#: How long a look at the desk stands before the next.
LOOK_SECONDS = 1.0

STANDS_IN = "A desk is used with no solo and no key of the control room on"
BUSY = "The service is still at the last operation"
NO_DESK = "No desk is known to this window"


class Desks(Protocol):
    """Where the desks come from and what can be done with them."""

    def current(self) -> Found: ...
    def names(self) -> list[str]: ...
    def named(self, name: str) -> Found: ...
    def use(self, name: str) -> Done: ...
    def reload(self) -> Done: ...


class NoDesks:
    """Before the app says where its desks are."""

    def current(self) -> Found:
        return Found(None, "", "", NO_DESK)

    def names(self) -> list[str]:
        return []

    def named(self, name: str) -> Found:
        return Found(None, name, "", NO_DESK)

    def use(self, name: str) -> Done:
        return Done(self.named(name).note, deskops.BAD)

    def reload(self) -> Done:
        return Done(NO_DESK, deskops.BAD)


class DeskRequests(Part):
    """The desk against the interface, as its window lists it, and the
    service's operations on the desks."""

    #: The desks, and what the interface said.
    desks: Desks
    desk_said: Callable[[], Mapping[str, Args]]
    #: The desk as last looked at, how the interface holds each of its
    #: registers, and when it was looked at (None while the window is shut).
    found: Found
    judged: tuple[deskstate.Judged, ...]
    desk_looked: float | None
    #: The filter's key and the first line the list shows.
    desk_filter: str
    desk_first: int
    #: The desks a hand may use, the one its chooser shows ("" for the one
    #: in effect), what the question that waits is about ("use" and a
    #: desk's name, or "reload") and its words, the operation that runs,
    #: and what the last one came to.
    desk_names: list[str]
    desk_choice: str
    desk_asked: tuple[str, str] | None
    desk_question: str
    desk_job: Job | None
    desk_done: Done | None
    heard: Mapping[str, Args]
    example: bool
    unread: bool
    presence: str
    windows: list[str]
    mixer: Mixer

    def start_desk(self) -> None:
        """Nothing known of a desk yet; the interface's word is what the
        session says it is."""
        self.heard = {}
        self.desks = NoDesks()
        self.desk_said = lambda: self.heard
        self.found, self.judged, self.desk_looked = Found(None, "", ""), (), None
        self.desk_filter, self.desk_first = "all", 0
        self.desk_names, self.desk_choice = [], ""
        self.desk_asked, self.desk_question = None, ""
        self.desk_job, self.desk_done = None, None

    def desk_read(self) -> bool:
        """Whether what the interface said is a read of it: the example's
        always, a real one's once it was read and while it is there."""
        return self.example or (not self.unread and self.presence != "absent")

    def watch_desk(self, now: float) -> bool:
        """Take what an operation came to; look at the desk again while its
        window is open, when it opens and then once a second. True when
        what the window shows changed."""
        ended = self._ended()
        if "desk" not in self.windows:
            self.desk_looked = None
            return ended
        if not ended and self.desk_looked is not None and now - self.desk_looked < LOOK_SECONDS:
            return False
        self.desk_looked = now
        before = (self.found, self.judged, self.desk_first, self.desk_names)
        self.desk_names = self.desks.names()
        self.look_at_desk(self.desks.current(), self.desk_said(), self.desk_read())
        return ended or (self.found, self.judged, self.desk_first, self.desk_names) != before

    def _ended(self) -> bool:
        """Whether an operation ended since the last look; what it came to
        is kept and said."""
        job = self.desk_job
        if job is None or job.result is None:
            return False
        self.desk_job, self.desk_done, self.desk_choice = None, job.result, ""
        self.say(job.result.words)
        return True

    def look_at_desk(self, found: Found, said: Mapping[str, Args], read: bool) -> None:
        """Hold the desk in effect against what the interface said; before
        the interface is read, nothing is known of it."""
        self.found = found
        self.judged = () if found.config is None else deskstate.judge(
            found.config, said, read=read)
        self.put_desk(self.desk_first)

    def filter_desk(self, which: int) -> None:
        """A filter key, by its place: the list keeps the lines it asks
        for, from its top."""
        self.desk_filter, self.desk_first = deskview.FILTERS[which][0], 0

    def move_desk(self, lines: int) -> None:
        """Move the list by some lines, as the wheel does."""
        self.put_desk(self.desk_first + lines)

    def put_desk(self, first: int) -> None:
        """Begin the list at a line, as its bar does; it stops at its ends."""
        self.desk_first = min(max(first, 0), deskview.furthest(self.judged, self.desk_filter))

    def choose_desk(self, place: int) -> None:
        """The desk the chooser shows, by its place among the desks."""
        if 0 <= place < len(self.desk_names):
            self.desk_choice = self.desk_names[place]

    def chosen_desk(self) -> str:
        """The desk a hand would use: the chosen one, or the one in effect."""
        return self.desk_choice or self.found.name

    def ask_desk(self, what: str) -> None:
        """A hand asks to use the chosen desk ("use") or to have the
        service read its desk again ("reload"): ask first, or say why not."""
        if self.desk_job is not None:
            self.say(BUSY)
            return
        if any(channel.solo for channel in self.mixer.channels()) or any(
                monitoring.on(self.mixer, key) for key in monitoring.KEYS):
            # The app puts back what stood there before, over the desk.
            self.say(STANDS_IN)
            return
        said, read = self.desk_said(), self.desk_read()
        if what == "reload":
            found = self.desks.current()
            judged = () if found.config is None else deskstate.judge(found.config, said,
                                                                     read=read)
            self.desk_asked = ("reload", found.name)
            self.desk_question = deskview.reload_question(found, judged)
            return
        name = self.chosen_desk()
        found = self.desks.named(name)
        if found.config is None:
            self.say(found.note or NO_DESK)
            return
        self.desk_asked = ("use", name)
        self.desk_question = deskview.use_question(
            name, deskstate.judge(found.config, said, read=read))

    def answer_desk(self, yes: bool) -> None:
        """The answer to the question: on a yes the operation starts."""
        asked, self.desk_asked, self.desk_question = self.desk_asked, None, ""
        if not yes or asked is None or self.desk_job is not None:
            return
        (what, name), desks = asked, self.desks
        if what == "reload":
            self.desk_job = Job("oscmix.service reads its desk again…", desks.reload)
        else:
            self.desk_job = Job("The service writes %s and reads it back…"
                                % deskview.called(name), lambda: desks.use(name))

    def desk_view(self) -> dict[str, object]:
        """What the window shows around the lines, and of the operations."""
        job, done = self.desk_job, self.desk_done
        return deskview.view(self.found, self.judged, self.desk_filter, self.desk_first) | (
            deskview.acts(self.desk_names, self.chosen_desk(), self.desk_asked,
                          self.desk_question, job.busy if job is not None else "",
                          done.words if done is not None else "",
                          done.tone if done is not None else "")) | {
            # The example has no interface to read.
            "readable": not self.example}

    def desk_choices(self) -> list[str]:
        """The desks as the chooser lists them."""
        return deskview.desk_names(self.desk_names, self.found.name)


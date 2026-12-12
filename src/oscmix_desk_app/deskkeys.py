"""The desk against the interface: the board's part for its window.

While the window is open the board looks at the desk in effect and at
what the interface said, at most once a second, and holds how the
interface holds each declared register; the window lists them under a
filter from a first line. A hand may use another desk or have the service
read its desk again: the board asks first, with what the interface holds
now, and on a yes runs the service's operation off the window's thread
and keeps what it came to. Two more pages of the window hold two desks
against each other and the check of the desk's files.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from . import deskops, deskpages, deskstate, deskview, monitoring
from .boardparts import Part
from .deskops import Done, Job
from .deskstate import Checked, Compared, Found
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
    def check(self) -> Checked: ...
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

    def check(self) -> Checked:
        return Checked((), NO_DESK)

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
    #: The page the window shows; the two desks the comparison holds ("" for
    #: the one in effect and for the chosen or the next one), what it found
    #: or why it cannot compare, and what the check of the files came to.
    desk_page: str
    desk_compared: list[str]
    compared: tuple[Compared, ...]
    compare_note: str
    checked: Checked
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
        self.desk_page, self.desk_compared = "interface", ["", ""]
        self.compared, self.compare_note, self.checked = (), "", Checked(())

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
        before = self._looked()
        self.desk_names = self.desks.names()
        self.look_at_desk(self.desks.current(), self.desk_said(), self.desk_read())
        self.look_at_page()
        return ended or self._looked() != before

    def _looked(self) -> tuple[object, ...]:
        return (self.found, self.judged, self.desk_first, self.desk_names, self.compared,
                self.compare_note, self.checked)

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

    def look_at_page(self) -> None:
        """Compare the two desks, or check the files, when the window shows
        that page."""
        if self.desk_page == "compare":
            found = [self.desks.named(name) for name in self.compared_desks()]
            first, second = (one.config for one in found)
            if first is None or second is None:
                broken = found[0] if first is None else found[1]
                self.compared, self.compare_note = (), broken.note or NO_DESK
            else:
                self.compared, self.compare_note = deskstate.compare(first, second), ""
        elif self.desk_page == "check":
            self.checked = self.desks.check()
        self.put_desk(self.desk_first)

    def compared_desks(self) -> tuple[str, str]:
        """The desks the comparison holds: those a hand chose, else the
        one in effect against the one chosen to switch to, or the next."""
        first = self.desk_compared[0] or self.found.name
        others = [name for name in self.desk_names if name != first]
        second = self.desk_compared[1] or (
            self.desk_choice if self.desk_choice in others else others[0] if others else first)
        return first, second

    def page_desk(self, which: int) -> None:
        """A page key, by its place: the list shows that page from its top,
        at once while the window is open, else when it opens."""
        self.desk_page, self.desk_first = deskpages.PAGES[which][0], 0
        if self.desk_looked is not None:
            self.look_at_page()

    def compare_desk(self, side: int, place: int) -> None:
        """A desk for one side of the comparison, by its place among the desks."""
        if side in (0, 1) and 0 <= place < len(self.desk_names):
            self.desk_compared[side], self.desk_first = self.desk_names[place], 0
            self.look_at_page()

    def filter_desk(self, which: int) -> None:
        """A filter key, by its place: the list keeps the lines it asks
        for, from its top, on the page of the desk against the interface."""
        self.desk_filter, self.desk_first = deskview.FILTERS[which][0], 0
        self.desk_page = "interface"

    def move_desk(self, lines: int) -> None:
        """Move the list by some lines, as the wheel does."""
        self.put_desk(self.desk_first + lines)

    def put_desk(self, first: int) -> None:
        """Begin the list at a line, as its bar does; it stops at its ends."""
        self.desk_first = min(max(first, 0), max(len(self.desk_rows()) - deskview.ROWS, 0))

    def desk_rows(self) -> list[dict[str, object]]:
        """Every line of the page the window shows."""
        if self.desk_page == "compare":
            return deskpages.compare_rows(self.compared)
        if self.desk_page == "check":
            return deskpages.check_rows(self.checked)
        return deskview.flat(self.judged, self.desk_filter)

    def desk_lines(self) -> list[dict[str, object]]:
        """The shown part of the page's list."""
        return self.desk_rows()[self.desk_first:self.desk_first + deskview.ROWS]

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
            "readable": not self.example} | self._page_view()

    def _page_view(self) -> dict[str, object]:
        """What the page shows around its lines; the desk against the
        interface counts its own (``deskview.view``)."""
        page = self.desk_page
        heads = deskpages.COLUMNS[page]
        shown: dict[str, object] = {
            "page": [key for key, _ in deskpages.PAGES].index(page),
            "title": deskpages.TITLES[page], "head-path": heads[0], "head-desk": heads[1],
            "head-device": heads[2], "head-state": heads[3], "first-desk": "",
            "second-desk": "", "first-choice": -1, "second-choice": -1, "compare-sum": "",
            "check-sum": "", "check-tone": "", "empty-tone": ""}
        if page == "interface":
            return shown
        counted = {"count": len(self.desk_rows()), "first": self.desk_first}
        if page == "compare":
            return shown | counted | deskpages.compare_view(
                self.compared_desks(), self.desk_names, self.compared, self.compare_note)
        return shown | counted | deskpages.check_view(self.checked)

    def desk_choices(self) -> list[str]:
        """The desks as the chooser lists them."""
        return deskview.desk_names(self.desk_names, self.found.name)


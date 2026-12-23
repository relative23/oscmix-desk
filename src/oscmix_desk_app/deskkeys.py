"""The desk against the interface: the board's part for its window.

While the window is open the board looks at the desk in effect and at
what the interface said, at most once a second, and holds how the
interface holds each declared register; the window lists them under a
filter from a first line. A hand may use another desk or have the service
read its desk again: the board asks first, with what the interface holds
now, and on a yes runs the service's operation off the window's thread
and keeps what it came to. Two more pages of the window hold two desks
against each other and the check of the desk's files. A press chooses a
line of the desk against the interface, and two keys act on it after a
question (``deskline``): the desk's value goes into the mixer as one step,
or the interface's value into the desk's file.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from . import deskline, deskops, deskpages, deskstate, deskview, device, monitoring, reports
from .boardparts import Part
from .deskops import Done, Extra, Heard, Job, Opened
from .deskstate import Checked, Compared, Found, Judged, Move
from .mixer import Mixer
from .wire import Args

#: How long a look at the desk stands before the next.
LOOK_SECONDS = 1.0

STANDS_IN = "A desk is used with no solo and no key of the control room on"
SAVED_IN = "The interface's values are saved with no solo and no key of the control room on"
BUSY = "The service is still at the last operation"
UNHEARD = "Set in this app and not read back yet: the interface is being asked, try again"
READING_BACK = "Reading back what this app has set\u2026"
NO_DESK = "No desk is known to this window"


class Desks(Protocol):
    """Where the desks come from and what can be done with them."""

    def current(self) -> Found: ...
    def names(self) -> list[str]: ...
    def named(self, name: str) -> Found: ...
    def check(self) -> Checked: ...
    def use(self, name: str) -> Done: ...
    def reload(self) -> Done: ...
    def save(self, name: str, path: str, args: Args, /) -> Done: ...
    def move(self, name: str, path: str, sends: Mapping[str, Args], /) -> Done: ...
    def add(self, name: str, extras: tuple[Extra, ...], /) -> Done: ...
    def capture(self, name: str, heard: Heard, /) -> Done: ...
    def missing(self) -> bool: ...
    def create(self) -> Done: ...
    def rename(self, name: str, new: str, /) -> Done: ...
    def remove(self, name: str, /) -> Done: ...
    def text(self, name: str, /) -> tuple[Opened | None, str]: ...
    def stale(self, opened: Opened, /) -> bool: ...
    def check_text(self, name: str, text: str, /) -> Done: ...
    def save_text(self, name: str, opened: Opened, text: str, /) -> Done: ...
    def export(self, heard: Heard, written: bool, /) -> tuple[str, str]: ...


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

    def save(self, _name: str, _path: str, _args: Args, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def move(self, _name: str, _path: str, _sends: Mapping[str, Args], /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def add(self, _name: str, _extras: tuple[Extra, ...], /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def capture(self, _name: str, _heard: Heard, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def missing(self) -> bool:
        return False

    def create(self) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def rename(self, _name: str, _new: str, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def remove(self, _name: str, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def text(self, _name: str, /) -> tuple[Opened | None, str]:
        return None, NO_DESK

    def stale(self, _opened: Opened, /) -> bool:
        return False

    def check_text(self, _name: str, _text: str, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def save_text(self, _name: str, _opened: Opened, _text: str, /) -> Done:
        return Done(NO_DESK, deskops.BAD)

    def export(self, _heard: Heard, _written: bool, /) -> tuple[str, str]:
        return "", NO_DESK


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
    #: What that look found, as far as the window shows it.
    desk_seen: tuple[object, ...]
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
    #: The chosen line by its register, the register and the value a
    #: line's question is about, and the sends its route is to follow.
    desk_line: str
    line_asked: tuple[str, Args]
    line_sends: Mapping[str, Args] | None
    heard: Mapping[str, Args]
    example: bool
    unread: bool
    #: Whether this app wrote values the interface has not said since.
    unheard: bool
    presence: str
    windows: list[str]
    mixer: Mixer

    def start_desk(self) -> None:
        """Nothing known of a desk yet; the interface's word is what the
        session says it is."""
        self.heard, self.unheard = {}, False
        self.desks = NoDesks()
        self.desk_said = lambda: self.heard
        self.found, self.judged, self.desk_looked = Found(None, "", ""), (), None
        self.desk_filter, self.desk_first = "all", 0
        self.desk_seen = ()
        self.desk_names, self.desk_choice = [], ""
        self.desk_asked, self.desk_question = None, ""
        self.desk_job, self.desk_done = None, None
        self.desk_page, self.desk_compared = "interface", ["", ""]
        self.compared, self.compare_note, self.checked = (), "", Checked(())
        self.desk_line, self.line_asked, self.line_sends = "", ("", ()), None

    def desk_read(self) -> bool:
        """Whether what the interface said is a read of it: the example's
        always, a real one's once it was read and while it is there."""
        return self.example or (not self.unread and self.presence != "absent")

    def looks_at_desk(self) -> bool:
        """Whether a window that holds the desk's file against the interface
        is open: what this app wrote is read back then."""
        return "desk" in self.windows or "deskfiles" in self.windows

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
        self.desk_looked, before = now, self.desk_seen
        self.desk_names = self.desks.names()
        self.look_at_desk(self.desks.current(), self.desk_said(), self.desk_read())
        self.look_at_page()
        self.desk_seen = self._looked()
        return ended or self.desk_seen != before

    def _looked(self) -> tuple[object, ...]:
        return (self.found, self.judged, self.desk_first, self.desk_names, self.compared,
                self.compare_note, self.checked, self.unheard)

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
            found.config, said, read=read, written=self.held())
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

    def choose_line(self, path: str) -> None:
        """A press on a line of the desk against the interface chooses it."""
        self.desk_line = path

    def chosen_line(self) -> Judged | None:
        """The chosen line as the desk holds it now: of a volume that a route
        and a key declare, the key's, which an apply writes last."""
        return next((line for line in reversed(self.judged) if line.path == self.desk_line), None)

    def choose_desk(self, place: int) -> None:
        """The desk the chooser shows, by its place among the desks."""
        if 0 <= place < len(self.desk_names):
            self.desk_choice = self.desk_names[place]

    def chosen_desk(self) -> str:
        """The desk a hand would use: the chosen one, or the one in effect."""
        return self.desk_choice or self.found.name

    def _standing(self) -> bool:
        """Whether a solo or a key of the control room stands in the mix's place."""
        return any(channel.solo for channel in self.mixer.channels()) or any(
            monitoring.on(self.mixer, key) for key in monitoring.KEYS)

    def _in_the_way(self, path: str) -> str:
        """What stands on the interface in the place of a value of the mix,
        so the desk's cannot go there; an option of the interface is none."""
        return STANDS_IN if path not in device.SETTABLE and self._standing() else ""

    def use_option(self, path: str, args: Args, desk: str) -> None:
        """Set an option of the interface (``optionkeys``)."""
        raise NotImplementedError

    def ask_desk(self, what: str) -> None:
        """A hand asks to use the chosen desk ("use"), to have the service
        read its desk again ("reload"), to use the desk's value of the
        chosen line or to save the interface's: ask first, or say why not."""
        if self.desk_job is not None:
            self.say(BUSY)
            return
        if what in (deskline.USE, deskline.SAVE):
            # On what the interface holds now, not on a look up to a second old.
            self.look_at_desk(self.desks.current(), self.desk_said(), self.desk_read())
            self._ask_line(what)
            return
        if self._standing():
            # The app puts back what stood there before, over the desk.
            self.say(STANDS_IN)
            return
        said, read = self.desk_said(), self.desk_read()
        if what == "reload":
            found = self.desks.current()
            judged = () if found.config is None else deskstate.judge(
                found.config, said, read=read, written=self.held())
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
            name, deskstate.judge(found.config, said, read=read, written=self.held()))

    def held(self) -> Mapping[str, Args]:
        """What the interface holds, as far as this app knows it."""
        return self.desk_said()

    def _move(self, line: Judged, key: str) -> Move | None:
        """How a route would follow the send of a line no key declares."""
        config = self.found.config
        return None if key or config is None else deskstate.route_move(
            config, line.path, self.held())

    def _ask_line(self, what: str) -> None:
        """The question before a line's key acts, or why it cannot."""
        line, found, sends = self.chosen_line(), self.found, None
        if line is None or found.config is None:
            self.say(deskline.CHOOSE)
            return
        if what == deskline.USE:
            args = deskstate.desk_args(found.config, line.path)
            paths = None if args is None else deskline.writes(self.mixer, line.path, args)
            why = deskline.use_refusal(line, paths) or self._in_the_way(line.path)
            caution = (device.caution(line.path, int(args[0]))
                       if args and line.path in device.SETTABLE else "")
            question = "" if why or paths is None or args is None else deskline.use_question(
                line, paths, caution, deskline.undone(self.mixer, line.path, args))
        else:
            key, maker = deskstate.file_key(found.config, line.path)
            move = self._move(line, key)
            args = self.held().get(line.path)
            why = deskline.save_refusal(line, key, maker, move) or (
                SAVED_IN if self._standing() else UNHEARD if self.unheard
                else "" if args is not None else deskline.NOT_READ)
            question = deskline.save_question(line, key, deskview.called(found.name))
            if move is not None:
                sends = dict(self.held())
                question = deskline.move_question(move, deskview.called(found.name))
        if why or args is None:
            self.say(why or deskline.CHOOSE)
            return
        self.desk_asked, self.line_asked = (what, found.name), (line.path, args)
        self.line_sends = sends
        self.desk_question = question

    def answer_desk(self, yes: bool) -> None:
        """The answer to the question: on a yes the operation starts."""
        asked, self.desk_asked, self.desk_question = self.desk_asked, None, ""
        if not yes or asked is None or self.desk_job is not None:
            return
        (what, name), desks, (path, args) = asked, self.desks, self.line_asked
        sends = self.line_sends
        if what == deskline.USE:
            self._use_line(path, args)
        elif what == deskline.SAVE:
            self.desk_job = Job("Saving into %s…" % deskview.called(name),
                                lambda: desks.save(name, path, args) if sends is None
                                else desks.move(name, path, sends))
        elif what == "reload":
            self.desk_job = Job("oscmix.service reads its desk again…", desks.reload)
        else:
            self.desk_job = Job("The service writes %s and reads it back…"
                                % deskview.called(name), lambda: desks.use(name))

    def _use_line(self, path: str, args: Args) -> None:
        """The desk's value goes into the mixer as one step; the app writes
        what changed. Asked again, since the mixer may have moved."""
        line = self.chosen_line()
        paths = deskline.writes(self.mixer, path, args)
        why = deskline.use_refusal(line, paths) or self._in_the_way(path)
        if line is None or line.path != path or paths is None or why:
            self.say(why or deskline.CHOOSE)
            return
        if path in device.SETTABLE:
            self.use_option(path, args, line.desk)
            self.desk_looked = None
            return
        undo = deskline.undone(self.mixer, path, args)
        self._step("%s from the desk" % path, ("desk", path),
                   lambda: reports.absorb(self.mixer, path, args))
        self.desk_done = Done(deskline.used(line, paths, undo), deskops.OK)
        self.say(self.desk_done.words)
        # The list looks again at the next draw, not a second later.
        self.desk_looked = None

    def desk_view(self) -> dict[str, object]:
        """What the window shows around the lines, and of the operations."""
        job, done = self.desk_job, self.desk_done
        return deskview.view(self.found, self.judged, self.desk_filter, self.desk_first) | (
            deskview.acts(self.desk_names, self.chosen_desk(), self.desk_asked,
                          self.desk_question, job.busy if job is not None else "",
                          done.words if done is not None else "",
                          done.tone if done is not None else "")) | {
            **({"sum": READING_BACK} if self.unheard else {}),
            # The example has no interface to read.
            "readable": not self.example} | self._page_view() | self._line_view() | (
            {"answer": deskline.answer(*self.desk_asked)} if self.desk_asked is not None
            and self.desk_asked[0] in (deskline.USE, deskline.SAVE) else {})

    def _line_view(self) -> dict[str, object]:
        """The chosen line, what follows from its state, and whether each of
        its keys may act; a dimmed key says why when it is pressed."""
        line, config = self.chosen_line(), self.found.config
        if line is None or config is None:
            return {"line": "", "line-effect": "", "line-use": False, "line-save": False}
        key, maker = deskstate.file_key(config, line.path)
        return {"line": line.path, "line-effect": deskstate.effect(line),
                "line-use": not deskline.line_refusal(line),
                "line-save": not deskline.save_refusal(
                    line, key, maker, self._move(line, key))}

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
        if page in ("interface", "add"):
            return shown
        counted = {"count": len(self.desk_rows()), "first": self.desk_first}
        if page == "compare":
            return shown | counted | deskpages.compare_view(
                self.compared_desks(), self.desk_names, self.compared, self.compare_note)
        return shown | counted | deskpages.check_view(self.checked)

    def desk_choices(self) -> list[str]:
        """The desks as the chooser lists them."""
        return deskview.desk_names(self.desk_names, self.found.name)


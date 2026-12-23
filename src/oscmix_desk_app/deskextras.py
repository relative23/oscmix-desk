"""What the interface holds and the desk does not say: the board's part for
the page "Add" of the Desk window.

The page lists every value and send a file of the desk could say and this
one does not (``deskadd.undeclared``), a section of the file at a time.
The first filter keeps what this app wrote since it connected, as that is
mostly what a hand wants to keep. A press chooses a line or the head of a
section, and the key under the list adds it to the file after a question.
The playback sends are the ones the backend took from this app, since the
interface never says them. Nothing here knows the toolkit.
"""

from collections.abc import Iterable, Mapping

from oscmix_desk.deskadd import Extra, undeclared
from oscmix_desk.devices import device_for_name
from oscmix_desk.model import Config
from oscmix_desk.reconcile import policy_for
from oscmix_desk.registers import PIN

from . import deskops, deskview
from .deskcapture import CaptureRequests
from .deskkeys import BUSY, NO_DESK, READING_BACK, SAVED_IN, UNHEARD
from .deskops import Heard, Job
from .wire import Args

#: The page's key among the pages, and what its question is about.
PAGE, ADD = "add", "add-line"

#: The filters, by key and as their keys read.
FILTERS = (("app", "Set in this app"), ("route", "Routes"), ("input", "Inputs"),
           ("output", "Outputs"), ("other", "Others"))
#: The line that stands for every line of the first filter.
EVERY = "*"

CHOOSE = "Press a line of the list or the head of a section first"
NOT_READ = "The interface has not been read"
NONE = {"app": "Nothing this app has set is missing from the desk. The other keys show "
               "everything else the interface holds.",
        "route": "Every send that a route can say is in the desk"}
#: What the interface says all the time and no desk holds.
RESTLESS = ("/hardware/dsp", "/durec/")


def kind(extra: Extra) -> str:
    """The filter that keeps an addition."""
    words = extra.sections[0].split(":")
    if words[0] in ("route", "playback"):
        return "route"
    return next((row for row in ("input", "output") if row in words), "other")


def picked(extras: Iterable[Extra], chosen: str, wrote: Iterable[str]) -> list[Extra]:
    """The additions a filter keeps; ``wrote`` names what this app wrote."""
    if chosen != "app":
        return [extra for extra in extras if kind(extra) == chosen]
    wrote = {path for path in wrote if not path.endswith("/stereo")}
    return [extra for extra in extras if wrote.intersection(extra.paths)]


def _said(extra: Extra) -> dict[str, str]:
    return dict(extra.options)


def _send(extra: Extra) -> str:
    """A route in a few words."""
    said = _said(extra)
    source = next(row for row in ("input", "playback") if row in said)
    return "%s %s to output %s" % (source.capitalize(), said[source], said["output"])


def _row(path: str, key: str, value: str, label: str, effect: str) -> dict[str, object]:
    return {"head": False, "title": "", "path": path, "desk": key, "device": value,
            "state": "adds", "label": label, "effect": effect}


def _rows(section: str, extras: list[Extra], config: Config) -> list[dict[str, object]]:
    """The lines of a section of the file; a route is one."""
    first = extras[0]
    if section.startswith("route:"):
        said = _said(first)
        value = "%s dB" % said["level"] + (", pan %s" % said["pan"] if "pan" in said else "")
        return [_row("[%s]" % section, "", value, _send(first),
                     "The desk has no route for this send. A reload writes a route again.")]
    if section.startswith("playback:"):
        return [_row("[%s]" % section, "mute", "on", "Playback pair muted",
                     "The desk does not say it, for either channel of the pair.")]
    device = device_for_name(config.device_name)
    rows: list[dict[str, object]] = [{
        "head": True, "title": "[%s] · %d" % (section, len(extras)), "path": "[%s]" % section,
        "desk": "", "device": "", "state": "", "label": "", "effect": ""}]
    for extra in extras:
        (option, value), (path,) = extra.options[0], extra.paths
        pinned = policy_for(path, device, config.policies) == PIN
        rows.append(_row(path, option, value,
                         "Not in the desk · PIN" if pinned else "Not in the desk · REMEMBER",
                         "Once it is in the desk, a reload writes it again." if pinned else
                         "Once it is in the desk, a start and a switch write it; a reload "
                         "leaves what a hand set."))
    return rows


def rows(extras: list[Extra], chosen: str, config: Config) -> list[dict[str, object]]:
    """Every line of the page under a filter."""
    sections: dict[str, list[Extra]] = {}
    for extra in extras:
        sections.setdefault(extra.sections[0], []).append(extra)
    lines = [row for section, held in sections.items() for row in _rows(section, held, config)]
    if chosen == "app" and len(extras) > 1:
        lines.insert(0, {"head": True, "title": "All that this app has set · %d" % len(extras),
                         "path": EVERY, "desk": "", "device": "", "state": "", "label": "",
                         "effect": ""})
    return lines


def meant(extras: list[Extra], line: str) -> tuple[Extra, ...]:
    """The additions a chosen line stands for: its own, those of its
    section, or all of them."""
    if line == EVERY:
        return tuple(extras)
    return tuple(extra for extra in extras
                 if line == "[%s]" % extra.sections[0] or (line,) == extra.paths)


def question(extras: tuple[Extra, ...], called: str) -> str:
    """What to know before something is added."""
    first = extras[0]
    if len(extras) > 1:
        sections = {extra.sections[0] for extra in extras}
        what = "%d values to [%s] of" % (len(extras), first.sections[0]) if (
            len(sections) == 1) else "%d values and routes to" % len(extras)
    elif len(first.options) > 1:
        what = "a route to %s: %s at %s dB?" % (called, _send(first), _said(first)["level"])
        return "Add %s oscmix.service uses it once it reads its desk again." % what
    else:
        what = "%s = %s under %s to" % (*first.options[0], " and ".join(
            "[%s]" % section for section in first.sections))
    return ("Add %s %s? What the file says now stays as it is; oscmix.service uses the "
            "addition once it reads its desk again." % (what, called))


class AdditionRequests(CaptureRequests):
    """The page of what the desk does not say, and its key."""

    #: What could be added, how many sends no route of the desk can say, and
    #: what they were read from; the filter, the chosen line, and what the question
    #: that waits is about.
    extras: tuple[Extra, ...]
    unsaid: int
    extras_of: object
    add_filter: str
    add_line: str
    adding: tuple[Extra, ...]

    def start_desk(self) -> None:
        super().start_desk()
        self.extras, self.unsaid, self.extras_of = (), 0, None
        self.add_filter, self.add_line, self.adding = "app", "", ()

    def desk_heard(self) -> Heard:
        """What the app knows of the interface now."""
        return Heard(dict(self.desk_said()), self.heard_from, self.desk_took())

    def held(self) -> Mapping[str, Args]:
        return deskops.held(self.desk_heard())

    def look_at_page(self) -> None:
        if self.desk_page == PAGE:
            self.look_at_extras()
        super().look_at_page()

    def look_at_extras(self) -> None:
        """Hold the interface against the desk's file; again only where
        either changed."""
        config, heard = self.found.config, self.desk_heard()
        if config is None or not self.desk_read():
            self.extras, self.unsaid, self.extras_of = (), 0, None
            return
        said = {path: args for path, args in heard.said.items() if not path.startswith(RESTLESS)}
        read_from = (config, said, heard.took)
        if read_from == self.extras_of:
            return
        self.extras, left = undeclared(config, said, deskops.app_writes(heard))
        self.unsaid, self.extras_of = len(left), read_from

    def _looked(self) -> tuple[object, ...]:
        return (*super()._looked(), self.extras, self.unsaid)

    def picked_extras(self) -> list[Extra]:
        return picked(self.extras, self.add_filter, self.desk_took())

    def filter_extras(self, which: int) -> None:
        """A filter key of the page, by its place."""
        self.add_filter, self.add_line, self.desk_first = FILTERS[which][0], "", 0

    def choose_line(self, path: str) -> None:
        if self.desk_page == PAGE:
            self.add_line = path
            return
        super().choose_line(path)

    def desk_rows(self) -> list[dict[str, object]]:
        config = self.found.config
        if self.desk_page != PAGE:
            return super().desk_rows()
        return [] if config is None else rows(self.picked_extras(), self.add_filter, config)

    def ask_desk(self, what: str) -> None:
        """A hand asks to add what the chosen line stands for."""
        if what != ADD:
            super().ask_desk(what)
            return
        if self.desk_job is not None:
            self.say(BUSY)
            return
        # On what the interface holds now, not on a look up to a second old.
        self.look_at_desk(self.desks.current(), self.desk_said(), self.desk_read())
        self.look_at_extras()
        chosen = meant(self.picked_extras(), self.add_line)
        why = (NOT_READ if not self.desk_read() else SAVED_IN if self._standing()
               else UNHEARD if self.unheard else "" if chosen else CHOOSE)
        if why:
            self.say(why)
            return
        self.capture_name, self.capture_note = None, ""
        self.adding, self.desk_asked = chosen, (ADD, self.found.name)
        self.desk_question = question(chosen, deskview.called(self.found.name))

    def answer_desk(self, yes: bool) -> None:
        if self.desk_asked is None or self.desk_asked[0] != ADD:
            super().answer_desk(yes)
            return
        name, desks, adding = self.desk_asked[1], self.desks, self.adding
        self.desk_asked, self.desk_question, self.adding = None, "", ()
        if yes and self.desk_job is None:
            self.desk_job = Job("Adding to %s…" % deskview.called(name),
                                lambda: desks.add(name, adding))

    def desk_view(self) -> dict[str, object]:
        shown = super().desk_view()
        asked = self.desk_asked
        if asked is not None and asked[0] == ADD:
            shown |= {"answer": "Add to %s" % deskview.called(asked[1])}
        shown |= {"add-filter": [key for key, _ in FILTERS].index(self.add_filter)}
        if self.desk_page != PAGE:
            return shown
        extras = self.picked_extras()
        empty = "" if extras else (
            self.found.note or NO_DESK if self.found.config is None
            else NOT_READ if not self.desk_read()
            else READING_BACK if self.unheard
            else NONE.get(self.add_filter, "The desk says all of it"))
        chosen = meant(extras, self.add_line)
        return shown | {
            "count": len(self.desk_rows()), "first": self.desk_first, "empty": empty,
            "empty-tone": "", "line": self.add_line if chosen else "", "line-use": False,
            "line-save": bool(chosen), "line-effect": self._foot(chosen)}

    def _foot(self, chosen: tuple[Extra, ...]) -> str:
        """What stands under the list while the pointer is on no line."""
        if chosen:
            return "%s chosen. Add writes %s into the desk's file." % (
                deskops.many(len(chosen)).capitalize(), "it" if len(chosen) == 1 else "them")
        if self.unsaid and self.add_filter in ("app", "route"):
            return ("%d send%s of the mix fit%s no route of this desk: Save as profile keeps "
                    "or names %s." % ((self.unsaid, "", "s", "it") if self.unsaid == 1
                                      else (self.unsaid, "s", "", "them")))
        return "Press a line, or the head of a section for all of it."

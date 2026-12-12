"""What the app asks the service to do with the desk: use routing.conf or
a profile, reload the running service, write the interface's value of a
register into the desk's file, and keep the interface as a new profile.

These are the service's own operations, called as ``oscmix-session
--profile NAME``, ``--no-profile`` and a reload call them: a switch takes
the interface's lock, writes every value of the desk, reads them back,
remembers the choice and hands the new desk to the running service; a
reload has that service read its desk again and write what the desk pins;
a save changes the one key of the file that declares the register, once
the edited desk loaded and holds that value (``deskedit.save_live``); a
capture is the profile ``--capture NAME`` makes, of what the interface
said to the app and of the playback values the service and the app wrote
last (``reads.capture_of``), stored as the command stores it. A desk's
file is opened, checked and saved as text by the service (``deskfiles``),
and the interface exported as ``--dump-config`` writes it
(``reads.export_of``).
Beside the line to the interface and the desk's reading this is the third
module of the app that uses the service's code. A switch reads the
interface back for seconds, so each operation runs on a thread of its own
(``Job``), and the board asks whether it ended. Nothing here knows the
toolkit.
"""

import logging
import os
import re
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from oscmix_desk.deskedit import Saved, save_live
from oscmix_desk.deskfiles import Opened as Opened
from oscmix_desk.deskfiles import Verdict, changed, check_edit, open_file, save_edit
from oscmix_desk.discovery import serial_in
from oscmix_desk.errors import ConfigError
from oscmix_desk.journal import stamp
from oscmix_desk.log import log
from oscmix_desk.outcome import APPLIED_MISMATCHED, REFUSED, WRITTEN_IN_PART, Outcome
from oscmix_desk.paths import discover_config_path
from oscmix_desk.process import RELOAD_DONE, RELOAD_NOT_RUNNING, reload_service
from oscmix_desk.profiles import restore_main, save_capture, switch_profile
from oscmix_desk.reads import DeviceRead, capture_of, export_of

from . import deskstate
from .deskstate import MAIN, Checked, DeskFiles, Found
from .deskview import called
from .wire import Args

#: How an outcome stands: as asked, with something to know, or not done.
OK, WAIT, BAD = "ok", "wait", "bad"

NO_FILES = "No routing.conf: there is no desk file to show"


@dataclass(frozen=True)
class Done:
    """What an operation came to, in the service's words, and how it stands."""

    words: str
    tone: str


def outcome_done(outcome: Outcome) -> Done:
    """A switch's outcome as the command line says it, and how it stands.
    Refused or written in part: not done. Confirmed by the read-back (but
    for what this backend can never report), remembered for good and
    handed to the service: as asked. Anything between has something to
    know."""
    unconfirmed = set(outcome.unverified) - set(outcome.unverifiable)
    if outcome.state in (REFUSED, WRITTEN_IN_PART):
        tone = BAD
    elif outcome.state == APPLIED_MISMATCHED or unconfirmed or not outcome.persisted \
            or not outcome.durable or outcome.reload_failed:
        tone = WAIT
    else:
        tone = OK
    words = outcome.describe()
    return Done(words[:1].upper() + words[1:], tone)


def reload_done(answer: str) -> Done:
    """A reload's answer: done, no service to ask, or refused."""
    if answer == RELOAD_DONE:
        return Done("oscmix.service read its desk again and wrote what the desk pins", OK)
    if answer == RELOAD_NOT_RUNNING:
        return Done("oscmix.service is not running: there was nothing to reload", WAIT)
    return Done("The running service refused the reload and may still use its previous desk",
                BAD)


def _key(saved: Saved) -> str:
    return "[%s] %s" % (saved.place.section, saved.place.option)


def saved_done(saved: Saved, name: str) -> Done:
    """What a save came to."""
    return Done("Saved %s = %s into %s (it was %s); oscmix.service uses it once it reads its "
                "desk again" % (_key(saved), saved.after, called(name), saved.before), OK)


def refused(problem: ConfigError) -> Done:
    """A refusal of the service, as a sentence."""
    words = str(problem)
    return Done(words[:1].upper() + words[1:], BAD)


#: What the backend took from the app, per path: the tags, the last value
#: and when, as the service's journal keeps a write.
Took = dict[str, tuple[str, Args, str]]


class Heard(NamedTuple):
    """What the app knows of the interface: what it said, its name (which
    carries its serial), and what the backend took from the app there, as
    the service's journal keeps a write."""

    said: Mapping[str, Args]
    name: str
    took: Took


#: What a profile made by the app holds beside the journal: the app's
#: writes, and how the backend links the playback channels, which the
#: device never says and the app's playback strips stand on.
APP_WRITES = "the desktop app's writes and the backend's playback links"
PLAYBACK_LINK = re.compile(r"/playback/\d+/stereo")
#: What the service warns of when a profile holds no playback send, and
#: of a reported value it leaves out; an input cell of the mix it leaves
#: out, which its base silences at a switch.
NO_PLAYBACK = "the capture knows no playback routing"
LEFT_OUT = "incomplete export: "
LEFT_CELL = re.compile(r"incomplete export: /mix/\d+/input/\d+: ")
#: The line of an export's section of writes where none is known.
NOTHING_WRITTEN = "\n# The journal holds no playback route or mute flag.\n"


@contextmanager
def _told() -> Iterator[list[str]]:
    """What the service's code warns of meanwhile, kept for the window
    and not printed."""
    told: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            told.append(record.getMessage())

    keep = Keep(logging.WARNING)
    log.addHandler(keep)
    try:
        yield told
    finally:
        log.removeHandler(keep)


def captured(heard: Heard, name: str, desk: Found, path: Path | None) -> tuple[Path, list[str]]:
    """The interface as the profile ``--capture NAME`` makes, of what the
    app heard and wrote: the stored file, and what the service warned of."""
    if desk.config is None:
        raise ConfigError(desk.note or "no desk is in effect")
    with _told() as told:
        text = capture_of(_reading(heard), desk.config, path, _app_writes(heard), APP_WRITES)
        return save_capture(name, text, path), told


def _reading(heard: Heard) -> DeviceRead:
    return DeviceRead(dict(heard.said), serial_in(heard.name) or "?", "")


def _app_writes(heard: Heard) -> Took:
    """What the app wrote, as the journal keeps a write, and the backend's
    links, which stand now, later than any write before them."""
    now = stamp(time.time())
    return {**heard.took, **{link: ("i", tuple(args), now) for link, args in heard.said.items()
                             if PLAYBACK_LINK.fullmatch(link)}}


def exported(heard: Heard, written: bool, desk: Found, path: Path | None) -> str:
    """The interface as ``--dump-config`` writes it, of what the app heard;
    ``written`` adds the writes, as ``--include-written`` does."""
    if desk.config is None:
        raise ConfigError(desk.note or "no desk is in effect")
    with _told():
        return export_of(_reading(heard), desk.config, path, include_written=written,
                         also=_app_writes(heard) if written else None,
                         also_from=APP_WRITES if written else "")


def writes_in(text: str) -> bool:
    """Whether an export made with the writes holds one."""
    return NOTHING_WRITTEN not in text


def captured_done(name: str, told: list[str], example: bool = False) -> Done:
    """What a capture came to, and what to know of it before a switch to it."""
    words = ["Example: captured profile %s; no file was written" % name if example
             else "Captured profiles/%s.conf: a switch to it makes it the desk in effect" % name]
    if any(note.startswith(NO_PLAYBACK) for note in told):
        words.append("No playback send is in it: none was written that the app knows of")
    left = [note for note in told if note.startswith(LEFT_OUT)]
    cells = sum(1 for note in left if LEFT_CELL.match(note))
    if cells:
        words.append("%d input cell%s of the mix %s left out, as no route says %s: a switch "
                     "to it silences %s" % (cells, "" if cells == 1 else "s",
                                            "is" if cells == 1 else "are",
                                            "it" if cells == 1 else "them",
                                            "it" if cells == 1 else "them"))
    if len(left) > cells:
        words.append("The head of the file names what %sit leaves out" % ("else " if cells
                                                                          else ""))
    return Done(". ".join(words), WAIT if len(words) > 1 else OK)


def _profile(name: str) -> str | None:
    return None if name == MAIN else name


def _beside(done: Done, path: Path) -> Done:
    """What the service said on one line, its files named from
    routing.conf's folder."""
    return Done(" ".join(done.words.replace(str(path.parent) + os.sep, "").split()),
                done.tone)


def _check_text(name: str, text: str, path: Path) -> Done:
    try:
        with _told():
            return _beside(checked_done(check_edit(_profile(name), text, path)), path)
    except ConfigError as problem:
        return _beside(refused(problem), path)


def _save_text(name: str, opened: Opened, text: str, path: Path, example: bool) -> Done:
    try:
        with _told():
            return _beside(file_saved_done(save_edit(_profile(name), opened, text, path),
                                           name, example), path)
    except ConfigError as problem:
        return _beside(refused(problem), path)


def _notes(verdict: Verdict) -> list[str]:
    """What to know of an edit that stands."""
    notes = []
    if verdict.ignored:
        notes.append("The service ignores a part of it, and --check refuses it: %s"
                     % verdict.ignored)
    if verdict.broken:
        notes.append("%d other desk%s did not load before the edit either: %s" % (
            len(verdict.broken), "" if len(verdict.broken) == 1 else "s", verdict.broken[0]))
    return notes


def _loads(verdict: Verdict) -> str:
    """Which desks load with an edit."""
    others = len(verdict.desks) - 1
    if others < 2:
        return "it loads, and so does the profile read onto it" if others else "it loads"
    return "it loads, and so do the %d profiles read onto it" % others


def checked_done(verdict: Verdict) -> Done:
    """What the check of an edit came to."""
    if verdict.refusal:
        return Done("Refused: %s" % verdict.refusal, BAD)
    notes = _notes(verdict)
    return Done(". ".join(["Checked: %s" % _loads(verdict), *notes]), WAIT if notes else OK)


def file_saved_done(verdict: Verdict, name: str, example: bool = False) -> Done:
    """What the save of an edited file came to."""
    if example:
        first = "Example: %s holds the edit now; no file was written" % called(name)
    elif name == MAIN:
        first = "Saved routing.conf: oscmix.service uses it once it reads its desk again"
    else:
        first = ("Saved profiles/%s.conf: a switch to it, or a reload while it is in effect, "
                 "writes it" % name)
    notes = _notes(verdict)
    return Done(". ".join([first, *notes]), WAIT if notes else OK)


class Job:
    """One operation on a thread of its own; ``result`` is None until it ended."""

    def __init__(self, busy: str, work: Callable[[], Done]) -> None:
        self.busy = busy
        self.result: Done | None = None
        self._thread = threading.Thread(target=self._run, args=(work,), name="desk-operation",
                                        daemon=True)
        self._thread.start()

    def _run(self, work: Callable[[], Done]) -> None:
        try:
            self.result = work()
        except Exception as fault:  # the window must learn that it ended
            self.result = Done("The operation failed: %s" % fault, BAD)

    def wait(self, seconds: float) -> None:
        """Wait for the end, for a caller that has nothing else to do."""
        self._thread.join(seconds)


class ServiceDesks:
    """The desks this session finds, and the service's operations on them."""

    def __init__(self, find: Callable[[], Path | None] = discover_config_path) -> None:
        self._files = DeskFiles(find)
        self._find = find

    def current(self) -> Found:
        return self._files.current()

    def names(self) -> list[str]:
        return self._files.names()

    def named(self, name: str) -> Found:
        return self._files.named(name)

    def check(self) -> Checked:
        return self._files.check()

    def use(self, name: str) -> Done:
        """Use a desk, as ``--no-profile`` or ``--profile NAME`` does."""
        path = self._find()
        return outcome_done(restore_main(path) if name == MAIN else switch_profile(name, path))

    def reload(self) -> Done:
        """Have the running service read its desk again, as its reload does."""
        return reload_done(reload_service())

    def save(self, name: str, path: str, args: Args, /) -> Done:
        """Write the interface's value of a register into a desk's file."""
        try:
            saved = save_live(path, args, None if name == MAIN else name, self._find())
        except ConfigError as problem:
            return refused(problem)
        return saved_done(saved, name)

    def capture(self, name: str, heard: Heard, /) -> Done:
        """Keep what the interface holds as a new profile, as ``--capture
        NAME`` does."""
        try:
            _stored, told = captured(heard, name, self.current(), self._find())
        except ConfigError as problem:
            return refused(problem)
        return captured_done(name, told)

    def text(self, name: str, /) -> tuple[Opened | None, str]:
        """A desk's file as text, or why it cannot be read."""
        path = self._find()
        if path is None:
            return None, NO_FILES
        try:
            return open_file(_profile(name), path), ""
        except ConfigError as problem:
            return None, _beside(refused(problem), path).words

    def stale(self, opened: Opened, /) -> bool:
        """Whether the disk holds another file than the one opened."""
        return changed(opened)

    def check_text(self, name: str, text: str, /) -> Done:
        """Whether an edited text of a desk's file would stand."""
        path = self._find()
        return Done(NO_FILES, BAD) if path is None else _check_text(name, text, path)

    def save_text(self, name: str, opened: Opened, text: str, /) -> Done:
        """Put an edited text in a desk's file's place, once it was checked."""
        path = self._find()
        return Done(NO_FILES, BAD) if path is None else _save_text(
            name, opened, text, path, example=False)

    def export(self, heard: Heard, written: bool, /) -> tuple[str, str]:
        """The interface as a config, or why it cannot be one."""
        try:
            return exported(heard, written, self.current(), self._find()), ""
        except ConfigError as problem:
            return "", refused(problem).words


class ExampleDesks:
    """The example's desks: routing.conf, one profile, and those a hand
    captured. A switch makes another the desk in effect and writes
    nothing."""

    def __init__(self) -> None:
        self._texts = dict(deskstate.EXAMPLE_TEXTS)
        self._found = {name: deskstate.example(name) for name in self._texts}
        self._in_effect = MAIN

    def current(self) -> Found:
        return self._found[self._in_effect]

    def names(self) -> list[str]:
        return list(self._found)

    def named(self, name: str) -> Found:
        return self._found[name]

    def check(self) -> Checked:
        return Checked(tuple(name if name == MAIN else "profiles/%s.conf" % name
                             for name in self._texts))

    def use(self, name: str) -> Done:
        self._in_effect = name
        return Done("Example: %s is the desk in effect now; nothing was written" % called(name),
                    OK)

    def reload(self) -> Done:
        return Done("Example: no service was asked; nothing was written", WAIT)

    def save(self, name: str, path: str, args: Args, /) -> Done:
        """The service's save, on the example's files laid out for it; the
        example keeps the edited text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            try:
                saved = save_live(path, args, None if name == MAIN else name,
                                  deskstate.lay_out(Path(folder), self._texts))
            except ConfigError as problem:
                return refused(problem)
            self._texts[name] = saved.file.read_text()
        self._found = {name: deskstate.example(name, self._texts) for name in self._texts}
        return Done("Example: %s now says %s = %s (it was %s); no file was written" % (
            called(name), _key(saved), saved.after, saved.before), OK)

    def capture(self, name: str, heard: Heard, /) -> Done:
        """The service's capture, on the example's files laid out for it;
        the example keeps the new profile."""
        if name in self._texts:
            # The service would name a folder of the moment.
            return Done("Example: profile %r exists already; choose another name" % name, BAD)
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            try:
                stored, told = captured(heard, name, self.current(),
                                        deskstate.lay_out(Path(folder), self._texts))
            except ConfigError as problem:
                return refused(problem)
            self._texts[name] = stored.read_text()
        self._found = {name: deskstate.example(name, self._texts) for name in self._texts}
        return captured_done(name, told, example=True)

    def text(self, name: str, /) -> tuple[Opened | None, str]:
        """A file of the example as text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return open_file(_profile(name), deskstate.lay_out(Path(folder), self._texts)), ""

    def stale(self, _opened: Opened, /) -> bool:
        """The example's files change by this window alone."""
        return False

    def check_text(self, name: str, text: str, /) -> Done:
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return _check_text(name, text, deskstate.lay_out(Path(folder), self._texts))

    def save_text(self, name: str, _opened: Opened, text: str, /) -> Done:
        """The service's save, on the example's files laid out for it; the
        example keeps the edited text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            path = deskstate.lay_out(Path(folder), self._texts)
            done = _save_text(name, open_file(_profile(name), path), text, path, example=True)
        if done.tone != BAD:
            self._texts[name] = text
            self._found = {name: deskstate.example(name, self._texts) for name in self._texts}
        return done

    def export(self, heard: Heard, written: bool, /) -> tuple[str, str]:
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return exported(heard, written, self.current(),
                            deskstate.lay_out(Path(folder), self._texts)), ""

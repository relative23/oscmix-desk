"""What the app asks the service to do with the desk: use routing.conf or
a profile, reload the running service, and write the interface's value of
a register into the desk's file.

These are the service's own operations, called as ``oscmix-session
--profile NAME``, ``--no-profile`` and a reload call them: a switch takes
the interface's lock, writes every value of the desk, reads them back,
remembers the choice and hands the new desk to the running service; a
reload has that service read its desk again and write what the desk pins;
a save changes the one key of the file that declares the register, once
the edited desk loaded and holds that value (``deskedit.save_live``).
Beside the line to the interface and the desk's reading this is the third
module of the app that uses the service's code. A switch reads the
interface back for seconds, so each operation runs on a thread of its own
(``Job``), and the board asks whether it ended. Nothing here knows the
toolkit.
"""

import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from oscmix_desk.deskedit import Saved, save_live
from oscmix_desk.errors import ConfigError
from oscmix_desk.outcome import APPLIED_MISMATCHED, REFUSED, WRITTEN_IN_PART, Outcome
from oscmix_desk.paths import discover_config_path
from oscmix_desk.process import RELOAD_DONE, RELOAD_NOT_RUNNING, reload_service
from oscmix_desk.profiles import restore_main, switch_profile

from . import deskstate
from .deskstate import MAIN, Checked, DeskFiles, Found
from .deskview import called
from .wire import Args

#: How an outcome stands: as asked, with something to know, or not done.
OK, WAIT, BAD = "ok", "wait", "bad"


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


class ExampleDesks:
    """The example's desks: routing.conf and one profile. A switch makes
    the other one the desk in effect and writes nothing."""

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
        return Checked(("routing.conf", "profiles/late.conf"))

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

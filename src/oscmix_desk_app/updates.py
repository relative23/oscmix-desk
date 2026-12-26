"""Whether a newer release of oscmix-desk is out, and how it gets here.

The app asks GitHub for one page, the latest release, and reads only
where it is sent on to: that page's address ends in the version. Of the
answer three numbers are taken; every word and address the window shows
is written here. The question names the program and nothing else, no
version, no interface and no user. A release is asked for and not a tag:
the tag stands hours before the packages can be had.

How a release gets here depends on the installation. Where the system's
package tool can take it, a press does (``installing``); for the others the
window says what to do, with the commands where there are any that fit. No
way goes round the project's signature: the lines for pacman run the check
of a press, and who has to take files by hand is told how to check them.

A look happens when the app starts and once a day while it runs, unless
the last one was less than a day ago (a note in the user's state folder
says when) or somebody has switched it off. One that fails says nothing
by itself. Nothing here knows the toolkit or the service.
"""

import json
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import NamedTuple

PROJECT = "https://github.com/relative23/oscmix-desk"
LATEST = PROJECT + "/releases/latest"
#: What GitHub sends the question on to.
ANSWER = re.compile(re.escape(PROJECT) + r"/releases/tag/v(\d{1,4})\.(\d{1,4})\.(\d{1,4})")
#: Who asks, as far as GitHub is told.
AGENT = "oscmix-desk-app"
#: How long an answer may take, in seconds.
PATIENCE = 10.0
DAY = 24 * 3600.0
#: When to try again after a look that failed.
HOUR = 3600.0
#: How often a running app thinks of whether a look is due.
PAUSE = 5.0
#: The format of the note.
VERSION = 1

Release = tuple[int, int, int]


def release(text: str) -> Release | None:
    """The release a version belongs to: 0.12.1 for ``0.12.1.dev1`` too."""
    found = re.match(r"(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?!\d)", text)
    return None if found is None else (int(found[1]), int(found[2]), int(found[3]))


def written(number: Release) -> str:
    return "%d.%d.%d" % number


def answered(address: str) -> Release:
    """The release an answer names; anything but this project's own page of
    a release is no answer."""
    found = ANSWER.fullmatch(address)
    if found is None:
        raise ValueError("no release was named")
    return int(found[1]), int(found[2]), int(found[3])


def ask() -> Release:
    """Ask GitHub, and wait for the answer."""
    # Loaded with the first question: most of a start's time would go here.
    from urllib import error, request

    class Stay(request.HTTPRedirectHandler):
        """Where the question is sent on to is the answer."""

        def redirect_request(self, *_: object) -> None:
            return None

    question = request.Request(  # noqa: S310 -- LATEST is https, and nobody can change it
        LATEST, method="HEAD", headers={"User-Agent": AGENT})
    try:
        with request.build_opener(Stay).open(question, timeout=PATIENCE) as page:
            sent_on = page.headers.get("Location")
    except error.HTTPError as sent:
        with sent:
            sent_on = sent.headers.get("Location")
    return answered(sent_on or "")


class Way(NamedTuple):
    """How a new release is installed here: what to know, the lines for a
    terminal, none where there is no command that fits, the package tool
    that can do it at a press, and whether a hand has to check the files."""

    words: str
    commands: tuple[str, ...] = ()
    tool: str = ""
    check: bool = False


#: The package tools a press can use: one that has the project's signed
#: repository, and pacman, for which there is none.
REPOSITORY, PACMAN = "repository", "pacman"


STOP = "systemctl --user stop oscmix.service"
START = "systemctl --user start oscmix.service"
PACKAGES = "oscmix-desk oscmix-desk-app"
#: The signed repositories' files, and what updates from each.
REPOSITORIES = (
    ("etc/apt/sources.list.d/oscmix-desk.sources",
     "sudo apt update && sudo apt install --only-upgrade %s" % PACKAGES),
    ("etc/yum.repos.d/oscmix-desk.repo", "sudo dnf upgrade --refresh %s" % PACKAGES),
    ("etc/zypp/repos.d/oscmix-desk.repo",
     "sudo zypper refresh && sudo zypper update %s" % PACKAGES),
)
BY_REPOSITORY = ("Close this app, then run these lines in a terminal. The service stops for the "
                 "update and applies your desk again when it starts.")
BY_PACKAGE = ("Take the new packages from the release's page, the service's and the app's, and "
              "check that the project signed them. Close this app and stop oscmix.service, then "
              "install both in one step.")
BY_PACMAN = ("Take the two packages from the release's page, the service's and the app's, with "
             "SHA256SUMS-arch and SHA256SUMS-arch.asc, and close this app. Then run these lines "
             "in their folder. Files the project did not sign are refused.")
#: What checks and installs a release's files for pacman, by hand as at a
#: press. Its question, once all is checked, has its answer beforehand.
CHECKED = 'echo go | sudo /usr/lib/oscmix-desk/app-update %s --folder "$PWD"'
BY_IMAGE = ("Take the new packages from the release's page and check that the project signed "
            "them. Put them in place of the old ones with rpm-ostree and start the computer "
            "again.")
BY_NIX = "Take the new release into your Nix configuration and build it again."
BY_SOURCE = ("This is a source installation. Close this app, stop oscmix.service, check out v%s "
             "and run its install.sh as you did before.")


def _format(root: Path) -> str:
    """The kind of package the app was installed from, as it says itself."""
    try:
        record = json.loads((root / "usr/share/oscmix-desk/app-package.json").read_text())
        return str(record["format"])
    except (OSError, ValueError, TypeError, KeyError):
        return ""


def way(package: Path, newer: Release, root: Path = Path("/")) -> Way:
    """How the installation the app's files lie in gets a release."""
    if package.is_relative_to(root / "nix/store"):
        return Way(BY_NIX)
    if not package.is_relative_to(root / "usr/lib/oscmix-desk"):
        return Way(BY_SOURCE % written(newer))
    if (root / "run/ostree-booted").exists():
        return Way(BY_IMAGE, check=True)
    for file, command in REPOSITORIES:
        if (root / file).exists():
            return Way(BY_REPOSITORY, (STOP, command, START), REPOSITORY)
    if _format(root) == "arch":
        # No repository of the project has packages for pacman, and by
        # itself pacman takes a file nobody signed.
        return Way(BY_PACMAN, (STOP, CHECKED % written(newer), START), PACMAN)
    return Way(BY_PACKAGE, check=True)


class Look(NamedTuple):
    """The last look that was answered."""

    at: float
    latest: Release


def _noted(path: Path) -> Look | None:
    """The look a note tells of; None for no note, or one the app could not
    have written."""
    try:
        said = json.loads(path.read_text())
        at, latest = said["at"], release(said["latest"])
        if said["version"] != VERSION or isinstance(at, bool) or latest is None:
            return None
        return Look(float(at), latest)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return None


def _note(path: Path, look: Look) -> None:
    """Keep a look for the next start. Without the note that one asks again."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        beside = path.with_suffix(".new")
        beside.write_text(json.dumps({"version": VERSION, "at": look.at,
                                      "latest": written(look.latest)}) + "\n")
        os.replace(beside, path)
    except OSError:
        pass


class Lookout:
    """Looks for a newer release: when one is due and wanted, and when a
    hand asks. The question waits for its answer on a thread of its own."""

    def __init__(self, running: str, note: Path, wanted: Callable[[], bool],
                 asked: Callable[[], Release],
                 clock: Callable[[], float] = time.time) -> None:
        self.running = running
        self._note = note
        self._wanted = wanted
        self._ask = asked
        self._clock = clock
        self.look = _noted(note)
        #: Whether a question is out, and whether the last one failed.
        self.asking = False
        self.failed = False
        self._answers: SimpleQueue[Release | None] = SimpleQueue()
        self._rest_until = 0.0

    @property
    def newer(self) -> Release | None:
        """The release that is out and newer than this app, or None."""
        here = release(self.running)
        if self.look is None or here is None or self.look.latest <= here:
            return None
        return self.look.latest

    def ask_now(self) -> None:
        """Ask, unless a question is out already."""
        if self.asking:
            return
        self.asking = True
        threading.Thread(target=self._answer, name="updates", daemon=True).start()

    def _answer(self) -> None:
        """On the thread: ask, and hand over what came of it."""
        try:
            latest: Release | None = self._ask()
        except Exception:
            # No network, no name, no certificate, no page: no answer.
            latest = None
        self._answers.put(latest)

    def tick(self) -> bool:
        """Take an answer that came and ask where a look is due. True where
        there is something new to show."""
        now = self._clock()
        told = self._take(now)
        if now >= self._rest_until or self._rest_until > now + HOUR:
            self._rest_until = now + PAUSE
            if not self.asking and self._due(now) and self._wanted():
                self.ask_now()
                told = True
        return told

    def _take(self, now: float) -> bool:
        try:
            latest = self._answers.get_nowait()
        except Empty:
            return False
        self.asking, self.failed = False, latest is None
        if latest is None:
            self._rest_until = now + HOUR
        else:
            self.look = Look(now, latest)
            _note(self._note, self.look)
        return True

    def _due(self, now: float) -> bool:
        """A look is due a day after the last; a note from the future is of
        a clock that was wrong."""
        return self.look is None or not 0 <= now - self.look.at < DAY

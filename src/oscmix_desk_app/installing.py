"""The app's part of an update at a press: fetch what the system's package
tool cannot fetch by itself, start the program that changes the packages
while the app is away, and tell how far it is.

On the signed package repositories nothing is fetched here. For pacman the
two packages come from the release's page with the list of their hashes and
its signature. A file is held against that list as it arrives, so that a
broken one is said before a password is asked for; whether the project
signed the list is judged by the helper that runs as root, which takes
nobody's word for it (``packaging/app-update``).

Everything slow happens on a thread. Nothing here knows the toolkit.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import NamedTuple

from . import updaterun
from .updates import AGENT, PACMAN, PROJECT, Release, Way, release, written

LIST = "SHA256SUMS-arch"
#: The largest file a release holds for pacman, and the largest list.
LARGEST = 300 * 1024 * 1024
SHORT = 64 * 1024
#: How long the server may be silent, in seconds.
PATIENCE = 30.0

FETCHING = "Downloading %d %%"
ASKING = "Checking the new version. Your system asks for your password."
CLOSING = "Installing. The app closes now and opens again by itself."
CANCELLED = updaterun.CANCELLED
UNFETCHED = "Nothing was changed: the new version could not be downloaded."
UNSTARTED = "Nothing was changed: the update could not be started."


class Outcome(NamedTuple):
    """What came of the update this start of the app follows."""

    release: Release
    installed: bool
    words: str


def outcome(path: Path) -> Outcome | None:
    """Read the note of an update, once: it is taken away."""
    try:
        said = json.loads(path.read_text())
        path.unlink()
        number = release(said["release"])
        if said["version"] != updaterun.VERSION or number is None:
            return None
        return Outcome(number, said["installed"] is True, str(said["words"]))
    except (OSError, ValueError, TypeError, KeyError):
        return None


def possible(way: Way, root: Path = Path("/")) -> bool:
    """Whether a press can update this installation: the package tool can,
    the system can ask for a password, and it runs the service."""
    return bool(way.tool) and all((root / part).exists() for part in (
        "run/systemd/system", "usr/bin/pkexec", "usr/bin/systemd-run",
        updaterun.HELPER.lstrip("/")))


def packages(listed: str, version: str, machine: str) -> dict[str, str]:
    """The release's two packages for this machine, each with its hash."""
    found = {}
    for name in ("oscmix-desk", "oscmix-desk-app"):
        shape = re.compile(r"([0-9a-f]{64})  (%s-%s-\d+-%s\.pkg\.tar\.zst)" % (
            re.escape(name), re.escape(version), re.escape(machine)))
        [line] = [line for line in map(shape.fullmatch, listed.splitlines()) if line]
        found[line[2]] = line[1]
    return found


def fetch(number: Release, folder: Path, told: Callable[[int], None],
          page: str = PROJECT + "/releases/download") -> None:
    """Bring the release's files for pacman into a folder of their own;
    ``told`` hears how much of the packages is here, in percent."""
    from urllib import request

    version = written(number)

    def opened(name: str) -> request.Request:
        return request.Request(  # noqa: S310 -- the project's own page, and what is taken is signed
            "%s/v%s/%s" % (page, version, name), headers={"User-Agent": AGENT})

    def short(name: str) -> bytes:
        with request.urlopen(opened(name), timeout=PATIENCE) as answer:  # noqa: S310
            data: bytes = answer.read(SHORT + 1)
        if len(data) > SHORT:
            raise ValueError("%s is too large" % name)
        return data

    folder.mkdir(parents=True, exist_ok=True)
    updaterun.empty(folder)
    listed = short(LIST)
    (folder / LIST).write_bytes(listed)
    (folder / (LIST + ".asc")).write_bytes(short(LIST + ".asc"))
    wanted = packages(listed.decode("ascii"), version, os.uname().machine)
    for place, (name, digest) in enumerate(wanted.items()):
        told(100 * place // len(wanted))
        seen = hashlib.sha256()
        with (request.urlopen(opened(name), timeout=PATIENCE) as answer,  # noqa: S310
              open(folder / name, "wb") as file):
            whole = int(answer.headers.get("Content-Length") or 0)
            here = 0
            while part := answer.read(256 * 1024):
                here += len(part)
                if here > LARGEST:
                    raise ValueError("%s is too large" % name)
                file.write(part)
                seen.update(part)
                if whole:
                    told((100 * place + 100 * here // whole) // len(wanted))
        if seen.hexdigest() != digest:
            raise ValueError("%s is not the file the list names" % name)


def started(number: Release, note: Path, folder: Path | None) -> subprocess.Popen[str]:
    """Start the program that outlives the app: in a scope of its own, or a
    desktop that starts its apps as services would end it with the app."""
    command = ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--",
               "/usr/bin/python3", "-I", str(Path(updaterun.__file__).resolve()),
               written(number), "--app", str(os.getpid()), "--note", str(note)]
    if folder is not None:
        command += ["--folder", str(folder)]
    return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            text=True, start_new_session=True)


def fetched_into(environment: Mapping[str, str]) -> Path:
    """Where the packages wait for the package tool."""
    cache = environment.get("XDG_CACHE_HOME", "")
    base = Path(cache) if os.path.isabs(cache) else Path.home() / ".cache"
    return base / "oscmix-desk" / "update"


class Installer:
    """One update at a time, from the press until the app is ended."""

    def __init__(self, note: Path, folder: Path,
                 fetch: Callable[[Release, Path, Callable[[int], None]], None] = fetch,
                 start: Callable[[Release, Path, Path | None], "subprocess.Popen[str]"] = started,
                 ) -> None:
        self._note = note
        self._folder = folder
        self._fetch = fetch
        self._start = start
        #: How far it is, or why it ended without a change; whether it runs.
        self.words = ""
        self.busy = False
        self._news: SimpleQueue[tuple[bool, str]] = SimpleQueue()

    @property
    def log(self) -> Path:
        """What the package tool said."""
        return self._note.with_name(updaterun.LOG)

    def install(self, number: Release, way: Way) -> None:
        """The press. A second one while it runs does nothing."""
        if self.busy:
            return
        self.busy, self.words = True, FETCHING % 0 if way.tool == PACMAN else ASKING
        threading.Thread(target=self._work, args=(number, way), name="update",
                         daemon=True).start()

    def _work(self, number: Release, way: Way) -> None:
        """On the thread: every step tells the window of itself."""
        folder = self._folder if way.tool == PACMAN else None
        if folder is not None:
            try:
                self._fetch(number, folder, lambda done: self._news.put((True, FETCHING % done)))
            except Exception as failed:
                print("oscmix-desk-app: update: %s" % failed, file=sys.stderr)
                self._news.put((False, UNFETCHED))
                return
            self._news.put((True, ASKING))
        last = UNSTARTED
        try:
            with self._start(number, self._note, folder) as runner:
                assert runner.stdout is not None  # noqa: S101 -- for the type checker: a pipe
                for line in runner.stdout:
                    if line == "ready\n":
                        self._news.put((True, CLOSING))
                    else:
                        last = line.strip()
        except OSError as failed:
            print("oscmix-desk-app: update: %s" % failed, file=sys.stderr)
        self._news.put((False, last))

    def tick(self) -> bool:
        """Take in what the thread told; True where there is news to show."""
        told = False
        while True:
            try:
                self.busy, self.words = self._news.get_nowait()
            except Empty:
                return told
            told = True

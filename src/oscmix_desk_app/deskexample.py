"""The desks of the example: routing.conf and a profile as texts, on which
the service's own functions work as they do on files.

Each operation lays the texts out in a folder of the moment, has the
service work there, and keeps the text it left. Nothing of the machine is
read or written. Nothing here knows the toolkit.
"""

import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from oscmix_desk.config import load_config
from oscmix_desk.deskadd import Extra, add_live, save_route
from oscmix_desk.deskedit import save_live
from oscmix_desk.deskfiles import open_file
from oscmix_desk.deskfolder import remove_profile, rename_profile
from oscmix_desk.errors import ConfigError
from oscmix_desk.marker import active_profile, remember_active_profile
from oscmix_desk.paths import list_profiles, profile_path
from oscmix_desk.profiles import load_profile

from .deskops import (
    BAD,
    OK,
    WAIT,
    Done,
    Heard,
    Opened,
    added_done,
    captured,
    captured_done,
    exported,
    judge_text,
    key_of,
    moved_done,
    profile_of,
    refused,
    removed_done,
    renamed_done,
    store_text,
)
from .deskstate import MAIN, Checked, Found
from .deskview import called
from .wire import Args

#: The example desk: a route the example mixer holds, one it holds in
#: another way, input monitoring for the vocal, a pinned monitor level, a
#: gain that AutoSet owns, and a reference level the phones differ in.
EXAMPLE = """\
[device]
name = Fireface UCX II
usb-id = 2a39:3fd9

[route:main-out]
playback = 1/2
output = 1/2
level = 0.0
volume = -10.0

[route:phones]
playback = 1/2
output = 7/8
level = -4.0

[route:mics-to-phones]
input = 1/2
output = 7/8
level = -6.0

[input:1]
gain = 40.0

[input:3]
hi-z = true

[output:3]
reflevel = +13dBu
"""


#: A profile of the example desk: the same routes, quieter, the mics off
#: the phones.
EXAMPLE_PROFILE = """\
[route:main-out]
playback = 1/2
output = 1/2
level = 0.0
volume = -30.0

[route:phones]
playback = 1/2
output = 7/8
level = -12.0
"""


#: The example's files by their desk's name.
EXAMPLE_TEXTS = {MAIN: EXAMPLE, "late": EXAMPLE_PROFILE}


def lay_out(folder: Path, texts: Mapping[str, str]) -> Path:
    """The example's files in a folder, routing.conf and its profiles."""
    (folder / "profiles").mkdir()
    for name, text in texts.items():
        (folder / (name if name == MAIN else "profiles/%s.conf" % name)).write_text(text)
    return folder / MAIN


def example(name: str = MAIN, texts: Mapping[str, str] = EXAMPLE_TEXTS) -> Found:
    """A desk of the example, as the service would read it from a file:
    routing.conf, or its one profile, ``late``."""
    with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
        path = lay_out(Path(folder), texts)
        config = load_config(path) if name == MAIN else load_profile(name, path)
        return Found(config, name, "Example desk (not a file)")


class ExampleDesks:
    """The example's desks: routing.conf, one profile, and those a hand
    captured. A switch makes another the desk in effect and writes
    nothing."""

    def __init__(self) -> None:
        self._texts = dict(EXAMPLE_TEXTS)
        self._found = {name: example(name) for name in self._texts}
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
                                  lay_out(Path(folder), self._texts))
            except ConfigError as problem:
                return refused(problem)
            self._texts[name] = saved.file.read_text()
        self._found = {name: example(name, self._texts) for name in self._texts}
        return Done("Example: %s now says %s = %s (it was %s); no file was written" % (
            called(name), key_of(saved), saved.after, saved.before), OK)

    def _edit(self, name: str, edit: Callable[[str | None, Path], Done]) -> Done:
        """An edit of the service on the example's files laid out for it;
        the example keeps the edited text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            path = lay_out(Path(folder), self._texts)
            try:
                done = edit(profile_of(name), path)
            except ConfigError as problem:
                return refused(problem)
            file = path if name == MAIN else path.parent / "profiles" / ("%s.conf" % name)
            self._texts[name] = file.read_text()
        self._found = {name: example(name, self._texts) for name in self._texts}
        # Of what the service says, the example's service never comes to use it.
        return Done("Example: %s; no file was written" % done.words.partition("; oscmix")[0],
                    done.tone)

    def move(self, name: str, path: str, sends: Mapping[str, Args], /) -> Done:
        return self._edit(name, lambda profile, file: moved_done(
            save_route(path, sends, profile, file), name))

    def add(self, name: str, extras: tuple[Extra, ...], /) -> Done:
        return self._edit(name, lambda profile, file: added_done(
            add_live(extras, profile, file), name))

    def capture(self, name: str, heard: Heard, /) -> Done:
        """The service's capture, on the example's files laid out for it;
        the example keeps the new profile."""
        if name in self._texts:
            # The service would name a folder of the moment.
            return Done("Example: profile %r exists already; choose another name" % name, BAD)
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            try:
                stored, told = captured(heard, name, self.current(),
                                        lay_out(Path(folder), self._texts))
            except ConfigError as problem:
                return refused(problem)
            self._texts[name] = stored.read_text()
        self._found = {name: example(name, self._texts) for name in self._texts}
        return captured_done(name, told, example=True)

    def missing(self) -> bool:
        return False

    def create(self) -> Done:
        return Done("Example: it has its routing.conf", BAD)

    def rename(self, name: str, new: str, /) -> Done:
        return self._refile(lambda path: renamed_done(name, new, rename_profile(name, new, path)))

    def remove(self, name: str, /) -> Done:
        return self._refile(lambda path: removed_done(name, remove_profile(name, path)))

    def _refile(self, change: Callable[[Path], Done]) -> Done:
        """A change of the profiles by the service, on the example's files
        laid out for it with the desk in effect remembered; the example
        keeps what that folder holds then."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            path = lay_out(Path(folder), self._texts)
            if self._in_effect != MAIN:
                remember_active_profile(self._in_effect, path)
            try:
                done = change(path)
            except ConfigError as problem:
                return refused(problem)
            self._texts = {MAIN: path.read_text()} | {
                name: profile_path(name, path).read_text() for name in list_profiles(path)}
            self._in_effect = active_profile(path) or MAIN
        self._found = {name: example(name, self._texts) for name in self._texts}
        # Of a removed profile no file stays in the example.
        return Done("Example: %s; no file was written" % done.words.partition(";")[0], done.tone)

    def text(self, name: str, /) -> tuple[Opened | None, str]:
        """A file of the example as text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return open_file(profile_of(name), lay_out(Path(folder), self._texts)), ""

    def stale(self, _opened: Opened, /) -> bool:
        """The example's files change by this window alone."""
        return False

    def check_text(self, name: str, text: str, /) -> Done:
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return judge_text(name, text, lay_out(Path(folder), self._texts))

    def save_text(self, name: str, _opened: Opened, text: str, /) -> Done:
        """The service's save, on the example's files laid out for it; the
        example keeps the edited text."""
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            path = lay_out(Path(folder), self._texts)
            done = store_text(name, open_file(profile_of(name), path), text, path, example=True)
        if done.tone != BAD:
            self._texts[name] = text
            self._found = {name: example(name, self._texts) for name in self._texts}
        return done

    def export(self, heard: Heard, written: bool, /) -> tuple[str, str]:
        with tempfile.TemporaryDirectory(prefix="oscmix-desk-example-") as folder:
            return exported(heard, written, self.current(),
                            lay_out(Path(folder), self._texts)), ""

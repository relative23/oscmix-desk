"""The files of the desk's folder: a first routing.conf, a profile renamed,
a profile put away.

The desktop app asks for these; in a shell they are ``mkdir``, ``cp`` and
``mv``. No file is replaced, and none is deleted: a removed profile stays
beside the others as ``NAME.conf.removed``, which no list of profiles and
no switch takes for one, until a person deletes it or gives it its name
back.

A renamed profile that is the desk in effect stays it. The remembered name
changes between the new file's appearance and the old one's end, so a
service that starts at any moment of it finds the profile it is told to use.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from .errors import ConfigError
from .marker import active_profile, remember_active_profile
from .paths import desk_to_create, discover_config_path, profile_path, regular_file

#: A desk that sets nothing: what is on the interface stays there.
FIRST = """\
# The desk of oscmix-desk: what the service sets on the interface.
#
# Nothing is set yet. The desktop app adds what you want kept (Desk window,
# page Add), or write it here by hand: routing.conf.example, installed with
# oscmix-desk, shows every section.

[device]
name = Fireface UCX II
usb-id = 2a39:3fd9
"""


def create_main(environ: Mapping[str, str] | None = None) -> Path:
    """Write a first routing.conf where the service looks for the user's own;
    refused where any is found."""
    target = desk_to_create(environ)
    temporary = ""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".%s-" % target.name, suffix=".tmp",
                                         dir=target.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(FIRST)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, target)
    except OSError as exc:
        raise ConfigError("cannot create %s: %s" % (target, exc.strerror or exc)) from None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
    return target


def rename_profile(name: str, new: str, config_path: Path | None = None) -> bool:
    """Give a profile another name; whether it is the desk in effect, which
    it stays."""
    main, file = _profile(name, config_path)
    target = profile_path(new, main)
    if os.path.lexists(target):
        raise ConfigError("profile %r already exists; choose another name" % new)
    in_effect = active_profile(main) == name

    def remembered() -> None:
        if in_effect and not remember_active_profile(new, main).in_effect:
            raise ConfigError("the desk in effect could not be remembered as %r; "
                              "nothing renamed" % new)

    _move(file, target, remembered)
    return in_effect


def remove_profile(name: str, config_path: Path | None = None) -> Path:
    """Put a profile away; the file that keeps it."""
    main, file = _profile(name, config_path)
    if active_profile(main) == name:
        raise ConfigError("profile %r is the desk in effect; switch to another one first" % name)
    kept, number = file.with_name(file.name + ".removed"), 2
    while os.path.lexists(kept):
        kept, number = file.with_name("%s.removed-%d" % (file.name, number)), number + 1
    _move(file, kept, lambda: None)
    return kept


def _profile(name: str, config_path: Path | None) -> tuple[Path, Path]:
    """routing.conf, and the file of a profile that is there."""
    main = config_path or discover_config_path()
    if main is None:
        raise ConfigError("there is no routing.conf")
    file = profile_path(name, main)
    if not regular_file(file):
        raise ConfigError("there is no profile %r" % name)
    return main, file


def _move(file: Path, target: Path, between: Callable[[], None]) -> None:
    """Give a file another name that no file has, with something done while
    it has both; where that fails, the file has its old name alone again."""
    try:
        os.link(file, target, follow_symlinks=False)
    except OSError as exc:
        raise ConfigError("cannot move %s to %s: %s"
                          % (file, target.name, exc.strerror or exc)) from None
    try:
        between()
    except ConfigError:
        os.unlink(target)
        raise
    try:
        os.unlink(file)
    except OSError as exc:
        raise ConfigError("%s is there as %s too: %s"
                          % (file, target.name, exc.strerror or exc)) from None

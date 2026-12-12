"""Open, check and save a file of the desk as text.

The desktop app's "Desk files" window shows routing.conf and the profiles
as they are on disk and lets a hand edit them there. An edit is held
against the files as they stand, without the device: the edited desk must
load as the service loads it, and no desk may load worse than it did. A
desk loads whole, in part (a section the device cannot apply is ignored
with a warning, and ``--check`` refuses it) or not at all. A profile is
read onto routing.conf, so an edit of routing.conf is held against every
profile as well. A desk that loaded no better before the edit is named, not
blamed on it.

A save runs the same check on the text written beside the file and then
puts it in the file's place in one rename, as ``deskedit`` does; a file
changed meanwhile is left as it is. The running service keeps the desk it
read until it reads it again.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .config import load_config
from .deskedit import replace_checked
from .errors import ConfigError
from .model import Config
from .paths import discover_config_path, list_profiles, profile_path
from .profiles import profile_at

#: How a desk loads: whole, with a part the service ignores, or not at all.
WHOLE, IN_PART, NOT_AT_ALL = 2, 1, 0


@dataclass(frozen=True)
class Opened:
    """A file of the desk as it was read: its path, its text with plain
    line ends, whether its lines end as DOS lines do, and the file then."""

    file: Path
    text: str
    dos: bool
    stat: os.stat_result


@dataclass(frozen=True)
class Verdict:
    """What an edit comes to: why it is refused ("" when it stands), the
    desks that load with it, what of the edited desk the service ignores
    (and ``--check`` refuses), and the desks that did not load before
    either, each with its reason."""

    refusal: str
    desks: tuple[str, ...] = ()
    ignored: str = ""
    broken: tuple[str, ...] = ()


def desk_file(profile: str | None, config_path: Path | None = None) -> Path:
    """The file of routing.conf (None) or of a profile."""
    config_path = config_path or discover_config_path()
    if config_path is None:
        raise ConfigError("there is no routing.conf")
    return Path(config_path) if profile is None else profile_path(profile, config_path)


def open_file(profile: str | None, config_path: Path | None = None) -> Opened:
    """The text of routing.conf (None) or of a profile."""
    named = desk_file(profile, config_path)
    try:
        with open(os.path.realpath(named), encoding="utf-8", newline="") as stream:
            stat, text = os.fstat(stream.fileno()), stream.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError("cannot read %s: %s"
                          % (named, getattr(exc, "strerror", None) or exc)) from None
    dos = "\r\n" in text and text.count("\r") == text.count("\n") == text.count("\r\n")
    return Opened(named, text.replace("\r\n", "\n") if dos else text, dos, stat)


def changed(opened: Opened) -> bool:
    """Whether the file is no longer the one that was opened."""
    try:
        now = os.stat(os.path.realpath(opened.file))
    except OSError:
        return True
    was = opened.stat
    return (now.st_ino, now.st_size, now.st_mtime_ns) != (was.st_ino, was.st_size, was.st_mtime_ns)


def check_edit(profile: str | None, text: str, config_path: Path | None = None) -> Verdict:
    """What an edited text of routing.conf (None) or of a profile comes to;
    nothing is written but a copy of the text in a folder of the moment."""
    named = desk_file(profile, config_path)
    main = Path(config_path or named)
    with tempfile.TemporaryDirectory(prefix="oscmix-desk-check-") as folder:
        written = Path(folder) / named.name
        written.write_text(text, encoding="utf-8")
        return _judge(profile, written, main)


def save_edit(profile: str | None, opened: Opened, text: str,
              config_path: Path | None = None) -> Verdict:
    """Check the edited text and put it in the file's place; a refusal, or a
    file changed since it was opened, is a ConfigError and writes nothing."""
    main = Path(config_path or desk_file(profile, config_path))
    verdicts: list[Verdict] = []

    def check(written: Path) -> None:
        verdicts.append(_judge(profile, written, main))
        if verdicts[0].refusal:
            raise ConfigError(verdicts[0].refusal)

    replace_checked(Path(os.path.realpath(opened.file)), opened.stat,
                    text.replace("\n", "\r\n") if opened.dos else text, check)
    return verdicts[0]


def _judge(profile: str | None, written: Path, main: Path) -> Verdict:
    """Hold the edited text, written at ``written``, against the files."""
    def loads(path: Path, name: str | None, onto: Path) -> Callable[[bool], Config]:
        if name is None:
            return lambda strict: load_config(path, strict=strict)
        return lambda strict: profile_at(path, name, onto, None, strict=strict)

    real = main if profile is None else profile_path(profile, main)
    mine = _name(profile, main)

    def said(reason: str) -> str:
        """A reason with the edited file under its own name."""
        return reason.replace(str(written), str(real))

    now, why = _how(loads(written, profile, main))
    before, _ = _how(loads(real, profile, main))
    if now == NOT_AT_ALL:
        return Verdict(said(why))
    if now < before:
        return Verdict("the service would ignore a part of %s: %s" % (mine, said(why)))
    desks, broken = [mine], []
    for other in list_profiles(main) if profile is None else ():
        path = profile_path(other, main)
        was, reason = _how(loads(path, other, main))
        then, reason_then = _how(loads(path, other, written))
        name = _name(other, main)
        if then < was:
            return Verdict("%s would %s with it: %s" % (
                name, "no longer load" if then == NOT_AT_ALL else "load only in part",
                said(reason_then)))
        if then == NOT_AT_ALL:
            broken.append("%s: %s" % (name, said(reason)))
        else:
            desks.append(name)
    return Verdict("", tuple(desks), said(why), tuple(broken))


def _name(profile: str | None, main: Path) -> str:
    """A desk's file as named beside routing.conf."""
    return main.name if profile is None else "profiles/%s.conf" % profile


def _how(load: Callable[[bool], object]) -> tuple[int, str]:
    """How a desk loads, and why not whole."""
    try:
        load(True)
    except ConfigError as exc:
        why = str(exc)
    else:
        return WHOLE, ""
    try:
        load(False)
    except ConfigError as exc:
        return NOT_AT_ALL, str(exc)
    return IN_PART, why

"""Set one value of a desk file to what the interface holds.

The desktop app's "Save live" asks for this: a register the desk declares
in a section of its file (``[input:3] gain``, ``[eq:output:5] band1freq``,
``[echo] time``) takes the value the interface reported. The file changes
in that one key's value; every other byte stays, comments, blank lines and
the order included. A register a route or the desk's base makes is refused
with the route named: its level stands for several cells, and which of them
to believe is a question for a person, not for this code.

Nothing reaches the file unchecked. The edited text is written beside the
file and loaded as the service loads that desk; it must declare the
interface's value for the register, as the apply's own comparison judges
it, and must otherwise be the same desk. Only then does it take the file's
place, in one rename, unless the file changed meanwhile. A link is
followed to the file it names. The running service keeps the desk it read
until it reads it again.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from .config import load_config
from .devices import device_for_name
from .dump import config_value, render_value
from .errors import ConfigError
from .model import Config
from .osc import Args
from .paths import discover_config_path, profile_path
from .profiles import profile_at
from .reconcile import desired, link_messages, mix_messages, plan
from .registers import ENABLE_OPTION, ENUM, Register, nested_families, register_at

#: An inline comment begins at one of these after a space, as the service's parser reads it.
COMMENTS = ("#", ";")
_HEADER = re.compile(r"\[(?P<header>.+)\]")
_OPTION = re.compile(r"\s*(?P<option>.*?)\s*[=:]\s*")


@dataclass(frozen=True)
class Place:
    """Where a desk file declares a register: its section and key."""

    section: str
    option: str


@dataclass(frozen=True)
class Saved:
    """What was written: the file, the key, and its value before and after."""

    file: Path
    place: Place
    before: str
    after: str


def place_of(config: Config, path: str) -> Place | None:
    """The section and key that declare a register, as the service's dump
    names them; None for a register no section declares."""
    device = device_for_name(config.device_name)
    for setting in config.channels:
        if "/%s/%d/%s" % (setting.family, setting.channel, setting.option) != path:
            continue
        sub, _, rest = setting.option.partition("/")
        if rest:
            return Place("%s:%s:%d" % (sub, setting.family, setting.channel), rest)
        if setting.option in nested_families(device, setting.family):
            return Place("%s:%s:%d" % (sub, setting.family, setting.channel), ENABLE_OPTION)
        return Place("%s:%d" % (setting.family, setting.channel), setting.option)
    for found in config.globals:
        if found.path == path:
            return Place(found.family, found.option)
    return None


def maker(config: Config, path: str) -> str:
    """What makes a register the desk declares outside a section."""
    for entry in desired(config):
        if entry.path == path and entry.base:
            return "the desk's base ([desk] base = %s)" % config.base
    # The last route of the desk wins a register, and over the base's routes
    # too, which share a link with it at times (and stand last in the list).
    for route in reversed(config.routes):
        if not route.base and any(
                made == path for made, _, _ in link_messages(route) + mix_messages(route)):
            return "the route %s" % route.name
    return ""


def _identity(header: str) -> tuple[str | int, ...]:
    """A section's name as the service tells sections apart: a channel's
    number with or without spaces around it."""
    parts = header.split(":")
    return tuple(int(part) if part.strip().isdigit() else part for part in parts)


def _content(line: str) -> str:
    """A line without its inline comment."""
    ends = [index for index in range(len(line)) if line[index] in COMMENTS
            and (index == 0 or line[index - 1].isspace())]
    return line[:min(ends)] if ends else line


def edited(text: str, place: Place, value: str) -> tuple[str, str]:
    """The text with the key's value replaced, and the value it had. The
    key's line keeps its spaces and its comment."""
    lines = text.splitlines(keepends=True)
    wanted, section = _identity(place.section), None
    indent, option = 0, False
    for number, whole in enumerate(lines):
        line = whole.rstrip("\r\n")
        content = _content(line)
        if not content.strip():
            continue  # blank, or a comment (its mark stands first or after a space)
        depth = len(line) - len(line.lstrip())
        if option and depth > indent:
            continue  # a value's continuation
        indent, option = depth, False
        header = _HEADER.match(content.strip())
        if header is not None:
            section = _identity(header.group("header"))
            continue
        found = _OPTION.match(content)
        if found is None:
            continue
        option = True
        if section == wanted and found.group("option").lower() == place.option:
            start, end = found.end(), len(content.rstrip())
            lines[number] = line[:start] + value + line[end:] + whole[len(line):]
            return "".join(lines), line[start:end]
    raise ConfigError("[%s] %s was not found in the file" % (place.section, place.option))


def _without(config: Config, path: str) -> Config:
    """The desk without the setting that declares a register."""
    return replace(config, channels=tuple(
        setting for setting in config.channels
        if "/%s/%d/%s" % (setting.family, setting.channel, setting.option) != path),
        globals=tuple(setting for setting in config.globals if setting.path != path))


def _holds(config: Config, path: str, args: Args) -> bool:
    """Whether a desk declares the reported value for a register, as an apply judges it."""
    entries = [entry for entry in desired(config) if entry.path == path]
    device = device_for_name(config.device_name)
    return len(entries) == 1 and not plan(entries, {path: args}, device).writes


def _named(register: Register, args: Args) -> Args:
    """A choice as the interface reports it, its name beside its value; a
    value said alone takes its name from the register."""
    wire = register.values or tuple(range(len(register.choices)))
    if register.domain != ENUM or len(args) != 1 or args[0] not in wire:
        return args
    return args[0], register.choices[wire.index(args[0])]


def _spelled(register: Register | None, path: str, args: Args) -> str:
    """The interface's value as the desk's file spells it, as the dump does."""
    cannot = "the interface's value of %s cannot be written: %%s" % path
    if register is None:
        raise ConfigError(cannot % "no register of the interface has this path")
    try:
        return render_value(config_value(register, _named(register, args)), register)
    except (TypeError, ValueError) as exc:
        raise ConfigError(cannot % exc) from None


def _loader(profile: str | None, config_path: Path) -> Callable[[Path], Config]:
    if profile is None:
        return load_config
    return lambda path: profile_at(path, profile, config_path, None, strict=False)


def save_live(path: str, args: Args, profile: str | None = None,
              config_path: Path | None = None) -> Saved:
    """Write the interface's value of a register into routing.conf, or into
    a profile, where a section of it declares the register."""
    config_path = config_path or discover_config_path()
    if config_path is None:
        raise ConfigError("there is no routing.conf to write into")
    named = Path(config_path) if profile is None else profile_path(profile, config_path)
    file = Path(os.path.realpath(named))
    load = _loader(profile, Path(config_path))
    try:
        # As it is, line ends included.
        with open(file, encoding="utf-8", newline="") as stream:
            stat, text = os.fstat(stream.fileno()), stream.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError("cannot read %s: %s" % (named, getattr(exc, "strerror", exc))) from None
    before = load(file)
    place = place_of(before, path)
    if place is None:
        made = maker(before, path)
        raise ConfigError("%s is made by %s, not by a key of the file" % (path, made) if made
                          else "%s is not declared by this desk" % path)
    value = _spelled(register_at(device_for_name(before.device_name), path), path, args)
    changed, old = edited(text, place, value)
    replace_checked(file, stat, changed,
                    lambda written: _check(load(written), before, path, args))
    return Saved(named, place, old, value)


def _check(after: Config, before: Config, path: str, args: Args) -> None:
    if not _holds(after, path, args):
        raise ConfigError("the edited desk would not hold the interface's value of %s" % path)
    if _without(after, path) != _without(before, path):
        raise ConfigError("the edit would change more of the desk than %s" % path)


def replace_checked(file: Path, stat: os.stat_result, text: str,
                    check: Callable[[Path], None]) -> None:
    """Write the text beside the file, check it, and put it in the file's place,
    unless the file is no longer the one ``stat`` was taken of."""
    try:
        fd, name = tempfile.mkstemp(prefix=".%s-" % file.name, suffix=".tmp", dir=file.parent)
    except OSError as exc:
        raise ConfigError("cannot write beside %s: %s" % (file, exc.strerror or exc)) from None
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), stat.st_mode & 0o7777)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        _checked(temporary, check)
        _unchanged(file, stat)
        os.replace(temporary, file)
    except OSError as exc:
        raise ConfigError("cannot write %s: %s" % (file, exc.strerror or exc)) from None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)


def _checked(written: Path, check: Callable[[Path], None]) -> None:
    try:
        check(written)
    except ConfigError as exc:
        raise ConfigError("nothing written: %s" % exc) from None


def _unchanged(file: Path, stat: os.stat_result) -> None:
    """Refuse when the file is no longer the one that was read."""
    now = os.stat(file)
    if (now.st_ino, now.st_size, now.st_mtime_ns) != (stat.st_ino, stat.st_size,
                                                      stat.st_mtime_ns):
        raise ConfigError("%s changed while it was edited; nothing written" % file)

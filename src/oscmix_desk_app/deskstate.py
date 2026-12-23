"""The desk the service applies, and how the interface holds it: every
register the desk declares, what the interface says of it, and who keeps
a difference.

Beside the line to the interface and the desk's operations (``deskops``)
this is the module of the app that uses the service's own code, and it
uses only what reads a desk. The app finds routing.conf as the service's
command line does from this session (``discover_config_path``) and asks
which desk is in effect
(``profiles.effective_config``): a remembered profile that does not load
leaves routing.conf in effect, and the desk says so. The comparison is
the one ``oscmix-session --diff`` prints and an apply plans by
(``reconcile.desired`` and ``reconcile.plan``), held against what the app
has heard from the interface; nothing here asks the interface anything.
Where the two differ, the desk says who keeps the interface's value:
AutoSet owns a gain it set, a REMEMBERed value stays as a hand set it
until the next session, a PINned one is written again by a reload, a
resume or a repair. A register the interface never reports is written by
every apply, whatever it holds. Two desks are compared as
``oscmix-session --diff-profile`` compares them, and the files are
checked by the check of ``--check`` (``profiles.check_configurations``),
both without the interface. What a line's keys need of the desk is here
too: the value it declares for a register, and the key of its file that
declares it (``deskedit``) or what else makes it. Nothing here knows the
toolkit.
"""

import math
import os
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from oscmix_desk.autogain import retained_gains
from oscmix_desk.config import load_config
from oscmix_desk.deskadd import follow, moved_keys, route_of
from oscmix_desk.deskedit import maker, place_of
from oscmix_desk.devices import device_for_name
from oscmix_desk.errors import ConfigError
from oscmix_desk.marker import active_profile, active_profile_path
from oscmix_desk.model import Config
from oscmix_desk.osc import Args, Value
from oscmix_desk.paths import discover_config_path, list_profiles, profile_path, profiles_dir
from oscmix_desk.profiles import check_configurations, effective_config, load_profile
from oscmix_desk.reconcile import (
    MISSING,
    PHASE_LINK,
    PHASE_MIX,
    REWRITE,
    Entry,
    desired,
    plan,
    policy_for,
)
from oscmix_desk.registers import BOOL, ENUM, PIN, Register, register_at

from .values import format_pan

#: The groups of the apply's order, as the diff names them.
LINKS, MIX, CHANNELS = "links", "mix matrix", "channel and global state"
GROUPS = (LINKS, MIX, CHANNELS)

#: How the interface holds a declared value.
MATCHES, AUTOSET, REMEMBER, PINNED, ABSENT, NEVER, UNREAD = (
    "matches", "autoset", "remember", "pin", "missing", "never", "unread")
#: The states in which the interface holds another value than the desk.
DIFFERS = (AUTOSET, REMEMBER, PINNED, ABSENT)

LABELS = {
    MATCHES: "Matches",
    AUTOSET: "Differs · kept by AutoSet",
    REMEMBER: "Differs · kept by REMEMBER",
    PINNED: "Differs · PIN",
    ABSENT: "Missing",
    NEVER: "Not reported",
    UNREAD: "Not read",
}

#: What follows from a state, in a sentence.
EFFECTS = {
    MATCHES: "The interface holds the desk's value.",
    AUTOSET: "AutoSet owns this gain: an apply writes it only once AutoSet is off.",
    REMEMBER: "Remembered: the interface's value stays until the next start or a switch.",
    PINNED: "Pinned: a reload, a resume or a repair writes the desk's value again.",
    ABSENT: "Declared, but the interface did not report it.",
    NEVER: "The interface never reports it: every apply writes it again.",
    UNREAD: "The interface has not been read.",
}


@dataclass(frozen=True)
class Judged:
    """One declared register and how the interface holds it."""

    path: str
    group: str
    desk: str
    device: str
    state: str
    #: Whether a reload, a resume or a repair writes the desk's value again.
    pinned: bool = False


def group(entry: Entry) -> str:
    """The part of the apply's order a register is written in."""
    if entry.phase == PHASE_LINK:
        return LINKS
    return MIX if entry.phase == PHASE_MIX else CHANNELS


def shown(args: Args | None, register: Register | None = None) -> str:
    """Values as the desk writes them: a choice by the interface's own name,
    a switch as on or off, a level to a hundredth, a mix cell as level and
    pan; a dash for a value the interface did not say."""
    if args is None:
        return "-"
    if register is not None and not register.per_channel and len(args) == 2 \
            and isinstance(args[1], (int, float)):
        return "%s %s" % (_one(args[0]), format_pan(args[1]))
    if register is not None and args and type(args[0]) is int:
        if register.domain == BOOL and args[0] in (0, 1):
            return "on" if args[0] else "off"
        if register.domain == ENUM:
            wire = register.values or tuple(range(len(register.choices)))
            if args[0] in wire:
                return register.choices[wire.index(args[0])]
    return " ".join(_one(value) for value in args)


def _one(value: Value) -> str:
    if value == -math.inf:
        return "-inf"
    if isinstance(value, float):
        text = "%.2f" % value
        return text.removesuffix("0")
    return str(value)


def _flags(seen: Mapping[str, Args]) -> dict[str, tuple[str, Args]]:
    """The interface's AutoSet and link flags, as AutoSet's rules read them:
    a whole number, never a guess."""
    return {path: ("i", args) for path, args in seen.items()
            if path.endswith(("/autoset", "/stereo")) and len(args) == 1
            and type(args[0]) is int}


def judge(config: Config, seen: Mapping[str, Args], *, read: bool = True) -> tuple[Judged, ...]:
    """Every register the desk declares, in the order an apply writes them,
    with what the interface said of it and how it holds it. Before the
    interface is read, nothing is known of it."""
    entries = sorted(desired(config), key=lambda entry: GROUPS.index(group(entry)))
    device = device_for_name(config.device_name)
    if not read:
        return tuple(Judged(entry.path, group(entry), shown(entry.args, register_at(
            device, entry.path)), "-", UNREAD) for entry in entries)
    reasons = {write.path: write.reason for write in plan(entries, seen, device).writes}
    owned = retained_gains(config, _flags(seen))
    judged = []
    for entry in entries:
        reason = reasons.get(entry.path)
        pinned = not entry.base and policy_for(entry.path, device, config.policies) == PIN
        if reason is None:
            state = MATCHES
        elif reason == REWRITE:
            state = NEVER
        elif reason == MISSING:
            state = ABSENT
        elif entry.path in owned:
            state = AUTOSET
        elif not pinned:
            state = REMEMBER
        else:
            state = PINNED
        heard = None if state == NEVER else seen.get(entry.path)
        register = register_at(device, entry.path)
        judged.append(Judged(entry.path, group(entry), shown(entry.args, register),
                             shown(heard, register), state, pinned))
    return tuple(judged)


def desk_args(config: Config, path: str) -> Args | None:
    """The value a desk declares for a register, as an apply writes it."""
    found = {entry.path: entry.args for entry in desired(config)}
    return found.get(path)


def file_key(config: Config, path: str) -> tuple[str, str]:
    """The key of the desk's file that declares a register ("[input:1]
    gain"), or else what makes it ("the route main-out")."""
    place = place_of(config, path)
    if place is not None:
        return "[%s] %s" % (place.section, place.option), ""
    return "", maker(config, path)


@dataclass(frozen=True)
class Move:
    """What a route of the desk's file would say of its sends as they stand:
    the route, its keys that change, or why none does."""

    route: str
    keys: str
    problem: str = ""


def route_move(config: Config, path: str, held: Mapping[str, Args]) -> Move | None:
    """How the route that makes a send would follow it; None for a register
    no route of the file makes."""
    route = route_of(config, path)
    if route is None:
        return None
    now = follow(route, path, held)
    if path not in held:
        problem = "Neither the interface nor this app says what %s holds" % path
    elif now is None:
        problem = ("The sends of the route %s say no one level and pan: change it in the file"
                   % route.name)
    else:
        keys = ", ".join("%s = %s" % each for each in moved_keys(route, now).items())
        problem = "" if keys else "The desk says this already"
        return Move(route.name, keys, problem)
    return Move(route.name, "", problem)


def counts(judged: tuple[Judged, ...]) -> dict[str, int]:
    """How many registers stand in each state."""
    found = dict.fromkeys(LABELS, 0)
    for line in judged:
        found[line.state] += 1
    return found


# -- two desks against each other ---------------------------------------------

#: What a switch from the first desk to the second does with a register the
#: two set differently: writes another value, writes one where the first
#: left the register alone, leaves the first's value standing, or keeps the
#: value and holds it with another policy.
CHANGES, ADDS, LEAVES, HOLDS = "changes", "adds", "leaves", "holds"


@dataclass(frozen=True)
class Compared:
    """A register two desks set differently."""

    path: str
    group: str
    first: str
    second: str
    state: str
    #: The policies the two hold it with, where both set it and they differ.
    policies: tuple[str, str] | None = None


def _set_by(config: Config) -> dict[str, tuple[Entry, str, str]]:
    """Each register a desk sets, its value as written and the policy it
    holds it with, as the service's comparison reads a desk
    (``profiles.compare_desks``)."""
    device = device_for_name(config.device_name)
    return {entry.path: (entry, " ".join(map(str, entry.args)),
                         "remember" if entry.base
                         else policy_for(entry.path, device, config.policies).value)
            for entry in desired(config)}


def _natural(path: str) -> tuple[int | str, ...]:
    return tuple(int(part) if part.isdigit() else part for part in path.split("/"))


def compare(first: Config, second: Config) -> tuple[Compared, ...]:
    """Every register the two desks set differently, in the apply's order and
    then by its path, as ``oscmix-session --diff-profile`` lists them."""
    sides = (_set_by(first), _set_by(second))
    devices = (device_for_name(first.device_name), device_for_name(second.device_name))
    groups = {path: group(entry) for side in sides for path, (entry, _, _) in side.items()}
    found = []
    for path in groups:
        before, after = sides[0].get(path), sides[1].get(path)
        policies = (before[2], after[2]) if before and after and before[2] != after[2] else None
        if before and after and before[1] == after[1] and policies is None:
            continue
        state = (ADDS if before is None else LEAVES if after is None
                 else CHANGES if before[1] != after[1] else HOLDS)
        values = [shown(side[0].args, register_at(device, path)) if side else "-"
                  for side, device in zip((before, after), devices, strict=True)]
        found.append(Compared(path, groups[path], values[0], values[1], state, policies))
    return tuple(sorted(found, key=lambda line: (GROUPS.index(line.group), _natural(line.path))))


# -- the desk in effect ------------------------------------------------------

@dataclass(frozen=True)
class Found:
    """The desk in effect, which file it is, and why there is none."""

    config: Config | None
    #: "routing.conf", or the profile's name.
    name: str
    where: str
    #: Why the desk cannot be shown, or what to know of it; empty when
    #: there is nothing to say.
    note: str = ""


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

#: The main desk's name among the desks, whatever its file is called.
MAIN = "routing.conf"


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


def _signature(paths: list[Path]) -> tuple[tuple[str, int, int], ...]:
    """When and how large each file was last written; a missing one counts too."""
    found = []
    for path in paths:
        try:
            stat = os.stat(path)
        except OSError:
            found.append((str(path), -1, -1))
        else:
            found.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(found)


NO_FILE = "There is no routing.conf yet: Create routing.conf in the window Desk files makes one"
UNREADABLE = "The desk cannot be read: %s"


@dataclass(frozen=True)
class Checked:
    """What a check of the desk's files came to: the files found valid, as
    named beside routing.conf, or why the check refused."""

    files: tuple[str, ...]
    refusal: str = ""


def _beside(path: Path, folder: Path) -> str:
    """A file as named from routing.conf's folder."""
    return str(path.relative_to(folder)) if path.is_relative_to(folder) else str(path)


class DeskFiles:
    """The desk the service applies, read again only when its files change."""

    def __init__(self, find: Callable[[], Path | None] = discover_config_path) -> None:
        self._find = find
        self._seen: tuple[object, ...] | None = None
        self._found = Found(None, "", "")
        self._checked_at: tuple[object, ...] | None = None
        self._checked = Checked(())

    def _watched(self, path: Path) -> list[Path]:
        """routing.conf, the marker of the remembered profile and every profile."""
        marker = active_profile_path(path)
        folder = profiles_dir(path)
        profiles = sorted(folder.glob("*.conf")) if folder is not None and folder.is_dir() else []
        return [path, *([marker] if marker is not None else []), *profiles]

    def current(self) -> Found:
        """The desk in effect now."""
        path = self._find()
        if path is None:
            self._seen, self._found = None, Found(None, "", "", NO_FILE)
            return self._found
        signature = (str(path), _signature(self._watched(path)))
        if signature != self._seen:
            self._seen, self._found = signature, _read(path)
        return self._found

    def check(self) -> Checked:
        """routing.conf, every profile and the stored selection, checked as
        ``oscmix-session --check`` checks them, offline; again only when a
        file changed."""
        path = self._find()
        if path is None:
            return Checked((), NO_FILE)
        signature = (str(path), _signature(self._watched(path)))
        if signature != self._checked_at:
            try:
                files = check_configurations(path)
            except ConfigError as problem:
                # The refusal names its file from routing.conf's folder too.
                self._checked = Checked((), str(problem).replace(str(path.parent) + os.sep, ""))
            else:
                self._checked = Checked(tuple(_beside(file, path.parent) for file in files))
            self._checked_at = signature
        return self._checked

    def names(self) -> list[str]:
        """routing.conf, and every profile beside it."""
        path = self._find()
        return [] if path is None else [MAIN, *list_profiles(path)]

    def named(self, name: str) -> Found:
        """A desk by its name, as a switch to it reads it."""
        path = self._find()
        if path is None:
            return Found(None, name, "", NO_FILE)
        where = path if name == MAIN else profile_path(name, path)
        try:
            config = load_config(path) if name == MAIN else load_profile(name, path)
        except ConfigError as problem:
            return Found(None, name, str(where), UNREADABLE % problem)
        return Found(config, name, str(where))


def _read(path: Path) -> Found:
    """The desk in effect, from its files."""
    try:
        config, name = effective_config(path, quiet=True)
    except ConfigError as problem:
        return Found(None, MAIN, str(path), UNREADABLE % problem)
    if name is not None:
        folder = profiles_dir(path)
        return Found(config, name, str(folder / ("%s.conf" % name)) if folder else str(path))
    remembered = active_profile(path)
    note = ("The remembered profile %s cannot be used; the service applies routing.conf"
            % remembered) if remembered is not None else ""
    return Found(config, MAIN, str(path), note)

"""Write into a desk's file what the interface holds and the desk does not say.

``deskedit`` sets a key the file has. This is the other half, for the
desktop app too: a value no section declares yet (``[eq:input:3]
band1gain``), a send no route makes yet, and a new level for a route whose
send was moved. ``undeclared`` lists what could be added, spelled as
``dump`` spells it; ``add_live`` writes some of it, and ``save_route``
takes the level and pan of a route from its sends.

The playback sends and mutes come from what was written to the backend,
as the interface never reports them. What the file says already stays as it
is, comments included, and nothing reaches it unchecked: the edited desk
must load, must set what was added to what the interface holds, and must
otherwise be the same desk. Outputs that mirror another follow it.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from .conftext import stated, with_options
from .constants import LEVEL_MIN, UNLINKED_GAIN_OFFSET
from .deskedit import DeskText, Place, Saved, place_of, read_desk, replace_checked, spelled
from .devices import device_for_name
from .dump import (
    channels_from_observed,
    globals_from_observed,
    route_options,
    routes_from_observed,
    written_state,
)
from .errors import ConfigError
from .model import ChannelSetting, Config, GlobalSetting, Route
from .osc import Args
from .reconcile import desired, link_messages, mix_messages, observed
from .registers import WRITE_ONLY, register_at, verify_class

#: What was written to the backend, as the journal keeps it: per path the
#: tags, the last value and when.
Written = Mapping[str, tuple[str, Args, str]]


@dataclass(frozen=True)
class Extra:
    """Something the interface holds and a desk could say: the sections that
    say it (two for the mute of a playback pair), their keys as the file
    spells them, and the registers they set."""

    sections: tuple[str, ...]
    options: tuple[tuple[str, str], ...]
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Added:
    """What was written: the file, and what each section got."""

    file: Path
    extras: tuple[Extra, ...]


def _setting(config: Config, setting: ChannelSetting | GlobalSetting, path: str,
             args: Args) -> Extra:
    alone = (replace(config, channels=(setting,), globals=())
             if isinstance(setting, ChannelSetting)
             else replace(config, channels=(), globals=(setting,)))
    place = place_of(alone, path)
    if place is None:
        raise ConfigError("%s is no value of a desk" % path)
    value = spelled(register_at(device_for_name(config.device_name), path), path, args)
    return Extra((place.section,), ((place.option, value),), (path,))


def _route_paths(route: Route) -> tuple[str, ...]:
    return tuple(path for path, _tags, _args in link_messages(route) + mix_messages(route))


def _free_name(name: str, taken: Collection[str]) -> str:
    """A route's name that no route of the desk has."""
    count = 2
    found = name
    while found in taken:
        found, count = "%s-%d" % (name, count), count + 1
    return found


def undeclared(config: Config, seen: Mapping[str, Args], written: Written
               ) -> tuple[tuple[Extra, ...], tuple[str, ...]]:
    """What the interface holds and a key or a route of the desk could say,
    in the order of a dump, and what of the rest no route of it can say. The
    desk's base is no such key: a send it silences can become a route."""
    device = device_for_name(config.device_name)
    declared = {entry.path: entry.args for entry in desired(config) if not entry.base}
    left: list[str] = []
    state = written_state(written, seen, device, "", left)
    taken = {route.name for route in config.routes}
    found: list[Extra] = []
    for route in (*routes_from_observed(observed(seen), device, left), *state.routes):
        if any(path in declared for path, _tags, _args in mix_messages(route)):
            continue
        if any(declared.get(path, args) != args for path, _tags, args in link_messages(route)):
            left += ["%s: a route of the desk has the pair linked otherwise; omitted" % path
                     for path, _tags, _args in mix_messages(route)]
            continue
        name = _free_name(route.name, taken)
        found.append(Extra(("route:%s" % name,), tuple(route_options(route)), _route_paths(route)))
    for channel, muted in sorted(state.mutes.items()):
        pair = tuple("/playback/%d/mute" % each for each in (channel, channel + 1))
        if (channel % 2 and muted and state.mutes.get(channel + 1)
                and declared.keys().isdisjoint(pair)):
            found.append(Extra(("playback:%d" % channel, "playback:%d" % (channel + 1)),
                               (("mute", "true"),), pair))
    unsaid: list[str] = []  # a value outside its register's range, which no hand set
    # Of a name and of loopback, which are never reported, the last write counts.
    seen = {**{path: entry[1] for path, entry in written.items()
               if verify_class(device, path) == WRITE_ONLY}, **seen}
    settings: list[tuple[ChannelSetting | GlobalSetting, str]] = [
        (setting, "/%s/%d/%s" % (setting.family, setting.channel, setting.option))
        for setting in channels_from_observed(seen, device, unsaid)]
    settings += [(setting, setting.path) for setting in globals_from_observed(
        seen, device, unsaid)]
    found += [_setting(config, setting, path, seen[path]) for setting, path in settings
              if path not in declared]
    # Of a send the desk says already nothing is lacking.
    return tuple(found), tuple(note for note in left if note.partition(": ")[0] not in declared)


def _same(one: Args, other: Args) -> bool:
    """Whether a send holds a desk's level and pan: a level stands in a file
    to a tenth of a decibel."""
    return len(one) <= len(other) and all(
        isinstance(second, (int, float)) and isinstance(first, (int, float))
        and abs(first - second) < 0.0501 for first, second in zip(one, other, strict=False))


def _check(after: Config, before: Config, paths: Collection[str]) -> None:
    """The edited desk sets what was asked for, and is otherwise the desk it
    was, but for the outputs that mirror a changed one."""
    was = {entry.path: entry for entry in desired(before)}
    now = {entry.path: entry for entry in desired(after)}
    lacking = [path for path in paths if path not in now or now[path].base]
    if lacking:
        raise ConfigError("the edited desk would not set %s" % lacking[0])
    follow = {path for route in after.routes if route.mirror_of for path in _route_paths(route)}
    moved = {path for path, entry in now.items() if was.get(path) != entry}
    # A silent cell of the base goes where a route takes its place.
    moved |= {path for path, entry in was.items() if path not in now and not entry.base}
    beside = sorted(moved - follow - set(paths))
    if beside or _bare(after) != _bare(before):
        raise ConfigError("the edit would change more of the desk%s" % (
            ": %s" % ", ".join(beside[:3]) if beside else ""))


def _bare(config: Config) -> Config:
    return replace(config, routes=(), channels=(), globals=())


def _replace(desk: DeskText, text: str, paths: Collection[str]) -> None:
    replace_checked(desk.file, desk.stat, text,
                    lambda written: _check(desk.load(written), desk.config, paths))


def add_live(extras: Iterable[Extra], profile: str | None = None,
             config_path: Path | None = None) -> Added:
    """Write what the interface holds into routing.conf or a profile, each
    key into its section, a section the file lacks at its end."""
    extras, desk = tuple(extras), read_desk(profile, config_path)
    if not extras:
        raise ConfigError("there is nothing to add")
    text = desk.text
    for extra in extras:
        for section in extra.sections:
            there = stated(text, section)
            if any(option in there for option, _value in extra.options):
                raise ConfigError("[%s] says it already" % section)
            text = with_options(text, section, dict(extra.options))
    _replace(desk, text, {path for extra in extras for path in extra.paths})
    return Added(desk.named, extras)


def route_of(config: Config, path: str) -> Route | None:
    """The route of the desk's file that makes a send or an output's volume."""
    for route in reversed(config.routes):
        if not route.base and not route.mirror_of and any(
                made == path for made, _tags, _args in mix_messages(route)):
            return route
    return None


def follow(route: Route, path: str, held: Mapping[str, Args]) -> Route | None:
    """The route as the interface holds it: with the level and pan of its
    sends, or with its outputs' volume. None where no route says them."""
    value = held.get(path)
    if not value or not isinstance(value[0], (int, float)):
        return None
    level, pan = float(value[0]), value[1] if len(value) > 1 else 0
    if path.endswith("/volume"):
        tries = [replace(route, volume=round(level, 1))]
        made = "/volume"
    elif level <= LEVEL_MIN:
        tries, made = [replace(route, level=float(LEVEL_MIN), pan=0)], "/mix/"
    else:
        tries, made = [], "/mix/"
        for dbs in (level, level - UNLINKED_GAIN_OFFSET):
            for balance in (pan, 0):
                try:
                    tries.append(replace(route, level=round(dbs, 1), pan=int(balance)))
                except (TypeError, ValueError):
                    continue
    for candidate in tries:
        if all(_same(args, _silent(held.get(each, ())))
               for each, _tags, args in mix_messages(candidate) if made in each):
            return candidate
    return None


def _silent(args: Args) -> Args:
    """A send below the scale as the file's silence."""
    if args and isinstance(args[0], (int, float)) and args[0] <= LEVEL_MIN:
        return (float(LEVEL_MIN), 0)
    return args


def moved_keys(route: Route, now: Route) -> dict[str, str]:
    """The keys of a route that say something else now."""
    keys = {}
    if now.level != route.level:
        keys["level"] = "%.1f" % now.level
    if now.pan != route.pan:
        keys["pan"] = "%d" % now.pan
    if now.volume != route.volume and now.volume is not None:
        keys["volume"] = "%.1f" % now.volume
    return keys


def save_route(path: str, held: Mapping[str, Args], profile: str | None = None,
               config_path: Path | None = None) -> tuple[Saved, ...]:
    """Write the level and pan of a route's sends, or its outputs' volume,
    into the route that makes them."""
    desk = read_desk(profile, config_path)
    route = route_of(desk.config, path)
    if route is None:
        raise ConfigError("%s is not made by a route of the file" % path)
    now = follow(route, path, held)
    if now is None:
        raise ConfigError("the sends of the route %s say no one level and pan" % route.name)
    keys = moved_keys(route, now)
    if not keys:
        raise ConfigError("the route %s says it already" % route.name)
    section = "route:%s" % route.name
    there = stated(desk.text, section)
    paths = {each for each, _tags, _args in mix_messages(now)}
    _replace(desk, with_options(desk.text, section, keys), paths)
    return tuple(Saved(desk.named, Place(section, option), there.get(option, ""), value)
                 for option, value in keys.items())

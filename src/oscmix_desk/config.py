"""routing.conf, read: the parser that turns a file into a ``Config``.

Unreadable or invalid files raise ConfigError with file or section context.
``[device]``, ``[osc]``, ``[route:*]`` and ``[pin]`` are read here; the
sections the register table declares are read by ``sections``.
"""

from __future__ import annotations

import configparser
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .appconf import parse_updates
from .autogain import validate_autogain
from .base import base_routes, check_base
from .colours import parse_colours
from .constants import (
    CHANNEL_MAX,
    CHANNEL_MIN,
    DEFAULT_DEVICE_NAME,
    LEVEL_MAX,
    LEVEL_MIN,
)
from .deskconf import parse_desk
from .devices import device_for_name
from .errors import ConfigError
from .limits import validate_dsp_limits
from .mirrors import MIRROR_OPTION, Mirror, expand_mirrors, parse_mirror
from .model import (
    ChannelSetting,
    Config,
    GlobalSetting,
    Machine,
    Overrides,
    Remote,
    Route,
    _resolve_overrides,
    validate_route_pan,
)
from .paths import regular_file
from .playback import validate_playback_mute
from .registers import (
    POLICIES,
    Device,
    Policy,
    global_families,
    register_at,
    settable_options,
)
from .remoteconf import parse_remote
from .sections import (
    _is_nested_section,
    _parse_bool,
    _parse_channel_section,
    _parse_global_section,
    _parse_nested_section,
    _unknown_section,
)


def _parse_channels(raw: str, section: str, option: str) -> tuple[int, ...]:
    """Parse ``1/2`` (stereo pair) or ``3`` (mono) into a channel tuple."""
    parts = [p.strip() for p in raw.split("/")]
    if len(parts) not in (1, 2) or not all(parts):
        raise ConfigError("[%s] %s: expected a channel ('3') or a pair ('1/2'), got %r"
                          % (section, option, raw))
    channels = []
    for part in parts:
        try:
            value = int(part)
        except ValueError:
            raise ConfigError("[%s] %s: %r is not a channel number"
                              % (section, option, part)) from None
        if not CHANNEL_MIN <= value <= CHANNEL_MAX:
            raise ConfigError("[%s] %s: channel %d out of range %d..%d"
                              % (section, option, value, CHANNEL_MIN, CHANNEL_MAX))
        channels.append(value)
    return tuple(channels)


def _parse_db(raw: str, section: str, option: str) -> float:
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError("[%s] %s: %r is not a dB value" % (section, option, raw)) from None
    if not LEVEL_MIN <= value <= LEVEL_MAX:
        raise ConfigError(
            "[%s] %s: %.1f dB out of range %.0f..%.0f"
            % (section, option, value, LEVEL_MIN, LEVEL_MAX)
        )
    return value


_KNOWN_OPTIONS = {
    "app": {"updates"},
    "device": {"name", "usb-id", "serial"},
    "desk": {"base", "enforce", "peak-safe"},
    "osc": {"port", "recv-port"},
    "remote": {"enabled", "listen", "clients", "phantom", "meters"},
    "route": {"playback", "input", "output", "level", "volume", "stereo", "pan"},
}

#: Overrides for who wins after the initial write, as
#: ``<family>.<option> = pin|remember``. The register table carries a
#: default for every option; this is for the installation that disagrees
#: with it -- a fixed venue that really does want its monitor faders
#: pinned, or a studio that would rather ride an input gain by hand.
#:
#: A section rather than an option inside ``[output:N]``, and that is not
#: a style choice: an unknown *option* in a known section is
#: an error, so putting it there would mean every config using it is
#: rejected whole by 0.2.x. An unknown *section* only warns, so this one
#: degrades to "the defaults apply", which is the behaviour those
#: versions already have.


def _parse_pin(parser: configparser.ConfigParser, section: str,
               config: _Draft) -> None:
    """Read ``[pin]``: per-option overrides of the register table default.

    Keys are ``<family>.<option>``; values are ``pin`` or ``remember``.
    Both halves are checked against the register model rather than
    accepted as strings, because a typo here is silent by nature -- the
    routing still applies, and the only symptom is a fader that does or
    does not come back weeks later.
    """
    device = device_for_name(config.used)
    for key in parser.options(section):
        raw = parser.get(section, key).strip().lower()
        if raw not in POLICIES:
            raise ConfigError(
                "[pin] %s: expected one of %s, got %r"
                % (key, " or ".join(sorted(POLICIES)), raw))
        if key.count(".") != 1:
            raise ConfigError(
                "[pin] %s: expected '<family>.<option>', e.g. 'output.volume'"
                % key)
        family, option = key.split(".", 1)
        if family not in ("input", "output", "playback"):
            raise ConfigError(
                "[pin] %s: unknown family %r (input, output or playback)" % (key, family))
        known = set(settable_options(device, family))
        # Routes own the declared stereo value; this only changes who may
        # restore it later, without making stereo a channel-section option.
        if register_at(device, "/%s/1/stereo" % family) is not None:
            known.add("stereo")
        if option not in known:
            raise ConfigError(
                "[pin] %s: %s has no settable option %r (valid: %s)"
                % (key, family, option, ", ".join(sorted(known)) or "none"))
        config.policies[(family, option)] = Policy(raw)


def _check_options(section: str, kind: str, options: Sequence[str]) -> None:
    unknown = set(options) - _KNOWN_OPTIONS[kind]
    if unknown:
        raise ConfigError(
            "[%s]: unknown option(s) %s (valid: %s)"
            % (section, ", ".join(sorted(unknown)),
               ", ".join(sorted(_KNOWN_OPTIONS[kind])))
        )


def _parse_route(parser: configparser.ConfigParser, section: str) -> Route:
    name = section.split(":", 1)[1].strip() or section
    _check_options(section, "route", parser.options(section))
    if not parser.has_option(section, "output"):
        raise ConfigError("[%s]: missing required option 'output'" % section)

    has_playback = parser.has_option(section, "playback")
    has_input = parser.has_option(section, "input")
    if has_playback and has_input:
        raise ConfigError(
            "[%s]: 'playback' and 'input' are alternatives -- a route has "
            "one source. Split it into two routes." % section)
    if not has_playback and not has_input:
        raise ConfigError(
            "[%s]: missing a source -- give it 'playback' (software) or "
            "'input' (a hardware input, for direct monitoring)" % section)

    kind = "input" if has_input else "playback"
    source = _parse_channels(parser.get(section, kind), section, kind)
    output = _parse_channels(parser.get(section, "output"), section, "output")
    if len(source) != len(output) and not (has_input and len(source) == 1):
        raise ConfigError(
            "[%s]: %s (%s) and output (%s) must both be mono or both be a pair"
            " unless a single input feeds a linked output pair"
            % (section, kind, parser.get(section, kind),
               parser.get(section, "output"))
        )
    playback = source if kind == "playback" else ()
    inputs = source if kind == "input" else ()
    level = 0.0
    if parser.has_option(section, "level"):
        level = _parse_db(parser.get(section, "level"), section, "level")
    volume = None
    if parser.has_option(section, "volume"):
        volume = _parse_db(parser.get(section, "volume"), section, "volume")
    stereo = True
    if parser.has_option(section, "stereo"):
        stereo = _parse_bool(parser.get(section, "stereo"), section, "stereo")
    if len(output) == 2 and not stereo and level > 0:
        raise ConfigError("[%s] level: an unlinked pair supports at most 0 dB; "
                          "its gain compensation uses the available headroom" % section)
    pan = 0
    if parser.has_option(section, "pan"):
        raw = parser.get(section, "pan")
        try:
            pan = int(raw)
        except ValueError:
            raise ConfigError("[%s] pan: %r is not an integer -100..100"
                              % (section, raw)) from None
    try:
        return Route(name=name, playback=playback, input=inputs, output=output,
                     level=level, volume=volume, stereo=stereo, pan=pan)
    except ValueError as exc:
        option = "pan" if pan else "output"
        raise ConfigError("[%s] %s: %s" % (section, option, exc)) from None


def _parse_osc(parser: configparser.ConfigParser, section: str,
               config: _Draft) -> None:
    """Legacy [osc] port syntax stays validated; ODK1 selects a device socket."""
    _check_options(section, "osc", parser.options(section))
    for option, attr in (("port", "osc_port"), ("recv-port", "osc_recv_port")):
        raw = parser.get(section, option, fallback=str(getattr(config, attr)))
        try:
            port = int(raw)
        except ValueError:
            raise ConfigError(
                "[osc] %s: %r is not a port number" % (option, raw)) from None
        if not 1 <= port <= 65535:
            raise ConfigError(
                "[osc] %s: %d out of range 1..65535" % (option, port))
        setattr(config, attr, port)


@dataclass
class _Draft:
    """A config while it is being read: what ``Config`` is, not yet frozen.

    The parser fills this in section by section and ``load_config`` turns
    it into a ``Config`` once everything in it has been checked. Nothing
    outside this module sees one.
    """

    device_name: str
    usb_id: str
    serial: str
    osc_port: int
    osc_recv_port: int
    #: What the command line puts over the file. The five fields above
    #: stay what the *file* says; everything that is checked against a
    #: device is checked against ``used``, the one the desk goes to.
    overrides: Overrides = field(default_factory=Overrides)
    routes: list[Route] = field(default_factory=list)
    channels: list[ChannelSetting] = field(default_factory=list)
    globals: list[GlobalSetting] = field(default_factory=list)
    policies: dict[tuple[str, str], Policy] = field(default_factory=dict)
    #: `[desk] base`: what the matrix is beneath the routes.
    base: str = "keep"
    #: `[desk] enforce`: how the running session keeps the desk (`deskconf.ENFORCE`).
    enforce: str = "apply"
    #: `[desk] peak-safe`: an explicit switch quiets the outputs it changes.
    peak_safe: bool = False
    #: `[remote]`: OSC over UDP, None where it is off.
    remote: Remote | None = None
    #: `[app] updates`: whether the desktop app may look for a newer release.
    updates: bool = True
    #: `mirror =` declarations, expanded into routes once every section is read.
    mirrors: list[Mirror] = field(default_factory=list)
    #: `colour =` by family and channel: the desktop app's, planned by nothing.
    colours: dict[tuple[str, int], str] = field(default_factory=dict)

    @property
    def used(self) -> str:
        """The device name the desk is for: ``--device``, else the file's."""
        return self.overrides.device_name or self.device_name

    def frozen(self) -> Config:
        file = Machine(self.device_name, self.usb_id, self.serial,
                       self.osc_port, self.osc_recv_port)
        run = file.under(self.overrides)
        return Config(run.device_name, run.usb_id, run.serial, run.osc_port,
                      run.osc_recv_port, tuple(self.routes),
                      tuple(self.channels), tuple(self.globals),
                      dict(self.policies), file, self.overrides, base=self.base,
                      enforce=self.enforce, peak_safe=self.peak_safe, remote=self.remote,
                      updates=self.updates, colours=self.colours)


def load_config(path: Path | None, base: Config | None = None,
                overrides: Overrides | None = None, *,
                said: Overrides | None = None, strict: bool = False,
                profile: bool = False) -> Config:
    """Load routing.conf. ``path=None`` returns built-in defaults.

    ``overrides`` selects the device used during validation and carries the
    legacy OSC port value. The file's machine settings remain in
    ``Config.loaded``; ``Config.overrides`` records the invocation. ``said``
    is a compatible keyword alias; supplying both is a TypeError before I/O.

    ``base`` supplies defaults, including a profile's main-config device.
    The selected model is known while every section is validated.

    ``strict=True`` rejects unknown sections and sections the selected
    device cannot apply. The default warns and ignores them for config
    compatibility. Both modes validate all supported options and values.

    ``profile=True`` reads a profile, which may not set `[desk] enforce` or `peak-safe`:
    routing.conf alone decides how the running session keeps a desk.
    """
    overrides = _resolve_overrides(overrides, said)
    onto = Config() if base is None else base
    config = _Draft(onto.device_name, onto.usb_id, onto.serial, onto.osc_port,
                    onto.osc_recv_port, overrides)
    if path is None:
        # No file resolves to the defaults, and that is a record like any
        # other: which interface the (empty) desk was checked for.
        return config.frozen()
    if not regular_file(path):
        raise ConfigError("config file not found: %s" % path)

    parser = configparser.ConfigParser(
        interpolation=None, inline_comment_prefixes=("#", ";")
    )
    try:
        with open(path, encoding="utf-8") as handle:
            parser.read_file(handle)
    except (configparser.Error, OSError, UnicodeDecodeError) as exc:
        # UnicodeDecodeError is a ValueError, not an OSError: a config
        # saved in a single-byte encoding used to leave a traceback
        # instead of the line that names the file.
        raise ConfigError("cannot read %s: %s" % (path, exc)) from None

    pending: list[str] = []
    pending_globals: list[str] = []
    pending_nested: list[str] = []
    _dispatch(parser, config, pending, pending_globals, pending_nested, strict=strict,
              profile=profile)
    device = device_for_name(config.used)
    _parse_collected(parser, config, device, pending, pending_globals, pending_nested,
                     strict=strict)
    _desk_wide(config, device)

    _check_device_channels(config)
    _check_link_agreement(config.routes)
    try:
        validate_route_pan(config.routes)
    except ValueError as exc:
        raise ConfigError(str(exc)) from None
    result = config.frozen()
    validate_autogain(result)
    validate_playback_mute(result)
    validate_dsp_limits(result)
    return result


def _parse_desk(parser: configparser.ConfigParser, section: str, config: _Draft, *,
                profile: bool) -> None:
    """`[desk]`: see deskconf."""
    _check_options(section, "desk", parser.options(section))
    for attribute, value in parse_desk(parser, section, profile=profile).items():
        setattr(config, attribute, value)


def _parse_collected(parser: configparser.ConfigParser, config: _Draft,
                     device: Device | None, pending: list[str], pending_globals: list[str],
                     pending_nested: list[str], *, strict: bool) -> None:
    """The sections that needed the device: global, nested and channel sections."""
    for section in pending_globals:
        config.globals.extend(_parse_global_section(parser, section, device))
    for section in pending_nested:
        config.channels.extend(_parse_nested_section(parser, section, device))
    for section in pending:
        family = section.split(":", 1)[0]
        config.channels.extend(
            _parse_channel_section(parser, section, family, device,
                                   config.used, strict=strict))
        if family == "output" and device is not None and parser.has_option(section,
                                                                           MIRROR_OPTION):
            config.mirrors.append(parse_mirror(parser.get(section, MIRROR_OPTION), section,
                                               int(section.split(":", 1)[1]), device))
    config.colours = parse_colours(parser, pending, device)


def _desk_wide(config: _Draft, device: Device | None) -> None:
    """What spans the whole desk once every section is read: the base's routes, then mirrors.

    In that order, so a mirror copies the base's routes of its source like any other. The
    base's silent cells are planning's: they depend on which cells the routes take.
    """
    check_base(config.base)
    if device is not None:
        config.routes += base_routes(config.base, config.routes, config.channels,
                                     config.mirrors, device)
    config.routes = expand_mirrors(config.routes, config.mirrors)


def _dispatch(parser: configparser.ConfigParser, config: _Draft,
              pending: list[str], pending_globals: list[str],
              pending_nested: list[str], *, strict: bool = False,
              profile: bool = False) -> None:
    """Route each section to its parser, or refuse/report an ignored section.

    Channel and nested sections are only *collected* here: both need the
    device, and `[device]` may appear anywhere in the file.
    """
    # [device] first, wherever it stands in the file: which model a
    # `[clock]` or a `[pin]` line is checked against depends on it, and
    # until 0.6.10 a section above `[device]` was checked against the
    # default model -- accepted or refused for the wrong reason.
    ordered = sorted(parser.sections(), key=lambda s: s != "device")
    for section in ordered:
        if section == "device":
            _check_options(section, "device", parser.options(section))
            config.device_name = parser.get(section, "name",
                                            fallback=config.device_name).strip()
            if not config.device_name:
                # The name is a substring match, and the empty string is
                # a substring of every name. Measured on the start path:
                # with one MIDI-capable card `name =` selected it, with
                # two -- a USB keyboard beside the interface -- it was
                # "2 interfaces match ''" with `serial` as the remedy, and
                # either way the desk had no model, so nothing in it was
                # checked. It worked by accident; it is refused (0.6.11).
                raise ConfigError(
                    "[device] name: expected the interface's name, for "
                    "example %r; an empty name matches every card that "
                    "has a MIDI port" % DEFAULT_DEVICE_NAME)
            usb_id = parser.get(section, "usb-id", fallback=config.usb_id).strip()
            if not re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{4}", usb_id):
                raise ConfigError(
                    "[device] usb-id: expected 'vvvv:pppp' hex format, got %r" % usb_id
                )
            config.usb_id = usb_id.lower()
            serial = parser.get(section, "serial",
                                fallback=config.serial).strip()
            # Digits, as RME prints them and as the sequencer client name
            # carries them: a serial the selection can never match would
            # only turn into a start that waits and fails (0.6.9).
            if serial and not re.fullmatch(r"\d{4,}", serial):
                raise ConfigError(
                    "[device] serial: expected the number printed on the "
                    "box (digits only), got %r" % serial
                )
            config.serial = serial
        elif section == "osc":
            _parse_osc(parser, section, config)
        elif section == "desk":
            _parse_desk(parser, section, config, profile=profile)
        elif section == "app":
            _check_options(section, "app", parser.options(section))
            config.updates = parse_updates(parser, section, profile=profile)
        elif section == "remote":
            _check_options(section, "remote", parser.options(section))
            config.remote = parse_remote(parser, section, profile=profile)
        elif section.startswith("route:"):
            config.routes.append(_parse_route(parser, section))
        elif section.startswith(("input:", "output:", "playback:")):
            pending.append(section)
        elif section == "pin":
            _parse_pin(parser, section, config)
        elif section in global_families(device_for_name(config.used)):
            pending_globals.append(section)
        elif _is_nested_section(section, config.used):
            pending_nested.append(section)
        else:
            _unknown_section(section, config.used, strict=strict)


def _check_device_channels(config: _Draft) -> None:
    """Reject channels the configured device does not have.

    ``CHANNEL_MIN..CHANNEL_MAX`` is 1..64 and says nothing about any
    particular interface, so ``output = 40/41`` parsed cleanly on a
    20-channel UCX II, was applied, and did nothing -- the exact shape of
    failure this project exists to prevent, since at message level the
    routing is perfect.

    Deliberately a separate pass rather than a check inside
    ``_parse_channels``: ``[device]`` may appear after the routes in the
    file, so the device is only known once every section has been read.
    It also keeps syntax ("is this a channel number") apart from
    capability ("does this device have it").

    An unmodelled device is *no opinion*, not an error. The 802 has never
    been tested here, and a model that rejected its channels would be
    guessing at hardware nobody can check.
    """
    device = device_for_name(config.used)
    if device is None:
        return
    for route in config.routes:
        kind, source = route.source
        for option, channels, capability in (
                (kind, source, kind),
                ("output", route.output, "output")):
            valid = device.channels_for(capability)
            if not valid:
                # Modelled, but this capability was never recorded --
                # the 802 is listed so the device dimension is real, and
                # declares nothing because guessing is how a model
                # becomes a lie. Being in the table is not an opinion.
                continue
            for channel in channels:
                if channel not in valid:
                    raise ConfigError(
                        "[route:%s] %s: channel %d does not exist on a %s "
                        "(it has %s %d..%d)"
                        % (route.name, option, channel, device.name,
                           capability, min(valid), max(valid))
                    )


def _check_link_agreement(routes: Sequence[Route]) -> None:
    """Reject routes that disagree on a source or output pair's link.

    The stereo link is a property of the hardware pair, not of a route, so
    two routes feeding the same outputs cannot each have their own. Left
    unchecked the last link message wins while both routes still write
    their own mix shape, and the mismatched one silently loses a channel:
    a linked pair fed by the hard-panned pair of an unlinked route folds
    both messages onto the same register, and one output goes dead.
    """
    seen: dict[tuple[str, int], tuple[Route, bool]] = {}
    for route in routes:
        for family, channel, linked in route.link_requirements:
            key = family, channel
            previous = seen.get(key)
            if previous is None:
                seen[key] = route, linked
            elif previous[1] != linked:
                raise ConfigError(
                    "[route:%s] and [route:%s] both use %s pair %d/%d but "
                    "disagree on 'stereo' (%s vs %s); the link belongs to "
                    "the pair, and a mono route requires it unlinked"
                    % (previous[0].name, route.name, family, channel, channel + 1,
                       str(previous[1]).lower(), str(linked).lower())
                )

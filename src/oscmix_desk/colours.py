"""The colour a desk marks a channel by: ``colour =`` in a channel's section.

It belongs to the desk, not to the interface, which has no register for it: nothing is
written, planned, compared or read back. The desktop app shows it on the channel's strip.
"""

from __future__ import annotations

import configparser
from collections.abc import Iterable

from .errors import ConfigError
from .registers import Device

COLOUR_OPTION = "colour"

#: The seven TotalMix has beside its default.
COLOURS = ("grey", "red", "orange", "yellow", "green", "blue", "pink")


def parse_colours(parser: configparser.ConfigParser, sections: Iterable[str],
                  device: Device | None) -> dict[tuple[str, int], str]:
    """What ``[input:N]``, ``[output:N]`` and ``[playback:N]`` say, by family and channel.

    The sections were read before, so each names a channel number and only known options.
    Without a device there are no channels to mark, as such a section sets nothing else either.
    """
    found: dict[tuple[str, int], str] = {}
    for section in sections:
        if device is None or not parser.has_option(section, COLOUR_OPTION):
            continue
        family, _, number = section.partition(":")
        channel, raw = int(number), parser.get(section, COLOUR_OPTION)
        colour = raw.strip().lower()
        if colour not in COLOURS:
            raise ConfigError("[%s] colour: %r is not one of %s" % (
                section, raw, ", ".join(COLOURS)))
        if channel not in device.channels_for(family):
            raise ConfigError("[%s] colour: %s has no %s %d" % (
                section, device.name, family, channel))
        found[family, channel] = colour
    return found

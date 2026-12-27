"""The ``[device]`` section: which interface a desk is for."""

from __future__ import annotations

import configparser
import re

from .constants import DEFAULT_DEVICE_NAME
from .errors import ConfigError

#: An interface as a desk names it: its name, USB ID and serial number.
Named = tuple[str, str, str]


def parse_device(parser: configparser.ConfigParser, section: str, before: Named) -> Named:
    """The interface the section names; what it leaves out stays as ``before`` has it."""
    name = parser.get(section, "name", fallback=before[0]).strip()
    if not name:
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
    usb_id = parser.get(section, "usb-id", fallback=before[1]).strip()
    if not re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{4}", usb_id):
        raise ConfigError(
            "[device] usb-id: expected 'vvvv:pppp' hex format, got %r" % usb_id
        )
    serial = parser.get(section, "serial", fallback=before[2]).strip()
    # Digits, as RME prints them and as the sequencer client name
    # carries them: a serial the selection can never match would
    # only turn into a start that waits and fails (0.6.9).
    if serial and not re.fullmatch(r"\d{4,}", serial):
        raise ConfigError(
            "[device] serial: expected the number printed on the "
            "box (digits only), got %r" % serial
        )
    return name, usb_id.lower(), serial

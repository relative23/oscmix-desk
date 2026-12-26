"""The `[app]` section: what routing.conf says to the desktop app.

The service reads it, checks it and does nothing with it. It is routing.conf's alone: an app
has one user, whichever profile is in use.
"""

from __future__ import annotations

import configparser

from .errors import ConfigError
from .sections import _parse_bool


def parse_updates(parser: configparser.ConfigParser, section: str, *, profile: bool) -> bool:
    """`updates`: whether the app may look for a newer release by itself."""
    if profile:
        raise ConfigError("[app]: what the desktop app does is set in routing.conf, and every "
                          "profile inherits it; take it out of the profile")
    if not parser.has_option(section, "updates"):
        return True
    return _parse_bool(parser.get(section, "updates"), section, "updates")

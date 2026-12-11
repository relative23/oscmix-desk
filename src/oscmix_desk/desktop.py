"""Inspect the desktop app without opening its window."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .constants import __version__
from .diagnostics import query
from .discovery import resolve_binary

#: The desktop app's command, and the variable that names another one.
COMMAND = "oscmix-desk-app"
OVERRIDE = "OSCMIX_BIN_APP"
#: What the command answers to ``--version``: its version, then its toolkit's.
ANSWER = re.compile(r"oscmix-desk-app (\S+)\nSlint (?:not found|(\S+))")


@dataclass(frozen=True)
class DesktopStatus:
    """The desktop app as its own command tells it; asking opens no display
    and connects to nothing."""

    command: str | None
    problem: str | None
    version: str | None = None
    toolkit: str | None = None


def inspect_desktop(command: str | None = None) -> DesktopStatus:
    """Ask the app's command for its version and its toolkit's. The app answers
    before it loads the toolkit, so no window opens and no display is needed."""
    command = command or resolve_binary(COMMAND, OVERRIDE)
    if command is None:
        return DesktopStatus(None, "%s is not installed; the package of that name brings the "
                             "mixer window" % COMMAND)
    try:
        answer = ANSWER.fullmatch(query([command, "--version"]))
    except OSError as exc:
        return DesktopStatus(command, "cannot ask the desktop app for its version: %s" % exc)
    if answer is None:
        return DesktopStatus(command, "the desktop app's answer to --version is not understood")
    version, toolkit = answer.groups()
    problem = None
    if version != __version__:
        problem = ("the desktop app is of version %s, this service of %s; install both from "
                   "one build" % (version, __version__))
    elif toolkit is None:
        problem = "the desktop app does not find its toolkit, Slint; install its package again"
    return DesktopStatus(command, problem, version, toolkit)

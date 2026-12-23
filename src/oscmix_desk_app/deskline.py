"""One line of the desk against the interface, and what a hand may do
with it.

A press on a line of the desk's list chooses it, and two keys act on the
chosen line. "Use desk" takes the desk's value into the app's mixer as one
step of the history, and the app writes what the step changes, as it
writes any change of a hand: tried first on a copy of the mixer, so that
the question names every path that goes out (a pair is one strip, and
some of its values go to both channels). "Save live" has the service write
the interface's value into the desk's file (``deskops``), for a send into
the route that makes it. Each key says
why it cannot where it cannot. Nothing here knows the toolkit.
"""

import copy

from . import device, reports, wire
from .deskstate import (
    ABSENT,
    AUTOSET,
    LINKS,
    MATCHES,
    NEVER,
    UNKNOWN,
    UNREAD,
    WRITTEN,
    Judged,
    Move,
)
from .mixer import Mixer
from .wire import Args

#: What a line's question is about.
USE, SAVE = "use-line", "save-line"

CHOOSE = "Press a line of the list first"
NOT_READ = "The interface has not been read"


def _natural(path: str) -> tuple[int | str, ...]:
    return tuple(int(part) if part.isdigit() else part for part in path.split("/"))


def writes(mixer: Mixer, path: str, args: Args) -> tuple[str, ...] | None:
    """The paths the app writes once the desk's value of a register is in
    its mixer, tried on a copy; None for a register the app keeps no
    value of. An option of the interface is no part of the mixer."""
    if path in device.SETTABLE:
        return (path,)
    trial = copy.deepcopy(mixer)
    before = wire.render(trial)
    if not reports.absorb(trial, path, args):
        return None
    after = wire.render(trial)
    return tuple(sorted((path for path, value in after.items() if before.get(path) != value),
                        key=_natural))


def undone(mixer: Mixer, path: str, args: Args) -> bool:
    """Whether Undo takes the desk's value of a register back. A channel's
    name and its mark for the recorder are no step of the history, nor is
    an option of the interface."""
    trial = copy.deepcopy(mixer)
    reports.absorb(trial, path, args)
    return trial.state() != mixer.state()


def line_refusal(line: Judged | None) -> str:
    """Why the desk's value of the line cannot be used, whatever the mixer
    holds, or ""."""
    if line is None:
        return CHOOSE
    if line.state == UNREAD:
        return NOT_READ
    if line.state == MATCHES:
        return "The interface holds the desk's value already"
    if line.group == LINKS:
        return "A link changes the strips: the Stereo key of the strip links and parts them"
    if line.state == AUTOSET:
        return "AutoSet owns this gain: switch AutoSet off first"
    return ""


def use_refusal(line: Judged | None, paths: tuple[str, ...] | None) -> str:
    """Why the desk's value of the line cannot be used, or ""."""
    if line_refusal(line):
        return line_refusal(line)
    if paths is None:
        return "The app does not set %s" % line.path if line is not None else CHOOSE
    if not paths:
        return "The app holds the desk's value already and has nothing to write"
    return ""


def save_refusal(line: Judged | None, key: str, maker: str, move: Move | None = None) -> str:
    """Why the interface's value of the line cannot be saved, or ""; a send
    goes into its route, which this app may know better than the interface."""
    if line is None:
        return CHOOSE
    if line.state == UNREAD:
        return NOT_READ
    if move is not None:
        return move.problem
    if line.state == MATCHES:
        return "The desk holds the interface's value already"
    if line.state == NEVER and line.device == UNKNOWN:
        return "The interface never reports this value, and nobody noted a write of it"
    if line.state == NEVER:
        return "The desk holds the value that was written last already"
    if line.state == ABSENT:
        return "The interface did not report this value: there is none to save"
    if not key:
        return "%s is made by %s: change it in the file" % (line.path, maker)
    return ""


def _listed(paths: tuple[str, ...]) -> str:
    return paths[0] if len(paths) == 1 else "%s and %s" % (", ".join(paths[:-1]), paths[-1])


def use_question(line: Judged, paths: tuple[str, ...], caution: str = "",
                 undo: bool = True) -> str:
    """What to know before the desk's value is used."""
    holds = ("never reports it" if line.state == NEVER else "did not report it"
             if line.state == ABSENT else "never reports it, %s was written last" % line.device
             if line.state == WRITTEN else "holds %s" % line.device)
    if line.path in device.SETTABLE:
        return ("Set %s to the desk's %s? The interface %s. It acts at once, and Undo does not "
                "take it back. %s" % (line.path, line.desk, holds, caution)).rstrip()
    return ("Set %s to the desk's %s? The interface %s. The app writes %s; Undo %s."
            % (line.path, line.desk, holds, _listed(paths),
               "takes it back" if undo else "does not take it back"))


def used(line: Judged, paths: tuple[str, ...], undo: bool = True) -> str:
    """What the use of the desk's value came to."""
    return "The app wrote the desk's %s to %s%s" % (
        line.desk, _listed(paths), "; Undo takes it back" if undo else "")


def used_option(path: str, desk: str) -> str:
    """The same of an option of the interface, which is no step of the history."""
    return "The app wrote the desk's %s to %s" % (desk, path)


def save_question(line: Judged, key: str, called: str) -> str:
    """What to know before the interface's value is saved."""
    value = "%s, which was written last," if line.state == WRITTEN else "the interface's %s"
    return ("Write %s into %s as %s? The desk says %s now; oscmix.service uses the new value "
            "once it reads its desk again." % (value % line.device, called, key, line.desk))


def move_question(move: Move, called: str) -> str:
    """What to know before a route follows its sends."""
    return ("Write %s into %s for [route:%s]? The route follows its sends; oscmix.service uses "
            "it once it reads its desk again." % (move.keys, called, move.route))


def answer(what: str, name: str) -> str:
    """The word of the key that answers a line's question yes."""
    return "Set on the interface" if what == USE else "Save into %s" % (
        name if name == "routing.conf" else "the profile %s" % name)

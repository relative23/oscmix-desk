"""The recorder's keys: what each asks of the interface, and what it lacks.

The interface plays, stops, records and deletes on a command, and takes
the choice of a file. A command is no value of the mix: nothing of it is
kept or taken back, and how the recorder stands afterwards is what the
interface says. A key that can do nothing now says what it lacks. The
interface records the channels that are marked for it: with none marked
a record starts nothing, so the record key lacks a mark then.
Ending a recording and deleting a file are asked about first, as
TotalMix FX asks.
"""

from collections.abc import Mapping
from typing import NamedTuple

from .recorder import STATES, Args, title, whole

#: The keys, in the order they stand.
KEYS = ("previous", "stop", "play", "record", "next", "delete")
STOPPED, RECORDING, PLAYING, PAUSED = 5, 6, 10, 11
#: Said at a refresh by a backend that passes play, stop, record and
#: delete on to the interface. One that does not takes them and is silent.
COMMANDS = "/durec/commands"

UNREPORTED = "The interface has not reported its recorder"
OLD_BACKEND = "The running backend cannot command the recorder"
STOP_FIRST = "Stop the recorder first"
NO_MARK = "No channel is marked for recording: mark one in the record view"
CHANGED = "The recorder changed meanwhile: nothing was asked of it"


class Order(NamedTuple):
    """One command, and what the app says once it has asked."""

    path: str
    tags: str
    args: Args
    words: str


def _chosen(known: Mapping[str, Args]) -> int | None:
    """The chosen file's place, where it is one of the list."""
    count, chosen = whole(known, "/durec/numfiles") or 0, whole(known, "/durec/file")
    return chosen if chosen is not None and 0 <= chosen < count else None


def _other(known: Mapping[str, Args], key: str) -> int:
    """The file before or after the chosen one, around the list's ends;
    with none chosen, the last or the first."""
    count, chosen = whole(known, "/durec/numfiles") or 0, _chosen(known)
    if chosen is None:
        return 0 if key == "next" else count - 1
    return (chosen + (1 if key == "next" else -1)) % count


def _lacks_of_state(known: Mapping[str, Args], key: str, marked: bool) -> str:
    state, count = whole(known, "/durec/status"), whole(known, "/durec/numfiles")
    if key == "stop":
        return "The recorder stands still" if state == STOPPED else ""
    if key == "play":
        if state == RECORDING:
            return "Stop the recording first"
        return "No file to play" if count == 0 else ""
    if state == RECORDING and key == "record":
        return "The recorder is recording"
    if state != STOPPED:
        return STOP_FIRST
    if key == "delete":
        return "" if _chosen(known) is not None else "No file is chosen"
    if key in ("previous", "next"):
        return "" if (count or 0) >= 2 else "No other file to choose"
    return "" if marked else NO_MARK


def _unready(known: Mapping[str, Args], line: str) -> str:
    """Why nothing at all can be asked of the recorder: ``line`` (no
    interface to ask), no report of it, or no medium; nothing where
    something can."""
    state = whole(known, "/durec/status")
    if line or state is None:
        return line or UNREPORTED
    if state not in (STOPPED, RECORDING, PLAYING, PAUSED):
        return "The recorder has no medium ready: %s" % STATES.get(state, "status %d" % state)
    return ""


def lacks(known: Mapping[str, Args], key: str, line: str = "", marked: bool = True) -> str:
    """What a key lacks before it can do anything, as a sentence; nothing
    where it can. ``line`` is why nothing can be asked of the interface
    at all, ``marked`` whether a channel is marked for recording. The
    choice of a file is taken by every backend, the four commands only
    by one that says so."""
    unready = _unready(known, line)
    if unready:
        return unready
    if key not in ("previous", "next") and whole(known, COMMANDS) != 1:
        return OLD_BACKEND
    return _lacks_of_state(known, key, marked)


def question(known: Mapping[str, Args], key: str) -> tuple[str, str, str]:
    """What is asked before a key's command goes out, the word of the
    answer that sends it and what that answer is called; nothing where
    the command goes at once."""
    chosen = _chosen(known)
    if key == "stop" and whole(known, "/durec/status") == RECORDING:
        return "Stop the recording?", "Stop", "Stop the recording"
    if key == "delete" and chosen is not None:
        return ("Delete %s.wav from the medium?" % title(known, chosen), "Delete",
                "Delete the file")
    return "", "", ""


def order(known: Mapping[str, Args], key: str) -> Order:
    """The command of a key that lacks nothing."""
    chosen = _chosen(known)
    if key in ("previous", "next"):
        other = _other(known, key)
        return Order("/durec/file", "i", (other,),
                     "Asked the recorder for %s" % title(known, other))
    if key == "delete" and chosen is not None:
        return Order("/durec/delete", "i", (chosen,),
                     "Asked the recorder to delete %s" % title(known, chosen))
    pausing = key == "play" and whole(known, "/durec/status") == PLAYING
    return Order("/durec/%s" % key, "", (),
                 "Asked the recorder to %s" % ("pause" if pausing else key))


def choosing(known: Mapping[str, Args], line: str = "") -> str:
    """Why no other file of the list can be chosen now; nothing where
    one can. Every backend takes the choice of a file."""
    unready = _unready(known, line)
    if unready:
        return unready
    return "" if whole(known, "/durec/status") == STOPPED else STOP_FIRST


def choice(known: Mapping[str, Args], place: int,
           line: str = "") -> tuple[str, Order | None]:
    """A press on a file of the list: the command that chooses it, or
    the words why nothing is asked of the recorder."""
    unready = _unready(known, line)
    if unready or not 0 <= place < (whole(known, "/durec/numfiles") or 0):
        return unready or "No such file on the medium", None
    name = title(known, place)
    if place == _chosen(known):
        return "%s is the chosen file" % name, None
    if whole(known, "/durec/status") != STOPPED:
        return STOP_FIRST, None
    return "", Order("/durec/file", "i", (place,), "Asked the recorder for %s" % name)


def _without(known: Mapping[str, Args], gone: int) -> dict[str, Args]:
    """The list without one file: those after it move up a place."""
    count = whole(known, "/durec/numfiles") or 0
    kinds = ("name", "samplerate", "channels", "length")
    said = {path: args for path, args in known.items()
            if not path.startswith(tuple("/durec/%s " % kind for kind in kinds))}
    for at in range(count):
        for kind in kinds:
            args = known.get("/durec/%s %d" % (kind, at))
            if args is not None and at != gone:
                place = at - (at > gone)
                said["/durec/%s %d" % (kind, place)] = (place, *args[1:])
    said["/durec/numfiles"] = (count - 1,)
    said["/durec/file"] = (min(gone, count - 2),)
    return said


def answered(known: Mapping[str, Args], asked: Order) -> dict[str, Args]:
    """How a recorder might stand after a command: the example desk's
    stand-in for the interface, which alone knows."""
    state = whole(known, "/durec/status")
    if asked.path == "/durec/delete":
        return _without(known, int(asked.args[0]))
    said = dict(known)
    if asked.path == "/durec/file":
        said["/durec/file"] = asked.args
        return said
    after = {"/durec/stop": STOPPED, "/durec/record": RECORDING,
             "/durec/play": PAUSED if state == PLAYING else PLAYING}[asked.path]
    said["/durec/status"] = (after, STATES[after])
    if after in (STOPPED, RECORDING):
        said["/durec/position"] = said["/durec/time"] = (0,)
    return said


def view(known: Mapping[str, Args], line: str = "", asking: str = "",
         marked: bool = True) -> dict[str, str | bool]:
    """What the window shows of the keys: which of them can do something,
    whether the play key pauses, and the question that waits with its
    answer."""
    shown: dict[str, str | bool] = {
        "can_%s" % key: not lacks(known, key, line, marked) for key in KEYS}
    asked, answer, name = question(known, asking) if asking else ("", "", "")
    shown.update(pauses=whole(known, "/durec/status") == PLAYING,
                 question=asked, answer=answer, answer_name=name)
    return shown

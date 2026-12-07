"""The recorder (DURec): what the interface says of it, in the words the window shows.

The interface records to a USB medium and plays from it by itself, and
reports how that stands in ``/durec/...``. A file of the medium's list
is described by four reports that carry the file's place in the list as
their first argument, so those are kept by place. This module only
reads: what a hand asks of the recorder is in ``transport``.
"""

from collections.abc import Mapping

Args = tuple[float | int | str, ...]

UNKNOWN = "Not reported"
#: The reports that describe one file of the list.
_OF_A_FILE = ("/durec/name", "/durec/samplerate", "/durec/channels", "/durec/length")
#: The states the backend names, by their number.
STATES = {0: "No Media", 1: "Filesystem Error", 2: "Initializing", 3: "Reinitializing",
          5: "Stopped", 6: "Recording", 10: "Playing", 11: "Paused"}
#: How a state reads at a glance, where it is more than standing still.
_TONES = {1: "bad", 6: "record", 10: "play", 11: "wait"}
#: The states in which there is a medium with files on it.
WITH_MEDIUM = (5, 6, 10, 11)
#: The states in which a file is being played, so its position means something.
_PLAYING = (10, 11)
#: A word of the interface holds 16 bits and the backend reads it signed:
#: what comes out negative is that much too low, in a time of seconds and
#: in a space of sixteenths of a gigabyte.
_WORD = 65536
_SPACE = _WORD / 16.0


def place(path: str, args: Args) -> str:
    """Where a report is kept: under its path, and what describes a file
    under its path and the file's place in the list."""
    if path in _OF_A_FILE and args and isinstance(args[0], int):
        return "%s %d" % (path, args[0])
    return path


def said(seen: Mapping[str, Args]) -> dict[str, Args]:
    """Of everything reported, what is said of the recorder."""
    return {path: args for path, args in seen.items() if path.startswith("/durec/")}


def whole(known: Mapping[str, Args], path: str, at: int = 0) -> int | None:
    """A whole number that was said under a path, or none."""
    args = known.get(path, ())
    value = args[at] if len(args) > at else None
    return value if isinstance(value, int) else None


def title(known: Mapping[str, Args], at: int) -> str:
    """What a file of the list is called: its name, or its number where
    the interface has not named it."""
    name = known.get("/durec/name %d" % at, ())
    said = name[1] if len(name) > 1 and isinstance(name[1], str) else ""
    return said or "File %d" % (at + 1)


def _number(known: Mapping[str, Args], path: str) -> float | None:
    args = known.get(path, ())
    value = args[0] if args else None
    return float(value) if isinstance(value, (int, float)) else None


def _span(seconds: int, hours: bool = False) -> str:
    """A length of time: 1:05, and from an hour on 1:00:05."""
    seconds = seconds + _WORD if seconds < 0 else seconds
    if hours or seconds >= 3600:
        return "%d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return "%d:%02d" % (seconds // 60, seconds % 60)


def _space(gigabytes: float) -> str:
    gigabytes = gigabytes + _SPACE if gigabytes < 0 else gigabytes
    return "%.0f" % gigabytes if gigabytes >= 100 else "%.1f" % gigabytes


def described(known: Mapping[str, Args], at: int) -> tuple[str, str, str]:
    """A file's length, its sample rate and its channels as they read. A
    value of zero is one the interface has not said: it reads as nothing."""
    length = whole(known, "/durec/length %d" % at, 1)
    rate = whole(known, "/durec/samplerate %d" % at, 1)
    channels = whole(known, "/durec/channels %d" % at, 1)
    return (_span(length) if length else "", "%g kHz" % (rate / 1000.0) if rate else "",
            "%d ch" % channels if channels else "")


def _file(known: Mapping[str, Args]) -> tuple[str, str]:
    """The chosen file, and what it holds."""
    count, chosen = whole(known, "/durec/numfiles"), whole(known, "/durec/file")
    if count == 0:
        return "No file", ""
    if chosen is None or chosen < 0:
        return "", ""
    length, rate, channels = described(known, chosen)
    return (" \u00b7 ".join(text for text in (title(known, chosen), length) if text),
            " \u00b7 ".join(text for text in (rate, channels) if text))


def _medium(known: Mapping[str, Args]) -> str:
    free, total = _number(known, "/durec/freespace"), _number(known, "/durec/totalspace")
    if free is None or total is None:
        return ""
    return "%s of %s GB free" % (_space(free), _space(total))


def _usb(known: Mapping[str, Args]) -> tuple[str, bool]:
    """The load of the medium's connection, or its errors once there are some."""
    load, errors = whole(known, "/durec/usbload"), whole(known, "/durec/usberrors")
    if errors:
        return "%d USB error%s" % (errors, "" if errors == 1 else "s"), True
    return ("USB load %d %%" % load if load is not None else ""), False


def view(known: Mapping[str, Args]) -> dict[str, str | float | bool]:
    """What the window shows of the recorder, from what was said of it.
    Without a medium there is only the state to say."""
    state = whole(known, "/durec/status")
    shown: dict[str, str | float | bool] = {
        "status": UNKNOWN if state is None else STATES.get(state, "Status %d" % state),
        "tone": _TONES.get(state, "") if state is not None else "",
        "known": state is not None, "time": "", "position": 0.0,
        "file": "", "holds": "", "medium": "", "usb": "", "errors": False}
    if state not in WITH_MEDIUM:
        return shown
    time, position = whole(known, "/durec/time"), whole(known, "/durec/position")
    usb, errors = _usb(known)
    file, holds = _file(known)
    shown.update(
        time=_span(time, hours=True) if time is not None else "",
        position=min(max(position, 0), 100) / 100.0
        if state in _PLAYING and position is not None else 0.0,
        file=file, holds=holds, medium=_medium(known), usb=usb, errors=errors)
    return shown

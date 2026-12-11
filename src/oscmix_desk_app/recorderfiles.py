"""The files on the recorder's medium, as their window lists them.

The interface numbers the files of its medium and describes each by a
name, a length, a sample rate and a number of channels. A medium may
hold more than a thousand of them, so the window shows a part of the
list: a few lines from a first one, which follows the chosen file until
a hand moves the list.
"""

from collections.abc import Mapping

from .recorder import UNKNOWN, WITH_MEDIUM, Args, described, title, whole

#: The lines the window shows at once.
ROWS = 12


def count(known: Mapping[str, Args]) -> int:
    """The files of the medium that is there. Without a medium there are
    none, whatever the interface still says of the last one."""
    if whole(known, "/durec/status") not in WITH_MEDIUM:
        return 0
    return whole(known, "/durec/numfiles") or 0


def furthest(known: Mapping[str, Args]) -> int:
    """The last place the shown part can begin at."""
    return max(count(known) - ROWS, 0)


def first(known: Mapping[str, Args], wanted: int | None) -> int:
    """The first line shown: where a hand moved the list to, or, while
    the list follows the chosen file, where that file stands in the
    middle."""
    if wanted is None:
        wanted = (whole(known, "/durec/file") or 0) - ROWS // 2
    return min(max(wanted, 0), furthest(known))


def _line(known: Mapping[str, Args], at: int, chosen: bool) -> dict[str, object]:
    length, rate, channels = described(known, at)
    return {"place": at, "number": "%d" % (at + 1), "name": title(known, at),
            "length": length, "rate": rate, "channels": channels,
            "says": ", ".join(text for text in (length, rate, channels) if text),
            "chosen": chosen}


def lines(known: Mapping[str, Args], wanted: int | None) -> list[dict[str, object]]:
    """The shown part of the list, a line a file."""
    start, chosen = first(known, wanted), whole(known, "/durec/file")
    return [_line(known, at, at == chosen)
            for at in range(start, min(start + ROWS, count(known)))]


def _empty(known: Mapping[str, Args]) -> str:
    """What stands in the list's room while it has no line."""
    state = whole(known, "/durec/status")
    if state is None:
        return UNKNOWN
    if state not in WITH_MEDIUM:
        return "No medium"
    return "" if count(known) else "No file on the medium"


def _next(known: Mapping[str, Args]) -> str:
    """The file the interface says it plays after this one."""
    after = whole(known, "/durec/next")
    if after is None:
        return UNKNOWN
    return title(known, after) if 0 <= after < count(known) else "None"


def _play_mode(known: Mapping[str, Args]) -> str:
    said = known.get("/durec/playmode", ())
    return said[1] if len(said) > 1 and isinstance(said[1], str) and said[1] else UNKNOWN


def view(known: Mapping[str, Args], wanted: int | None, lacks: str = "") -> dict[str, object]:
    """What the window shows around the lines: how many files there are
    and where the shown part lies, what stands there while there is no
    line, in what order the interface plays, and why no file can be
    chosen now (nothing where one can, or where there is none to choose)."""
    files = count(known)
    return {
        "count": files, "first": first(known, wanted), "rows": ROWS,
        "total": "%d file%s" % (files, "" if files == 1 else "s") if files else "",
        "empty": _empty(known), "play_mode": _play_mode(known), "next": _next(known),
        "lacks": lacks if files else "",
    }

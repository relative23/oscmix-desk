"""The window of the desk, as it lists the desk against the interface.

A desk may declare some hundred registers, so the window shows a part of
the list: a few lines from a first one, moved by the wheel and the bar.
The lines stand in the apply's order, under a head for each of its three
parts, and a filter keeps the lines a question is about: those that
differ, those AutoSet keeps, those the interface never reports, those
the desk pins.
"""

from .deskstate import (
    ABSENT,
    AUTOSET,
    DIFFERS,
    EFFECTS,
    GROUPS,
    LABELS,
    MATCHES,
    NEVER,
    PINNED,
    REMEMBER,
    UNREAD,
    Found,
    Judged,
    counts,
)

#: The lines the window shows at once.
ROWS = 14

#: The filters, by key and as their keys read.
FILTERS = (("all", "All"), ("differs", "Differs"), ("autoset", "AutoSet"),
           ("never", "Not reported"), ("pinned", "Pinned"))

#: The heads of the apply's three parts.
HEADS = {GROUPS[0]: "Links", GROUPS[1]: "Mix matrix", GROUPS[2]: "Channel and global state"}


def _kept(line: Judged, chosen: str) -> bool:
    """Whether a filter keeps a line."""
    if chosen == "differs":
        return line.state in DIFFERS
    if chosen == "autoset":
        return line.state == AUTOSET
    if chosen == "never":
        return line.state == NEVER
    if chosen == "pinned":
        return line.pinned
    return True


def picked(judged: tuple[Judged, ...], chosen: str) -> list[Judged]:
    """The lines a filter keeps."""
    return [line for line in judged if _kept(line, chosen)]


def _value(line: Judged) -> dict[str, object]:
    return {"head": False, "title": "", "path": line.path, "desk": line.desk,
            "device": line.device, "state": line.state, "label": LABELS[line.state],
            "effect": EFFECTS[line.state]}


def flat(judged: tuple[Judged, ...], chosen: str) -> list[dict[str, object]]:
    """Every line of the list, a head before each part that has any."""
    rows: list[dict[str, object]] = []
    kept = picked(judged, chosen)
    for name in GROUPS:
        lines = [line for line in kept if line.group == name]
        if lines:
            rows.append({"head": True, "title": "%s · %d" % (HEADS[name], len(lines)),
                         "path": "", "desk": "", "device": "", "state": "", "label": "",
                         "effect": ""})
            rows.extend(_value(line) for line in lines)
    return rows


def furthest(judged: tuple[Judged, ...], chosen: str) -> int:
    """The last line the shown part can begin at."""
    return max(len(flat(judged, chosen)) - ROWS, 0)


def lines(judged: tuple[Judged, ...], chosen: str, first: int) -> list[dict[str, object]]:
    """The shown part of the list."""
    start = min(max(first, 0), furthest(judged, chosen))
    return flat(judged, chosen)[start:start + ROWS]


def _empty(found: Found, judged: tuple[Judged, ...], chosen: str) -> str:
    """What stands in the list's room while it has no line."""
    if found.config is None:
        return found.note or "No desk"
    if not judged:
        return "The desk declares no register"
    return "" if picked(judged, chosen) else "No line of the desk is %s" % {
        "differs": "different on the interface", "autoset": "kept by AutoSet",
        "never": "unreported", "pinned": "pinned"}.get(chosen, "shown")


def _sum(judged: tuple[Judged, ...]) -> str:
    """How the interface holds the desk, in a line."""
    if not judged:
        return ""
    found = counts(judged)
    if found[UNREAD]:
        return "%d declared · the interface has not been read" % len(judged)
    parts = ["%d differ" % (found[REMEMBER] + found[PINNED])]
    if found[AUTOSET]:
        parts.append("%d kept by AutoSet" % found[AUTOSET])
    if found[ABSENT]:
        parts.append("%d missing" % found[ABSENT])
    parts += ["%d not reported" % found[NEVER], "%d match" % found[MATCHES]]
    return " · ".join(parts)


def view(found: Found, judged: tuple[Judged, ...], chosen: str, first: int) -> dict[str, object]:
    """What the window shows around the lines: which desk is in effect and
    in which file, what to know of it, how the interface holds it, the
    filter, and where the shown part of the list lies."""
    every = flat(judged, chosen)
    return {
        "name": "" if found.config is None else (
            "routing.conf" if found.name == "routing.conf" else "Profile %s" % found.name),
        "where": found.where,
        "note": found.note if found.config is not None else "",
        "sum": _sum(judged),
        "filter": [key for key, _ in FILTERS].index(chosen),
        "count": len(every), "first": min(max(first, 0), furthest(judged, chosen)),
        "rows": ROWS, "empty": _empty(found, judged, chosen),
    }


def called(name: str) -> str:
    """A desk as a sentence names it."""
    return name if name == "routing.conf" else "the profile %s" % name


def use_question(name: str, judged: tuple[Judged, ...]) -> str:
    """What to know before a desk is used: everything it declares is
    written, and how the interface holds it now."""
    values = "its value and reads it" if len(judged) == 1 else "its %d values and reads them" % (
        len(judged))
    return ("Switch to %s? The service writes %s back. Against the interface now: %s."
            % (called(name), values, _sum(judged) or "nothing"))


def reload_question(found: Found, judged: tuple[Judged, ...]) -> str:
    """What to know before a reload: what the desk pins is written again."""
    if found.config is None:
        return "Have oscmix.service read its desk again? It writes again what the desk pins."
    now = ("the interface has not been read" if counts(judged)[UNREAD]
           else "%d pinned values differ on the interface now" % counts(judged)[PINNED])
    return ("Have oscmix.service read %s again? It writes again what the desk pins and keeps "
            "what REMEMBER keeps; %s." % (called(found.name), now))


def desk_names(names: list[str], in_effect: str) -> list[str]:
    """The desks as the chooser lists them, the one in effect marked."""
    return [name + (" · in effect" if name == in_effect else "") for name in names]


def acts(names: list[str], chosen: str, asked: tuple[str, str] | None, question: str,
         busy: str, words: str, tone: str) -> dict[str, object]:
    """What the window shows of the operations: the desk the chooser
    shows, the question that waits and its key, the operation that runs,
    and what the last one came to."""
    return {
        "choice": names.index(chosen) if chosen in names else -1, "chosen": chosen,
        "question": question,
        "answer": "" if asked is None else "Reload" if asked[0] == "reload" else (
            "Switch to %s" % asked[1]),
        "busy": busy, "done": words, "tone": tone, "free": not busy and asked is None,
    }


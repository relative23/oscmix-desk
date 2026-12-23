"""The desk's window beside the desk against the interface: two desks
against each other, and the check of the desk's files. The fourth page,
what the desk does not say, is made in ``deskextras``.

Two desks are compared as ``oscmix-session --diff-profile`` compares them:
without the device, one line for each register the two set differently,
and what a switch from the first to the second does with it. The check is
``oscmix-session --check``: routing.conf, every profile and the stored
selection, strictly and offline; the window lists the files it found
valid, or says why it refused.
"""

from .deskstate import ADDS, CHANGES, GROUPS, HOLDS, LEAVES, MATCHES, Checked, Compared
from .deskview import HEADS

#: The window's pages, by key and as their keys read, and the title of each.
PAGES = (("interface", "Interface"), ("compare", "Compare"), ("check", "Check"),
         ("add", "Add"))
TITLES = {"interface": "Every declared register", "compare": "Two desks against each other",
          "check": "The desk's files", "add": "What the desk does not say"}

#: The heads above the columns of each page.
COLUMNS = {"interface": ("Register", "Desk", "Interface", "State"),
           "compare": ("Register", "", "", "On a switch"),
           "check": ("File", "", "", "Check"), "add": ("Register", "Key", "Interface", "State")}

LABELS = {CHANGES: "Changes", ADDS: "Only the second sets it", LEAVES: "Left as it is",
          HOLDS: "Policy"}

EFFECTS = {
    CHANGES: "A switch from the first desk to the second writes the second value",
    ADDS: "Only the second desk sets it: a switch to it writes its value",
    LEAVES: "The second desk leaves it alone: after a switch the first value stays",
    HOLDS: "Both desks set the same value",
}

#: How a desk holds a value it sets, in a few words.
HOLDS_IT = {"pin": "pins it: a reload writes it again",
            "remember": "remembers it: a hand's value stays until the next start"}

VALID = "Strictly valid: the service loads it as it stands"


def _label(line: Compared) -> str:
    if line.policies is None:
        return LABELS[line.state]
    turn = "%s → %s" % line.policies
    return turn if line.state == HOLDS else "%s · %s" % (LABELS[line.state], turn)


def _effect(line: Compared) -> str:
    if line.policies is None:
        return EFFECTS[line.state] + "."
    return "%s; the second %s." % (EFFECTS[line.state], HOLDS_IT[line.policies[1]])


def _head(title: str) -> dict[str, object]:
    return {"head": True, "title": title, "path": "", "desk": "", "device": "", "state": "",
            "label": "", "effect": ""}


def compare_rows(compared: tuple[Compared, ...]) -> list[dict[str, object]]:
    """Every line of the comparison, a head before each part of the apply's
    order that has any."""
    rows: list[dict[str, object]] = []
    for name in GROUPS:
        lines = [line for line in compared if line.group == name]
        if lines:
            rows.append(_head("%s · %d" % (HEADS[name], len(lines))))
            rows.extend({"head": False, "title": "", "path": line.path, "desk": line.first,
                         "device": line.second, "state": line.state, "label": _label(line),
                         "effect": _effect(line)} for line in lines)
    return rows


def compare_view(desks: tuple[str, str], names: list[str], compared: tuple[Compared, ...],
                 note: str) -> dict[str, object]:
    """What the comparison shows around its lines: the two desks, their
    places among the desks, and how many registers differ."""
    first, second = desks
    return {
        "first-desk": first, "second-desk": second,
        "first-choice": names.index(first) if first in names else -1,
        "second-choice": names.index(second) if second in names else -1,
        "head-desk": first, "head-device": second,
        "compare-sum": "" if note else "%d differ; no device access" % len(compared),
        "empty": note or ("" if compared else
                          "The two desks set the same registers to the same values"),
        "empty-tone": "bad" if note else "",
    }


def check_rows(checked: Checked) -> list[dict[str, object]]:
    """A line for each file the check found valid."""
    return [{"head": False, "title": "", "path": file, "desk": "", "device": "",
             "state": MATCHES, "label": "Valid", "effect": VALID + "."}
            for file in checked.files]


def check_view(checked: Checked) -> dict[str, object]:
    """What the check came to, in the command line's words."""
    if checked.refusal:
        return {"check-sum": "Configuration check refused", "check-tone": "bad",
                "empty": checked.refusal, "empty-tone": "bad"}
    count = len(checked.files)
    return {"check-sum": "Configuration check passed (%d file%s); no device access"
            % (count, "" if count == 1 else "s"), "check-tone": "ok", "empty": "",
            "empty-tone": ""}

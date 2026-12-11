"""Measurements taken with one backend series, carried to a later one by source proofs (ADR 0008).

A measurement names the series of the backend it ran with. Three times the user chose to carry
the measurements over a patch instead of recording them again, a fourth carry came with the GTK
mixer's removal, and each is a link here:

- 2026-11-15, patch 0020 (0.10.2), from the series of 0.10.1 (48a73594). It changes only the DURec
  file list handlers and fatal(), and on every run in which the backend of 0.10.1 did not exit it
  does what that backend did (tests/backend_mixer/durec_files.c, its surviving reports also built
  against the series before), so no completed measurement ran a changed line.
- 2026-12-07, patch 0021, from the series with 0020 (ceaa59ab). It changes what the backend tells
  its clients of the recorder and nothing it writes to the device: the DURec report handlers pass
  on a first report of zero, a refresh says the recorder's state again (senddurec), and the
  recorder's cache starts as unknown. No line it adds calls anything but the functions that speak
  to clients, and a refresh writes the one word it wrote before
  (tests/backend_mixer/durec_refresh.c).
- 2026-12-07, patch 0022, from the series with 0021 (f5e95aad). It lets play, stop, record and
  delete of the recorder reach the device, which no carried measurement asked for: the four
  addresses had no register before, and no tool that took a measurement names an address of
  the recorder. A write to the device is added in setdurecclock alone, which only
  setdurecrecord calls, and setdurecstop keeps its one; every control keeps its number; a
  refresh says one message more and writes the one word it wrote before
  (tests/backend_mixer/durec_commands.c). What the commands do on the device has a
  measurement of its own (tests/data/durec-commands-ucx2.json).
- 2026-12-11, from the series with 0022 (55b54cdf): the series loses what its patches changed
  under gtk/, the upstream GTK mixer's sources, which no installation builds any more. Two
  patches go whole, two lose their files under gtk/, and no other line of the series changes:
  every file the backend and the bridge are built from is prepared as it was.

This module holds each choice to what it rests on, offline: a link's manifest is the one its
record names, the next manifest adds only the recorded patches to it, each of them changes
nothing but what its link allows, and each carried record is the one recorded, in every link
between its series and the shipped one. The fourth link holds its manifest to the next in
another way: put together again with what patches/retired/ keeps of them, the patches of the
next manifest are the ones its own names, by their hashes, and all that was taken out lies
under gtk/. Any further change to the series breaks the chain, and the evidence has to be
taken again or carried by a link of its own.
"""

import hashlib
import json
import re
from typing import NamedTuple

from support import repo_file

#: What a changed line outside every function is named when its link allows it.
DECLARATIONS = "(declarations)"
FUNCTION = re.compile(r"([A-Za-z_]\w*)\(")
RETURN_TYPE = re.compile(r"(?:static\s+)?[A-Za-z_][\w\s*]*")
INCLUDE = re.compile(r"#include <[\w/.]+>")
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
#: Where the code of a line stops: at a comment, or for the length of a string or a character.
NOT_CODE = re.compile(r"""/\*|//|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])+'""")
KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof"}
#: A hunk's header, with the number of lines it has of the old file.
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+\d+(?:,\d+)? @@")


class Link(NamedTuple):
    """One carry: its record, and what the patches it carries over may change."""

    record: tuple
    #: The functions whose lines may change, by prepared source file.
    functions: dict
    #: The lines outside every function that may change, as patterns of the whole line.
    declarations: tuple = ()
    #: The names an added line may call; None holds the added lines to nothing.
    calls: frozenset = None
    #: The calls among them that write to the device, each with the functions whose added
    #: lines may make it.
    writes: dict = None
    #: Instead of all that: the folder whose files the next series no longer changes.
    without: str = None


LINKS = (
    Link(("tests", "data", "series-carry-forward-0020.json"),
         {"oscmix.c": {"resizedurecfiles", "newdurecfileslen", "newdurecindex"},
          "util.c": {"fatal"}}),
    Link(("tests", "data", "series-carry-forward-0021.json"),
         {"oscmix.c": {DECLARATIONS, "newdurecstatus", "newdurecfileslen", "newdurecnext",
                       "senddurec", "setrefresh"}},
         # Comments, the recorder's constants, its cache with the values it starts from, and
         # the names of two enumerations, moved out of their handlers.
         declarations=(r"/\*.*\*/|/\*| \*( .*)?| \*/",
                       r"#define DUREC_[A-Z]+ (INT_MIN|\d+)",
                       r"\tbool counted;",
                       r"\} durec = \{(\.index = -1\};)?",
                       r"\t(\.[a-z]+ = (DUREC_UNKNOWN|NAN|-1),? ?)+",
                       r"\};",
                       r"static const char \*const durec(status|playmode)names\[\] = \{",
                       r'\t((\[\d+\] = )?"[A-Za-z ]+",? ?)+'),
         # Messages to clients (oscsend, oscsendenum, oscflush), two that change nothing
         # (isnan, LEN), the list's memory as patch 0020 left it, and senddurec itself.
         calls=frozenset({"oscsend", "oscsendenum", "oscflush", "isnan", "LEN",
                          "resizedurecfiles", "senddurec"})),
    Link(("tests", "data", "series-carry-forward-0022.json"),
         {"device.h": {DECLARATIONS},
          "device_ffucxii.c": {"ctltoreg"},
          "oscmix.c": {DECLARATIONS, "setdurecstop", "setdurecclock", "setdurecrecord",
                       "setdurecdelete", "durecdoes", "senddurec"}},
         # Comments, the clock's two controls, and the control each of the four commands
         # writes to, in the table of the addresses.
         declarations=(r"/\*.*\*/|/\*| \*( .*)?| \*/",
                       r"\tRTC_(TIME|DATE),",
                       r'\t\t\{"(play|stop|record)", (DUREC_CONTROL, )?\.set=setdurec\1\},',
                       r'\t\t\{"delete", (DUREC_DELETE, )?\.set=setdurecdelete\},'),
         # The host's clock (time, localtime), a control's register (ctltoreg), a message to
         # clients (oscsend), the two new functions, and the two calls that write.
         calls=frozenset({"time", "localtime", "ctltoreg", "oscsend", "setdurecclock",
                          "durecdoes", "setreg", "setval"}),
         writes={"setreg": {"setdurecclock"}, "setval": {"setdurecstop"}}),
    Link(("tests", "data", "series-carry-forward-without-gtk.json"), {}, without="gtk/"),
)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shipped_manifest():
    return repo_file("patches", "backend-series.json").read_bytes()


def records():
    return [json.loads(repo_file(*link.record).read_text()) for link in LINKS]


def changed_functions(patch_text, declarations=()):
    """{file: names of the functions whose lines the patch changes}.

    The prepared sources name each function at the start of a line, after a line with its
    return type, and close it with a brace there. A changed line outside every function is
    passed over as an include or a blank line and named DECLARATIONS where it is one of
    ``declarations``; anything else names the file's "" entry.
    """
    found, path, lines = {}, None, []

    def scan(hunk_lines, current):
        for index, (marker, text) in enumerate(hunk_lines):
            name = FUNCTION.match(text)
            if name and not text.startswith(("if", "for", "while", "switch", "return")):
                current = name.group(1)
            if marker != " ":
                owner = current
                if owner is None and RETURN_TYPE.fullmatch(text):
                    following = [t for _m, t in hunk_lines[index + 1:]
                                 if not RETURN_TYPE.fullmatch(t)]
                    nxt = FUNCTION.match(following[0]) if following else None
                    owner = nxt.group(1) if nxt else None
                if owner is None and not (INCLUDE.fullmatch(text) or not text.strip()):
                    allowed = any(re.fullmatch(form, text) for form in declarations)
                    owner = DECLARATIONS if allowed else ""
                if owner is not None:
                    found.setdefault(path, set()).add(owner)
            if text == "}":
                current = None
        return current

    header = None
    for raw in patch_text.splitlines():
        if raw.startswith(("diff --git ", "--- ", "+++ ")):
            if lines:
                scan(lines, header)
                lines = []
            if raw.startswith("+++ "):
                path = raw[len("+++ b/"):]
            continue
        if raw.startswith("@@"):
            if lines:
                scan(lines, header)
                lines = []
            context = FUNCTION.match(raw.split("@@", 2)[2].strip())
            header = context.group(1) if context else None
            continue
        if raw[:1] in (" ", "+", "-"):
            lines.append((raw[0], raw[1:]))
    if lines:
        scan(lines, header)
    return found


def code_of(text, commented):
    """One line's code without comments, strings and characters, and whether a comment that
    began on it or before it goes on."""
    code = ""
    while text:
        if commented:
            _, closed, text = text.partition("*/")
            commented = not closed
            continue
        found = NOT_CODE.search(text)
        if not found:
            return code + text, False
        code += text[:found.start()] + " "
        if found.group() == "//":
            return code, False
        commented = found.group() == "/*"
        text = text[found.end():]
    return code, commented


def added_calls_by_function(patch_text):
    """{function: the names its added lines call or define}, "" for lines outside one.

    Read as the new text is: the lines a hunk keeps and adds, in their order, so that a
    comment one of them opens hides what another holds of it. A hunk is taken to begin
    outside a comment, and in the function its header names.
    """
    calls, commented, current = {}, False, None
    for raw in patch_text.splitlines():
        if raw.startswith("@@"):
            commented = False
            context = FUNCTION.match(raw.split("@@", 2)[2].strip())
            current = context.group(1) if context else None
        if raw[:1] not in (" ", "+") or raw.startswith("+++ "):
            continue
        text = raw[1:]
        name = FUNCTION.match(text)
        if name and not text.startswith(("if", "for", "while", "switch", "return")):
            current = name.group(1)
        code, commented = code_of(text, commented)
        found = set(CALL.findall(code)) - KEYWORDS
        if raw[0] == "+" and found:
            calls.setdefault(current or "", set()).update(found)
        if text == "}":
            current = None
    return calls


def added_calls(patch_text):
    """The names the lines a patch adds call or define."""
    return set().union(*added_calls_by_function(patch_text).values())


def writes_within(link, patch_text):
    """Whether every added call that writes to the device stands where the link allows it."""
    return all(function in link.writes[call]
               for function, calls in added_calls_by_function(patch_text).items()
               for call in calls & set(link.writes))


def within(link, patch_text):
    """Whether a patch changes something, and nothing but what the link allows."""
    functions = changed_functions(patch_text, link.declarations)
    return bool(functions) and all(name in link.functions and changed <= link.functions[name]
                                   for name, changed in functions.items())


def sections(text):
    """(what stands before the first file, [(path, that file's part of the patch)]).

    A file's part begins at its ``diff --git`` line or, where a patch has none, at its ``---``
    line. A hunk's lines of the old file are counted off as its header says, so that none of
    them is taken for the beginning of a file; what a hunk has left after them are added
    lines, and no file begins with one.
    """
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    starts, index, headed = [], 0, False
    while index < len(lines):
        line, hunk = lines[index], HUNK.match(lines[index])
        index += 1
        if hunk:
            old = 1 if hunk.group(1) is None else int(hunk.group(1))
            while old > 0 and index < len(lines):
                old -= lines[index][0] in " -\n"
                index += 1
            headed = False
        elif line.startswith("diff --git "):
            starts.append([index - 1, named(*line.split()[2:4])])
            headed = True
        elif line.startswith("--- ") and lines[index:index + 1] \
                and lines[index][:4] == "+++ ":
            path = named(line[4:], lines[index][4:])
            need(not headed or starts[-1][1] == path, "a patch names a file in two ways")
            if not headed:
                starts.append([index - 1, path])
            index += 1
    bounds = [start for start, _path in starts] + [len(lines)]
    return "".join(lines[:bounds[0]]), [(path, "".join(lines[bounds[at]:bounds[at + 1]]))
                                        for at, (_start, path) in enumerate(starts)]


def named(old, new):
    """The one file two names of a patch stand for, without the first part of the path."""
    names = {name.split()[0].split("/", 1)[1] for name in (old, new)
             if name.split()[0] != "/dev/null"}
    need(len(names) == 1, "a patch moves a file")
    return names.pop()


def rejoined(kept, taken):
    """One patch out of two halves of it, the files' parts in the order of their paths."""
    head, files = sections(kept)
    nothing, more = sections(taken)
    need(not nothing, "what was taken out of a patch begins with more than a file")
    return head + "".join(part for _path, part in sorted(files + more))


def held_without(link, record, successor):
    """The manifest a link carries from, once the manifest after it is that one without all
    its patches changed under ``link.without``, and with nothing else different."""
    old_bytes = record["from_manifest"].encode()
    need(sha(old_bytes) == record["from_series_sha256"], "carried from another series")
    old, new = json.loads(old_bytes), json.loads(successor)
    need(old["upstream"] == new["upstream"], "the upstream pin changed")
    retired, left = record["retired"], list(new["patches"])
    need(set(retired) <= {entry["file"] for entry in old["patches"]},
         "the record retires a patch its series does not hold")

    def under(text):
        files = sections(text)[1]
        return [path.startswith(link.without) for path, _part in files]

    for entry in old["patches"]:
        fate = retired.get(entry["file"], {})
        taken = repo_file("patches", "retired", fate["taken"]).read_bytes() if fate else b""
        need(not fate or (any(under(taken.decode())) and all(under(taken.decode()))),
             "more was taken out of a patch than its link allows")
        if fate and "now" not in fate:
            need(sha(taken) == entry["sha256"], "a retired patch is not the one of its series")
            continue
        need(left, "an earlier patch of the series changed")
        kept = left.pop(0)
        text = repo_file("patches", kept["file"]).read_bytes()
        need(sha(text) == kept["sha256"], "patch differs from its manifest entry")
        need(not any(under(text.decode())), "a patch still changes what its link takes out")
        if fate:
            need(kept["file"] == fate["now"]
                 and sha(rejoined(text.decode(), taken.decode()).encode()) == entry["sha256"],
                 "an earlier patch of the series changed")
        else:
            need(kept == entry, "an earlier patch of the series changed")
    need(not left, "the series adds more than the carried patches")
    return old_bytes


def held(link, record, successor):
    """The manifest a link carries from, once its step to the manifest after it holds."""
    need(record.get("schema") == 1 and record.get("kind") == "backend-series-carry-forward",
         "not a carry-forward record")
    if link.without:
        return held_without(link, record, successor)
    old_bytes = record["from_manifest"].encode()
    need(sha(old_bytes) == record["from_series_sha256"], "carried from another series")
    old, new = json.loads(old_bytes), json.loads(successor)
    need(old["upstream"] == new["upstream"], "the upstream pin changed")
    count = len(old["patches"])
    need(new["patches"][:count] == old["patches"], "an earlier patch of the series changed")
    added = new["patches"][count:]
    need([entry["file"] for entry in added] == record["added_patches"],
         "the series adds more than the carried patches")
    for entry in added:
        text = repo_file("patches", entry["file"]).read_bytes()
        need(sha(text) == entry["sha256"], "patch differs from its manifest entry")
        need(within(link, text.decode()), "a carried patch changes more than its link allows")
        need(link.calls is None or added_calls(text.decode()) <= link.calls,
             "a carried patch adds a call its link does not allow")
        need(link.writes is None or writes_within(link, text.decode()),
             "a carried patch writes to the device where its link does not allow it")
    return old_bytes


def chain(shipped=None, carried=None):
    """[(record, the manifest it carries from)] from the oldest link on, once every step to
    the shipped manifest holds."""
    successor = shipped if shipped is not None else shipped_manifest()
    carried = carried if carried is not None else records()
    steps = []
    for link, record in zip(reversed(LINKS), reversed(carried), strict=True):
        successor = held(link, record, successor)
        steps.append((record, successor))
    return steps[::-1]


def manifest_for(evidence, series_sha256, carried=None):
    """The manifest a record was taken with: the shipped one, or one the chain carries from.

    A record of an earlier series has to be named, as the file it is, by every link between
    that series and the shipped one.
    """
    shipped = shipped_manifest()
    if series_sha256 == sha(shipped):
        return shipped
    steps = chain(shipped, carried)
    first = next((index for index, (_record, old) in enumerate(steps)
                  if sha(old) == series_sha256), None)
    need(first is not None, "taken with a backend series this tree does not ship")
    name, data = "/".join(evidence), sha(repo_file(*evidence).read_bytes())
    for record, _old in steps[first:]:
        need(name in record["evidence"], "a record the carry-forward does not cover")
        need(data == record["evidence"][name], "carried evidence differs from the recorded one")
    return steps[first][1]

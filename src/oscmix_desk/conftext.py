"""Change single options in the text of a desk file.

A desk file belongs to the person who wrote it: its comments, its blank
lines and the order of its sections carry meaning the parser never sees.
So an option is set, added or taken out in the text itself, and every
other byte stays. What a line is (a header, an option, a value's further
line, a comment) is judged as the service's parser judges it.

Nothing here decides whether the result is a desk. Whoever changes a file
loads the new text before it takes the file's place (``deskedit``,
``deskfiles``).
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

#: An inline comment begins at one of these after a space, as the service's parser reads it.
COMMENTS = ("#", ";")
_HEADER = re.compile(r"\[(?P<header>.+)\]")
_OPTION = re.compile(r"\s*(?P<option>.*?)\s*[=:]\s*")

Identity = tuple[str | int, ...]


@dataclass(frozen=True)
class Line:
    """A line that says something: a section's header (``option`` is None),
    an option, or a further line of the option before it (``more``)."""

    number: int
    section: Identity | None
    option: str | None = None
    more: bool = False
    #: Where the option's value stands in its line, without its comment.
    start: int = 0
    end: int = 0


def identity(header: str) -> Identity:
    """A section's name as the service tells sections apart: a channel's
    number with or without spaces around it."""
    return tuple(int(part) if part.strip().isdigit() else part for part in header.split(":"))


def _content(line: str) -> str:
    """A line without its inline comment."""
    ends = [index for index in range(len(line)) if line[index] in COMMENTS
            and (index == 0 or line[index - 1].isspace())]
    return line[:min(ends)] if ends else line


def scan(lines: list[str]) -> Iterator[Line]:
    """The lines of a text that say something, in order. A blank line, a
    comment and a line the parser would refuse are left out."""
    section: Identity | None = None
    indent, option = 0, ""
    for number, whole in enumerate(lines):
        line = whole.rstrip("\r\n")
        content = _content(line)
        if not content.strip():
            continue  # blank, or a comment (its mark stands first or after a space)
        depth = len(line) - len(line.lstrip())
        if option and depth > indent:
            yield Line(number, section, option, more=True)
            continue
        indent, option = depth, ""
        header = _HEADER.match(content.strip())
        if header is not None:
            section = identity(header.group("header"))
            yield Line(number, section)
            continue
        found = _OPTION.match(content)
        if found is not None:
            option = found.group("option").lower()
            yield Line(number, section, option, start=found.end(), end=len(content.rstrip()))


def stated(text: str, section: str) -> dict[str, str]:
    """The options a section of the text states, as they are written there:
    without comments, a value's further lines behind its first."""
    found: dict[str, str] = {}
    lines, wanted = text.splitlines(), identity(section)
    for line in scan(lines):
        if line.section != wanted or line.option is None:
            continue
        if line.more:
            found[line.option] = (found[line.option] + " " + _content(
                lines[line.number]).strip()).strip()
        else:
            found[line.option] = lines[line.number][line.start:line.end]
    return found


def _ending(lines: list[str]) -> str:
    """How the text ends its lines."""
    return "\r\n" if lines and lines[0].endswith("\r\n") else "\n"


def _put(lines: list[str], found: Line, value: str) -> None:
    whole = lines[found.number]
    line = whole.rstrip("\r\n")
    # "key =" with nothing behind it has no space of its own to keep.
    gap = " " if found.start == found.end and line[:found.start].endswith(("=", ":")) else ""
    lines[found.number] = line[:found.start] + gap + value + line[found.end:] + whole[len(line):]


def with_options(text: str, section: str, options: Mapping[str, str | None]) -> str:
    """The text with these options of a section set, and with those that are
    None taken out.

    An option the section has keeps its line, its spaces and its comment; a
    new one follows the section's last option. A section the file lacks is
    added at the end, unless there is nothing to put into it.
    """
    lines = text.splitlines(keepends=True)
    ending = _ending(lines)
    wanted = identity(section)
    left = dict(options)
    last: int | None = None
    gone: set[int] = set()
    for found in list(scan(lines)):
        if found.section != wanted:
            continue
        last = found.number
        if found.option is None or found.option not in options:
            continue
        value = options[found.option]
        if value is None or found.more:
            gone.add(found.number)
        else:
            _put(lines, found, value)
        left.pop(found.option, None)
    new = ["%s = %s%s" % (option, value, ending) for option, value in left.items()
           if value is not None]
    if not new:
        return "".join(line for number, line in enumerate(lines) if number not in gone)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += ending
    if last is None:
        before = [ending] if lines and lines[-1].strip() else []
        return "".join([*lines, *before, "[%s]%s" % (section, ending), *new])
    return "".join([*(line for number, line in enumerate(lines[:last + 1]) if number not in gone),
                    *new, *lines[last + 1:]])

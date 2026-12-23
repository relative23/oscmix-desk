"""A channel's name: what the interface keeps of one and how a desk's file spells it.

The backend copies at most eleven bytes of a name into six registers and
reports nothing back. So a longer name, or one with a letter that is more
than one byte, would stand on the interface cut short with nobody told:
every writer of a name asks here first. A file has one limit of its own,
as a ``#`` or ``;`` after a space begins a comment there.
"""

from __future__ import annotations

import re

#: Characters a channel's name keeps on the interface.
NAME_LENGTH = 11
_NAME = re.compile(r"[!-~](?:[ -~]{0,%d}[!-~])?" % (NAME_LENGTH - 2))
_COMMENT = re.compile(r"(?:^|\s)[#;]")


def name_value(value: object) -> str:
    """The name, where the interface keeps it as it is; ValueError where not."""
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ValueError("a name has 1 to %d characters of plain ASCII: no accents, and no "
                         "space at either end" % NAME_LENGTH)
    return value


def spelled_name(value: object) -> str:
    """A name as ``name =`` of a desk's file takes it; ValueError for one it would cut."""
    name = name_value(value)
    if _COMMENT.search(name):
        raise ValueError("a # or ; after a space begins a comment in the file: %r" % name)
    return name

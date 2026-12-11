"""What the About window says: the app, its version and its toolkit's,
whose work it is, that it comes with no warranty, the licence it is
offered under, and where the licence texts and the notices of the parts
under other licences are.

These are the notices the GNU General Public License asks an interactive
program to show. The words follow the project's notice, COPYRIGHT, which
a package carries beside the licence texts. Nothing here knows the
toolkit.
"""

import textwrap
from pathlib import Path

from .startup import toolkit_version

#: The project's copyright line, as COPYRIGHT says it.
COPYRIGHT = "Copyright (C) 2026 oscmix-desk contributors"
#: What the licence allows and what it does not promise.
TERMS = (
    ("This program is free software: you can redistribute it and/or modify it under the "
     "terms of the GNU General Public License as published by the Free Software "
     "Foundation, either version 3 of the License, or (at your option) any later version."),
    ("It comes with ABSOLUTELY NO WARRANTY; without even the implied warranty of "
     "MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE."),
)
#: The parts under other licences, each with its licence.
PARTS = (
    ("oscmix (the backend)", "ISC license, Copyright (C) 2023-2024 Michael Forney"),
    ("Slint (the toolkit)",
     "GNU General Public License, version 3, Copyright (C) SixtyFPS GmbH"),
    ("Archivo (the font)",
     "SIL Open Font License 1.1, Copyright 2020 The Archivo Project Authors"),
)
#: Where the licences are on the web.
WEB = "https://www.gnu.org/licenses/"
#: The characters a line of the window holds: its cards are 512 px wide,
#: a line of Archivo at 11.5 px averages under 5.5 px a character, and a
#: system with another FreeType sets the letters a little wider.
WIDTH = 86


def licences(package: Path) -> str:
    """The folder that holds the licence texts beside the app: in an
    installed tree ``<prefix>/share/licenses/oscmix-desk-app`` for the app
    in ``<prefix>/lib/oscmix-desk``, in a checkout the project's own folder
    for the app in ``src``. Empty when neither is there."""
    root = package.parent.parent
    if package.parent.name == "oscmix-desk" and root.name == "lib":
        folder = root.parent / "share" / "licenses" / "oscmix-desk-app"
    elif package.parent.name == "src":
        folder = root
    else:
        return ""
    return str(folder) if (folder / "LICENSE").is_file() else ""


def lines(paragraphs: tuple[str, ...], gap: bool = True) -> list[str]:
    """Paragraphs as the window's lines, with an empty line between two
    where they are to stand apart."""
    shown: list[str] = []
    for paragraph in paragraphs:
        if shown and gap:
            shown.append("")
        shown += textwrap.wrap(paragraph, WIDTH, break_on_hyphens=False)
    return shown


def about_window(version: str, package: Path) -> dict[str, object]:
    """What the window shows, as plain values: the cards' lines."""
    folder = licences(package)
    where = ("The license texts and the notices of every part are in %s." % folder
             if folder else "A package of the app carries the license texts and notices.")
    return {
        "app": ["Version %s" % version, "Toolkit: Slint %s" % toolkit_version(), COPYRIGHT],
        "terms": lines(TERMS),
        "parts": lines(tuple("%s: %s." % part for part in PARTS), gap=False),
        "where": lines((where, "The licenses are also at %s." % WEB)),
    }

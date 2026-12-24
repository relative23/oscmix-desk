"""What the About window says: the app, its version and its toolkit's,
whose work it is and who made it and its backend, where the project and
its support are on the web, that it comes with no warranty, the licence
it is offered under, and where the licence texts and the notices of the
parts under other licences are.

These are the notices the GNU General Public License asks an interactive
program to show. The words follow the project's notice, COPYRIGHT, which
a package carries beside the licence texts. Nothing here knows the
toolkit.
"""

import re
import textwrap
from pathlib import Path

from .startup import toolkit_version

#: The project's copyright line, as COPYRIGHT says it.
COPYRIGHT = "Copyright (C) 2026 oscmix-desk contributors"
#: Who made oscmix-desk and who made oscmix, which its backend is built
#: from: each person once, in the order of their first commit, bots not
#: named. tests/test_app_about.py holds the first to the project's history
#: and the second to the revision of oscmix it was read at.
CONTRIBUTORS = ("Simon Buttadauro (relative23)",)
BACKEND_CONTRIBUTORS = ("Michael Forney", "meg33", "David Honour",
                        "Simon Buttadauro (relative23)")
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
    ("oscmix (the backend)", "ISC license, Copyright (C) 2023-2024 Michael Forney; "
     "contributors: %s" % ", ".join(BACKEND_CONTRIBUTORS)),
    ("Slint (the toolkit)",
     "GNU General Public License, version 3, Copyright (C) SixtyFPS GmbH"),
    ("Archivo (the font)",
     "SIL Open Font License 1.1, Copyright 2020 The Archivo Project Authors"),
)
#: The project's page, and where to ask for support: each with the word
#: before it. The window shows an address without its scheme and opens it whole.
LINKS = (
    ("GitHub", "https://github.com/relative23/oscmix-desk"),
    ("Support", "https://github.com/relative23/oscmix-desk/issues"),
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


def toolkit(version: str) -> str:
    """The toolkit as the window names it. Slint gives the Python package
    of a release a beta's mark while it calls its Python API a beta: the
    package of Slint 1.19.1 is 1.19.1b1, built from the release's commit.
    The release comes first, the package's own version after it."""
    release = re.fullmatch(r"(\d+\.\d+\.\d+)b\d+", version)
    if release is None:
        return "Slint %s" % version
    return "Slint %s (Python package %s)" % (release[1], version)


def lines(paragraphs: tuple[str, ...], gap: bool = True) -> list[str]:
    """Paragraphs as the window's lines, with an empty line between two
    where they are to stand apart."""
    shown: list[str] = []
    for paragraph in paragraphs:
        if shown and gap:
            shown.append("")
        shown += textwrap.wrap(paragraph, WIDTH, break_on_hyphens=False)
    return shown


def opened(address: str, started: bool) -> str:
    """What the status bar says after a press on an address: whether the
    desktop had a browser to hand it to."""
    if started:
        return "Opening %s in the browser" % address
    return "No browser was found to open %s" % address


def about_window(version: str, package: Path) -> dict[str, object]:
    """What the window shows, as plain values: the cards' lines."""
    folder = licences(package)
    where = ("The license texts and the notices of every part are in %s." % folder
             if folder else "A package of the app carries the license texts and notices.")
    return {
        "app": ["Version %s" % version, "Toolkit: %s" % toolkit(toolkit_version()), COPYRIGHT,
                "Contributors: %s" % ", ".join(CONTRIBUTORS)],
        "links": [{"label": label, "text": address.removeprefix("https://"), "address": address}
                  for label, address in LINKS],
        "terms": lines(TERMS),
        "parts": lines(tuple("%s: %s." % part for part in PARTS), gap=False),
        "where": lines((where, "The licenses are also at %s." % WEB), gap=False),
    }

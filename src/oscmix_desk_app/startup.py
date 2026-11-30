"""What is settled before the toolkit is loaded.

Slint picks its backend when it is imported. With neither a Wayland nor
an X11 display it does not fail: it falls back to drawing straight on
the console's screen through the kernel (its "linuxkms" backend). An app
started from a login shell or over SSH would then paint over whatever
that screen shows. So the choice is made here, in a module that does
not import the toolkit.
"""

import argparse
from collections.abc import Mapping, MutableMapping

#: The backend of a desktop window: Wayland or X11, through winit.
WINDOW_BACKEND = "winit"


def display_refusal(environment: Mapping[str, str]) -> str | None:
    """Why the window cannot open here, or None when it can.

    A backend that the user or a test names is taken as given.
    """
    if environment.get("SLINT_BACKEND"):
        return None
    if environment.get("WAYLAND_DISPLAY") or environment.get("DISPLAY"):
        return None
    return ("no display: neither WAYLAND_DISPLAY nor DISPLAY is set. "
            "Start the app from a desktop session.")


def window_size(text: str) -> tuple[int, int]:
    """A window size as the command line gives it: ``1440x900``."""
    width, cross, height = text.lower().partition("x")
    if not (cross and width.isdigit() and height.isdigit() and int(width) and int(height)):
        raise argparse.ArgumentTypeError("%r is not a size such as 1440x900" % text)
    return int(width), int(height)


def choose_backend(environment: MutableMapping[str, str]) -> None:
    """Name the window backend unless one is named already."""
    environment.setdefault("SLINT_BACKEND", WINDOW_BACKEND)

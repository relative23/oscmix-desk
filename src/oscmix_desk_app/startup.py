"""What is settled before the toolkit is loaded.

Slint picks its backend when it is imported. With neither a Wayland nor
an X11 display it does not fail: it falls back to drawing straight on
the console's screen through the kernel (its "linuxkms" backend). An app
started from a login shell or over SSH would then paint over whatever
that screen shows. So the choice is made here, in a module that does
not import the toolkit.
"""

import argparse
import os
from collections.abc import Mapping, MutableMapping, Sequence
from importlib import metadata

#: The backend of a desktop window: Wayland or X11, through winit.
WINDOW_BACKEND = "winit"
#: Whether NVIDIA's driver holds the app until the screen has shown its picture.
WAITING = "__GL_SYNC_TO_VBLANK"
#: The window's application id: the desktop entry's name without its ending, by
#: which a desktop knows the window and the entry as one application.
APP_ID = "oscmix-desk-app"
#: The toolkit's name as its distribution carries it.
TOOLKIT = "slint"
#: The markers that stand while a package's files change, and after a
#: change that did not finish (``packaging/package-guard``): the service's
#: package, whose modules the app talks through, and the app's own.
MAINTENANCE = ("/var/lib/oscmix-desk/package-update",
               "/var/lib/oscmix-desk/app-package-update")


def maintenance_refusal(markers: Sequence[str] | None = None) -> str | None:
    """Why the app must not start, or None: files it runs from are being
    replaced, or a replacement stopped halfway. Run from a mixture of two
    versions, it would write to the interface."""
    for marker in MAINTENANCE if markers is None else markers:
        try:
            os.stat(marker)
        except FileNotFoundError:
            continue
        except OSError as failure:
            return ("cannot tell whether the installation is being changed: %s"
                    % (failure.strerror or failure))
        return ("the installation is being changed, or a change was left unfinished (%s). "
                "Finish or repair the package, then start the app again." % marker)
    return None


def toolkit_version() -> str:
    """The toolkit's version as its installed files name it, or that there
    is none. The toolkit is not loaded for it."""
    try:
        return metadata.version(TOOLKIT)
    except metadata.PackageNotFoundError:
        return "not found"


def version_text(version: str) -> str:
    """What ``--version`` prints: the app's version in the first line, in the
    second the toolkit's. This opens no window and needs no display;
    ``oscmix-session --status`` reads these two lines."""
    return "%s %s\nSlint %s" % (APP_ID, version, toolkit_version())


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
    """Name the window backend unless one is named already.

    On Wayland the driver is told not to wait for the screen: a window that
    opens on a workspace nobody sees is never shown, and the whole app
    stood still until somebody looked. The toolkit paces its pictures there
    by the desktop's own word. On X11 it does not, so the driver goes on.
    """
    environment.setdefault("SLINT_BACKEND", WINDOW_BACKEND)
    if environment.get("WAYLAND_DISPLAY") or environment.get("WAYLAND_SOCKET"):
        environment.setdefault(WAITING, "0")


def pass_on(environment: MutableMapping[str, str]) -> None:
    """The driver has read what it was told: a program the app opens, such
    as the browser, is not told the same."""
    if environment.get(WAITING) == "0":
        del environment[WAITING]

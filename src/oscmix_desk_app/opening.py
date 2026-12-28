"""How the window opens on this desktop: the screen asked, the size chosen,
and what the toolkit has to be told before it is loaded."""

from collections.abc import MutableMapping

from . import screens, waylandscreen, x11screen

#: Sets the toolkit's scale for good; the desktop's counts while it is unset.
SCALE = "SLINT_SCALE_FACTOR"


def chosen(environment: MutableMapping[str, str],
           size: tuple[int, int] | None = None,
           left: screens.Left | None = None) -> screens.Opening:
    """The opening on the screen in use, as the window was ``left`` before,
    or with a size that was asked for.

    A scale it needs is set in the environment, where the toolkit reads it.
    Nothing is asked where the toolkit draws on no desktop, or where the
    user has set its scale.
    """
    if size:
        return screens.asked(size)
    left = left or screens.Left()
    if not environment.get("SLINT_BACKEND", "").startswith("winit") or environment.get(SCALE):
        return screens.again(screens.unknown(), left)
    # The toolkit takes Wayland where there is one, and X11 otherwise.
    wayland = environment.get("WAYLAND_DISPLAY") or environment.get("WAYLAND_SOCKET")
    room = (waylandscreen if wayland else x11screen).room(environment)
    if not room:
        return screens.again(screens.unknown(), left)
    opening = screens.fitted(room)
    if opening.scale:
        environment[SCALE] = "%g" % opening.scale
    return screens.again(opening, left, room)

"""The board's part for a newer release: the notice in the status bar, the
window "Updates", its keys, and whether the app may look by itself.

That is decided in two places, so that the app and the text file both can:
the switch in the window, which the app keeps among its preferences, and
``updates = off`` in the ``[app]`` section of routing.conf. The app looks
by itself only while neither says no. A hand may ask at any time.
"""

import time
from pathlib import Path

from .boardparts import Part
from .deskkeys import Desks
from .updates import PROJECT, Lookout, way, written

#: The window's name among the windows.
WINDOW = "updates"
HELD = "routing.conf switches this off: updates = off in its [app] section."
UNREADABLE = ("routing.conf cannot be read, and it may switch this off. Until it can be read, the "
              "app checks only when you ask it to.")
COPIED = "The commands are copied. Close this app, then paste them into a terminal"


class UpdateRequests(Part):
    """What a hand asks about a newer release, and what the window shows."""

    desks: Desks
    windows: list[str]
    check_for_updates: bool
    #: What looks for a newer release; None for the example desk, which
    #: asks nothing.
    lookout: Lookout | None

    def start_updates(self) -> None:
        self.check_for_updates = True
        self.lookout = None

    def updates_held(self) -> str:
        """Why the app must not look by itself, as far as the text file
        says; empty where it may."""
        found = self.desks.current()
        if found.config is None:
            # Without a file there is nobody to say no.
            return UNREADABLE if found.where else ""
        return "" if found.config.updates else HELD

    def updates_wanted(self) -> bool:
        """Whether the app may look by itself."""
        return self.check_for_updates and not self.updates_held()

    def updates_switch(self) -> tuple[bool, str]:
        """The switch as the windows show it: whether the app checks by
        itself, and why a hand cannot change that, empty where it can."""
        if self.lookout is None:
            return False, "The example desk asks nothing."
        held = self.updates_held()
        return self.check_for_updates and not held, held

    def ask_updates(self) -> None:
        """The key and the menu line that check now."""
        if self.lookout is not None:
            self.lookout.ask_now()

    def copied_updates(self) -> None:
        self.say(COPIED)

    def update_notice(self) -> str:
        """What the status bar says of a newer release; empty without one."""
        newer = self.lookout.newer if self.lookout is not None else None
        return "" if newer is None else "Version %s is available" % written(newer)

    def updates_view(self, package: Path) -> dict[str, object]:
        """The window, for the app whose files lie in this folder."""
        lookout = self.lookout
        on, held = self.updates_switch()
        view: dict[str, object] = {"on": on, "held": held, "newer": False, "links": [],
                                   "how": "", "commands": "", "asking": False}
        if lookout is None:
            return {**view, "headline": "This is the example desk",
                    "detail": "It does not check for updates."}
        newer, here = lookout.newer, "This is version %s. %s" % (lookout.running, _asked(lookout))
        view.update(detail=here.strip(), asking=lookout.asking)
        if newer is None:
            return {**view, "headline": _known(lookout)}
        page = "%s/releases/tag/v%s" % (PROJECT, written(newer))
        guide = "%s/blob/v%s/docs/UPGRADING.md" % (PROJECT, written(newer))
        how = way(package, newer)
        return {
            **view, "newer": True, "headline": "Version %s is available" % written(newer),
            "links": [_link("What is new", page), _link("Before you update", guide)],
            "how": how.words, "commands": "\n".join(how.commands)}


def _link(label: str, address: str) -> dict[str, str]:
    return {"label": label, "text": address.removeprefix("https://"), "address": address}


def _known(lookout: Lookout) -> str:
    if lookout.failed:
        return "GitHub could not be asked"
    if lookout.look is None:
        return "Not checked yet"
    return "You have the latest version"


def _asked(lookout: Lookout) -> str:
    """When GitHub answered last."""
    if lookout.look is None:
        return ""
    return time.strftime("GitHub was asked on %Y-%m-%d at %H:%M.", time.localtime(lookout.look.at))

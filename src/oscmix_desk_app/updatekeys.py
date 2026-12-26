"""The board's part for a newer release: the notice in the status bar, the
window "Updates", its keys, and whether the app may look by itself.

The key "Update now" stands where the system's package tool can take the
release. It ends the app, which starts again when the packages are
changed; what came of it is the first thing the new one shows.

That is decided in two places, so that the app and the text file both can:
the switch in the window, which the app keeps among its preferences, and
``updates = off`` in the ``[app]`` section of routing.conf. The app looks
by itself only while neither says no. A hand may ask at any time.
"""

import time
from pathlib import Path

from .boardparts import Part
from .deskkeys import Desks
from .installing import CANCELLED, Installer, Outcome, outcome, possible
from .updates import PROJECT, Lookout, way, written

#: The window's name among the windows.
WINDOW = "updates"
HELD = "routing.conf switches this off: updates = off in its [app] section."
UNREADABLE = ("routing.conf cannot be read, and it may switch this off. Until it can be read, the "
              "app checks only when you ask it to.")
COPIED = "The commands are copied. Close this app, then paste them into a terminal"
AT_A_PRESS = ("Your system asks for your password. Then the app closes, the mixer service stops, "
              "and both start again with the new version. The service then applies your desk.")
FAILED = "Version %s could not be installed: %s. The update's log is %s."


class UpdateRequests(Part):
    """What a hand asks about a newer release, and what the window shows."""

    desks: Desks
    windows: list[str]
    check_for_updates: bool
    #: What looks for a newer release; None for the example desk, which
    #: asks nothing.
    lookout: Lookout | None
    #: What installs one at a press, and what came of it before this start.
    installer: Installer | None
    outcome: Outcome | None
    #: The folder the app's files lie in: it tells the kind of installation.
    package: Path

    def open_window(self, name: str) -> None:
        raise NotImplementedError

    def may_leave(self) -> bool:
        raise NotImplementedError

    def start_updates(self) -> None:
        self.check_for_updates = True
        self.lookout = None
        self.installer = None
        self.outcome = None
        self.package = Path(__file__).parent

    def follow_update(self, note: Path) -> None:
        """Show what came of the update that started this app, if one did."""
        self.outcome = outcome(note)
        if self.outcome is not None:
            self.open_window(WINDOW)

    def watch_updates(self) -> bool:
        """What the threads told; True where there is news to show."""
        looked = self.lookout is not None and self.lookout.tick()
        return (self.installer is not None and self.installer.tick()) or looked

    def press_update(self) -> None:
        """The key "Update now". An edit of a desk's file is said first, as
        at a Quit: the app is about to end."""
        newer = self.lookout.newer if self.lookout is not None else None
        if self.installer is None or newer is None or not self.may_leave():
            return
        self.outcome = None
        self.installer.install(newer, way(self.package, newer))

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

    def updates_view(self) -> dict[str, object]:
        """The window."""
        lookout = self.lookout
        on, held = self.updates_switch()
        view: dict[str, object] = {"on": on, "held": held, "newer": False, "links": [],
                                   "how": "", "commands": "", "asking": False,
                                   "press": False, "busy": False, "doing": ""}
        if lookout is None:
            return {**view, "headline": "This is the example desk",
                    "detail": "It does not check for updates."}
        newer, here = lookout.newer, "This is version %s. %s" % (lookout.running, _asked(lookout))
        view.update(detail=here.strip(), asking=lookout.asking)
        if newer is None:
            if self.outcome is not None and self.outcome.installed:
                done = written(self.outcome.release)
                return {**view, "headline": "Version %s is installed" % done,
                        "links": [_new_in(done)]}
            return {**view, "headline": _known(lookout)}
        guides = "%s/blob/v%s/docs/" % (PROJECT, written(newer))
        how = way(self.package, newer)
        links = [_new_in(written(newer)), _link("Before you update", guides + "UPGRADING.md")]
        if how.check:
            links.append(_link("Check files", guides + "RELEASE-ARTIFACTS.md"))
        view.update(newer=True, headline="Version %s is available" % written(newer),
                    links=links, how=how.words, commands="\n".join(how.commands))
        if self.installer is not None and possible(how):
            view.update(press=True, busy=self.installer.busy)
            failed = self._failed(self.installer)
            if failed:
                # What a press could not do, the lines still can.
                view["how"] = "%s\n%s" % (failed, how.words)
            else:
                view.update(how=AT_A_PRESS, commands="", doing=self.installer.words)
        return view

    def _failed(self, installer: Installer) -> str:
        """Why the last update came to nothing; empty without one, while one
        runs, and where somebody only called it off."""
        if installer.busy or installer.words == CANCELLED:
            return ""
        if self.outcome is not None and not self.outcome.installed:
            return FAILED % (written(self.outcome.release), self.outcome.words, installer.log)
        return installer.words


def _new_in(version: str) -> dict[str, str]:
    return _link("What is new", "%s/releases/tag/v%s" % (PROJECT, version))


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

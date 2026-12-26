"""The notice of a newer release and its window, in the running app before a
scripted interface. GitHub is a file of the test (tests/app_live.py)."""

import json
import os

import pytest
from app_window import AVAILABLE, REASON, live
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, leave
from test_app_menus import choose

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

NOTICE = "Version 99.0.0 is available"
LATEST = "You have the latest version"
SWITCH = "Check for updates automatically"


@pytest.fixture
def desk():
    backend = Desk(short_directory() / "control")
    yield backend
    backend.close()


class GitHub:
    """What the app is told, and how often it asked."""

    def __init__(self, latest, routing=""):
        self.folder = short_directory()
        self.latest = self.folder / "latest"
        self.latest.write_text(latest)
        routes = self.folder / "routing.conf"
        routes.write_text(routing)
        self.environment = {
            "OSCMIX_TEST_RELEASE": str(self.latest), "OSCMIX_CONFIG": str(routes),
            "XDG_CONFIG_HOME": str(self.folder / "config"),
            "XDG_STATE_HOME": str(self.folder / "state")}

    @property
    def asked(self):
        path = self.folder / "latest.asked"
        return len(path.read_text().splitlines()) if path.exists() else 0

    @property
    def note(self):
        return self.folder / "state" / "oscmix-desk" / "app" / "updates.json"

    @property
    def view(self):
        path = self.folder / "config" / "oscmix-desk" / "app" / "preferences.json"
        return json.loads(path.read_text())["view"]


def test_a_start_finds_a_newer_release_and_the_notice_opens_the_window(desk):
    github = GitHub("99.0.0")
    with live(desk.path, os.getpid(), environment=github.environment) as window:
        wait_for(lambda: window.has(NOTICE), timeout=SAYS)
        notice, bar = window.named(NOTICE), window.height
        # At the foot of the window, whole, and of the accent.
        assert notice.bottom <= bar
        assert notice.y > bar - 40
        assert not window.has("Updates")
        window.click(notice)
        shown = window.named("Updates")
        assert shown.description == "in front"
        link = window.named("What is new: github.com/relative23/oscmix-desk/releases/tag/v99.0.0")
        card = window.named("oscmix-desk")
        assert card.x < link.x
        assert link.bottom < card.bottom
        # The tests run from a checkout: no command fits there.
        assert not window.has("Copy the commands")
        assert window.named("How to get it").bottom < window.named("Checking for updates").y
        assert leave(window) == 0
    assert github.asked == 1
    assert desk.written() == []


def test_the_preferences_stop_the_daily_check_and_the_menu_line_still_checks(desk):
    github = GitHub("0.1.0")
    with live(desk.path, os.getpid(), 840, 672, environment=github.environment) as window:
        # The answer to the start's question has been taken in.
        wait_for(github.note.exists, timeout=SAYS)
        choose(window, "Edit", "Preferences\u2026")
        preferences = window.named("Preferences")
        assert preferences.bottom < window.height
        assert window.named(SWITCH).checked is True
        assert window.named(SWITCH).bottom < window.named("Updates").bottom < preferences.bottom
        window.click(window.named(SWITCH))
        assert window.named(SWITCH).checked is False
        window.click(window.named("Close Preferences"))
        assert not window.has(NOTICE)
        github.latest.write_text("99.0.0")
        choose(window, "Help", "Check for updates\u2026")
        wait_for(lambda: window.has("How to get it"), timeout=SAYS)
        assert window.has(NOTICE)
        # The switch of this window is the one of the preferences.
        assert window.named(SWITCH).checked is False
        assert window.named("Updates").bottom < window.height
        assert leave(window) == 0
    assert github.asked == 2
    assert github.view["check_for_updates"] is False


def test_the_text_file_stops_the_daily_check_and_the_window_says_so(desk):
    github = GitHub("0.1.0", "[app]\nupdates = off\n")
    with live(desk.path, os.getpid(), environment=github.environment) as window:
        choose(window, "Edit", "Preferences\u2026")
        assert (window.named(SWITCH).checked, window.named(SWITCH).enabled) == (False, False)
        window.click(window.named("Close Preferences"))
        assert github.asked == 0
        choose(window, "Help", "Check for updates\u2026")
        wait_for(lambda: window.has(LATEST), timeout=SAYS)
        assert (window.named(SWITCH).checked, window.named(SWITCH).enabled) == (False, False)
        assert not window.has("How to get it")
        window.click(window.named("Check for updates now"))
        wait_for(lambda: github.asked == 2, timeout=SAYS)
        assert leave(window) == 0

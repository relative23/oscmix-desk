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


class Runner:
    """The program the key starts, as the test has it act: it keeps its
    words and does what this shell line does with ``$app`` and ``$note``."""

    def __init__(self, line):
        self.folder = short_directory()
        self.told = self.folder / "told"
        program = self.folder / "systemd-run"
        program.write_text(
            "#!/bin/sh\necho \"$*\" >> '%s'\nwhile [ \"$1\" != --app ]; do shift; done\n"
            "app=$2 note=$4\n%s\n" % (self.told, line))
        program.chmod(0o755)
        self.environment = {"OSCMIX_TEST_UPDATE": "1",
                            "PATH": "%s:%s" % (self.folder, os.environ["PATH"])}

    @property
    def started(self):
        return self.told.read_text().splitlines()


def test_a_press_ends_the_app_and_the_next_one_says_what_came_of_it(desk):
    github = GitHub("99.0.0")
    note = '{"version": 1, "release": "0.1.0", "installed": true, "words": ""}'
    seen = short_directory() / "seen"
    runner = Runner("echo ready; until [ -e '%s' ]; do sleep 0.05; done\n"
                    "echo '%s' > \"$note\"; kill \"$app\"" % (seen, note))
    environment = {**github.environment, **runner.environment}
    with live(desk.path, os.getpid(), 840, 672, environment=environment) as window:
        wait_for(lambda: window.has(NOTICE), timeout=SAYS)
        window.click(window.named("Mic 2 solo"))
        wait_for(lambda: len(desk.written()) == 1, timeout=SAYS)
        window.click(window.named(NOTICE))
        # The key stands where the lines would.
        assert not window.has("Copy the commands")
        key = window.named("Update now")
        assert key.enabled is True
        assert key.bottom < window.named("How to get it").bottom < window.height
        window.click(key)
        wait_for(lambda: window.has("Installing. The app closes now and opens again by itself."),
                 timeout=SAYS)
        assert window.named("Update now").enabled is False
        pid = window.process.pid
        seen.touch()
        assert window.process.wait(timeout=10) == 0
    # The solo was taken back before the app went.
    assert desk.written()[1:] == [("/mix/1/input/1", "fi", (-6.0, 0))]
    [words] = runner.started
    assert " 99.0.0 --app %d --note " % pid in words
    assert words.endswith("/oscmix-desk/app/updated.json")
    github.latest.write_text("0.1.0")
    github.note.unlink()
    with live(desk.path, os.getpid(), 840, 672, environment=environment) as window:
        assert window.has("Version 0.1.0 is installed")
        assert window.named("Updates").description == "in front"
        assert leave(window) == 0


def test_a_password_that_was_not_given_leaves_the_app_and_the_key(desk):
    github = GitHub("99.0.0")
    said = "Nothing was changed: the password was not given."
    runner = Runner("echo '%s'" % said)
    with live(desk.path, os.getpid(), 840, 672,
              environment={**github.environment, **runner.environment}) as window:
        wait_for(lambda: window.has(NOTICE), timeout=SAYS)
        window.click(window.named(NOTICE))
        window.click(window.named("Update now"))
        wait_for(lambda: window.has(said), timeout=SAYS)
        assert window.named("Update now").enabled is True
        assert not window.has("Copy the commands")
        assert leave(window) == 0
    assert desk.written() == []


def test_after_a_failure_the_lines_stand_above_the_key(desk):
    github = GitHub("99.0.0")
    said = "Nothing was changed: apt-get ended with 100."
    runner = Runner("echo '%s'" % said)
    with live(desk.path, os.getpid(), 840, 672,
              environment={**github.environment, **runner.environment}) as window:
        wait_for(lambda: window.has(NOTICE), timeout=SAYS)
        window.click(window.named(NOTICE))
        window.click(window.named("Update now"))
        wait_for(lambda: window.has("Copy the commands"), timeout=SAYS)
        lines, key = window.named("Commands for a terminal"), window.named("Update now")
        assert lines.value == "the line for a terminal"
        assert lines.bottom < key.y
        assert key.right < window.named("Copy the commands").x
        assert window.named("Updates").bottom < window.height
        assert leave(window) == 0

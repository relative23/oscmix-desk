"""The window opens as a hand left it: the real window, its looks and the file."""

import json
import os
import subprocess
import sys

import pytest
from app_window import AVAILABLE, REASON, headless_environment, started
from support import short_directory

pytestmark = [pytest.mark.window, pytest.mark.skipif(not AVAILABLE, reason=REASON)]

#: The app before an interface that is not there. Once the window stands, or right at its
#: start, somebody maximizes it, or turns that off; then the window is closed. A run can
#: stand on a screen of which the window's size is the whole, or fill the screen itself, or
#: on a desktop that opens it larger than the app asked for.
RUN = '''import datetime
import os
import sys
from dataclasses import replace

import slint

from oscmix_desk_app import adapter, updates
from oscmix_desk_app.__main__ import as_left, live
from oscmix_desk_app.link import Link, NotRunning


def connect(should_stop):
    raise NotRunning("no interface in a test", False)


def ask():
    raise OSError("no network in a test")


def later(milliseconds, do):
    slint.Timer.single_shot(datetime.timedelta(milliseconds=milliseconds), do)


class Handled(adapter.MixerWindow):
    def turn(self):
        self.window.wants_full_screen = "full screen" in sys.argv[1]
        self.window.stands_maximized = "maximized" in sys.argv[1]

    def say(self):
        print(round(self.window.stands_width), round(self.window.stands_height),
              self.window.stands_maximized)

    def largest(self):
        print(round(self.window.most_width), round(self.window.most_height),
              os.environ.get("__GL_SYNC_TO_VBLANK"), file=sys.stderr)

    def open_at(self, width, height, *how):
        given = sys.argv[1].partition("given ")[2]
        super().open_at(*(map(int, given.split("x")) if given else (width, height)), *how)

    def run(self):
        later(100, self.say)
        later(600, self.largest)
        later(1300, self.largest)
        later(1400, self.say)
        later(int(sys.argv[2]), self.turn)
        later(1900, self.close)
        super().run()


updates.ask = ask
adapter.MixerWindow = Handled
opened = as_left(None)
if "whole" in sys.argv[1]:
    opened = replace(opened, pixel=0.5, whole=((opened.width / 2, opened.height / 2),))
live(Link(connect, retry=1, starter=bool), opened)
'''


@pytest.fixture
def state():
    return short_directory()


def file(state):
    return state / "oscmix-desk" / "app" / "window.json"


def leave(state, size, maximized):
    file(state).parent.mkdir(parents=True, exist_ok=True)
    file(state).write_text(json.dumps({"version": 1, "size": size, "maximized": maximized}))


def maximized(window):
    """Whether the toolkit has the window maximized, by its own word."""
    said = window._tool("get_window_properties", windowHandle=window._window)
    return said.get("isMaximized", False)


def run(state, how, after=1500, told="stdout"):
    done = subprocess.run([sys.executable, "-c", RUN, how, str(after)], capture_output=True,
                          text=True, timeout=60, check=True,
                          env={**headless_environment(), "XDG_STATE_HOME": str(state),
                               "__GL_SYNC_TO_VBLANK": "0"})
    return getattr(done, told).split()


def test_a_window_that_is_maximized_opens_so_until_a_hand_takes_it_back(state):
    assert run(state, "maximized") == ["1700", "1000", "False"] * 2
    assert json.loads(file(state).read_text()) == {"version": 1, "size": None, "maximized": True}
    assert run(state, "as it is") == ["1700", "1000", "True"] * 2
    assert json.loads(file(state).read_text()) == {"version": 1, "size": None, "maximized": False}


def test_a_desktop_that_did_not_maximize_the_new_window_is_asked_again(state):
    # X11 desktops pass over the wish of a window that is not there yet.
    leave(state, [1300, 800], True)
    before = file(state).read_text()
    assert run(state, "as it is", after=300) == ["1300", "800", "True"] * 2
    assert file(state).read_text() == before


@pytest.mark.parametrize(("given", "maximized", "most"), [
    # Omarchy opens every floating window in 1100 x 760. A pixel is left, or the window
    # could have one size only, which some desktops take for a dialog's.
    ("1100x720", False, ["1001", "721"]), ("1000x760", False, ["1001", "721"]),
    # GNOME counts the title in it, so a window that is as it was left is told nothing.
    ("1001x721", False, ["0", "0"]),
    # The size of a window that opens maximized is not the one it stands in.
    ("1100x760", True, ["0", "0"])])
def test_a_window_the_desktop_opens_larger_than_it_was_left_may_not_be_so(
        state, given, maximized, most):
    leave(state, [1000, 720], maximized)
    said = run(state, "as it is, given " + given, told="stderr")
    # A program the app opens once its window stands is not told the driver's word either.
    assert said[-6:] == [*most, "0", "0", "0", "None"]


def test_a_run_in_which_nobody_touches_the_window_writes_nothing(state):
    run(state, "as it is")
    assert not file(state).exists()


@pytest.mark.parametrize("how", ["maximized, on a whole screen", "maximized in full screen"])
def test_a_window_that_fills_the_screen_leaves_no_state_of_its_own(state, how):
    run(state, how)
    assert not file(state).exists()


def test_the_app_opens_in_the_size_it_was_left_with_and_the_example_does_not(state):
    leave(state, [1300, 800], True)
    kept = {"XDG_STATE_HOME": str(state)}
    nowhere = str(short_directory() / "control")
    with started(["tests/app_live.py", nowhere, str(os.getpid()), "kept"], kept) as window:
        assert (window.width, window.height) == (1300, 800)
        assert maximized(window)
    with started(["-m", "oscmix_desk_app", "--demo"], kept) as window:
        assert (window.width, window.height) == (1700, 1000)
        assert not maximized(window)

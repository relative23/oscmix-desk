"""The question what the playback channels shall do, in the running window
before a scripted interface nobody has noted a send of.
"""

import json
import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, leave, reads
from test_app_menus import choose

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

WINDOW = "Playback channels"
KEYS = ("Leave as it is", "Playback 1:1", "All off")


@pytest.fixture
def desk():
    backend = Desk(short_directory() / "control")
    yield backend
    backend.close()


def asked(window):
    wait_for(lambda: window.has(WINDOW), timeout=SAYS)
    return window.named(WINDOW)


def test_a_new_interface_is_asked_about_and_1_to_1_goes_out_whole(desk):
    config = short_directory()
    with live(desk.path, os.getpid(), environment={"XDG_CONFIG_HOME": str(config)},
              met=False) as window:
        assert asked(window).description == "in front"
        assert [window.named(key).enabled for key in KEYS] == [True, True, True]
        assert window.named("Playback 1/2 send").value == "\u2212\u221e"
        assert desk.written() == []
        window.click(window.named("Playback 1:1"))
        assert window.has(WINDOW) is False
        assert window.named("Playback 1/2 send").value == "0.0"
        assert window.named("Undo").enabled is False
        wait_for(lambda: len(desk.written()) == 100, timeout=SAYS)
        assert {path: args for path, _tags, args in desk.written()} == {
            "/mix/%d/playback/%d" % (output, playback): (0.0 if output == playback else -65.0, 0)
            for output in range(1, 21, 2) for playback in range(1, 21, 2)}
        assert leave(window) == 0
    kept = json.loads((config / "oscmix-desk" / "app" / "preferences.json").read_text())
    assert kept["interfaces"]["Fireface UCX II (00000000)"]["desk"] == {"playback": "straight"}


def test_the_question_can_be_closed_and_opened_from_the_menu_on_a_small_window(desk):
    with live(desk.path, os.getpid(), 960, 768, met=False) as window:
        shown = asked(window)
        # The whole of it stands between the toolbar and the status bar.
        assert shown.y > 60
        assert shown.bottom < 744
        window.click(window.named("Close Playback channels"))
        assert window.has(WINDOW) is False
        choose(window, "Device", "Playback channels\u2026")
        assert window.has(WINDOW)
        window.click(window.named("Leave as it is"))
        assert window.has(WINDOW) is False
        assert reads(window, "Status message", "The playback channels stay as they are")
        assert desk.written() == []
        # The key that had the keyboard is gone with its window: the app's own keys work.
        window.key("x")
        wait_for(lambda: not window.of_kind("Strip"), timeout=SAYS)


def test_on_the_example_desk_all_off_silences_the_playback_row_and_undo_brings_it_back():
    with running() as window:
        before = window.named("DAW \u00b7 main-out send").value
        choose(window, "Device", "Playback channels\u2026")
        window.click(window.named("All off"))
        assert window.named("DAW \u00b7 main-out send").value == "\u2212\u221e"
        assert before != "\u2212\u221e"
        window.click(window.named("Undo"))
        assert window.named("DAW \u00b7 main-out send").value == before

"""What the app says in its status bar: the last thing it did where the
window does not show it by itself, and why it did nothing. No window is
involved.
"""

import pytest

from oscmix_desk_app import demo, panels
from oscmix_desk_app.board import Board
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.mixer import Mixer


@pytest.fixture
def app():
    return Commands(demo.demo_board())


def said(app):
    return app.board.message


def test_the_status_bar_starts_ready_and_tells_the_example_desk(app):
    assert panels.status_view(app.board) == {
        "interface": "No interface connected", "presence": "absent", "startable": False,
        "message": "Ready", "said": 0, "notice": "Example data", "update": ""}
    # A desk that is no example wears no notice, unless it is the one
    # assumed until an interface has been read.
    plain = Board(Mixer([]))
    assert panels.status_view(plain)["notice"] == ""
    plain.unread = True
    assert panels.status_view(plain)["notice"] == "Not read yet"


def test_the_bar_says_ready_only_where_the_app_is():
    plain = Board(Mixer([]))
    # No interface, or one that is still read or set by the desk: not ready.
    assert panels.status_view(plain)["message"] == ""
    plain.presence = "waiting"
    assert panels.status_view(plain)["message"] == ""
    plain.presence = "ready"
    assert panels.status_view(plain)["message"] == "Ready"
    # What the app said last stands in its place, whatever the state.
    plain.say("Reading the interface again")
    plain.presence = "absent"
    assert panels.status_view(plain)["message"] == "Reading the interface again"


def test_a_message_counts_so_that_the_same_words_are_news_again(app):
    app.run("undo")
    app.run("undo")
    assert panels.status_view(app.board)["message"] == "Nothing to undo"
    assert panels.status_view(app.board)["said"] == 2


def test_undo_and_redo_say_what_they_did_or_that_there_was_nothing(app):
    board = app.board
    app.run("redo")
    assert said(app) == "Nothing to redo"
    board.step_fader("input", 2, 1)
    assert said(app) == "Nothing to redo"
    app.run("undo")
    assert said(app) == "Undid: Guitar DI send"
    app.run("redo")
    assert said(app) == "Redid: Guitar DI send"
    app.run("undo")
    app.run("undo")
    assert said(app) == "Nothing to undo"


def test_a_command_for_the_selected_channel_says_when_none_is_selected(app):
    for command in ("copy", "paste", "reset-channel", "rename", "hide-selected", "mute",
                    "solo", "show-in-matrix"):
        before = app.board.said
        app.run(command)
        assert said(app) == "Select a channel first", command
        assert app.board.said == before + 1, command
    app.run("fader", 1)
    assert said(app) == "Select a channel first"
    app.run("panel", 1)
    assert said(app) == "Select a channel first"
    app.run("group", 0)
    assert said(app) == "Select a channel first"
    assert app.board.said == 11


def test_copying_pasting_and_resetting_say_what_they_did(app):
    board = app.board
    board.choose("input", 1)
    app.run("paste")
    assert said(app) == "No settings were copied yet"
    board.choose("input", 0)
    app.run("copy")
    assert said(app) == "Copied the settings of Vocal Mic"
    board.choose("input", 1)
    app.run("paste")
    assert said(app) == "Pasted the copied settings onto Mic 2"
    app.run("reset-channel")
    assert said(app) == "Mic 2: equalizer, low cut and dynamics are off"


def test_a_playback_channel_says_why_it_takes_no_settings(app):
    app.board.choose("playback", 0)
    for command in ("copy", "paste", "reset-channel"):
        app.board.say("")
        app.run(command)
        assert said(app) == ("DAW \u00b7 main-out is a playback channel: "
                             "it has no equalizer or dynamics"), command
    assert app.board.clipboard is None


def test_hiding_a_channel_says_how_it_comes_back(app):
    board = app.board
    board.choose("input", 2)
    app.run("hide-selected")
    assert said(app) == "Guitar DI is hidden; Mixer \u203a Show all channels brings it back"
    app.run("show-all")
    assert said(app) == "Every channel is shown"


def test_snapshots_say_what_was_recalled_stored_or_empty(app):
    app.run("snapshot", 1)
    assert said(app) == "Recalled snapshot Mixing"
    # A name that says "Snapshot" itself is not called a snapshot twice.
    app.run("snapshot", 4)
    assert said(app) == "Snapshot 5 is empty"
    app.run("store-snapshot")
    assert said(app) == "Press the snapshot that is to take the mix"
    app.run("store-snapshot")
    assert said(app) == "Nothing was stored"
    app.run("store-snapshot")
    app.run("snapshot", 4)
    assert said(app) == "Stored the mix in Snapshot 5"
    app.run("snapshot", 4)
    assert said(app) == "Recalled Snapshot 5"
    app.run("store-snapshot")
    app.run("snapshot", 2)
    assert said(app) == "Stored the mix in snapshot Podcast"


def test_layouts_say_how_many_channels_they_hide(app):
    board = app.board
    app.run("layout", 1)
    assert said(app) == "Layout Tracking: 6 channels hidden"
    app.run("layout", 3)
    assert said(app) == "Layout 4: every channel shown"
    board.choose("input", 0)
    app.run("hide-selected")
    board.store_layout()
    assert said(app) == "Layout 4 now has 1 channel hidden"
    app.run("layout", 0)
    assert said(app) == "Layout All channels: every channel shown"


def test_solo_groups_and_phantom_power_say_what_happened(app):
    board = app.board
    board.press("input", 0, "solo")
    app.run("clear-solo")
    assert said(app) == "Solo cleared"
    board.edit_groups()
    assert said(app) == "Choose a group, then click the strips that belong to it"
    board.edit_groups()
    assert said(app) == "The groups keep their members"
    board.ask_phantom("input", 1)
    board.answer_phantom(False)
    assert said(app) == "The groups keep their members"
    board.ask_phantom("input", 1)
    board.answer_phantom(True)
    assert said(app) == "48V on for Mic 2"
    board.ask_phantom("input", 1)
    board.answer_phantom(True)
    assert said(app) == "48V off for Mic 2"


def test_a_control_that_shows_its_own_change_says_nothing(app):
    board = app.board
    board.choose("input", 2)
    board.step_fader("input", 2, 1)
    board.press("input", 2, "mute")
    board.toggle_panel("input", 2, "eq")
    app.run("view", 1)
    app.run("window", 0)
    assert (said(app), board.said) == ("", 0)

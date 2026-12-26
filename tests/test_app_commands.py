"""The commands of the app: what a menu or a key can ask for, the menus
as they stand, the keys, and what is asked of the selected channel. No
window is involved.
"""

import pytest

from oscmix_desk_app import channelviews, commands, demo
from oscmix_desk_app.boardparts import WINDOWS
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.processing import Eq
from oscmix_desk_app.values import SILENT

UP, DOWN, LEFT, RIGHT = "\uf700", "\uf701", "\uf702", "\uf703"
F2, F5, F11, ESCAPE = "\uf705", "\uf708", "\uf70e", "\u001b"
CONTROL, SHIFT = "\u0011", "\u0010"


@pytest.fixture
def app():
    return Commands(demo.demo_board())


def menu(app, title):
    return next(found for found in app.menus() if found["title"] == title)


def line(app, title, name):
    """A line of a menu by its name: its word, or the longer name of a
    line whose word another line of the menu wears too."""
    return next(item for item in menu(app, title)["items"] if item["name"] == name)


def labels(app, title):
    return [item["label"] if item["kind"] == "item" else item["kind"]
            for item in menu(app, title)["items"]]


@pytest.mark.parametrize(("text", "control", "shift", "named"), [
    ("z", True, False, "Ctrl+Z"), ("z", True, True, "Ctrl+Shift+Z"),
    ("Z", True, True, "Ctrl+Shift+Z"),
    ("x", False, False, "X"), ("X", False, True, "X"), (",", True, False, "Ctrl+,"),
    ("3", True, False, "Ctrl+3"), (F2, False, False, "F2"), (F11, False, True, "F11"),
    (F5, False, False, "F5"),
    (ESCAPE, False, False, "Esc"), (UP, False, False, "Up"), (LEFT, False, False, "Left"),
    (CONTROL, True, False, ""), (SHIFT, False, True, ""), ("", False, False, ""),
    ("\uf70f", False, False, ""),
])
def test_a_key_event_has_the_name_the_tables_use(text, control, shift, named):
    assert commands.chord(text, control, shift) == named


def test_every_key_of_the_app_is_listed_once_in_the_window_of_keys(app):
    listed = [key for keys, _ in commands.KEY_LINES for key in keys]
    assert sorted(listed) == sorted(commands.SHORTCUTS)
    # And every key leads to a command the app has.
    for command, argument in commands.SHORTCUTS.values():
        app.run(command, argument) if command != "quit" else None
    lines = commands.key_lines()
    assert lines[1] == {"keys": "Ctrl+Shift+Z / Ctrl+Y", "text": "Redo"}
    assert lines[3] == {"keys": "Ctrl+1 \u2026 Ctrl+8", "text": "Recall snapshot 1 to 8"}
    assert len(lines) == 17
    gestures = commands.mouse_lines()
    assert gestures[1] == {"keys": "Double-click a fader", "text": "0 dB"}
    assert gestures[2] == {"keys": "Click the level below a fader",
                           "text": "Type a level; so does Return or a digit on the fader"}
    assert gestures[6] == {"keys": "Return or a digit on a knob", "text": "Type its value"}
    # A wheel turned up and down leaves a row where it stands.
    assert gestures[10] == {"keys": "Sideways wheel, Shift and wheel",
                            "text": "Move a row that is wider than the window"}
    assert gestures[12] == {"keys": "Right-click a strip", "text": "The channel's menu"}
    assert len(gestures) == 13


def test_the_menu_bar_has_eight_menus_with_their_lines(app):
    assert [found["title"] for found in app.menus()] == [
        "File", "Edit", "View", "Desk", "Mixer", "Device", "Window", "Help"]
    assert labels(app, "File") == ["Close window", "separator", "Quit"]
    assert labels(app, "Edit") == [
        "Undo", "Redo", "separator", "Copy channel settings", "Paste channel settings",
        "Reset channel", "Rename channel\u2026", "separator", "Preferences\u2026"]
    assert labels(app, "View") == [
        "Mixer", "Matrix", "separator", "Three rows", "Two rows (hide playback)", "separator",
        "heading", "Peak and RMS", "Peak only", "separator", "Record view", "separator",
        "Full screen"]
    assert labels(app, "Desk") == [
        "Desk against the interface\u2026", "Compare two desks\u2026",
        "Check the desk's files\u2026", "Add to the desk\u2026", "Desk settings\u2026",
        "Edit the desk's files\u2026",
        "separator", "Save the interface as a profile\u2026",
        "Show the interface as a config\u2026",
        "separator", "heading", "All", "Differs", "AutoSet", "Not reported", "Pinned"]
    assert labels(app, "Mixer")[:4] == ["Clear solo", "separator", "heading", "Tracking"]
    assert labels(app, "Mixer")[-3:] == ["separator", "Effects\u2026", "Room EQ\u2026"]
    assert len(labels(app, "Mixer")) == 25
    assert labels(app, "Device") == ["Control room settings\u2026", "Playback channels\u2026",
                                     "Recorder files\u2026", "separator",
                                     "Read the interface again", "Start oscmix.service"]
    assert labels(app, "Window") == ["No open windows", "separator", "Close all windows"]
    assert labels(app, "Help") == [
        "Keyboard and mouse", "separator", "Check for updates\u2026", "About oscmix-desk"]


def test_a_line_shows_its_key_and_waits_while_it_cannot_be_done(app):
    assert line(app, "Edit", "Undo") == {
        "kind": "item", "label": "Undo", "name": "Undo", "key": "Ctrl+Z", "checked": False,
        "enabled": False, "command": "undo", "argument": 0, "top": 5, "next": 8, "previous": 8}
    assert line(app, "Edit", "Redo")["key"] == "Ctrl+Shift+Z"
    assert line(app, "Edit", "Preferences\u2026")["key"] == "Ctrl+,"
    assert (line(app, "View", "Mixer")["key"], line(app, "View", "Matrix")["key"]) == ("X", "X")
    assert line(app, "Mixer", "Snapshot Mixing")["key"] == "Ctrl+2"
    # A snapshot and a layout may wear the same word: their names differ.
    assert (line(app, "Mixer", "Snapshot Tracking")["label"],
            line(app, "Mixer", "Layout Tracking")["label"]) == ("Tracking", "Tracking")
    assert line(app, "File", "Quit")["key"] == "Ctrl+Q"
    # Nothing is selected, nothing was done, no window is open.
    waiting = [item["label"] for found in app.menus() for item in found["items"]
               if item["kind"] == "item" and not item["enabled"]]
    assert waiting == [
        "Close window", "Undo", "Redo", "Copy channel settings", "Paste channel settings",
        "Reset channel", "Rename channel\u2026", "Clear solo", "Snapshot 4", "Snapshot 5",
        "Snapshot 6", "Snapshot 7", "Snapshot 8", "Show all channels",
        "Hide the selected channel", "Read the interface again", "Start oscmix.service",
        "No open windows", "Close all windows"]


def test_a_menu_tells_where_its_lines_stand_and_where_the_arrow_keys_go(app):
    view = menu(app, "View")
    assert [item["top"] for item in view["items"]] == [5, 31, 57, 66, 92, 118, 127, 149, 175, 201,
                                                       210, 236, 245]
    assert view["height"] == 276
    assert (view["first"], view["last"]) == (0, 12)
    # From the last line of a group the keys go on past the separator
    # and the heading, and round from the last line to the first.
    assert [item["next"] for item in view["items"]] == [1, 3, 3, 4, 7, 7, 7, 8, 10, 10, 12, 12, 0]
    assert [item["previous"] for item in view["items"]] == [12, 0, 1, 1, 3, 4, 4, 4, 7, 8, 8, 10,
                                                            10]
    file = menu(app, "File")
    assert (file["first"], file["last"]) == (2, 2)
    assert [item["next"] for item in file["items"]] == [2, 2, 2]


def test_undo_and_redo_say_what_they_would_do(app):
    app.board.step_fader("output", 1, 1)
    undo = line(app, "Edit", "Undo Out 3/4 volume")
    assert (undo["enabled"], undo["command"]) == (True, "undo")
    app.run("undo")
    assert app.board.mixer.channel("output", 1).level == -10.0
    assert line(app, "Edit", "Redo Out 3/4 volume")["enabled"] is True
    assert line(app, "Edit", "Undo")["enabled"] is False
    assert app.press("y", True, False) is True
    assert app.board.mixer.channel("output", 1).level == -9.5
    assert app.press("z", True, False) is True
    assert app.board.mixer.channel("output", 1).level == -10.0
    assert app.press("z", True, True) is True
    assert app.board.mixer.channel("output", 1).level == -9.5


def test_a_key_the_app_does_not_know_is_left_alone(app):
    assert app.press("q", False, False) is False
    assert app.press("z", False, False) is False
    assert app.press(CONTROL, True, False) is False
    assert app.press("9", True, False) is False
    with pytest.raises(ValueError, match="no such command: dance"):
        app.run("dance")


def test_the_view_menu_and_its_key_switch_between_mixer_and_matrix(app):
    assert app.press("x", False, False) is True
    assert app.board.view == "matrix"
    assert (line(app, "View", "Matrix")["checked"], line(app, "View", "Mixer")["checked"]) == (
        True, False)
    app.run("view", 0)
    assert app.board.view == "mixer"
    app.run("view", 1)
    app.run("toggle-view")
    assert app.board.view == "mixer"


def test_the_view_menu_sets_the_rows_the_meters_and_the_full_screen(app):
    app.run("rows", 2)
    app.run("rows", 2)
    assert app.board.two_rows is True
    assert line(app, "View", "Two rows (hide playback)")["checked"] is True
    assert line(app, "View", "Three rows")["checked"] is False
    app.run("rows", 3)
    assert app.board.two_rows is False
    app.run("meters", 0)
    app.run("meters", 0)
    assert app.board.show_rms is False
    assert (line(app, "View", "Peak only")["checked"],
            line(app, "View", "Peak and RMS")["checked"]) == (True, False)
    app.run("meters", 1)
    assert app.board.show_rms is True
    assert (app.board.record_view, line(app, "View", "Record view")["checked"]) == (False, False)
    app.run("record-view")
    assert (app.board.record_view, line(app, "View", "Record view")["checked"]) == (True, True)
    app.run("record-view")
    assert app.board.record_view is False
    assert app.full_screen is False
    assert app.press(F11, False, False) is True
    assert (app.full_screen, line(app, "View", "Full screen")["checked"]) == (True, True)
    app.run("full-screen")
    assert app.full_screen is False


def test_the_keys_of_the_selected_strip_work_in_the_mixer_only(app):
    board = app.board
    # Nothing is selected: the keys are the app's, and do nothing.
    assert app.press("m", False, False) is True
    assert app.press(UP, False, False) is True
    assert board.history.undo_label == ""
    board.choose("input", 2)
    assert app.press("m", False, False) is True
    assert app.press("s", False, True) is True
    guitar = board.mixer.channel("input", 2)
    assert (guitar.mute, guitar.solo) == (True, True)
    assert app.press(UP, False, False) is True
    assert app.press(UP, False, False) is True
    assert app.press(DOWN, False, False) is True
    assert guitar.level == -8.5
    assert board.history.undo_label == "Guitar DI send"
    assert app.press(RIGHT, False, False) is True
    assert board.mixer.selected == ("input", 3)
    assert app.press(LEFT, False, False) is True
    assert app.press(LEFT, False, False) is True
    assert board.mixer.selected == ("input", 1)
    board.show("matrix")
    for text in ("m", "s", UP, DOWN, LEFT, RIGHT):
        assert app.press(text, False, False) is False
    assert board.mixer.selected == ("input", 1)


def test_the_arrow_keys_skip_hidden_channels_and_stop_at_the_ends(app):
    board = app.board
    board.press_layout(1)                     # Tracking hides inputs 1, 3, 7, 9, 10, 11
    board.choose("input", 0)
    app.press(RIGHT, False, False)
    assert board.mixer.selected == ("input", 2)
    app.press(LEFT, False, False)
    app.press(LEFT, False, False)
    assert board.mixer.selected == ("input", 0)
    board.choose("input", 8)
    app.press(RIGHT, False, False)
    app.press(RIGHT, False, False)
    assert board.mixer.selected == ("input", 8)


def test_the_settings_of_a_channel_are_copied_pasted_and_switched_off(app):
    board = app.board
    board.choose("input", 0)
    assert line(app, "Edit", "Copy channel settings")["enabled"] is True
    assert line(app, "Edit", "Paste channel settings")["enabled"] is False
    assert app.press("c", True, False) is True
    board.choose("input", 1)
    assert line(app, "Edit", "Paste channel settings")["enabled"] is True
    assert app.press("v", True, False) is True
    vocal, second = board.mixer.channel("input", 0), board.mixer.channel("input", 1)
    assert (second.eq, second.lowcut, second.dynamics, second.autolevel) == (
        vocal.eq, vocal.lowcut, vocal.dynamics, vocal.autolevel)
    assert second.eq.on is True
    # What is no part of the settings stays the channel's own.
    assert (second.gain, second.settings.fx, second.name) == (0, SILENT, "Mic 2")
    assert board.history.undo_label == "Paste settings to Mic 2"
    app.run("reset-channel")
    assert (second.eq.on, second.lowcut.on, second.dynamics.on) == (False, False, False)
    assert second.eq.bands == vocal.eq.bands
    assert board.history.undo_label == "Reset Mic 2"
    app.run("undo")
    app.run("undo")
    assert second.eq == Eq()


def test_a_playback_channel_has_no_settings_to_copy_or_to_take(app):
    board = app.board
    board.choose("input", 0)
    app.run("copy")
    board.choose("playback", 0)
    for label in ("Copy channel settings", "Paste channel settings", "Reset channel"):
        assert line(app, "Edit", label)["enabled"] is False
    app.run("paste")
    app.run("reset-channel")
    app.run("copy")
    assert board.history.undo_label == ""
    # What was copied before is still there for the next channel.
    board.choose("output", 0)
    app.run("paste")
    assert board.mixer.channel("output", 0).eq == board.mixer.channel("input", 0).eq


def test_renaming_opens_the_settings_panel_and_asks_for_its_name_field(app):
    board = app.board
    assert line(app, "Edit", "Rename channel\u2026")["enabled"] is False
    app.press(F2, False, False)
    assert board.naming is None
    board.choose("input", 2)
    assert app.press(F2, False, False) is True
    assert board.naming == ("input", 2)
    assert board.open[("input", 2)] == {"settings"}
    views = channelviews.settings_views(board, "input")
    assert [view["naming"] for view in views] == [True]
    board.naming_done()
    assert channelviews.settings_views(board, "input")[0]["naming"] is False
    assert board.history.undo_label == ""


def test_the_mixer_menu_recalls_and_stores_snapshots_as_the_slots_do(app):
    board = app.board
    assert line(app, "Mixer", "Snapshot Tracking")["checked"] is True
    assert line(app, "Mixer", "Snapshot Snapshot 5")["enabled"] is False
    assert app.press("2", True, False) is True
    assert board.mixer.channel("output", 0).level == -9.0
    assert line(app, "Mixer", "Snapshot Mixing")["checked"] is True
    # An empty slot recalls nothing; while storing, it takes the mix.
    app.press("5", True, False)
    assert board.snapshot_selected == 1
    app.run("store-snapshot")
    assert line(app, "Mixer", "Store into a slot\u2026")["checked"] is True
    assert line(app, "Mixer", "Snapshot Snapshot 5")["enabled"] is True
    app.run("snapshot", 4)
    assert (board.snapshot_selected, board.storing) == (4, False)


def test_the_mixer_menu_holds_the_layouts_and_hides_the_selected_channel(app):
    board = app.board
    app.run("layout", 2)
    assert board.layout_selected == 2
    assert line(app, "Mixer", "Layout Podcast")["checked"] is True
    assert line(app, "Mixer", "Snapshot Podcast")["checked"] is False
    assert line(app, "Mixer", "Show all channels")["enabled"] is True
    app.run("show-all")
    assert board.hidden == set()
    assert line(app, "Mixer", "Hide the selected channel")["enabled"] is False
    board.choose("playback", 4)
    app.run("hide-selected")
    assert board.hidden == {("playback", 4)}
    assert line(app, "Mixer", "Hide the selected channel")["enabled"] is False
    board.choose("input", 0)
    app.run("solo")
    assert line(app, "Mixer", "Clear solo")["enabled"] is True
    app.run("clear-solo")
    assert board.solo_count() == 0


def test_the_menus_open_windows_and_the_window_menu_lists_them(app):
    board = app.board
    app.run("window", WINDOWS.index("effects"))
    app.run("window", WINDOWS.index("device"))
    assert board.windows == ["effects", "device"]
    # A line of a menu opens a window or brings it to the front; it does not close it.
    app.run("window", WINDOWS.index("effects"))
    assert board.windows == ["device", "effects"]
    assert labels(app, "Window") == ["Effects: reverb and echo", "Device", "separator",
                                     "Close all windows"]
    assert (line(app, "Window", "Effects: reverb and echo")["checked"],
            line(app, "Window", "Device")["checked"]) == (True, False)
    assert app.press(",", True, False) is True
    assert board.windows[-1] == "preferences"
    app.run("window", WINDOWS.index("keys"))
    assert set(commands.WINDOW_TITLES) == set(WINDOWS)
    assert line(app, "File", "Close window")["enabled"] is True
    assert app.press("w", True, False) is True
    assert board.windows == ["device", "effects", "preferences"]
    app.run("close-windows")
    assert board.windows == []
    app.run("close-window")
    assert board.windows == []


def test_escape_leaves_what_is_being_done_before_it_closes_a_window(app):
    board = app.board
    board.toggle_window("effects")
    board.store_mode()
    board.edit_groups()
    assert app.press(ESCAPE, False, False) is True
    assert (board.groups.editing, board.storing, board.windows) == (None, True, ["effects"])
    app.press(ESCAPE, False, False)
    assert (board.storing, board.windows) == (False, ["effects"])
    app.press(ESCAPE, False, False)
    assert board.windows == []
    assert app.press(ESCAPE, False, False) is True


def test_quit_is_told_to_whoever_owns_the_window():
    left = []
    app = Commands(demo.demo_board(), leave=lambda: left.append(True))
    assert app.press("q", True, False) is True
    app.run("quit")
    assert left == [True, True]
    Commands(demo.demo_board()).run("quit")


def test_reading_the_interface_again_is_asked_of_whoever_stands_before_one():
    asked = []
    app = Commands(demo.demo_board(), read=lambda: asked.append(True))
    item = line(app, "Device", "Read the interface again")
    assert (item["enabled"], item["key"]) == (True, "F5")
    assert app.press(F5, False, False) is True
    app.run("read-again")
    assert asked == [True, True]
    # A board that stands before no interface has nothing to read.
    alone = Commands(demo.demo_board())
    assert line(alone, "Device", "Read the interface again")["enabled"] is False
    alone.run("read-again")


def test_the_service_is_started_from_the_device_menu_only_while_the_bar_offers_it():
    asked = []
    board = demo.demo_board()
    app = Commands(board, start=lambda: asked.append(True))
    assert line(app, "Device", "Start oscmix.service")["enabled"] is False
    board.startable = True
    assert line(app, "Device", "Start oscmix.service")["enabled"] is True
    app.run("start-service")
    assert asked == [True]
    # A board that stands before no interface has nothing to start.
    alone = Commands(board)
    assert line(alone, "Device", "Start oscmix.service")["enabled"] is False
    alone.run("start-service")
    assert asked == [True]

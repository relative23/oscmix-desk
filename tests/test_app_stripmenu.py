"""The menu of a strip: what a right press on a strip offers for its
channel, and what its lines do. No window is involved.
"""

import pytest

from oscmix_desk_app import demo
from oscmix_desk_app.commands import Commands


@pytest.fixture
def app():
    return Commands(demo.demo_board())


def ask(app, row, index):
    app.board.ask_menu(row, index)
    return app.strip_menu()


def line(menu, name):
    return next(item for item in menu["items"] if item["name"] == name)


def words(menu):
    return [item["label"] if item["kind"] in ("item", "choices", "swatches") else item["kind"]
            for item in menu["items"]]


def test_asking_a_strip_for_its_menu_selects_it_and_leaves_the_mix(app):
    board = app.board
    assert app.strip_menu() == {"title": "Channel", "items": [], "height": 10,
                                "first": -1, "last": -1}
    ask(app, "input", 2)
    assert board.mixer.selected == ("input", 2)
    # A click on an output makes the mix for it; asking for its menu does not.
    ask(app, "output", 3)
    assert board.mixer.selected == ("output", 3)
    assert board.mixer.submix == 0
    board.choose("output", 3)
    assert board.mixer.submix == 3


def test_the_menu_of_an_input_has_its_lines_in_their_places(app):
    menu = ask(app, "input", 2)
    assert menu["title"] == "Channel"
    assert words(menu) == [
        "Rename\u2026", "separator", "Settings", "EQ", "Dynamics", "separator", "Solo", "Mute",
        "separator", "Mute group", "Solo group", "Fader group", "Colour", "Hide channel",
        "separator", "Copy settings", "Paste settings", "Reset channel", "separator",
        "Show in matrix", "Monitor on Phones 7/8"]
    assert [item["top"] for item in menu["items"]] == [
        5, 31, 40, 66, 92, 118, 127, 153, 179, 188, 214, 240, 266, 292, 318, 327, 353, 379, 405,
        414, 440]
    assert menu["height"] == 471
    assert [(item["label"], item["key"]) for item in menu["items"] if item["key"]] == [
        ("Rename\u2026", "F2"), ("Solo", "S"), ("Mute", "M"), ("Copy settings", "Ctrl+C"),
        ("Paste settings", "Ctrl+V")]
    # Nothing was copied yet: pasting waits.
    assert [item["label"] for item in menu["items"]
            if item["kind"] == "item" and not item["enabled"]] == ["Paste settings"]


def test_a_line_of_group_keys_tells_which_groups_the_channel_is_in(app):
    menu = ask(app, "input", 2)
    assert line(menu, "Mute group") == {
        "kind": "choices", "label": "Mute group", "name": "Mute group", "key": "",
        "checked": False, "enabled": True, "command": "group", "argument": 0,
        "marks": [False, False, False, False], "top": 188, "next": 10, "previous": 7}
    assert (line(menu, "Solo group")["argument"], line(menu, "Fader group")["argument"]) == (4, 8)
    # The example puts the guitar into fader group 1.
    assert line(menu, "Fader group")["marks"] == [True, False, False, False]
    assert line(ask(app, "playback", 3), "Mute group")["marks"] == [True, False, False, False]


def test_the_arrow_keys_pass_through_the_group_lines_and_over_what_waits(app):
    menu = ask(app, "input", 2)
    chosen = [place for place, item in enumerate(menu["items"])
              if item["kind"] != "separator"]
    assert chosen == [0, 2, 3, 4, 6, 7, 9, 10, 11, 12, 13, 15, 16, 17, 19, 20]
    # Down from Copy settings passes over Paste settings, which waits.
    assert (line(menu, "Copy settings")["next"], line(menu, "Reset channel")["previous"]) == (
        17, 15)
    assert (menu["first"], menu["last"], line(menu, "Monitor on Phones 7/8")["next"]) == (0, 20, 0)
    # Once round by the arrow key down: every line that can be chosen,
    # the three group lines (9, 10, 11) and the colours (12) among them.
    walk, at = [], menu["first"]
    for _ in range(15):
        walk.append(at)
        at = menu["items"][at]["next"]
    assert walk == [0, 2, 3, 4, 6, 7, 9, 10, 11, 12, 13, 15, 17, 19, 20]
    assert at == 0


def test_a_playback_channel_has_its_settings_panel_only_and_nothing_to_copy(app):
    menu = ask(app, "playback", 0)
    assert words(menu) == [
        "Rename\u2026", "separator", "Settings", "separator", "Solo", "Mute", "separator",
        "Mute group", "Solo group", "Fader group", "Colour", "Hide channel", "separator",
        "Copy settings", "Paste settings", "Reset channel", "separator", "Show in matrix"]
    assert [item["label"] for item in menu["items"]
            if item["kind"] == "item" and not item["enabled"]] == [
        "Copy settings", "Paste settings", "Reset channel"]
    assert menu["height"] == 393


def test_the_panel_lines_open_and_close_the_panels_and_show_them_open(app):
    board = app.board
    menu = ask(app, "input", 2)
    assert [line(menu, name)["checked"] for name in ("Settings", "EQ", "Dynamics")] == [
        False, False, False]
    app.run("panel", 1)
    app.run("panel", 2)
    assert board.open["input", 2] == {"eq", "dynamics"}
    menu = app.strip_menu()
    assert [line(menu, name)["checked"] for name in ("Settings", "EQ", "Dynamics")] == [
        False, True, True]
    app.run("panel", 1)
    assert board.open["input", 2] == {"dynamics"}
    # The menu is the selected channel's: another strip's panels stay shut.
    assert board.open.get(("input", 1), set()) == set()


def test_solo_and_mute_show_their_state_and_switch_it(app):
    board = app.board
    menu = ask(app, "input", 2)
    assert (line(menu, "Solo")["checked"], line(menu, "Mute")["checked"]) == (False, False)
    app.run("mute")
    menu = app.strip_menu()
    assert (line(menu, "Solo")["checked"], line(menu, "Mute")["checked"]) == (False, True)
    assert board.mixer.channel("input", 2).mute is True
    assert board.history.undo_label == "Guitar DI mute"


def test_a_group_key_puts_the_channel_into_a_group_and_takes_it_out(app):
    board = app.board
    ask(app, "input", 1)
    app.run("group", 2)
    assert board.groups.members["mute"][2] == {("input", 1)}
    assert board.message == "Mic 2 joins mute group 3"
    app.run("group", 5)
    assert board.groups.members["solo"][1] == {("input", 1)}
    app.run("group", 11)
    assert board.groups.members["fader"][3] == {("input", 1)}
    assert board.groups.badges(("input", 1)) == "F4 M3 S2"
    menu = app.strip_menu()
    assert [line(menu, name)["marks"] for name in ("Mute group", "Solo group", "Fader group")] == [
        [False, False, True, False], [False, True, False, False], [False, False, False, True]]
    app.run("group", 2)
    assert board.groups.members["mute"][2] == set()
    assert board.message == "Mic 2 leaves mute group 3"
    # The groups of the example keep their other members.
    ask(app, "input", 2)
    app.run("group", 8)
    assert board.groups.members["fader"][0] == {("input", 0)}


def test_the_line_of_the_colours_marks_the_channel(app):
    menu = ask(app, "output", 1)
    assert line(menu, "Colour") == {
        "kind": "swatches", "label": "Colour", "name": "Colour", "key": "", "checked": False,
        "enabled": True, "command": "colour", "argument": 0,
        "marks": [True, False, False, False, False, False, False, False],
        "names": ["none", "grey", "red", "orange", "yellow", "green", "blue", "pink"],
        "top": 266, "next": 13, "previous": 11}
    app.run("colour", 6)
    assert app.board.colour(app.board.mixer.channel("output", 1)) == "blue"
    assert line(app.strip_menu(), "Colour")["marks"] == [
        False, False, False, False, False, False, True, False]
    assert app.board.history.undo_label == ""


def test_showing_a_channel_in_the_matrix_chooses_its_send_to_the_mix(app):
    board = app.board
    board.mix_for(3)
    ask(app, "playback", 3)
    app.run("show-in-matrix")
    assert board.view == "matrix"
    assert board.chosen_cell() == ("playback", 3, 3)
    board.show("mixer")
    # An output has a column, not a line: its first send is chosen.
    ask(app, "output", 1)
    app.run("show-in-matrix")
    assert (board.view, board.chosen_cell()) == ("matrix", ("input", 0, 1))


def test_the_lines_shared_with_the_edit_menu_do_the_same(app):
    board = app.board
    ask(app, "input", 0)
    app.run("copy")
    menu = ask(app, "input", 1)
    assert line(menu, "Paste settings")["enabled"] is True
    app.run("paste")
    assert board.mixer.channel("input", 1).eq == board.mixer.channel("input", 0).eq
    app.run("hide-selected")
    assert ("input", 1) in board.hidden
    app.run("rename")
    assert board.naming == ("input", 1)


def test_monitoring_is_undoable_and_keeps_other_sends_and_hardware_settings(app):
    board = app.board
    mixer = board.mixer
    mixer.set_send("input", 1, 3, -18.0, 25)
    before = mixer.state()
    assert line(ask(app, "input", 1), "Monitor on Phones 7/8")["checked"]
    app.run("monitor-input")
    assert mixer.submix == 3
    assert mixer.send("input", 1, 3) == (float("-inf"), 0)
    assert not line(app.strip_menu(), "Monitor on Phones 7/8")["checked"]
    app.run("undo")
    mixer.mix_for(0)  # Undo restores sends and leaves the selected output alone.
    assert mixer.state() == before


@pytest.mark.parametrize(("level", "expected"), [(-21.0, -21.0), (-3.0, -12.0)])
def test_monitoring_remembers_a_quieter_send_for_this_input(app, level, expected):
    mixer = app.board.mixer
    mixer.set_send("input", 1, 3, level, -10)
    ask(app, "input", 1)
    app.run("monitor-input")
    app.run("monitor-input")
    assert mixer.send("input", 1, 3) == (expected, 0)


def test_monitoring_requires_a_single_source_and_stereo_phones(app):
    board = app.board
    ask(app, "input", 4)
    before = board.mixer.state()
    app.run("monitor-input")
    assert "Separate" in board.message
    assert board.mixer.state() == before
    ask(app, "input", 0)
    board.mixer.channel("output", 3).width = 1
    app.run("monitor-input")
    assert "Link Phones" in board.message


def test_monitoring_waits_for_live_links_and_respects_solo_and_speaker_assignment(app):
    board = app.board
    ask(app, "input", 0)
    board.example = False
    board.presence = "waiting"
    app.run("monitor-input")
    assert "Wait" in board.message
    board.presence = "ready"
    board.press("input", 0, "solo")
    app.run("monitor-input")
    assert "solo" in board.message
    board.clear_solo()
    board.pick_main(3)
    app.run("monitor-input")
    assert "speakers" in board.message

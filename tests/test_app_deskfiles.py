"""The desk's files as text, as the board gives them to their window: the
list, the edits kept per file, the check, the save, the revert, and the
interface as a config. No window is involved; the window's part is in
tests/test_app_deskfilesui.py."""

import re
from types import SimpleNamespace

import pytest

from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import journal_path, record_written
from oscmix_desk_app import demo, deskeditor, deskops
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.deskeditor import EXPORT
from oscmix_desk_app.deskkeys import NoDesks
from oscmix_desk_app.deskops import Done, ServiceDesks

MAIN = "[device]\nname = Fireface UCX II\nusb-id = 2a39:3fd9\n\n[output:3]\nvolume = -10.0\n"
NO_FILE = "There is no routing.conf yet: Create routing.conf in the window Desk files makes one"
LATE = "[output:3]\nvolume = -30.0\n"


def _board():
    board = demo.demo_board()
    board.open_files()
    return board


@pytest.fixture
def disk(tmp_path):
    """A desk on disk, and a board before it."""
    main = tmp_path / "routing.conf"
    main.write_text(MAIN)
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "late.conf").write_text(LATE)
    board = demo.demo_board()
    board.example, board.unread = False, False
    board.presence = "ready"
    board.desks = ServiceDesks(lambda: main)
    board.open_files()
    return board, main


def _state(board):
    view = board.files_view()
    return view["state"], view["tone"]


def test_the_window_lists_the_files_and_shows_the_desk_in_effect():
    board = _board()
    assert board.windows[-1] == "deskfiles"
    assert [(line["name"], line["says"], line["chosen"], line["export"])
            for line in board.file_lines()] == [
        ("routing.conf", "in effect", True, False), ("profiles/late.conf", "", False, False),
        ("Interface as config", "", False, True)]
    view = board.files_view()
    assert (view["title"], view["where"], view["editable"], view["edited"], view["revert"]) == (
        "routing.conf", "Example desk (not a file)", True, False, "")
    assert view["text"].startswith("[device]\nname = Fireface UCX II\n")
    assert _state(board) == ("", "")


def test_each_file_keeps_its_edit_while_another_is_shown():
    board = _board()
    first = board.files_view()["text"]
    board.edit_file(first + "# mine\n")
    assert _state(board) == ("Edited, not saved", "wait")
    turn = board.files_view()["turn"]
    board.choose_file_line(1)
    view = board.files_view()
    assert (view["title"], view["edited"]) == ("profiles/late.conf", False)
    assert view["turn"] > turn, "the editor takes the other text"
    assert [line["says"] for line in board.file_lines()] == ["in effect, edited", "", ""]
    turn = view["turn"]
    board.choose_file_line(0)
    view = board.files_view()
    assert (view["text"], view["turn"]) == (first + "# mine\n", turn + 1)
    # A press on the line that is shown leaves the editor alone.
    board.choose_file_line(0)
    assert board.files_view()["turn"] == turn + 1


def test_the_check_says_what_the_edit_would_do():
    board = _board()
    board.edit_file(board.files_view()["text"].replace("level = 0.0", "level = loud"))
    board.check_file()
    words = "Refused: [route:main-out] level: 'loud' is not a dB value"
    assert _state(board) == (words, "bad")
    assert board.message == words
    board.edit_file(board.files_view()["text"].replace("loud", "-1.0"))
    assert _state(board) == ("Edited, not saved", "wait"), "the old word is gone"
    board.ask_file("check")
    assert _state(board) == ("Checked: it loads, and so does the profile read onto it", "ok")


def test_a_check_of_a_profile_is_about_it_alone():
    board = _board()
    board.choose_file_line(1)
    board.ask_file("check")
    assert _state(board) == ("Checked: it loads", "ok")


def test_the_example_keeps_a_saved_edit_and_its_desk():
    board = _board()
    text = board.files_view()["text"].replace("volume = -10.0", "volume = -12.5")
    board.edit_file(text)
    board.ask_file("save")
    assert _state(board) == ("Example: routing.conf holds the edit now; no file was written", "ok")
    view = board.files_view()
    assert (view["edited"], view["text"]) == (False, text)
    assert board.desks.current().config.channels[0].value == 40.0
    main = [route for route in board.desks.current().config.routes if route.name == "main-out"]
    assert main[0].volume == -12.5


def test_nothing_is_saved_without_an_edit():
    board = _board()
    board.ask_file("save")
    assert board.message == "There is nothing to save: the text is as on disk"
    assert _state(board) == ("", "")


def test_a_save_puts_the_text_on_disk_and_says_who_uses_it(disk):
    board, main = disk
    assert board.files_view()["where"] == str(main)
    text = MAIN.replace("-10.0", "-12.0")
    board.edit_file(text)
    board.ask_file("save")
    assert main.read_text() == text
    assert _state(board) == (("Saved routing.conf: oscmix.service uses it once it reads its desk "
                              "again"), "ok")
    board.choose_file_line(1)
    board.edit_file(LATE.replace("-30.0", "-31.0"))
    board.ask_file("save")
    assert (main.parent / "profiles" / "late.conf").read_text() == "[output:3]\nvolume = -31.0\n"
    assert _state(board) == (("Saved profiles/late.conf: a switch to it, or a reload while it is "
                              "in effect, writes it"), "ok")


def test_the_desk_window_holds_a_saved_edit_against_the_interface_at_once(disk):
    board, _ = disk
    board.open_window("desk")
    board.desk_said = lambda: {"/output/3/volume": (-12.0,)}
    board.watch_desk(50.0)
    board.filter_desk(0)

    def line():
        return next(line for line in board.desk_lines() if line["path"] == "/output/3/volume")

    assert line()["desk"] == "-10.0"
    board.open_files()
    board.edit_file(MAIN.replace("-10.0", "-12.0"))
    board.ask_file("save")
    # No second passes: the window looks again at once.
    board.watch_desk(50.1)
    assert line()["desk"] == "-12.0"


def test_a_refused_save_keeps_the_edit_and_the_file(disk):
    board, main = disk
    board.edit_file(MAIN + "oops\n")
    board.ask_file("save")
    assert main.read_text() == MAIN
    assert _state(board) == (
        ("Nothing written: cannot read routing.conf: Source contains parsing errors: "
         "'routing.conf' [line 7]: 'oops\\n'"), "bad")
    assert board.files_view()["text"] == MAIN + "oops\n"


def test_a_file_not_edited_follows_the_disk_and_an_edited_one_does_not(disk):
    board, main = disk
    kept = board.kept["routing.conf"]
    board.watch_desk(10.0)
    assert board.kept["routing.conf"] is kept, "read once while it is the same file"
    main.write_text(MAIN + "# by another hand\n")
    assert board.watch_desk(10.5) is False, "looked at once a second"
    turn = board.files_view()["turn"]
    assert board.watch_desk(11.0) is True
    view = board.files_view()
    assert (view["text"], view["turn"]) == (MAIN + "# by another hand\n", turn + 1)
    board.edit_file(MAIN + "# mine\n")
    main.write_text(MAIN + "# a third\n")
    assert board.watch_desk(20.0) is True, "the window says so"
    assert board.watch_desk(22.0) is False
    assert board.files_view()["text"] == MAIN + "# mine\n"
    assert _state(board) == (("Edited, and the file changed on disk since it was opened: a save "
                              "is refused"), "bad")
    board.ask_file("save")
    assert _state(board) == ("routing.conf changed while it was edited; nothing written", "bad")
    assert main.read_text() == MAIN + "# a third\n"


def test_revert_takes_the_file_and_gives_the_edit_back_once(disk):
    board, main = disk
    board.edit_file(MAIN + "# mine\n")
    main.write_text(MAIN + "# a third\n")
    turn = board.files_view()["turn"]
    board.ask_file("revert")
    view = board.files_view()
    assert (view["text"], view["edited"], view["revert"], view["turn"]) == (
        MAIN + "# a third\n", False, "Restore edit", turn + 1)
    board.ask_file("revert")
    view = board.files_view()
    assert (view["text"], view["edited"], view["revert"], view["turn"]) == (
        MAIN + "# mine\n", True, "Revert", turn + 2)
    # Taken back once: undone by hand, nothing is left to restore.
    board.edit_file(MAIN + "# a third\n")
    assert board.files_view()["revert"] == ""
    board.edit_file(MAIN + "# mine\n")
    board.ask_file("revert")
    board.ask_file("save")
    assert board.message == "There is nothing to save: the text is as on disk"


def test_a_revert_without_an_edit_or_one_put_away_does_nothing():
    board = _board()
    turn = board.files_view()["turn"]
    board.ask_file("revert")
    assert board.files_view()["turn"] == turn


def test_an_edit_put_away_outlives_a_file_that_cannot_be_read_for_a_while(disk):
    board, main = disk
    board.edit_file(MAIN + "# mine\n")
    main.write_bytes(b"\xff")
    board.ask_file("revert")
    assert (board.files_view()["editable"], board.files_view()["text"]) == (False, "")
    main.write_text(MAIN + "# a third\n")
    board.watch_desk(100.0)
    assert board.files_view()["text"] == MAIN + "# a third\n"
    board.ask_file("revert")
    assert board.files_view()["text"] == MAIN + "# mine\n"


def test_a_profile_that_is_gone_stays_listed_while_it_holds_an_edit(disk):
    board, main = disk
    board.choose_file_line(1)
    board.edit_file(LATE + "# mine\n")
    (main.parent / "profiles" / "late.conf").unlink()
    board.watch_desk(100.0)
    board.choose_file_line(0)
    assert [(line["name"], line["says"]) for line in board.file_lines()] == [
        ("routing.conf", "in effect"), ("profiles/late.conf", "edited"),
        ("Interface as config", "")]
    board.choose_file_line(1)
    assert board.files_view()["text"] == LATE + "# mine\n"
    board.ask_file("save")
    assert _state(board)[1] == "bad"
    assert not (main.parent / "profiles" / "late.conf").exists()
    board.ask_file("revert")
    board.watch_desk(200.0)
    assert [line["name"] for line in board.file_lines()] == ["routing.conf", "Interface as config"]


def test_quit_is_held_up_once_for_an_edit_that_is_not_saved(disk):
    board, _ = disk
    left = []
    commands = Commands(board, leave=lambda: left.append(True))
    board.choose_file_line(1)
    board.edit_file(LATE + "# mine\n")
    board.choose_file_line(0)
    board.close_window("deskfiles")
    commands.run("quit")
    words = ("profiles/late.conf holds an edit that is not saved: Quit once more leaves "
             "without it")
    assert (left, board.message, board.windows) == ([], words, ["deskfiles"])
    assert board.files_view()["title"] == "profiles/late.conf"
    # Another edit is another question.
    board.edit_file(LATE + "# mine, and more\n")
    commands.run("quit")
    assert left == []
    commands.run("quit")
    assert left == [True]
    board.ask_file("save")
    commands.run("quit")
    assert left == [True, True]


def test_an_edit_of_the_example_holds_up_no_quit():
    board = _board()
    board.edit_file("# mine\n")
    assert board.may_leave() is True


def test_while_the_service_is_at_work_nothing_is_checked_or_saved(disk):
    board, main = disk
    board.edit_file(MAIN + "# mine\n")
    board.desk_job = SimpleNamespace(result=None)
    board.ask_file("save")
    board.ask_file("check")
    assert board.message == "The service is still at the last operation"
    assert main.read_text() == MAIN


def test_a_file_that_is_gone_or_unreadable_says_why(disk):
    board, main = disk
    (main.parent / "profiles" / "late.conf").write_bytes(b"\xff")
    board.choose_file_line(1)
    view = board.files_view()
    assert (view["text"], view["editable"], view["edited"]) == ("", False, False)
    assert view["state"].startswith("Cannot read profiles/late.conf: 'utf-8' codec")
    board.edit_file("typed")
    board.ask_file("check")
    assert board.files_view()["text"] == ""
    (main.parent / "profiles" / "late.conf").write_text(LATE)
    board.watch_desk(100.0)
    assert board.files_view()["text"] == LATE


def test_without_a_routing_conf_the_window_says_so():
    board = demo.demo_board()
    board.desks = ServiceDesks(lambda: None)
    board.open_files()
    assert [line["name"] for line in board.file_lines()] == ["Interface as config"]
    assert _state(board) == (NO_FILE, "bad")
    assert board.desks.check_text("routing.conf", "") == Done(deskops.NO_FILE, "bad")
    assert board.desks.save_text("routing.conf", None, "") == Done(deskops.NO_FILE, "bad")
    board.choose_file_line(0)
    assert _state(board) == (NO_FILE, "bad")


def test_a_desk_that_names_parts_and_desks_the_service_leaves_out_is_told(disk):
    board, main = disk
    main.write_text(MAIN + "\n[foo]\nx = 1\n")
    (main.parent / "profiles" / "old.conf").write_text("[output:3]\nvolume = loud\n")
    board.watch_desk(50.0)
    board.ask_file("check")
    words, tone = _state(board)
    assert tone == "wait"
    assert words.startswith("Checked: it loads, and so does the profile read onto it. The "
                            "service ignores a part of it, and --check refuses it: unknown "
                            "section [foo] -- ")
    assert words.endswith("1 other desk did not load before the edit either: profiles/old.conf: "
                          "[output:3] volume: 'loud' is not a number in dB")


def test_the_interface_as_a_config_is_the_dump_s_text_and_made_again_by_its_key(monkeypatch):
    board = _board()
    monkeypatch.setattr(deskeditor.time, "strftime", lambda form: "14:02:11")
    board.choose_file_line(2)
    view = board.files_view()
    assert (view["title"], view["export"], view["editable"]) == (
        "Interface as config", True, False)
    assert view["text"].startswith("# Generated by oscmix-session --dump-config.\n")
    assert "\n[route:in5-6-out1-2]\ninput = 5/6\noutput = 1/2\nlevel = -14.0\n" in view["text"]
    assert _state(board) == ("Made at 14:02:11; its head names what it leaves out",
                             "ok")
    turn = view["turn"]
    board.desk_said = lambda: {"/output/3/volume": (-22.0,)}
    board.ask_file("export")
    view = board.files_view()
    assert (view["turn"], "\n# volume = -22.0   # " in view["text"]) == (turn + 1, True)
    board.mixer.channel("input", 0).solo = True
    board.ask_file("export")
    assert _state(board) == (("Made at 14:02:11; its head names what it leaves out; "
                              "it holds the mix of the solo or the control room key that is on"),
                             "wait")


def test_the_config_holds_the_writes_where_asked(disk):
    board, main = disk
    key = lock_key("2a39:3fd9", "00000000")
    journal = journal_path(main, key)
    journal.parent.mkdir(parents=True, exist_ok=True)
    assert record_written(journal, {"/playback/1/stereo": ("i", (1,)),
                                    "/playback/2/stereo": ("i", (1,)),
                                    "/mix/1/playback/1": ("fi", (-20.0, 0))}, now=1000.0)
    board.desk_said = lambda: {"/output/1/stereo": (1,), "/output/2/stereo": (1,),
                               "/output/3/volume": (-20.0,)}
    board.desk_written = dict
    board.heard_from = "Fireface UCX II (00000000)"
    board.choose_file_line(2)
    assert "\n# volume = -20.0   # " in board.files_view()["text"]
    assert "playback = 1/2" not in board.files_view()["text"]
    board.desk_written = lambda: {"/mix/1/playback/1": ("fi", (-3.0, 0),
                                                        "2026-12-12T12:00:00.000000Z")}
    board.choose_written(True)
    text = board.files_view()["text"]
    assert "playback = 1/2\noutput = 1/2\nlevel = -3.0\n" in text
    assert "the desktop app's writes" in text
    assert board.files_view()["written"] is True
    assert _state(board)[0].endswith("what it leaves out; what was written stands at its end")


def test_the_config_says_where_no_write_is_known_to_add():
    board = _board()
    board.desk_written = dict
    board.choose_file_line(2)
    assert "known to add" not in _state(board)[0]
    board.choose_written(True)
    assert _state(board)[0].endswith(
        "leaves out; no playback write is known to add")


def test_the_check_counts_the_profiles_read_onto_the_main_desk(disk):
    board, main = disk
    (main.parent / "profiles" / "early.conf").write_text(LATE)
    board.ask_file("check")
    assert _state(board) == ("Checked: it loads, and so do the 2 profiles read onto it", "ok")


def test_before_a_read_there_is_no_config_of_the_interface():
    board = _board()
    board.example, board.unread = False, True
    board.choose_file_line(2)
    assert (board.files_view()["text"], _state(board)) == (
        "", ("The interface is written as a config once it was read", "bad"))


def test_a_press_on_a_file_of_the_check_opens_it():
    board = demo.demo_board()
    board.open_window("desk")
    board.page_desk(2)
    board.watch_desk(0.0)
    board.choose_line("profiles/late.conf")
    assert (board.windows[-1], board.files_view()["title"]) == ("deskfiles", "profiles/late.conf")
    board.page_desk(0)
    board.choose_line("/output/3/reflevel")
    assert board.desk_line == "/output/3/reflevel"


def test_the_menu_opens_the_files_or_the_interface_as_a_config():
    board = demo.demo_board()
    commands = Commands(board)
    commands.run("desk-files", 1)
    assert board.files_view()["title"] == "Interface as config"
    commands.run("desk-files", 0)
    assert board.files_view()["title"] == "Interface as config", "where it stood before"
    board.choose_file_line(1)
    commands.run("close-windows")
    commands.run("window", board_window())
    board.watch_desk(0.0)
    assert board.files_view()["title"] == "profiles/late.conf"


def board_window():
    from oscmix_desk_app.boardparts import WINDOWS
    return WINDOWS.index("deskfiles")


def test_a_window_opened_alone_shows_the_desk_in_effect():
    board = demo.demo_board()
    board.open_window("deskfiles")
    assert board.watch_desk(0.0) is True
    assert board.files_view()["title"] == "routing.conf"
    board.close_window("deskfiles")
    board.watch_desk(0.1)
    assert board.files_looked is None


def test_an_unknown_key_is_refused_and_no_desk_is_known_before_the_app_says():
    board = _board()
    with pytest.raises(ValueError, match="no such key of the desk's files: erase"):
        board.ask_file("erase")
    desks = NoDesks()
    assert desks.text("routing.conf") == (None, "No desk is known to this window")
    assert desks.check_text("", "") == desks.save_text("", None, "") == Done(
        "No desk is known to this window", "bad")
    assert desks.export(None, False) == ("", "No desk is known to this window")
    assert desks.stale(None) is False


def test_the_list_s_last_line_is_no_profile_s_name():
    from oscmix_desk.errors import ConfigError
    from oscmix_desk.paths import profile_path
    with pytest.raises(ConfigError, match=re.escape("is not a profile name")):
        profile_path(EXPORT)

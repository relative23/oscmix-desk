"""The board's part of the window "Desk settings": the form and the text of a
file are one draft, the pages of routing.conf show that file, 48V by a client
is asked first, and a reload's outcome stands where the save's words stood.
No window is involved; the window's part is in tests/test_app_settingsui.py."""

import pytest

from oscmix_desk.marker import remember_active_profile
from oscmix_desk_app import demo, deskops
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.deskops import Done, ServiceDesks

MAIN = ("# mine\n[device]\nname = Fireface UCX II   # the box\nusb-id = 2a39:3fd9\n\n"
        "[output:3]\nvolume = -10.0\n")
LATE = "[output:3]\nvolume = -30.0\n"
PAGES = {"desk": 0, "pins": 1, "mirrors": 2, "remote": 3, "service": 4}


@pytest.fixture
def board():
    board = demo.demo_board()
    board.open_settings()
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
    board.open_settings()
    return board, main


def line(board, label):
    return next(one for one in board.setting_lines() if one["label"] == label)


def pick(board, label, word):
    found = line(board, label)
    board.pick_setting(found["key"], found["choices"].index(word))


def state(board):
    view = board.settings_view()
    return view["state"], view["tone"]


def test_the_window_opens_on_the_desk_in_effect(board):
    assert board.windows[-1] == "desksettings"
    view = board.settings_view()
    assert (view["page"], view["title"], view["file"], view["file-at"], view["fixed"]) == (
        0, "Beside the mix", "routing.conf", 0, False)
    assert (view["editable"], view["edited"], view["revert"], view["answer"], view["free"]) == (
        True, False, "", "", True)
    assert state(board) == ("", "")
    assert board.settings_files() == ["routing.conf", "profiles/late.conf"]
    assert view["note"].startswith("A clock or hardware option set here is put back")
    board.open_window("effects")
    board.open_settings()
    assert board.windows.count("desksettings") == 1
    assert board.windows[-1] == "desksettings"


def test_a_setting_stands_in_the_text_at_once_and_the_other_way_round(disk):
    board, _main = disk
    board.open_files()
    turn = board.files_view()["turn"]
    pick(board, "Clock source", "Word Clock")
    view = board.files_view()
    assert view["text"] == MAIN + "\n[clock]\nsource = Word Clock\n"
    assert (view["edited"], view["turn"]) == (True, turn + 1), "the editor takes the new text"
    assert state(board) == ("Edited, not saved", "wait")
    board.edit_file(view["text"].replace("Word Clock", "Optical"))
    assert line(board, "Clock source")["text"] == "Optical"
    # The same choice again changes nothing, the editor's caret stays.
    turn = board.files_view()["turn"]
    pick(board, "Clock source", "Optical")
    assert board.files_view()["turn"] == turn


def test_a_setting_is_checked_saved_and_reverted_as_a_text_is(disk):
    board, main = disk
    pick(board, "Lock keys", "All")
    board.ask_file("check")
    assert state(board) == ("Checked: it loads, and so does the profile read onto it", "ok")
    board.ask_file("save")
    assert state(board) == (
        "Saved routing.conf: oscmix.service uses it once it reads its desk again", "ok")
    assert main.read_text() == MAIN + "\n[hardware]\nlockkeys = All\n"
    assert board.settings_view()["edited"] is False
    pick(board, "Lock keys", "Not set")
    assert board.settings_view()["revert"] == "Revert"
    board.ask_file("revert")
    assert line(board, "Lock keys")["text"] == "All"
    assert board.settings_view()["revert"] == "Restore edit"
    board.ask_file("revert")
    assert line(board, "Lock keys")["text"] == "Not set"


def test_a_setting_the_service_refuses_is_not_saved(disk):
    board, main = disk
    board.page_settings(PAGES["remote"])
    board.switch_setting("remote/enabled")
    pick(board, "Reachable from", "The network")
    board.ask_file("save")
    words, tone = state(board)
    assert words.startswith("Nothing written: [remote]: listen = 0.0.0.0 is open to other "
                            "machines; name the ones that may work the mixer in clients")
    assert tone == "bad"
    assert main.read_text() == MAIN
    board.type_setting("remote/clients", "192.168.1.20:9000")
    assert state(board) == ("Edited, not saved", "wait"), "what was said of the last text went"
    board.ask_file("save")
    assert main.read_text() == MAIN + (
        "\n[remote]\nenabled = on\nlisten = 0.0.0.0\nclients = 192.168.1.20:9000\n")


def test_a_profile_has_its_own_desk_and_the_model_of_routing_conf(disk):
    board, main = disk
    board.file_settings(1)
    view = board.settings_view()
    assert (view["file"], view["file-at"]) == ("profiles/late.conf", 1)
    assert len(board.setting_lines()) == 12, "the model's clock and hardware are offered"
    pick(board, "Base", "Silence everything else")
    board.page_settings(PAGES["mirrors"])
    assert board.settings_view()["file"] == "profiles/late.conf"
    pick(board, "Output 5/6", "Output 1/2")
    board.ask_file("save")
    assert (main.parent / "profiles" / "late.conf").read_text() == (
        LATE + "\n[desk]\nbase = clear-submixes\n\n[output:5]\nmirror = 1/2\n")
    assert main.read_text() == MAIN
    board.file_settings(2)
    assert board.settings_view()["file"] == "profiles/late.conf", "there is no third file"
    board.file_settings(0)
    assert board.settings_view()["file"] == "routing.conf"


def test_the_window_opens_on_the_profile_in_effect(disk):
    board, main = disk
    remember_active_profile("late", main)
    board.file_chosen = ""
    board.open_settings()
    assert board.settings_view()["file"] == "profiles/late.conf"


def test_the_pages_of_routing_conf_show_routing_conf(disk):
    board, _main = disk
    board.file_settings(1)
    board.page_settings(PAGES["service"])
    view = board.settings_view()
    assert (view["page"], view["file"], view["fixed"]) == (4, "routing.conf", True)
    assert line(board, "Interface")["text"] == "Fireface UCX II"
    # A profile chosen in the window of the texts has no such page.
    board.open_files("late")
    view = board.settings_view()
    assert (view["page"], view["title"], view["file"], view["fixed"]) == (
        0, "Beside the mix", "profiles/late.conf", False)
    board.open_files("routing.conf")
    assert board.settings_view()["page"] == 4


def test_a_model_without_registers_offers_the_base_alone(disk):
    board, main = disk
    board.page_settings(PAGES["service"])
    board.type_setting("device/name", "Another Box")
    board.page_settings(PAGES["desk"])
    assert [one["label"] for one in board.setting_lines()] == ["Base"]
    # A profile is for the model its routing.conf names, once that is saved.
    main.write_text(MAIN.replace("Fireface UCX II", "Another Box"))
    board.file_settings(1)
    assert [one["label"] for one in board.setting_lines()] == ["Base"]


def test_a_press_on_what_is_no_longer_there_sets_nothing(disk):
    board, _main = disk
    board.pick_setting("desk/base", len(line(board, "Base")["choices"]))
    board.type_setting("remote/clients", "192.168.1.20")
    board.switch_setting("remote/enabled")
    assert board.settings_view()["edited"] is False


def test_48v_by_a_client_is_asked_first(board):
    board.page_settings(PAGES["remote"])
    question = ("Let a client switch 48V? It acts at once and without a question. 48V can damage "
                "a ribbon microphone or a line source")
    board.switch_setting("remote/phantom")
    assert (state(board), board.settings_view()["answer"]) == ((question, ""), "Allow")
    assert line(board, "48V by a client")["on"] is False
    board.answer_setting(False)
    assert (line(board, "48V by a client")["on"], state(board)) == (False, ("", ""))
    # An answer to no question sets nothing.
    board.answer_setting(True)
    assert line(board, "48V by a client")["on"] is False
    board.switch_setting("remote/phantom")
    board.answer_setting(True)
    assert line(board, "48V by a client")["on"] is True
    assert board.settings_view()["answer"] == ""
    # Taking it back needs no question.
    board.switch_setting("remote/phantom")
    assert line(board, "48V by a client")["on"] is False


@pytest.mark.parametrize("leave", [
    lambda board: board.page_settings(PAGES["desk"]),
    lambda board: board.file_settings(0),
    lambda board: board.switch_setting("remote/meters")],
    ids=["another-page", "a-file", "another-switch"])
def test_the_question_about_48v_ends_with_what_it_was_about(board, leave):
    board.page_settings(PAGES["remote"])
    board.switch_setting("remote/phantom")
    leave(board)
    board.answer_setting(True)
    board.page_settings(PAGES["remote"])
    assert line(board, "48V by a client")["on"] is False


def test_a_reload_is_asked_here_and_its_outcome_said_here(disk, monkeypatch):
    board, _main = disk
    monkeypatch.setattr(deskops, "reload_service", lambda: "reloaded")
    pick(board, "Lock keys", "All")
    board.ask_file("save")
    board.ask_desk("reload")
    view = board.settings_view()
    assert (view["answer"], view["free"], view["state"]) == (
        "Reload", False, board.desk_question)
    assert "oscmix.service" in view["state"]
    board.answer_desk(True)
    assert board.settings_view()["state"] == "oscmix.service reads its desk again\u2026"
    board.desk_job.wait(5)
    board.watch_desk(0.0)
    assert state(board) == (board.desk_done.words, "ok")
    # The next change speaks of itself.
    pick(board, "Lock keys", "Off")
    assert state(board) == ("Edited, not saved", "wait")
    board.ask_file("revert")
    assert state(board) == ("", "")


def test_a_reload_that_is_not_wanted_leaves_the_words_of_the_save(disk):
    board, _main = disk
    pick(board, "Lock keys", "All")
    board.ask_file("save")
    board.ask_desk("reload")
    board.answer_desk(False)
    assert state(board)[0].startswith("Saved routing.conf")


def test_an_operation_of_the_desk_window_is_not_told_here(disk):
    board, _main = disk
    board.desk_done = Done("Switched", "ok")
    assert state(board) == ("", "")


def test_a_change_outside_the_app_is_taken_over_while_the_window_is_open(disk):
    board, main = disk
    board.watch_desk(0.0)
    main.write_text(MAIN + "[clock]\nsource = AES\n")
    board.watch_desk(5.0)
    assert line(board, "Clock source")["text"] == "AES"
    # An own edit is kept, and the state says that the file moved.
    pick(board, "Clock source", "SPDIF")
    main.write_text(MAIN + "[clock]\nsource = Internal\n")
    board.watch_desk(10.0)
    assert line(board, "Clock source")["text"] == "SPDIF"
    assert "changed on disk" in state(board)[0]


def test_without_a_desk_file_the_form_is_empty_and_says_why(tmp_path):
    board = demo.demo_board()
    board.desks = ServiceDesks(lambda: None)
    board.open_settings()
    view = board.settings_view()
    assert board.setting_lines() == []
    assert (view["editable"], view["tone"]) == (False, "bad")
    assert view["state"] == (
        "There is no routing.conf yet: Create routing.conf in the window Desk files makes one")
    board.pick_setting("desk/base", 1)
    board.switch_setting("remote/enabled")
    board.type_setting("remote/clients", "x")
    assert board.setting_lines() == []


def test_the_interface_as_a_config_has_no_settings(board):
    board.open_files("=interface")
    assert board.setting_lines() == []
    view = board.settings_view()
    assert (view["state"], view["tone"], view["file"], view["file-at"]) == (
        "Choose a file of the desk", "wait", "", -1)
    # Opened again, the window goes back to a file.
    board.open_settings()
    assert board.settings_view()["file"] == "routing.conf"


def test_an_unsaved_setting_holds_up_a_quit(disk):
    board, _main = disk
    pick(board, "Lock keys", "All")
    assert board.may_leave() is False


def test_the_desk_menu_opens_it():
    board = demo.demo_board()
    commands = Commands(board, leave=lambda: None)
    [menu] = [menu for menu in commands.menus() if menu["title"] == "Desk"]
    [item] = [item for item in menu["items"] if item.get("label") == "Desk settings\u2026"]
    commands.run(item["command"], item["argument"])
    assert board.windows == ["desksettings"]

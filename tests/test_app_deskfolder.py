"""The keys under the list of the desk's files, as the board answers them: a
profile renamed, a profile put away, a first routing.conf. No window is
involved; the window's part is in tests/test_app_deskfolderui.py."""

import pytest

from oscmix_desk.marker import active_profile, remember_active_profile
from oscmix_desk_app import demo, deskops
from oscmix_desk_app.deskkeys import NoDesks
from oscmix_desk_app.deskops import Done, ServiceDesks

MAIN = "[device]\nname = Fireface UCX II\nusb-id = 2a39:3fd9\n\n[output:3]\nvolume = -10.0\n"
LATE = "[output:3]\nvolume = -30.0\n"
RENAME = "A new name for profiles/late.conf. No file is replaced."
REMOVE = ("Remove profiles/late.conf? No list and no switch offers it any more. Its file stays "
          "beside the others, with .removed after its name.")
IDLE = {"asking": "", "question": "", "answer": "", "refused": False, "new-name": ""}


@pytest.fixture
def disk(tmp_path):
    """A desk on disk, and a board before it with the profile chosen."""
    main = tmp_path / "routing.conf"
    main.write_text(MAIN)
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles/late.conf").write_text(LATE)
    (tmp_path / "profiles/loud.conf").write_text("")
    board = _before(ServiceDesks(lambda: main))
    board.open_files("late")
    return board, main


def _before(desks):
    board = demo.demo_board()
    board.example, board.unread = False, False
    board.presence = "ready"
    board.desks = desks
    return board


def _asked(board):
    view = board.files_view()
    return {key: view[key] for key in IDLE}


def _names(board):
    return [line["name"] for line in board.file_lines()]


def _files(main):
    return sorted(entry.name for entry in (main.parent / "profiles").iterdir())


def test_a_profile_is_renamed_after_its_question(disk):
    board, main = disk
    board.ask_folder("rename")
    assert _asked(board) == {"asking": "rename", "question": RENAME, "answer": "Rename",
                             "refused": False, "new-name": "late"}
    assert _files(main) == ["late.conf", "loud.conf"]
    board.name_folder("night")
    board.answer_folder(True)
    assert _files(main) == ["loud.conf", "night.conf"]
    assert (main.parent / "profiles/night.conf").read_text() == LATE
    assert board.message == "Renamed the profile late to the profile night"
    assert _asked(board) == IDLE
    # The list and the text follow at once.
    assert _names(board) == ["routing.conf", "profiles/loud.conf", "profiles/night.conf",
                             "Interface as config"]
    view = board.files_view()
    assert (view["title"], view["text"], view["state"]) == ("profiles/night.conf", LATE, "")


def test_a_refused_name_keeps_the_question_with_its_reason(disk):
    board, main = disk
    board.ask_folder("rename")
    board.name_folder("loud")
    board.answer_folder(True)
    words = "Profile 'loud' already exists; choose another name"
    assert _asked(board) == {"asking": "rename", "question": words, "answer": "Rename",
                             "refused": True, "new-name": "loud"}
    assert board.message == words
    board.name_folder("loude")
    assert (_asked(board)["question"], _asked(board)["refused"]) == (RENAME, False)
    board.name_folder("a/b")
    board.answer_folder(True)
    assert _asked(board)["question"].startswith("'a/b' is not a profile name")
    assert _files(main) == ["late.conf", "loud.conf"]


@pytest.mark.parametrize("yes", [True, False])
def test_the_same_name_or_a_cancel_changes_nothing(disk, yes):
    board, main = disk
    board.message = ""
    board.ask_folder("rename")
    if not yes:
        board.name_folder("night")
    board.answer_folder(yes)
    assert (_asked(board), _files(main), board.message) == (IDLE, ["late.conf", "loud.conf"], "")
    # Nothing waits for a second answer.
    board.name_folder("night")
    board.answer_folder(True)
    assert (_asked(board), _files(main)) == (IDLE, ["late.conf", "loud.conf"])


def test_the_profile_in_effect_keeps_its_place_under_the_new_name(disk):
    board, main = disk
    remember_active_profile("late", main)
    board.watch_desk(10.0)
    board.ask_folder("rename")
    board.name_folder("night")
    board.answer_folder(True)
    assert active_profile(main) == "night"
    assert board.message == ("Renamed the profile late to the profile night; it stays the desk in "
                             "effect")
    assert [(line["name"], line["says"]) for line in board.file_lines()][2] == (
        "profiles/night.conf", "in effect")


def test_the_choices_of_the_desk_window_follow_a_rename_and_a_removal(disk):
    board, _main = disk
    board.windows.append("desk")
    board.watch_desk(10.0)
    board.desk_choice, board.desk_compared = "late", ["routing.conf", "late"]
    board.ask_folder("rename")
    board.name_folder("night")
    board.answer_folder(True)
    assert (board.desk_choice, board.desk_compared) == ("night", ["routing.conf", "night"])
    assert board.desk_looked is None, "the desk's window looks again at once"
    board.ask_folder("remove")
    board.answer_folder(True)
    assert (board.desk_choice, board.desk_compared) == ("", ["routing.conf", ""])


def test_a_choice_of_another_desk_stays(disk):
    board, _main = disk
    board.desk_choice, board.desk_compared = "loud", ["loud", ""]
    board.ask_folder("remove")
    board.answer_folder(True)
    assert (board.desk_choice, board.desk_compared) == ("loud", ["loud", ""])


def test_a_profile_is_put_away_after_its_question(disk):
    board, main = disk
    board.ask_folder("remove")
    assert _asked(board) == {"asking": "remove", "question": REMOVE, "answer": "Remove",
                             "refused": False, "new-name": ""}
    assert _files(main) == ["late.conf", "loud.conf"]
    board.answer_folder(True)
    assert _files(main) == ["late.conf.removed", "loud.conf"]
    assert board.message == ("Removed the profile late; its file stays as "
                             "profiles/late.conf.removed")
    assert _asked(board) == IDLE
    assert _names(board) == ["routing.conf", "profiles/loud.conf", "Interface as config"]
    assert board.files_view()["title"] == "routing.conf"


def test_an_edit_put_away_is_not_offered_for_a_later_file_of_the_name(disk):
    board, main = disk
    board.edit_file(LATE + "# mine\n")
    board.ask_file("revert")
    assert board.files_view()["revert"] == "Restore edit"
    board.ask_folder("remove")
    board.answer_folder(True)
    (main.parent / "profiles/late.conf").write_text("# another\n")
    board.open_files("late")
    view = board.files_view()
    assert (view["text"], view["revert"]) == ("# another\n", "")


def test_the_profile_in_effect_is_not_offered_for_removal(disk):
    board, main = disk
    remember_active_profile("late", main)
    board.watch_desk(10.0)
    view = board.files_view()
    assert (view["can-rename"], view["can-remove"]) == (True, False)
    board.ask_folder("remove")
    assert board.message == ("profiles/late.conf is the desk in effect: switch to another one "
                             "first")
    assert _asked(board) == IDLE


def test_a_profile_that_came_into_effect_since_the_key_is_kept(disk):
    board, main = disk
    board.ask_folder("remove")
    remember_active_profile("late", main)
    board.answer_folder(True)
    assert (_asked(board)["asking"], _asked(board)["refused"]) == ("remove", True)
    assert _asked(board)["question"] == ("Profile 'late' is the desk in effect; switch to another "
                                         "one first")
    board.watch_desk(10.0)
    board.answer_folder(True)
    assert _asked(board)["question"].startswith("profiles/late.conf is the desk in effect")
    assert _files(main) == ["late.conf", "loud.conf"]


@pytest.mark.parametrize("what", ["rename", "remove"])
def test_an_edit_that_is_not_saved_comes_first(disk, what):
    board, main = disk
    board.edit_file(LATE + "# mine\n")
    view = board.files_view()
    assert (view["can-rename"], view["can-remove"]) == (False, False)
    board.ask_folder(what)
    assert board.message == "Save or revert the edit of profiles/late.conf first"
    assert _asked(board) == IDLE
    # Nor does an edit begun while the question waits get lost.
    board.ask_file("revert")
    board.ask_folder(what)
    board.edit_file(LATE + "# mine\n")
    board.name_folder("night")
    board.answer_folder(True)
    assert (_asked(board)["question"], _asked(board)["refused"]) == (
        "Save or revert the edit of profiles/late.conf first", True)
    assert _files(main) == ["late.conf", "loud.conf"]
    assert board.files_view()["text"] == LATE + "# mine\n"


@pytest.mark.parametrize("place", [0, 3])
def test_the_keys_are_for_profiles(disk, place):
    board, _main = disk
    board.choose_file_line(place)
    view = board.files_view()
    assert (view["can-rename"], view["can-remove"], view["can-create"]) == (False, False, False)
    board.ask_folder("rename")
    assert board.message == "Rename and Remove are for profiles: choose one in the list"
    assert _asked(board) == IDLE


def test_an_operation_of_the_service_comes_first(disk):
    board, _main = disk
    board.desk_job = object()
    assert board.files_view()["can-rename"] is False
    board.ask_folder("rename")
    assert board.message == "The service is still at the last operation"
    assert _asked(board) == IDLE


def test_another_file_takes_the_question_away(disk):
    board, _main = disk
    board.ask_folder("remove")
    board.choose_file_line(1)
    assert _asked(board)["asking"] == "remove", "a press on the same line leaves it"
    board.choose_file_line(2)
    assert _asked(board) == IDLE


def test_an_unknown_key_is_a_fault_of_the_window(disk):
    with pytest.raises(ValueError, match="no such key of the desk's folder: delete"):
        disk[0].ask_folder("delete")


def test_a_first_routing_conf_is_made_and_shown(tmp_path, monkeypatch):
    monkeypatch.delenv("OSCMIX_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("OSCMIX_SYSTEM_CONFIG", str(tmp_path / "none"))
    board = _before(ServiceDesks())
    board.open_files()
    view = board.files_view()
    assert (view["can-create"], view["state"]) == (True, (
        "There is no routing.conf yet: Create routing.conf in the window Desk files makes one"))
    board.ask_folder("create")
    made = tmp_path / "oscmix/routing.conf"
    assert board.message == ("Created %s: it sets nothing yet. A running oscmix.service uses it "
                             "once it is started again" % made)
    view = board.files_view()
    assert (view["can-create"], view["title"], view["where"], view["editable"]) == (
        False, "routing.conf", str(made), True)
    assert view["text"] == made.read_text()
    assert _names(board) == ["routing.conf", "Interface as config"]
    # A second press, from a window drawn before, replaces nothing.
    made.write_text(MAIN)
    board.ask_folder("create")
    assert board.message == "There is a routing.conf already: %s" % made
    assert made.read_text() == MAIN


def test_a_named_routing_conf_that_is_not_there_can_be_created(tmp_path):
    main = tmp_path / "routing.conf"
    assert ServiceDesks(lambda: main).missing() is True
    main.write_text(MAIN)
    assert ServiceDesks(lambda: main).missing() is False


def test_the_example_renames_and_removes_without_a_file():
    board = demo.demo_board()
    board.open_files("late")
    board.ask_folder("rename")
    board.name_folder("night")
    board.answer_folder(True)
    assert board.message == ("Example: Renamed the profile late to the profile night; no file was "
                             "written")
    assert _names(board) == ["routing.conf", "profiles/night.conf", "Interface as config"]
    assert board.desks.named("night").config is not None
    board.ask_folder("rename")
    board.name_folder("a b")
    board.answer_folder(True)
    assert board.message.startswith("'a b' is not a profile name")
    board.answer_folder(False)
    board.ask_folder("remove")
    board.answer_folder(True)
    assert board.message == "Example: Removed the profile night; no file was written"
    assert board.desks.names() == ["routing.conf"]
    assert board.files_view()["can-create"] is False
    assert board.desks.create() == Done("Example: it has its routing.conf", deskops.BAD)


def test_the_examples_desk_in_effect_goes_with_its_name():
    desks = demo.demo_board().desks
    desks.use("late")
    assert desks.remove("late").tone == deskops.BAD
    assert desks.rename("late", "night").tone == deskops.OK
    assert (desks.current().name, desks.names()) == ("night", ["routing.conf", "night"])


def test_without_desks_there_is_nothing_to_do():
    desks = NoDesks()
    assert desks.missing() is False
    assert {desks.create(), desks.rename("a", "b"), desks.remove("a")} == {
        Done(desks.current().note, deskops.BAD)}

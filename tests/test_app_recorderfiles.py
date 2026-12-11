"""The list of the recorder's files: its lines, the part of a long list
that shows, the choice of a file by a press, and the board's part."""

from app_session import Scene, dump

from oscmix_desk_app import demo, recorderfiles, transport, windowviews
from oscmix_desk_app.link import Event
from oscmix_desk_app.transport import Order

FIRST = "Stop the recorder first"


def medium(files=3, chosen=2, state=5):
    """A recorder with takes on its medium, each named by its number."""
    known = {"/durec/status": (state, "a name"), "/durec/numfiles": (files,),
             "/durec/file": (chosen,)}
    for at in range(files):
        known["/durec/name %d" % at] = (at, "TAKE%04d" % (at + 1))
    return known


def places(known, wanted=None):
    return [line["place"] for line in recorderfiles.lines(known, wanted)]


def test_a_line_tells_a_file_by_its_number_its_name_and_what_it_holds():
    known = {**medium(), "/durec/length 1": (1, 665), "/durec/samplerate 1": (1, 44100),
             "/durec/channels 1": (1, 8)}
    assert recorderfiles.lines(known, None)[1] == {
        "place": 1, "number": "2", "name": "TAKE0002", "length": "11:05",
        "rate": "44.1 kHz", "channels": "8 ch", "says": "11:05, 44.1 kHz, 8 ch",
        "chosen": False}


def test_a_file_the_interface_has_not_described_is_a_line_with_its_number_alone():
    known = {"/durec/status": (5, "Stopped"), "/durec/numfiles": (1,), "/durec/file": (0,),
             "/durec/length 0": (0, 0)}
    assert recorderfiles.lines(known, None) == [{
        "place": 0, "number": "1", "name": "File 1", "length": "", "rate": "", "channels": "",
        "says": "", "chosen": True}]


def test_a_short_list_shows_every_file_from_the_first():
    assert places(medium()) == [0, 1, 2]
    # There is nowhere to move it to.
    assert places(medium(), wanted=2) == [0, 1, 2]
    assert places(medium(files=12, chosen=11)) == list(range(12))


def test_a_long_list_shows_twelve_lines_with_the_chosen_file_in_their_middle():
    assert places(medium(files=40, chosen=20)) == list(range(14, 26))
    # Near an end the list stops at the end.
    assert places(medium(files=40, chosen=2)) == list(range(12))
    assert places(medium(files=40, chosen=39)) == list(range(28, 40))
    assert places(medium(files=13, chosen=12)) == list(range(1, 13))
    assert [line["chosen"] for line in recorderfiles.lines(medium(files=40, chosen=20), None)
            ] == [False] * 6 + [True] + [False] * 5


def test_a_list_a_hand_moved_stays_where_it_was_put_as_far_as_the_list_reaches():
    known = medium(files=40, chosen=20)
    assert places(known, wanted=5) == list(range(5, 17))
    assert places(known, wanted=0) == list(range(12))
    assert recorderfiles.first(known, 100) == 28
    assert recorderfiles.first(known, -3) == 0
    # A list that became shorter ends where it ends.
    assert recorderfiles.first(medium(files=16), 20) == 4
    assert recorderfiles.furthest(known) == 28


def test_without_a_medium_the_list_is_empty_whatever_was_said_of_the_last_one():
    gone = medium(state=0)
    assert recorderfiles.lines(gone, None) == []
    assert recorderfiles.view(gone, None) == {
        "count": 0, "first": 0, "rows": 12, "total": "", "empty": "No medium",
        "play_mode": "Not reported", "next": "Not reported", "lacks": ""}


def test_an_empty_list_says_why_it_is_empty():
    assert recorderfiles.view({}, None)["empty"] == "Not reported"
    assert recorderfiles.view(medium(state=1), None)["empty"] == "No medium"
    assert recorderfiles.view(medium(files=0, chosen=-1), None)["empty"] == (
        "No file on the medium")
    assert recorderfiles.view(medium(), None)["empty"] == ""


def test_the_window_says_how_many_files_there_are_and_where_the_shown_part_lies():
    assert recorderfiles.view(medium(files=1, chosen=0), None)["total"] == "1 file"
    assert recorderfiles.view(medium(files=40, chosen=20), None) == {
        "count": 40, "first": 14, "rows": 12, "total": "40 files", "empty": "",
        "play_mode": "Not reported", "next": "Not reported", "lacks": ""}
    assert recorderfiles.view(medium(files=40, chosen=20), 3, FIRST)["first"] == 3
    assert recorderfiles.view(medium(), None, FIRST)["lacks"] == FIRST
    # An empty list says why it is empty, and that is enough.
    assert recorderfiles.view(medium(state=0), None, "No medium ready")["lacks"] == ""
    assert recorderfiles.view(medium(files=0, chosen=-1), None, FIRST)["lacks"] == ""


def test_the_order_of_play_is_told_as_the_interface_says_it():
    def said(more):
        view = recorderfiles.view({**medium(), **more}, None)
        return view["play_mode"], view["next"]

    assert said({"/durec/playmode": (2, "Continuous"), "/durec/next": (0,)}) == (
        "Continuous", "TAKE0001")
    # No file comes next, or one the list does not hold.
    assert said({"/durec/playmode": (0, "Single"), "/durec/next": (-1,)}) == ("Single", "None")
    assert said({"/durec/next": (3,)}) == ("Not reported", "None")
    # A mode the backend has no name for.
    assert said({"/durec/playmode": (9, "")})[0] == "Not reported"
    # Without a medium no file comes next.
    assert recorderfiles.view({**medium(state=0), "/durec/next": (0,)}, None)["next"] == "None"


def test_a_press_on_another_file_asks_the_recorder_for_it():
    assert transport.choice(medium(), 0) == (
        "", Order("/durec/file", "i", (0,), "Asked the recorder for TAKE0001"))
    assert transport.choosing(medium()) == ""


def test_a_press_on_the_chosen_file_asks_nothing_and_says_so():
    for state in (5, 10):
        assert transport.choice(medium(state=state), 2) == ("TAKE0003 is the chosen file", None)


def test_another_file_is_chosen_only_while_the_recorder_stands_still():
    for state in (6, 10, 11):
        assert transport.choice(medium(state=state), 0) == (FIRST, None)
        assert transport.choosing(medium(state=state)) == FIRST


def test_a_press_beside_the_list_asks_nothing():
    for place in (-1, 3):
        assert transport.choice(medium(), place) == ("No such file on the medium", None)


def test_nothing_is_chosen_where_nothing_can_be_asked_of_the_recorder():
    no_medium = "The recorder has no medium ready: No Media"
    unreported = "The interface has not reported its recorder"
    assert transport.choice(medium(), 0, "No interface to command") == (
        "No interface to command", None)
    assert transport.choosing(medium(), "No interface to command") == "No interface to command"
    assert transport.choice({}, 0) == (unreported, None)
    assert transport.choosing({}) == unreported
    assert transport.choice(medium(state=0), 0) == (no_medium, None)
    assert transport.choosing(medium(state=0)) == no_medium


#: A recorder that stands still before two takes, the second chosen.
STOPPED = {"/durec/status": (5, "Stopped"), "/durec/numfiles": (2,), "/durec/file": (1,)}
NAMES = [("/durec/name", (0, "TAKE0001")), ("/durec/name", (1, "LIVE"))]


def before(*more):
    """A session before an interface whose recorder stands still, or as ``more`` says."""
    scene = Scene()
    said = dict(STOPPED)
    for change in more:
        said.update(change)
    scene.connect({**dump(), **said})
    for path, args in NAMES:
        scene.line.say({path: args})
    scene.session.tick()
    return scene


def test_a_press_on_a_file_of_the_list_goes_to_the_interface_as_its_place():
    # The choice of a file needs no backend that commands the recorder.
    scene = before()
    scene.board.choose_file(0)
    scene.session.flush()
    assert scene.line.written == [("/durec/file", "i", (0,))]
    assert scene.board.message == "Asked the recorder for TAKE0001"
    assert scene.board.history.undo_label == ""


def test_a_press_on_the_chosen_file_sends_nothing():
    scene = before()
    scene.board.choose_file(1)
    scene.session.flush()
    assert (scene.line.written, scene.board.message) == ([], "LIVE is the chosen file")


def test_a_press_on_a_file_ends_a_question_that_waited():
    scene = before({"/durec/commands": (1,)})
    scene.board.press_recorder("delete")
    assert scene.board.recorder_asked() == "delete"
    scene.board.choose_file(1)
    assert scene.board.recorder_asked() == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == []


def test_no_file_is_chosen_while_a_desk_operation_holds_the_interface():
    scene = before()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    scene.board.choose_file(0)
    scene.session.flush()
    assert (scene.line.written, scene.board.orders) == ([], [])
    assert scene.board.message == "The interface is not ready yet"
    assert windowviews.files_window(scene.board)["lacks"] == "The interface is not ready yet"


def test_the_wheel_moves_a_long_list_by_lines_and_the_list_stops_at_its_ends():
    scene = before({"/durec/numfiles": (40,), "/durec/file": (20,)})
    assert scene.board.files_first is None
    scene.board.move_files(3)
    assert scene.board.files_first == 17
    assert [line["place"] for line in windowviews.file_lines(scene.board)] == list(range(17, 29))
    scene.board.move_files(-1)
    assert scene.board.files_first == 16
    scene.board.move_files(100)
    assert scene.board.files_first == 28
    scene.board.move_files(-100)
    assert scene.board.files_first == 0
    # Moving the list asks nothing of the interface.
    scene.session.flush()
    assert scene.line.written == []


def test_the_bar_puts_a_long_list_at_a_line():
    scene = before({"/durec/numfiles": (40,), "/durec/file": (20,)})
    scene.board.put_files(10)
    assert windowviews.files_window(scene.board)["first"] == 10
    scene.board.put_files(99)
    assert scene.board.files_first == 28
    scene.board.put_files(-5)
    assert scene.board.files_first == 0


def test_the_list_follows_the_chosen_file_again_once_the_file_before_or_after_is_asked_for():
    scene = before({"/durec/commands": (1,), "/durec/numfiles": (40,), "/durec/file": (20,)})
    scene.board.put_files(0)
    # A key that does nothing leaves the list where the hand put it,
    scene.board.press_recorder("stop")
    assert scene.board.files_first == 0
    # and so do a press on a file, which the hand has before it, and a
    # command that chooses no file.
    scene.board.choose_file(3)
    assert scene.board.files_first == 0
    scene.board.press_recorder("play")
    assert (scene.board.files_first, len(scene.board.orders)) == (0, 2)
    scene.board.press_recorder("next")
    assert scene.board.files_first is None
    scene.line.say({"/durec/file": (21,)})
    scene.session.tick()
    assert windowviews.files_window(scene.board)["first"] == 15


def test_on_the_example_desk_a_press_chooses_the_file():
    board = demo.demo_board()
    assert windowviews.files_window(board) == {
        "count": 3, "first": 0, "rows": 12, "total": "3 files", "empty": "",
        "play_mode": "Single", "next": "None", "lacks": ""}
    assert [(line["name"], line["says"], line["chosen"])
            for line in windowviews.file_lines(board)] == [
        ("UCX_0005", "3:42, 48 kHz, 12 ch", False),
        ("UCX_0006", "11:05, 48 kHz, 12 ch", False),
        ("UCX_0007", "0:58, 48 kHz, 8 ch", True)]
    board.choose_file(0)
    assert board.message == "Asked the recorder for UCX_0005"
    assert [line["chosen"] for line in windowviews.file_lines(board)] == [True, False, False]
    board.press_recorder("play")
    board.choose_file(1)
    assert board.message == FIRST
    assert windowviews.files_window(board)["lacks"] == FIRST

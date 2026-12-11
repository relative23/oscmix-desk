"""The recorder's keys on the board and through the session: what a press
says, asks or sends, what an answer does, and that a command goes out
now or never; and the marks the recorder takes its channels by."""

from app_session import Scene, dump

from oscmix_desk_app import demo, panels
from oscmix_desk_app.link import Event
from oscmix_desk_app.transport import Order

#: A recorder that stands still before two takes, the second chosen, behind
#: a backend that commands it.
STOPPED = {"/durec/commands": (1,), "/durec/status": (5, "Stopped"), "/durec/numfiles": (2,),
           "/durec/file": (1,)}
NAMES = [("/durec/name", (0, "TAKE0001")), ("/durec/name", (1, "LIVE"))]
PLAY = ("/durec/play", "", ())
CHANGED = "The recorder changed meanwhile: nothing was asked of it"
UNMARKED = "No channel is marked for recording: mark one in the record view"
#: The first input is marked for the recorder.
MARKED = {"/input/1/record": (1,)}
RECORD = Order("/durec/record", "", (), "Asked the recorder to record")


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


def asked(scene):
    return panels.transport_view(scene.board)["question"]


def test_a_key_s_command_goes_to_the_interface_and_the_bar_says_what_was_asked():
    scene = before()
    scene.board.press_recorder("play")
    assert scene.board.orders == [Order(*PLAY, "Asked the recorder to play")]
    scene.session.flush()
    assert scene.line.written == [PLAY]
    assert scene.board.orders == []
    assert scene.board.message == "Asked the recorder to play"
    # A command is no step of the mix: there is nothing to undo.
    assert scene.board.history.undo_label == ""
    # And it is written once: the next look at the board sends nothing.
    scene.session.flush()
    assert scene.line.written == [PLAY]


def test_the_choice_of_a_file_goes_out_as_its_place_in_the_list():
    scene = before()
    scene.board.press_recorder("previous")
    scene.session.flush()
    assert scene.line.written == [("/durec/file", "i", (0,))]
    assert scene.board.message == "Asked the recorder for TAKE0001"


def test_a_key_that_lacks_something_says_so_and_sends_nothing():
    scene = before()
    scene.board.press_recorder("stop")
    scene.session.flush()
    assert scene.board.message == "The recorder stands still"
    assert (scene.board.orders, scene.line.written) == ([], [])
    assert asked(scene) == ""


def test_deleting_a_file_is_asked_about_and_only_a_yes_sends_it():
    scene = before()
    scene.board.press_recorder("delete")
    scene.session.flush()
    assert asked(scene) == "Delete LIVE.wav from the medium?"
    assert scene.line.written == []
    scene.board.answer_recorder(False)
    scene.session.flush()
    assert (asked(scene), scene.line.written) == ("", [])
    # A no leaves nothing behind: a later yes without a question sends nothing.
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == []
    scene.board.press_recorder("delete")
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == [("/durec/delete", "i", (1,))]
    assert scene.board.message == "Asked the recorder to delete LIVE"
    assert asked(scene) == ""


def test_ending_a_recording_is_asked_about_and_a_yes_stops():
    scene = before({"/durec/status": (6, "Recording")})
    scene.board.press_recorder("stop")
    scene.session.flush()
    assert asked(scene) == "Stop the recording?"
    assert scene.line.written == []
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == [("/durec/stop", "", ())]
    assert scene.board.message == "Asked the recorder to stop"


def test_stopping_a_file_that_plays_is_not_asked_about():
    scene = before({"/durec/status": (10, "Playing")})
    scene.board.press_recorder("stop")
    scene.session.flush()
    assert (asked(scene), scene.line.written) == ("", [("/durec/stop", "", ())])


def test_a_question_about_another_file_than_the_chosen_one_sends_nothing():
    scene = before()
    scene.board.press_recorder("delete")
    # Another program chooses the first take while the question stands.
    scene.line.say({"/durec/file": (0,)})
    scene.session.tick()
    assert asked(scene) == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == []
    assert scene.board.message == CHANGED
    # The question is over: the same answer once more says and sends nothing.
    scene.board.say("")
    scene.board.answer_recorder(True)
    assert (scene.board.message, scene.line.written) == ("", [])


def test_a_recording_that_ended_by_itself_is_not_stopped_by_a_late_yes():
    scene = before({"/durec/status": (6, "Recording")})
    scene.board.press_recorder("stop")
    scene.line.say({"/durec/status": (5, "Stopped")})
    scene.session.tick()
    assert asked(scene) == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert (scene.line.written, scene.board.message) == ([], "The recorder stands still")


def test_a_yes_to_ending_a_recording_does_not_stop_a_file_that_plays_by_now():
    scene = before({"/durec/status": (6, "Recording")})
    scene.board.press_recorder("stop")
    # Another program ended the recording and started a file meanwhile.
    scene.line.say({"/durec/status": (10, "Playing")})
    scene.session.tick()
    assert asked(scene) == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert (scene.line.written, scene.board.message) == ([], CHANGED)


def test_a_question_does_not_stand_while_a_desk_operation_holds_the_interface():
    scene = before()
    scene.board.press_recorder("delete")
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    assert asked(scene) == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    # The app does not say it asked for what it could not send.
    assert (scene.line.written, scene.board.orders) == ([], [])
    assert scene.board.message == "The interface is not ready yet"


def test_a_file_renamed_under_the_question_is_not_deleted():
    scene = before()
    scene.board.press_recorder("delete")
    scene.line.say({"/durec/name": (1, "OTHER")})
    scene.session.tick()
    assert asked(scene) == ""
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert (scene.line.written, scene.board.message) == ([], CHANGED)


def test_another_key_ends_the_question():
    scene = before()
    scene.board.press_recorder("delete")
    scene.board.press_recorder("play")
    scene.session.flush()
    assert (asked(scene), scene.line.written) == ("", [PLAY])
    scene.board.answer_recorder(True)
    scene.session.flush()
    assert scene.line.written == [PLAY]


def test_without_an_interface_every_key_says_so():
    scene = Scene()
    scene.board.recorder = dict(STOPPED)
    for key in ("play", "next", "delete"):
        scene.board.say("")
        scene.board.press_recorder(key)
        assert scene.board.message == "No interface to command"
    assert (scene.board.orders, asked(scene)) == ([], "")
    assert panels.transport_view(scene.board)["can_play"] is False


def test_while_the_interface_is_read_or_held_by_the_desk_no_key_commands_it():
    scene = Scene()
    scene.line.events.append(Event("connected", "Fireface UCX II (12345678)"))
    scene.session.tick()
    scene.board.recorder = dict(STOPPED)
    scene.board.press_recorder("play")
    assert scene.board.message == "The interface is not ready yet"
    scene = before()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    scene.board.press_recorder("play")
    assert scene.board.message == "The interface is not ready yet"
    assert scene.board.orders == []
    scene.line.events.append(Event("free"))
    scene.session.tick()
    scene.board.press_recorder("play")
    assert scene.board.orders == [Order(*PLAY, "Asked the recorder to play")]


def test_a_command_does_not_wait_for_an_interface_that_went_away():
    scene = before(MARKED)
    scene.board.press_recorder("record")
    assert scene.board.orders == [RECORD]
    scene.line.events.append(Event("absent", "the connection to the backend was lost"))
    scene.session.tick()
    scene.session.flush()
    assert (scene.line.written, scene.board.orders) == ([], [])
    # Nor is it sent when the interface is back and read.
    scene.connect({**dump(), **STOPPED, **MARKED})
    scene.session.flush()
    assert [path for path, _tags, _args in scene.line.written
            if path.startswith("/durec/")] == []


def test_a_command_does_not_wait_for_a_desk_operation_to_end():
    scene = before(MARKED)
    scene.board.press_recorder("record")
    assert scene.board.orders == [RECORD]
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    scene.session.flush()
    scene.line.events.append(Event("free"))
    scene.session.tick()
    scene.session.flush()
    assert (scene.line.written, scene.board.orders) == ([], [])


def test_a_mark_goes_to_the_interface_for_every_channel_of_its_strip():
    scene = before()
    # The third input stands alone, the fourth output strip is the pair 7/8.
    scene.board.press("input", 2, "record")
    scene.board.press("output", 3, "record")
    scene.session.flush()
    assert scene.line.written == [
        ("/input/3/record", "i", (1,)), ("/output/7/record", "i", (1,)),
        ("/output/8/record", "i", (1,))]
    # A mark is no step of the mix: there is nothing to undo.
    assert scene.board.history.undo_label == ""
    scene.settle()
    scene.board.press("output", 3, "record")
    scene.session.flush()
    assert scene.line.written == [
        ("/output/7/record", "i", (0,)), ("/output/8/record", "i", (0,))]


def test_a_mark_the_interface_reports_is_the_strip_s_and_nothing_is_written_back():
    scene = before()
    assert scene.board.marked() is False
    # The interface tells a pair's mark by its second channel alone.
    scene.line.say({"/input/6/record": (1,)})
    scene.session.tick()
    assert scene.board.mixer.channel("input", 4).record is True
    assert scene.board.marked() is True
    scene.session.flush()
    assert scene.line.written == []
    scene.line.say({"/input/6/record": (0,)})
    scene.session.tick()
    assert (scene.board.marked(), scene.line.written) == (False, [])


def test_a_record_starts_only_with_a_channel_marked_for_it():
    scene = before()
    scene.board.press_recorder("record")
    scene.session.flush()
    assert scene.board.message == UNMARKED
    assert (scene.board.orders, scene.line.written) == ([], [])
    assert panels.transport_view(scene.board)["can_record"] is False
    scene.board.press("input", 0, "record")
    assert panels.transport_view(scene.board)["can_record"] is True
    scene.board.press_recorder("record")
    scene.session.flush()
    assert scene.line.written == [("/input/1/record", "i", (1,)), ("/durec/record", "", ())]
    assert scene.board.message == "Asked the recorder to record"


def test_the_example_desk_s_record_key_needs_a_mark_too():
    board = demo.demo_board()
    assert board.marked() is True
    # The vocal is the one channel the example marks.
    board.press("input", 0, "record")
    assert panels.transport_view(board)["can_record"] is False
    board.press_recorder("record")
    assert (board.message, panels.recorder_view(board)["status"]) == (UNMARKED, "Stopped")
    board.press("output", 2, "record")
    board.press_recorder("record")
    assert panels.recorder_view(board)["status"] == "Recording"


def test_the_example_desk_s_recorder_answers_its_keys_itself():
    board = demo.demo_board()
    assert panels.transport_view(board) == {
        "can_previous": True, "can_stop": False, "can_play": True, "can_record": True,
        "can_next": True, "can_delete": True, "pauses": False, "question": "", "answer": "",
        "answer_name": ""}
    board.press_recorder("play")
    assert panels.recorder_view(board)["status"] == "Playing"
    assert panels.transport_view(board)["pauses"] is True
    assert (board.orders, board.message) == ([], "Asked the recorder to play")
    board.press_recorder("stop")
    board.press_recorder("delete")
    assert panels.transport_view(board)["question"] == "Delete UCX_0007.wav from the medium?"
    board.answer_recorder(True)
    assert panels.recorder_view(board)["file"] == "UCX_0006 · 11:05"
    assert board.recorder["/durec/numfiles"] == (2,)
    assert board.orders == []

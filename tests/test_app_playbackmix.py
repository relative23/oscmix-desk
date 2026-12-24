"""The question what the playback channels shall do: when a session asks
it, what each answer writes, and what is kept of it. The interface never
says a playback send, so an answer has to write every one. No window is
involved; the line is a double.
"""

import json

import pytest
from app_session import NAME, Scene, dump
from support import short_directory

from oscmix_desk_app import playbackmix, preferences, windowviews
from oscmix_desk_app.demo import demo_board
from oscmix_desk_app.link import Event
from oscmix_desk_app.preferences import Preferences
from oscmix_desk_app.reports import desk
from oscmix_desk_app.values import SILENT
from oscmix_desk_app.written import Written

SEND = "/mix/7/playback/5"
NOTED = {SEND: ("fi", (-7.5, 10), "2026-12-24T10:00:00.000000Z")}
#: The first channels of the ten pairs of outputs and of playback channels.
PAIRS = range(1, 21, 2)


def noted_scene(notes, kept=None):
    """A session, and the notes of who wrote what, which a test may add to."""
    return Scene(written=Written(lambda: notes, lambda: None), kept=kept)


def asked(notes=(), kept=None):
    scene = noted_scene(dict(notes), kept)
    scene.connect()
    scene.pass_time(0.5)
    return scene


def cells(scene):
    """The playback sends that went out: the level and the pan by path."""
    return {path: args for path, _tags, args in scene.line.written if "/playback/" in path}


# -- when it is asked -------------------------------------------------------

def test_an_interface_nobody_noted_a_playback_send_of_is_asked_about_and_not_written_to():
    scene = noted_scene({"/input/3/name": ("s", ("Bass",), "2026-12-24T10:00:00.000000Z"),
                         "/mix/7/input/1": ("fi", (-3.0, 0), "2026-12-24T10:00:00.000000Z")})
    scene.pass_time(9.0)
    assert scene.board.windows == []
    scene.connect()
    # Half a second is left for the service, which may be about to set its desk.
    assert scene.pass_time(0.4) is False
    assert scene.board.windows == []
    assert scene.pass_time(0.1) is True
    assert scene.board.windows == ["playback"]
    scene.session.flush()
    assert scene.line.written == []


def test_where_a_note_names_a_playback_send_nothing_is_asked():
    scene = asked(NOTED)
    assert scene.board.windows == []
    assert scene.board.mixer.send("playback", 2, 3) == (-7.5, 10)


def test_it_is_asked_when_an_operation_of_the_desk_is_over_and_only_once():
    scene = noted_scene({})
    # The service begins its operation before the first read is over.
    scene.line.events += [Event("connected", NAME), Event("busy")]
    scene.line.say(dump())
    scene.session.tick()
    scene.pass_time(9.0)
    assert scene.session.state == "ready"
    scene.pass_time(9.0)
    assert scene.board.windows == []
    scene.line.events.append(Event("free"))
    scene.session.tick()
    scene.pass_time(0.5)
    assert scene.board.windows == ["playback"]
    # Closed without an answer: this app asks no second time.
    scene.board.close_window("playback")
    scene.session.read_again()
    scene.session.tick()
    assert scene.board.windows == []


def test_the_question_goes_when_an_operation_of_the_desk_has_set_the_sends():
    notes = {}
    scene = noted_scene(notes)
    scene.connect()
    scene.pass_time(0.5)
    scene.board.open_window("effects")
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    notes.update(NOTED)
    scene.line.events.append(Event("free"))
    scene.session.tick()
    assert scene.pass_time(0.5) is True
    assert scene.board.windows == ["effects"]
    assert scene.board.mixer.send("playback", 2, 3) == (-7.5, 10)
    # Opened by a hand after an answer it stays, whatever the desk sets.
    scene.board.open_window("playback")
    scene.board.answer_playback("keep")
    scene.board.open_window("playback")
    scene.session.read_again()
    scene.session.tick()
    assert scene.board.windows == ["effects", "playback"]


def test_a_window_a_hand_opened_is_neither_opened_twice_nor_taken_away():
    scene = noted_scene({})
    scene.board.open_window("playback")
    scene.connect()
    scene.pass_time(0.5)
    assert scene.board.windows == ["playback"]
    scene = asked(NOTED)
    scene.board.open_window("playback")
    scene.session.read_again()
    scene.session.tick()
    assert scene.board.windows == ["playback"]


def test_the_board_tells_when_the_question_came_and_went():
    board = demo_board()
    assert board.meet_playback(["/input/1/name"]) is True
    assert board.meet_playback([SEND]) is True
    assert board.meet_playback([SEND]) is False
    # Known once, the sends are not asked about when the notes are gone.
    known = demo_board()
    assert known.meet_playback([SEND]) is False
    assert known.meet_playback([]) is False
    assert (board.windows, known.windows) == ([], [])


# -- what an answer writes --------------------------------------------------

def test_playback_1_to_1_writes_every_send_also_those_shown_as_off():
    scene = asked()
    scene.board.move_fader("input", 1, 0.5)
    scene.session.flush()
    scene.settle()
    assert scene.board.history.undo_label
    scene.board.answer_playback("straight")
    scene.session.flush()
    assert cells(scene) == {
        "/mix/%d/playback/%d" % (output, playback): (0.0 if output == playback else -65.0, 0)
        for output in PAIRS for playback in PAIRS}
    assert len(scene.line.written) == 100
    assert scene.board.windows == []
    assert scene.board.message == (
        "Playback 1:1: each playback channel plays on the output of the same number")
    # No step leads back to sends nobody knew.
    assert scene.board.history.undo_label == ""
    # Written once: the next look writes nothing more.
    scene.settle()
    scene.session.flush()
    assert scene.line.written == []
    # The sends are known from now on, so the next answer is a step.
    scene.board.answer_playback("off")
    assert scene.board.history.undo_label == "Playback off"


def test_all_off_writes_silence_to_every_send_though_the_app_showed_it():
    scene = asked()
    scene.board.answer_playback("off")
    scene.session.flush()
    assert cells(scene) == {"/mix/%d/playback/%d" % (output, playback): (-65.0, 0)
                            for output in PAIRS for playback in PAIRS}
    assert scene.board.message == "Playback off: no playback channel is sent to an output"


def test_leave_as_it_is_writes_nothing_and_keeps_the_steps():
    scene = asked()
    scene.board.move_fader("input", 1, 0.5)
    scene.session.flush()
    scene.settle()
    before = scene.board.mixer.state()
    scene.board.answer_playback("keep")
    scene.session.flush()
    assert scene.line.written == []
    assert scene.board.mixer.state() == before
    assert scene.board.history.undo_label
    assert scene.board.windows == []
    assert scene.board.message == "The playback channels stay as they are"


def test_sends_that_were_noted_come_back_with_undo():
    scene = asked(NOTED)
    scene.board.open_window("playback")
    scene.board.answer_playback("off")
    scene.session.flush()
    assert cells(scene)[SEND] == (-65.0, 0)
    assert len(cells(scene)) == 100
    scene.settle()
    assert scene.board.history.undo_label == "Playback off"
    scene.board.undo()
    scene.session.flush()
    assert scene.line.written == [(SEND, "fi", (-7.5, 10))]


def test_an_answer_waits_for_nothing_and_is_refused_where_nothing_can_be_written():
    scene = asked()
    scene.line.events.append(Event("busy"))
    scene.session.tick()
    before = scene.board.mixer.state()
    scene.board.answer_playback("straight")
    assert scene.board.message == "No interface that is ready to take the playback mix"
    assert scene.board.mixer.state() == before
    assert (scene.board.windows, scene.board.playback_answer) == (["playback"], "")
    assert windowviews.playback_window(scene.board)["ready"] is False
    scene.line.events.append(Event("free"))
    scene.session.tick()
    assert windowviews.playback_window(scene.board)["ready"] is True
    with pytest.raises(ValueError, match="no answer about the playback channels: all"):
        scene.board.answer_playback("all")


def shaped(*singles):
    """A desk whose channels are pairs but for the first four of the rows named."""
    said = dump()
    for path in singles:
        for channel in range(1, 5):
            said["/%s/%d/stereo" % (path, channel)] = (0,)
    return desk(said)


@pytest.mark.parametrize(("singles", "expected"), [
    ((), {(1, 1): (0.0, 0), (3, 3): (0.0, 0)}),
    (("output", "playback"), {(1, 1): (0.0, 0), (2, 2): (0.0, 0), (3, 3): (0.0, 0),
                              (4, 4): (0.0, 0)}),
    # A single output carries one side of the pair, at half its level.
    (("output",), {(1, 1): (6.0, -100), (2, 1): (6.0, 100), (3, 3): (6.0, -100),
                   (4, 3): (6.0, 100)}),
    (("playback",), {(1, 1): (0.0, -100), (1, 2): (0.0, 100), (3, 3): (0.0, -100),
                     (3, 4): (0.0, 100)}),
], ids=["pairs", "single", "single outputs", "single playback"])
def test_each_playback_channel_plays_on_the_output_of_its_number(singles, expected):
    mixer = shaped(*singles)
    playbackmix.lay(mixer, "straight")
    outputs = [strip for strip in mixer.row("output") if strip.first <= 4]
    found = {(output.first, source.first): mixer.send("playback", source.index, output.index)
             for output in outputs for source in mixer.row("playback")}
    assert {place: send for place, send in found.items() if send[0] != SILENT} == expected
    assert {send for place, send in found.items() if place not in expected} == {(SILENT, 0)}


# -- what is kept -----------------------------------------------------------

def test_an_answer_is_kept_for_the_interface_and_the_next_start_asks_nothing():
    path = short_directory() / "preferences.json"
    scene = asked(kept=Preferences(path))
    scene.session.flush()
    # Closed without an answer it is asked again at the next start.
    scene.board.close_window("playback")
    scene.session.flush()
    again = asked(kept=Preferences(path))
    assert again.board.windows == ["playback"]
    again.board.answer_playback("keep")
    again.session.flush()
    assert json.loads(path.read_text())["interfaces"][NAME]["desk"] == {"playback": "keep"}
    third = asked(kept=Preferences(path))
    assert third.board.windows == []
    third.session.flush()
    assert third.line.written == []


def test_an_answer_the_app_could_not_have_written_is_none():
    path = short_directory() / "preferences.json"
    path.write_text(json.dumps({"version": preferences.VERSION, "view": {}, "interfaces": {
        NAME: {"desk": {"playback": ["keep"], "hidden": [["input", 1]]}}}}))
    scene = asked(kept=Preferences(path))
    assert scene.board.windows == ["playback"]
    assert scene.board.hidden == {("input", 0)}


# -- the window -------------------------------------------------------------

def test_the_window_says_why_it_asks_and_what_undo_can_do():
    unknown = windowviews.playback_window(asked().board)
    assert unknown["why"].startswith("The interface does not say what its playback channels send")
    assert unknown["undo"] == "What plays now is not known, so Undo cannot bring it back."
    known = windowviews.playback_window(asked(NOTED).board)
    assert known["why"].startswith("Sets every send of the playback channels at once.")
    assert known["undo"] == "Undo brings the sends back as the faders show them now."


def test_the_example_desk_answers_for_itself_and_takes_it_back():
    board = demo_board()
    shown = windowviews.playback_window(board)
    assert shown["ready"] is True
    assert shown["undo"] == "Undo brings the sends back as the faders show them now."
    before = board.mixer.state()
    board.answer_playback("straight")
    assert board.mixer.send("playback", 1, 1) == (0.0, 0)
    assert board.mixer.state() != before
    board.undo()
    assert board.mixer.state() == before

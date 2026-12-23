"""A line of the desk against the interface and its two keys, as the board
gives them: the desk's value into the mixer as one step of the history,
and the interface's value into the desk's file through the service. No
window is involved; the window's part is in tests/test_app_desklineui.py."""

from dataclasses import replace

import pytest

from oscmix_desk.config import load_config
from oscmix_desk_app import demo, deskexample, deskline, deskstate, deskview, wire
from oscmix_desk_app.deskkeys import NoDesks
from oscmix_desk_app.deskops import Done, ServiceDesks
from oscmix_desk_app.deskstate import (
    ABSENT,
    AUTOSET,
    CHANNELS,
    LINKS,
    MATCHES,
    MIX,
    NEVER,
    PINNED,
    REMEMBER,
    UNKNOWN,
    UNREAD,
    WRITTEN,
    Found,
    Judged,
)

REFLEVEL = "/output/3/reflevel"
ROUTING = """\
[device]
name = Fireface UCX II

[route:main]
playback = 1/2
output = 1/2
level = 0.0

[output:3]
reflevel = +13dBu
"""


def _board():
    board = demo.demo_board()
    board.windows.append("desk")
    board.watch_desk(0.0)
    return board


def _state(board, path):
    return next(line.state for line in board.judged if line.path == path)


@pytest.mark.parametrize(("path", "args", "paths"), [
    # A pair is one strip: its reference level goes to both channels.
    (REFLEVEL, (1,), ("/output/3/reflevel", "/output/4/reflevel")),
    ("/output/1/volume", (-10.0,), ("/output/1/volume", "/output/2/volume")),
    # In the order of the channels, not of the letters.
    ("/output/9/volume", (-10.0,), ("/output/9/volume", "/output/10/volume")),
    ("/mix/7/input/1", (-6.0, 0), ("/mix/7/input/1",)),
    # What the mixer holds already writes nothing.
    (REFLEVEL, (0,), ()),
    # An option of the interface is no part of the mixer and goes out by itself.
    ("/clock/source", (1,), ("/clock/source",)),
    ("/clock/samplerate", (48000,), None),
])
def test_the_desk_s_value_writes_what_its_step_changes_in_a_copy(path, args, paths):
    board = demo.demo_board()
    before = wire.render(board.mixer)
    assert deskline.writes(board.mixer, path, args) == paths
    assert wire.render(board.mixer) == before


def _line(state, group=CHANNELS):
    return Judged("/input/1/gain", group, "40.0", "30.0", state)


@pytest.mark.parametrize(("line", "paths", "why"), [
    (None, ("/input/1/gain",), "Press a line of the list first"),
    (_line(UNREAD), ("/input/1/gain",), "The interface has not been read"),
    (_line(MATCHES), ("/input/1/gain",), "The interface holds the desk's value already"),
    (_line(PINNED, LINKS), ("/input/1/gain",),
     "A link changes the strips: the Stereo key of the strip links and parts them"),
    (_line(AUTOSET), ("/input/1/gain",), "AutoSet owns this gain: switch AutoSet off first"),
    (_line(REMEMBER), None, "The app does not set /input/1/gain"),
    (_line(PINNED), (), "The app holds the desk's value already and has nothing to write"),
    (_line(REMEMBER), ("/input/1/gain",), ""),
    (_line(PINNED), ("/input/1/gain",), ""),
    (_line(ABSENT), ("/input/1/gain",), ""),
    (_line(NEVER, MIX), ("/input/1/gain",), ""),
])
def test_why_the_desk_s_value_cannot_be_used(line, paths, why):
    assert deskline.use_refusal(line, paths) == why


@pytest.mark.parametrize(("line", "key", "maker", "why"), [
    (None, "[input:1] gain", "", "Press a line of the list first"),
    (_line(UNREAD), "[input:1] gain", "", "The interface has not been read"),
    (_line(MATCHES), "[input:1] gain", "", "The desk holds the interface's value already"),
    (replace(_line(NEVER), device=UNKNOWN), "[input:1] gain", "",
     "The interface never reports this value, and nobody noted a write of it"),
    (_line(NEVER), "[input:1] gain", "",
     "The desk holds the value that was written last already"),
    (_line(WRITTEN), "[input:1] gain", "", ""),
    (_line(ABSENT), "[input:1] gain", "",
     "The interface did not report this value: there is none to save"),
    (_line(PINNED), "", "the route main",
     "/input/1/gain is made by the route main: change it in the file"),
    (_line(PINNED), "[input:1] gain", "", ""),
    (_line(REMEMBER), "[input:1] gain", "", ""),
    (_line(AUTOSET), "[input:1] gain", "", ""),
])
def test_why_the_interface_s_value_cannot_be_saved(line, key, maker, why):
    assert deskline.save_refusal(line, key, maker) == why


@pytest.mark.parametrize(("state", "holds"), [
    (PINNED, "The interface holds 30.0."),
    (NEVER, "The interface never reports it."),
    (ABSENT, "The interface did not report it."),
    (WRITTEN, "The interface never reports it, 30.0 was written last."),
])
def test_the_question_says_what_the_interface_holds(state, holds):
    assert deskline.use_question(_line(state), ("/input/1/gain",)) == (
        "Set /input/1/gain to the desk's 40.0? %s The app writes /input/1/gain; Undo takes "
        "it back." % holds)


NAMED = ROUTING + "loopback = true\n\n[input:3]\nname = Guitar\n"


def _named(tmp_path, wrote):
    """The board before a desk that names an input and loops an output back,
    with what was written last of values the interface never says."""
    path = tmp_path / "routing.conf"
    path.write_text(NAMED)
    board = _board()
    board.desk_written = lambda: wrote
    board.desks = ServiceDesks(lambda: path)
    board.watch_desk(5.0)
    return board, path


def test_a_name_is_used_from_the_desk_and_undo_does_not_take_it_back(tmp_path):
    board, _path = _named(tmp_path, {"/input/3/name": ("s", ("Bass",), "")})
    line = next(row for row in board.desk_rows() if row["path"] == "/input/3/name")
    assert (line["desk"], line["device"], line["state"], line["label"], line["effect"]) == (
        "Guitar", "Bass", "written", "Differs \u00b7 written last",
        "Never reported: a start or a switch writes the desk's value.")
    board.choose_line("/input/3/name")
    assert board.desk_view()["line-effect"] == line["effect"]
    board.ask_desk(deskline.USE)
    assert board.desk_question == (
        "Set /input/3/name to the desk's Guitar? The interface never reports it, Bass was "
        "written last. The app writes /input/3/name; Undo does not take it back.")
    board.answer_desk(True)
    assert board.desk_done == Done("The app wrote the desk's Guitar to /input/3/name", "ok")
    assert wire.render(board.mixer)["/input/3/name"].args == ("Guitar",)


def test_a_name_written_last_is_saved_into_the_desk(tmp_path):
    board, path = _named(tmp_path, {"/input/3/name": ("s", ("Bass",), ""),
                                    "/output/3/loopback": ("i", (1,), "")})
    assert _state(board, "/output/3/loopback") == NEVER
    board.choose_line("/output/3/loopback")
    board.ask_desk(deskline.SAVE)
    assert (board.desk_asked, board.message) == (
        None, "The desk holds the value that was written last already")
    board.choose_line("/input/3/name")
    board.ask_desk(deskline.SAVE)
    assert board.desk_question == (
        "Write Bass, which was written last, into routing.conf as [input:3] name? The desk "
        "says Guitar now; oscmix.service uses the new value once it reads its desk again.")
    board.answer_desk(True)
    board.desk_job.wait(10)
    board.watch_desk(9.0)
    assert path.read_text() == NAMED.replace("name = Guitar", "name = Bass")
    assert _state(board, "/input/3/name") == NEVER


def test_a_name_nobody_noted_is_the_strip_s_where_a_hand_gave_one(tmp_path):
    board, _path = _named(tmp_path, {})
    given = board.mixer.channel("input", 2).name
    assert given == "Guitar DI"
    line = next(row for row in board.desk_rows() if row["path"] == "/input/3/name")
    assert (line["device"], line["state"]) == ("Guitar DI", "written")
    line = next(row for row in board.desk_rows() if row["path"] == "/output/3/loopback")
    assert (line["device"], line["state"], line["label"]) == ("-", "never", "Not reported")
    board.choose_line("/output/3/loopback")
    board.ask_desk(deskline.SAVE)
    assert (board.desk_asked, board.message) == (
        None, "The interface never reports this value, and nobody noted a write of it")


def test_the_desk_s_value_is_one_step_of_the_history_and_undo_takes_it_back():
    board = _board()
    board.choose_line(REFLEVEL)
    board.ask_desk(deskline.USE)
    assert board.desk_question == (
        "Set /output/3/reflevel to the desk's +13dBu? The interface holds +4dBu. The app writes "
        "/output/3/reflevel and /output/4/reflevel; Undo takes it back.")
    assert board.desk_view()["answer"] == "Set on the interface"
    board.answer_desk(True)
    assert board.desk_done == Done("The app wrote the desk's +13dBu to /output/3/reflevel and "
                                   "/output/4/reflevel; Undo takes it back", "ok")
    assert board.message == board.desk_done.words
    assert board.history.undo_label == "/output/3/reflevel from the desk"
    assert wire.render(board.mixer)[REFLEVEL].args == (1,)
    # The list looks again at once, within the second of its last look.
    board.watch_desk(0.5)
    assert _state(board, REFLEVEL) == MATCHES
    board.undo()
    # A key judges the line on what the interface holds at the press.
    board.ask_desk(deskline.SAVE)
    assert board.desk_question.startswith("Write the interface's +4dBu into routing.conf")
    assert _state(board, REFLEVEL) == PINNED
    assert wire.render(board.mixer)[REFLEVEL].args == (0,)


def test_a_question_cancelled_changes_nothing():
    board = _board()
    before = wire.render(board.mixer)
    board.choose_line(REFLEVEL)
    board.ask_desk(deskline.USE)
    board.answer_desk(False)
    assert (board.desk_asked, board.desk_question, board.desk_done) == (None, "", None)
    assert wire.render(board.mixer) == before
    assert board.history.undo_label == ""


def test_an_answer_after_the_mixer_took_the_value_writes_nothing():
    board = _board()
    board.choose_line(REFLEVEL)
    board.ask_desk(deskline.USE)
    board.mixer.channel("output", 1).settings = replace(
        board.mixer.channel("output", 1).settings, reflevel="+13dBu")
    board.answer_desk(True)
    assert board.message == "The app holds the desk's value already and has nothing to write"
    assert (board.desk_done, board.history.undo_label) == (None, "")


@pytest.mark.parametrize(("path", "what", "said"), [
    ("/input/1/gain", deskline.USE, "AutoSet owns this gain: switch AutoSet off first"),
    ("/input/1/stereo", deskline.USE,
     "A link changes the strips: the Stereo key of the strip links and parts them"),
    ("/input/3/hi-z", deskline.USE, "The interface holds the desk's value already"),
    ("/mix/1/playback/1", deskline.SAVE, "The desk says this already"),
    ("/input/1/stereo", deskline.SAVE,
     "/input/1/stereo is made by the route mics-to-phones: change it in the file"),
    ("/input/3/hi-z", deskline.SAVE, "The desk holds the interface's value already"),
    ("/nowhere", deskline.USE, "Press a line of the list first"),
    ("/nowhere", deskline.SAVE, "Press a line of the list first"),
])
def test_a_key_that_cannot_act_says_why_and_asks_nothing(path, what, said):
    board = _board()
    board.choose_line(path)
    board.ask_desk(what)
    assert (board.desk_asked, board.desk_question, board.message) == (None, "", said)


@pytest.mark.parametrize(("what", "said"), [
    (deskline.USE, "A desk is used with no solo and no key of the control room on"),
    (deskline.SAVE,
     "The interface's values are saved with no solo and no key of the control room on"),
])
def test_neither_key_acts_while_a_solo_stands_in_the_mix_s_place(what, said):
    board = _board()
    board.mixer.channel("input", 0).solo = True
    board.choose_line(REFLEVEL)
    board.ask_desk(what)
    assert (board.desk_asked, board.message) == (None, said)


def test_a_send_nobody_knows_of_is_not_saved_and_one_this_app_wrote_is():
    board = _board()
    board.desk_written = dict
    board.watch_desk(5.0)
    board.choose_line("/mix/1/playback/1")
    board.ask_desk(deskline.SAVE)
    assert (board.desk_asked, board.message) == (
        None, "Neither the interface nor this app says what /mix/1/playback/1 holds")
    assert board.desk_view()["line-save"] is False
    board.desk_written = lambda: {"/mix/1/playback/1": ("fi", (-7.5, 0), "")}
    assert board.desk_view()["line-save"] is True
    board.ask_desk(deskline.SAVE)
    assert board.desk_question == (
        "Write level = -7.5 into routing.conf for [route:main-out]? The route follows its "
        "sends; oscmix.service uses it once it reads its desk again.")
    assert board.desk_view()["answer"] == "Save into routing.conf"
    board.answer_desk(True)
    board.desk_job.wait(10)
    board.watch_desk(9.0)
    assert board.desk_done == Done(
        "Example: Saved [route:main-out] level = -7.5 (it was 0.0) into routing.conf; no file "
        "was written", "ok")
    assert [route.level for route in board.found.config.routes] == [-7.5, -4.0, -6.0]


def test_the_interface_s_value_is_not_saved_before_what_was_set_is_read_back():
    board = _board()
    board.choose_line(REFLEVEL)
    board.unheard = True
    board.ask_desk(deskline.SAVE)
    assert (board.desk_asked, board.message) == (
        None, "Set in this app and not read back yet: the interface is being asked, try again")
    # The desk's value on the interface waits for no read.
    board.ask_desk(deskline.USE)
    assert board.desk_asked == (deskline.USE, "routing.conf")


def test_sends_no_one_level_says_leave_the_route_alone():
    board = _board()
    said = {**board.desk_said(), "/output/2/volume": (-20.0,)}
    board.desk_said = lambda: said
    board.watch_desk(5.0)
    board.choose_line("/output/1/volume")
    board.ask_desk(deskline.SAVE)
    assert (board.desk_asked, board.message) == (
        None, "The sends of the route main-out say no one level and pan: change it in the file")


def test_a_volume_with_a_key_of_its_own_is_saved_there_and_not_into_the_route(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING + "\n[route:other]\nplayback = 5/6\noutput = 5/6\nlevel = 0.0\n"
                              "volume = -12.0\n\n[output:5]\nvolume = -20.0\n")
    board = _board()
    said = {"/output/5/volume": (-6.0,), "/output/6/volume": (-6.0,)}
    board.desk_said = lambda: said
    desks = NoDesks()
    desks.current = lambda: Found(load_config(path), "routing.conf", str(path))
    board.desks = desks
    board.watch_desk(5.0)
    board.choose_line("/output/5/volume")
    board.ask_desk(deskline.SAVE)
    assert board.desk_question.startswith(
        "Write the interface's -6.0 into routing.conf as [output:5] volume? The desk says "
        "-20.0 now")
    assert board.line_sends is None


def test_the_service_s_desks_move_a_route_and_say_a_refusal(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    desks = ServiceDesks(lambda: path)
    sends = {"/mix/1/playback/1": (-3.0, 20)}
    assert desks.move("routing.conf", "/mix/1/playback/1", sends) == Done(
        "Saved [route:main] level = -3.0 (it was 0.0), pan = 20 into routing.conf; "
        "oscmix.service uses it once it reads its desk again", "ok")
    assert path.read_text() == ROUTING.replace("level = 0.0\n", "level = -3.0\npan = 20\n")
    assert desks.move("routing.conf", "/mix/1/playback/1", sends) == Done(
        "The route main says it already", "bad")
    assert desks.move("late", "/mix/1/playback/1", sends).tone == "bad"
    assert NoDesks().move("routing.conf", "/mix/1/playback/1", sends).tone == "bad"


def test_the_example_saves_into_its_own_text_and_writes_no_file():
    board = _board()
    board.choose_line(REFLEVEL)
    board.ask_desk(deskline.SAVE)
    assert board.desk_question == (
        "Write the interface's +4dBu into routing.conf as [output:3] reflevel? The desk says "
        "+13dBu now; oscmix.service uses the new value once it reads its desk again.")
    assert board.desk_view()["answer"] == "Save into routing.conf"
    board.answer_desk(True)
    assert board.desk_job is not None
    assert board.desk_view()["busy"] == "Saving into routing.conf…"
    board.desk_job.wait(10)
    board.watch_desk(2.0)
    assert board.desk_done == Done("Example: routing.conf now says [output:3] reflevel = +4dBu "
                                   "(it was +13dBu); no file was written", "ok")
    assert _state(board, REFLEVEL) == MATCHES
    assert "reflevel = +4dBu\n" in board.desks._texts["routing.conf"]
    assert board.desks._texts["late"] == deskexample.EXAMPLE_PROFILE


def test_a_key_waits_for_the_operation_that_runs():
    board = _board()
    board.choose_line(REFLEVEL)
    board.ask_desk(deskline.SAVE)
    board.answer_desk(True)
    board.ask_desk(deskline.USE)
    assert (board.desk_asked, board.message) == (
        None, "The service is still at the last operation")
    board.desk_job.wait(10)


def test_the_view_of_the_chosen_line_and_its_keys():
    board = _board()
    assert {key: board.desk_view()[key] for key in ("line", "line-use", "line-save")} == {
        "line": "", "line-use": False, "line-save": False}
    for path, view in (
            (REFLEVEL, {"line": REFLEVEL, "line-use": True, "line-save": True,
                        "line-effect": deskstate.EFFECTS[PINNED]}),
            ("/input/1/gain", {"line": "/input/1/gain", "line-use": False, "line-save": True,
                               "line-effect": deskstate.EFFECTS[AUTOSET]}),
            ("/output/1/volume", {"line": "/output/1/volume", "line-use": True,
                                  "line-save": True,
                                  "line-effect": deskstate.EFFECTS[REMEMBER]}),
            ("/input/3/hi-z", {"line": "/input/3/hi-z", "line-use": False, "line-save": False,
                               "line-effect": deskstate.EFFECTS[MATCHES]})):
        board.choose_line(path)
        assert {key: board.desk_view()[key] for key in view} == view


def test_the_service_s_desks_save_into_the_file_and_say_a_refusal(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    desks = ServiceDesks(lambda: path)
    assert desks.save("routing.conf", REFLEVEL, (0, "+4dBu")) == Done(
        "Saved [output:3] reflevel = +4dBu into routing.conf (it was +13dBu); oscmix.service "
        "uses it once it reads its desk again", "ok")
    assert path.read_text() == ROUTING.replace("+13dBu", "+4dBu")
    assert desks.save("routing.conf", "/mix/1/playback/1", (-3.0, 0)) == Done(
        "/mix/1/playback/1 is made by the route main, not by a key of the file", "bad")
    assert desks.save("late", "/output/3/reflevel", (0,)).tone == "bad"
    assert desks.save("routing.conf", REFLEVEL, (1, "+4dBu")) == Done(
        "The interface's value of /output/3/reflevel cannot be written: enum name disagrees "
        "with its wire value", "bad")
    assert deskexample.ExampleDesks().save("routing.conf", "/nowhere", (0,)) == Done(
        "/nowhere is not declared by this desk", "bad")
    assert deskview.called("late") == "the profile late"

"""The interface kept as a new profile, as the board gives it: the key, the
proposed name, the refusals, and the profile the service makes of what the
app heard and wrote. No window is involved; the window's part is in
tests/test_app_deskcaptureui.py."""

from datetime import date

import pytest

from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import journal_path, record_written
from oscmix_desk.profiles import load_profile
from oscmix_desk_app import demo, deskcapture, deskops
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.deskcapture import proposed
from oscmix_desk_app.deskkeys import NoDesks
from oscmix_desk_app.deskops import Done, Heard, ServiceDesks

TODAY = "captured-2026-12-12"
NAME = "Fireface UCX II (00000000)"
UNKNOWN = ". No playback send is in it: none was written that the app knows of"


@pytest.fixture(autouse=True)
def one_day(monkeypatch):
    """The app's day. The computer's own changes at midnight, in the middle
    of a long run of the tests."""
    class Day(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 12)
    monkeypatch.setattr(deskcapture, "date", Day)


def _board():
    board = demo.demo_board()
    board.windows.append("desk")
    board.watch_desk(0.0)
    return board


def test_the_proposed_name_is_the_day_and_a_free_number():
    day = date(2026, 12, 12)
    assert proposed(["routing.conf", "late"], day) == "captured-2026-12-12"
    assert proposed(["captured-2026-12-12"], day) == "captured-2026-12-12-2"
    assert proposed(["captured-2026-12-12", "captured-2026-12-12-2"], day) == (
        "captured-2026-12-12-3")


def test_the_key_asks_for_a_name_and_says_what_is_saved():
    board = _board()
    assert board.desk_view()["naming"] is False
    board.ask_capture()
    assert board.capture_name == TODAY
    view = board.desk_view()
    assert (view["naming"], view["profile-name"], view["capture-bad"]) == (True, TODAY, False)
    assert view["capture-note"] == (
        "Save what the interface holds as profiles/%s.conf: every value it reports, the "
        "playback sends and names written last, AutoSet's gains as comments. No file is "
        "replaced." % TODAY)
    board.name_capture("")
    assert board.desk_view()["capture-note"] == (
        "Give the profile a name: letters, digits, dot, dash and underscore")


def test_a_profile_is_saved_once_what_was_set_is_read_back():
    board = _board()
    board.unheard = True
    board.ask_capture()
    board.name_capture("evening")
    board.answer_capture(True)
    assert (board.capture_name, board.capture_note) == (
        "evening",
        "Set in this app and not read back yet: the interface is being asked, try again")
    assert "evening" not in board.desks.names()
    board.unheard = False
    board.answer_capture(True)
    assert (board.capture_name, "evening" in board.desks.names()) == (None, True)


def test_the_example_keeps_its_playback_sends_and_names_too():
    board = _board()
    board.ask_capture()
    board.answer_capture(True)
    assert board.desk_done == Done(
        "Example: captured profile %s; no file was written" % TODAY, "ok")
    text = board.desks._texts[TODAY]
    assert "[route:pb1-2-out1-2]" in text
    guitar = text[text.index("\n[input:3]\n"):]
    assert "\nname = Guitar DI\n" in guitar[:guitar.index("\n\n")]


def test_the_example_keeps_the_profile_and_the_chooser_shows_it():
    board = _board()
    board.desk_written = dict
    board.ask_capture()
    board.name_capture("evening")
    board.answer_capture(True)
    assert board.capture_name is None
    assert board.desk_done == Done(
        "Example: captured profile evening; no file was written" + UNKNOWN, "wait")
    assert board.message == board.desk_done.words
    assert board.desk_choice == "evening"
    board.watch_desk(5.0)
    assert board.desk_names == ["routing.conf", "late", "evening"]
    text = board.desks._texts["evening"]
    assert text.startswith("# Captured by oscmix-session --capture.\n")
    assert "[route:in1-out7-8]" in text
    assert text.count("[route:") == 10
    monitors = text[text.index("\n[output:1]\n"):]
    assert "\nvolume = -12.0\n" in monitors[:monitors.index("\n\n")], (
        "the example's interface holds -12 dB on its monitors")
    assert board.desks.check().files == ("routing.conf", "profiles/late.conf",
                                         "profiles/evening.conf")


def test_cancel_and_escape_keep_nothing():
    board = _board()
    board.ask_capture()
    board.answer_capture(False)
    assert (board.capture_name, board.desk_done) == (None, None)
    assert board.desks.names() == ["routing.conf", "late"]


@pytest.mark.parametrize(("name", "said"), [
    ("my desk", ("'my desk' is not a profile name -- letters, digits, dot, dash and "
                 "underscore, and it may not start with punctuation")),
    ("", ("'' is not a profile name -- letters, digits, dot, dash and underscore, and it may "
          "not start with punctuation")),
    ("late", "Example: profile 'late' exists already; choose another name"),
])
def test_a_name_the_service_refuses_keeps_the_field_with_the_reason(name, said):
    board = _board()
    board.ask_capture()
    board.name_capture(name)
    board.answer_capture(True)
    assert (board.capture_name, board.capture_note, board.message) == (name, said, said)
    view = board.desk_view()
    assert (view["naming"], view["capture-note"], view["capture-bad"]) == (True, said, True)
    board.name_capture("evening")
    assert (board.capture_note, board.desk_view()["capture-bad"]) == ("", False)
    assert board.desks.names() == ["routing.conf", "late"]


def _solo(board):
    board.mixer.channel("input", 0).solo = True


def _unread(board):
    board.example, board.unread = False, True


def _waiting(board):
    board.example, board.presence = False, "waiting"


def _busy(board):
    board.choose_line("/output/3/reflevel")
    board.ask_desk("save-line")
    board.answer_desk(True)


@pytest.mark.parametrize(("state", "said"), [
    (_solo, ("The interface is saved as a profile with no solo and no key of the control "
             "room on")),
    (_unread, "The interface is saved as a profile once it was read"),
    (_waiting, "The interface is saved as a profile once the operation that sets it is over"),
    (_busy, "The service is still at the last operation"),
])
def test_the_key_says_why_it_cannot_ask(state, said):
    board = _board()
    state(board)
    assert board.desk_view()["capture-ok"] is False
    board.ask_capture()
    assert (board.capture_name, board.message) == (None, said)
    if board.desk_job is not None:
        board.desk_job.wait(10)


def test_a_solo_set_while_the_name_is_typed_refuses_the_save():
    board = _board()
    board.ask_capture()
    _solo(board)
    board.answer_capture(True)
    assert board.capture_name is None
    assert board.message == deskcapture.CAPTURED_IN
    assert board.desks.names() == ["routing.conf", "late"]


def test_one_question_at_a_time():
    board = _board()
    board.ask_desk("reload")
    assert board.desk_question != ""
    board.ask_capture()
    assert (board.desk_asked, board.desk_question, board.capture_name) == (None, "", TODAY)
    board.ask_desk("reload")
    assert board.capture_name is None
    assert board.desk_asked == ("reload", "routing.conf")


ROUTING = "[device]\nname = Fireface UCX II\n"
#: The backend says how it links the playback channels; the app wrote one
#: playback send and an output's volume, which the interface reports too.
SAID = {"/output/1/stereo": (1,), "/output/2/stereo": (1,), "/output/3/volume": (-20.0,),
        "/playback/1/stereo": (1,), "/playback/2/stereo": (1,)}
TOOK = {"/mix/1/playback/1": ("fi", (-3.0, 0), "2026-12-12T18:00:00.000000Z"),
        "/output/3/volume": ("f", (-5.0,), "2026-12-12T18:00:00.000000Z")}


def test_the_service_s_desks_keep_what_the_app_heard_and_wrote(tmp_path, capsys):
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    desks = ServiceDesks(lambda: path)
    assert desks.capture("evening", Heard(SAID, NAME, TOOK)) == Done(
        "Captured profiles/evening.conf: a switch to it makes it the desk in effect", "ok")
    profile = load_profile("evening", path)
    assert [s.value for s in profile.channels
            if (s.family, s.channel, s.option) == ("output", 3, "volume")] == [-20.0]
    playback = [(route.source, route.output, route.level) for route in profile.routes
                if route.playback]
    assert playback == [(("playback", (1, 2)), (1, 2), -3.0)]
    assert "the desktop app's writes and the backend's playback links" in (
        tmp_path / "profiles/evening.conf").read_text()
    assert desks.capture("evening", Heard(SAID, NAME, {})).words.startswith(
        "Profile 'evening' already exists (")
    assert desks.capture("other", Heard(SAID, NAME, {})) == Done(
        "Captured profiles/other.conf: a switch to it makes it the desk in effect" + UNKNOWN,
        "wait")
    assert capsys.readouterr().err == "", "the service's warnings stay out of stderr"


def test_captured_mic_is_one_centred_send_with_independent_inputs(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    said = {**SAID, "/input/1/stereo": (0,), "/input/2/stereo": (0,),
            "/output/7/stereo": (1,), "/output/8/stereo": (1,),
            "/mix/7/input/1": (-12., 0), "/mix/7/input/2": (float("-inf"), 0)}
    done = ServiceDesks(lambda: path).capture("voice", Heard(said, NAME, TOOK))
    assert done.tone == "ok"
    mic, = [route for route in load_profile("voice", path).routes if route.input]
    assert (mic.input, mic.output, mic.level, mic.pan) == ((1,), (7, 8), -12., 0)


def test_the_backend_s_links_stand_over_an_older_journal_s(tmp_path, monkeypatch):
    monkeypatch.setenv("OSCMIX_LOCK_DIR", str(tmp_path))
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    # The service once parted playback 1/2 and sent playback 1 alone; the
    # backend links them now, and the app sent the pair since.
    assert record_written(journal_path(path, lock_key("2a39:3fd9", "00000000")), {
        "/playback/1/stereo": ("i", (0,)), "/playback/2/stereo": ("i", (0,)),
        "/mix/1/playback/1": ("fi", (-20.0, 0))}, now=1000.0)
    assert ServiceDesks(lambda: path).capture("evening", Heard(SAID, NAME, TOOK)).tone == "ok"
    assert [(route.source, route.output, route.level)
            for route in load_profile("evening", path).routes if route.playback] == [
        (("playback", (1, 2)), (1, 2), -3.0)]


def test_a_desk_that_does_not_load_saves_no_profile(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text("[route:x]\noutput = 99\ninput = 1\n")
    done = ServiceDesks(lambda: path).capture("evening", Heard(SAID, NAME, {}))
    assert done.tone == "bad"
    assert not (tmp_path / "profiles").exists()


def test_no_desks_save_no_profile():
    assert NoDesks().capture("evening", Heard({}, "", {})) == Done(
        "No desk is known to this window", "bad")


def test_the_desk_menu_line_opens_the_window_with_the_name_asked_for():
    board = demo.demo_board()
    commands = Commands(board)
    desk = next(found for found in commands.menus() if found["title"] == "Desk")
    line = next(item for item in desk["items"]
                if item.get("label") == "Save the interface as a profile…")
    commands.run(line["command"], line["argument"])
    assert "desk" in board.windows
    assert board.capture_name == TODAY


@pytest.mark.parametrize(("told", "words", "tone"), [
    ([], "Captured profiles/x.conf: a switch to it makes it the desk in effect", "ok"),
    ([("incomplete export: /mix/3/input/5: pan, balance or channel pairing is not "
       "expressible as a route; omitted")],
     ("Captured profiles/x.conf: a switch to it makes it the desk in effect. 1 input cell of "
      "the mix is left out, as no route says it: a switch to it silences it"), "wait"),
    (["incomplete export: /mix/3/input/5: pan; omitted",
      "incomplete export: /mix/3/playback/5: pan; omitted"],
     ("Captured profiles/x.conf: a switch to it makes it the desk in effect. 1 input cell "
      "of the mix is left out, as no route says it: a switch to it silences it. The head of "
      "the file names what else it leaves out"), "wait"),
    (["incomplete export: /output/3/volume: out of range; omitted",
      "the interface named no serial, so its write journal is unknown"],
     ("Captured profiles/x.conf: a switch to it makes it the desk in effect. The head of "
      "the file names what it leaves out"), "wait"),
])
def test_what_a_capture_came_to_names_what_a_switch_to_it_does(told, words, tone):
    assert deskops.captured_done("x", told) == Done(words, tone)

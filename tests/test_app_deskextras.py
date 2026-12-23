"""What the interface holds and the desk does not say, as the board gives it:
the page's filters and lines, what a chosen line stands for, the question,
and the addition through the service. No window is involved; the window's
part is in tests/test_app_deskextrasui.py."""

import pytest

from oscmix_desk.deskadd import Extra
from oscmix_desk_app import demo, deskextras, deskops
from oscmix_desk_app.deskextras import ADD, EVERY
from oscmix_desk_app.deskkeys import NoDesks
from oscmix_desk_app.deskops import Done, Heard, ServiceDesks

HEADROOM = "/input/1/autolevel/headroom"
APP, ROUTES, INPUTS, OUTPUTS, OTHERS = range(5)


def _board(which=APP):
    board = demo.demo_board()
    board.windows.append("desk")
    board.watch_desk(0.0)
    board.page_desk(3)
    board.filter_extras(which)
    return board


def _line(board, path):
    return next(row for row in board.desk_rows() if row["path"] == path)


def _add(board, at):
    board.answer_desk(True)
    board.desk_job.wait(10)
    board.watch_desk(at)
    return board.desk_done


@pytest.mark.parametrize(("section", "kept"), [
    ("route:main", "route"), ("playback:3", "route"), ("input:1", "input"),
    ("eq:input:3", "input"), ("output:1", "output"), ("roomeq:output:4", "output"),
    ("reverb", "other"), ("clock", "other"),
])
def test_an_addition_stands_under_one_filter(section, kept):
    assert deskextras.kind(Extra((section,), (), ())) == kept


def test_a_link_this_app_wrote_picks_no_send_of_the_pair():
    send = Extra(("route:in5-6-out1-2",), (("input", "5/6"), ("output", "1/2"), ("level", "0.0")),
                 ("/input/5/stereo", "/output/1/stereo", "/mix/1/input/5"))
    assert deskextras.picked([send], "app", ["/input/5/stereo"]) == []
    assert deskextras.picked([send], "app", ["/input/5/stereo", "/mix/1/input/5"]) == [send]


def test_only_the_playback_channels_are_known_from_the_app_s_own_writes():
    took = {"/mix/1/playback/1": ("fi", (-7.5, 0), ""), "/input/1/gain": ("f", (12.0,), ""),
            "/input/2/gain": ("f", (12.0,), "")}
    assert deskops.held(Heard({"/input/2/gain": (3.0,)}, "", took)) == {
        "/mix/1/playback/1": (-7.5, 0), "/input/2/gain": (3.0,)}


def test_the_filters_part_all_that_the_desk_does_not_say():
    board = _board()
    shown = []
    for which in (ROUTES, INPUTS, OUTPUTS, OTHERS):
        board.filter_extras(which)
        assert board.desk_view()["add-filter"] == which
        shown += board.picked_extras()
    assert sorted(shown, key=str) == sorted(board.extras, key=str)
    assert len(shown) > 2000


def test_a_section_has_a_head_and_a_line_for_each_key():
    board = _board(INPUTS)
    assert board.desk_rows()[:2] == [
        {"head": True, "title": "[autolevel:input:1] \u00b7 4", "path": "[autolevel:input:1]",
         "desk": "", "device": "", "state": "", "label": "", "effect": ""},
        {"head": False, "title": "", "path": "/input/1/autolevel", "desk": "enabled",
         "device": "false", "state": "adds", "label": "Not in the desk \u00b7 REMEMBER",
         "effect": "Once it is in the desk, a start and a switch write it; a reload leaves "
                   "what a hand set."}]
    board.filter_extras(OTHERS)
    line = _line(board, "/clock/source")
    assert (line["desk"], line["device"], line["label"], line["effect"]) == (
        "source", "Internal", "Not in the desk \u00b7 PIN",
        "Once it is in the desk, a reload writes it again.")


def test_a_line_says_what_the_desk_s_own_pins_make_of_it(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text("[device]\nname = Fireface UCX II\n\n[pin]\ninput.gain = remember\n")
    board = _board(INPUTS)
    assert _line(board, "/input/3/gain")["label"].endswith("PIN")
    board.desks = ServiceDesks(lambda: path)
    board.watch_desk(3.0)
    assert _line(board, "/input/3/gain")["label"].endswith("REMEMBER")


def test_a_route_is_one_line_with_its_level_and_pan():
    board = _board(ROUTES)
    line = _line(board, "[route:in3-out1-2]")
    assert (line["head"], line["desk"], line["device"], line["label"]) == (
        False, "", "-9.0 dB", "Input 3 to output 1/2")
    said = {**board.desk_said(), "/mix/1/input/3": (-9.0, 40)}
    board.desk_said = lambda: said
    board.watch_desk(3.0)
    assert _line(board, "[route:in3-out1-2]")["device"] == "-9.0 dB, pan 40"


def test_the_first_filter_keeps_what_this_app_set():
    board = _board()
    assert (board.desk_rows(), board.desk_view()["empty"]) == (
        [], deskextras.NONE["app"])
    assert board.desk_view()["empty"].startswith("Nothing this app has set is missing")
    board.mixer.channel("input", 2).gain = 20
    assert board.watch_desk(3.0) is True
    assert board.watch_desk(4.5) is False
    # One line needs no head that stands for all.
    assert [row["path"] for row in board.desk_rows()] == ["[input:3]", "/input/3/gain"]
    board.mixer.channel("playback", 1).mute = True
    board.watch_desk(6.0)
    assert board.desk_rows()[0] == {
        "head": True, "title": "All that this app has set \u00b7 2", "path": EVERY,
        "desk": "", "device": "", "state": "", "label": "", "effect": ""}
    assert [(row["path"], row["title"], row["desk"], row["device"], row["label"])
            for row in board.desk_rows()[1:]] == [
        ("[playback:3]", "", "mute", "on", "Playback pair muted"),
        ("[input:3]", "[input:3] \u00b7 1", "", "", ""),
        ("/input/3/gain", "", "gain", "20.0", "Not in the desk \u00b7 PIN")]
    assert board.desk_view()["empty"] == ""


@pytest.mark.parametrize(("which", "line", "count", "question", "done"), [
    (INPUTS, HEADROOM, 1,
     "Add headroom = 6.0 under [autolevel:input:1] to routing.conf?",
     "Added [autolevel:input:1] headroom = 6.0 to routing.conf"),
    (INPUTS, "[autolevel:input:1]", 4, "Add 4 values to [autolevel:input:1] of routing.conf?",
     "Added 4 entries to routing.conf"),
    (ROUTES, "[route:in3-out1-2]", 1,
     "Add a route to routing.conf: Input 3 to output 1/2 at -9.0 dB?",
     "Added [route:in3-out1-2] to routing.conf"),
    (APP, "[playback:3]", 1,
     "Add mute = true under [playback:3] and [playback:4] to routing.conf?",
     "Added [playback:3] mute = true to routing.conf"),
    (APP, EVERY, 2, "Add 2 values and routes to routing.conf?",
     "Added 2 entries to routing.conf"),
])
def test_a_chosen_line_is_asked_about_and_added(which, line, count, question, done):
    board = _board(which)
    if which == APP:
        board.mixer.channel("input", 2).gain = 20
        board.mixer.channel("playback", 1).mute = True
        board.watch_desk(3.0)
    before = len(board.extras)
    assert board.desk_view()["line-save"] is False
    board.choose_line(line)
    view = board.desk_view()
    assert (view["line"], view["line-use"], view["line-save"]) == (line, False, True)
    board.ask_desk(ADD)
    assert board.desk_question.startswith(question + " ")
    assert board.desk_question.endswith("once it reads its desk again.")
    view = board.desk_view()
    assert (view["answer"], view["question"], view["free"]) == (
        "Add to routing.conf", board.desk_question, False)
    assert _add(board, 9.0) == Done("Example: %s; no file was written" % done, "ok")
    assert len(board.extras) == before - count
    view = board.desk_view()
    assert (view["line"], view["line-save"]) == ("", False)


def test_a_cancelled_question_adds_nothing():
    board = _board(INPUTS)
    board.choose_line(HEADROOM)
    board.ask_desk(ADD)
    board.answer_desk(False)
    assert (board.desk_asked, board.desk_question, board.desk_job) == (None, "", None)
    assert "headroom" not in board.desks.text("routing.conf")[0].text


def test_the_key_says_what_it_lacks():
    board = _board(INPUTS)
    board.ask_desk(ADD)
    assert board.message == "Press a line of the list or the head of a section first"
    board.choose_line(HEADROOM)
    # A line chosen under one filter is not added under another.
    board.filter_extras(OUTPUTS)
    board.ask_desk(ADD)
    assert board.message == "Press a line of the list or the head of a section first"
    board.filter_extras(INPUTS)
    assert board.desk_view()["line"] == ""
    board.choose_line(HEADROOM)
    board.mixer.channel("input", 0).solo = True
    board.ask_desk(ADD)
    assert (board.desk_asked, board.message) == (
        None, "The interface's values are saved with no solo and no key of the control room on")


def test_the_question_is_of_what_the_interface_holds_now():
    board = _board(INPUTS)
    board.choose_line(HEADROOM)
    said = {**board.desk_said(), HEADROOM: (9.0,)}
    board.desk_said = lambda: said
    # No look since: the list would follow within a second.
    board.ask_desk(ADD)
    assert board.desk_question.startswith("Add headroom = 9.0 under ")
    assert board.adding[0].options == (("headroom", "9.0"),)


def test_nothing_is_added_before_what_was_set_is_read_back():
    board = _board(INPUTS)
    board.choose_line(HEADROOM)
    board.watch_desk(40.0)
    board.unheard = True
    # The window hears of it at the next look, though nothing else changed.
    assert [board.watch_desk(now) for now in (50.0, 60.0)] == [True, False]
    assert board.desk_view()["sum"] == "Reading back what this app has set\u2026"
    board.filter_extras(0)
    assert board.desk_view()["empty"] == "Reading back what this app has set\u2026"
    board.filter_extras(INPUTS)
    board.choose_line(HEADROOM)
    board.ask_desk(ADD)
    assert (board.desk_asked, board.message) == (
        None, "Set in this app and not read back yet: the interface is being asked, try again")
    board.unheard = False
    board.ask_desk(ADD)
    assert board.desk_asked == (ADD, "routing.conf")


def test_before_the_first_read_the_page_is_empty_and_says_why():
    board = _board(INPUTS)
    board.desk_read = lambda: False
    board.watch_desk(3.0)
    board.choose_line(HEADROOM)
    assert (board.extras, board.desk_rows(), board.desk_view()["empty"]) == (
        (), [], "The interface has not been read")
    board.ask_desk(ADD)
    assert board.message == "The interface has not been read"


def test_what_no_route_can_say_is_counted_under_the_list():
    board = _board(ROUTES)
    assert board.desk_view()["line-effect"] == (
        "3 sends of the mix fit no route of this desk: Save as profile keeps or names them.")
    board.filter_extras(INPUTS)
    assert board.desk_view()["line-effect"] == (
        "Press a line, or the head of a section for all of it.")
    board.choose_line("[autolevel:input:1]")
    assert board.desk_view()["line-effect"] == (
        "4 entries chosen. Add writes them into the desk's file.")
    board.choose_line(HEADROOM)
    assert board.desk_view()["line-effect"] == (
        "One entry chosen. Add writes it into the desk's file.")
    board.filter_extras(APP)
    board.unsaid = 1
    assert board.desk_view()["line-effect"] == (
        "1 send of the mix fits no route of this desk: Save as profile keeps or names it.")


def test_an_empty_page_says_why():
    board = _board()
    board.extras, board.unsaid = (), 0
    for which in (APP, ROUTES, INPUTS, OUTPUTS, OTHERS):
        board.filter_extras(which)
        assert board.desk_view()["empty"], which
    board.desks = ServiceDesks(lambda: None)
    board.watch_desk(3.0)
    assert board.found.config is None
    assert board.desk_view()["empty"] == board.found.note != ""


def test_only_a_change_of_what_a_desk_can_say_is_read_again(monkeypatch):
    board = _board(INPUTS)
    asked = []
    real = deskextras.undeclared

    def counted(config, seen, written):
        asked.append(len(seen))
        return real(config, seen, written)
    monkeypatch.setattr(deskextras, "undeclared", counted)
    said = dict(board.desk_said())
    board.desk_said = lambda: said
    board.watch_desk(3.0)
    asked.clear()
    said |= {"/hardware/dspload": (55,), "/durec/position": (12,)}
    board.watch_desk(6.0)
    assert asked == []
    said["/input/1/gain"] = (12.0,)
    board.watch_desk(9.0)
    assert len(asked) == 1


def test_a_choice_on_another_page_stays_that_page_s():
    board = _board(INPUTS)
    board.choose_line(HEADROOM)
    board.page_desk(0)
    assert board.desk_view()["line"] == ""
    board.choose_line("/output/3/reflevel")
    board.page_desk(3)
    assert board.desk_view()["line"] == HEADROOM


def test_the_service_s_desks_add_to_the_file_and_say_a_refusal(tmp_path):
    path = tmp_path / "routing.conf"
    text = "[device]\nname = Fireface UCX II\n"
    path.write_text(text)
    desks = ServiceDesks(lambda: path)
    gain = (Extra(("input:1",), (("gain", "40.0"),), ("/input/1/gain",)),)
    assert desks.add("routing.conf", gain) == Done(
        "Added [input:1] gain = 40.0 to routing.conf; oscmix.service uses it once it reads its "
        "desk again", "ok")
    assert path.read_text() == text + "\n[input:1]\ngain = 40.0\n"
    assert desks.add("routing.conf", gain).tone == "bad"
    assert desks.add("late", gain).tone == "bad"
    assert NoDesks().add("routing.conf", gain).tone == "bad"

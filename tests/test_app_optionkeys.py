"""The clock and the hardware options as a hand sets them in the device
window, and the desk's value of one from the Desk window: what is asked
first, what goes out, and that the interface confirms it. The window's
part is in tests/test_app_optionsui.py.
"""

import pytest
from app_session import Scene, dump

from oscmix_desk.devices import UCX2
from oscmix_desk_app import demo, deskline, device, windowviews
from oscmix_desk_app.deskops import Done, ServiceDesks
from oscmix_desk_app.link import Event

SOURCE, OPTICAL, MIX, LOCK = ("/clock/source", "/hardware/opticalout", "/hardware/ccmix",
                              "/hardware/lockkeys")
SAID = {
    SOURCE: (0, "Internal"), "/clock/wckout": (0,), "/clock/wckterm": (0,),
    "/clock/wcksingle": (0,), OPTICAL: (0, "ADAT"), "/hardware/spdifout": (0, "Consumer"),
    "/hardware/ccmode": (1,), MIX: (0, "TotalMix App"), "/hardware/standalonearc": (2, "Normal"),
    "/hardware/standalonemidi": (0,), LOCK: (0, "Off"), "/hardware/remapkeys": (0,),
    "/hardware/dspvers": (36,), "/hardware/dspload": (27,),
}


def connected():
    scene = Scene()
    scene.connect({**dump(), **SAID})
    assert scene.line.written == []
    return scene


def held(board, path):
    return next(line["text"] for card in windowviews.device_facts(board).values()
                for line in card if line["path"] == path)


def test_what_a_hand_can_set_is_what_the_desk_s_file_can_and_no_more():
    declared = {row.template for row in UCX2.registers
                if row.template.startswith(("/clock/", "/hardware/"))}
    told = {"/clock/samplerate", "/hardware/ccmode", "/hardware/dspvers", "/hardware/dspload"}
    assert set(device.SETTABLE) == declared - told
    assert len(device.SETTABLE) == 11


@pytest.mark.parametrize("path", device.SETTABLE)
def test_every_option_goes_out_once_as_its_place_and_is_no_step_of_the_history(path):
    scene = connected()
    place = 1
    scene.board.pick_option(path, place)
    scene.board.answer_option(True)     # where nothing was asked it answers nothing
    scene.session.flush()
    assert scene.line.written == [(path, "i", (place,))]
    assert scene.board.history.undo_label == ""
    assert scene.board.message.endswith(": " + device.words(path)[place])
    scene.session.flush()
    assert len(scene.line.written) == 1


def test_the_window_shows_a_value_once_it_went_out_and_the_interface_is_asked_to_confirm_it():
    scene = connected()
    scene.board.pick_option(LOCK, 2)
    scene.session.flush()
    assert held(scene.board, LOCK) == "Off"
    assert scene.board.capture_refusal() == ""
    scene.line.went()
    assert scene.session.tick() is True
    assert held(scene.board, LOCK) == "All"
    assert scene.board.device[LOCK] == (2, "All")
    # Nothing is kept as a profile while it is only the app that says so.
    assert scene.board.capture_refusal() == (
        "Waiting for the interface to confirm an option. Use Read again if needed.")
    scene.pass_time(0.4)
    assert scene.line.reads == 0
    scene.pass_time(0.2)
    assert scene.line.reads == 1
    scene.line.say({LOCK: (2, "All")})
    scene.session.tick()
    assert scene.board.capture_refusal() == ""
    scene.pass_time(2.0)
    assert scene.line.reads == 1


def test_what_the_interface_says_after_the_write_is_what_the_window_shows():
    scene = connected()
    scene.board.pick_option(LOCK, 2)
    scene.session.flush()
    scene.settle()
    scene.line.say({LOCK: (1, "Keys")})
    scene.session.tick()
    assert held(scene.board, LOCK) == "Keys"


def test_an_option_the_interface_refuses_stays_what_it_was():
    scene = connected()
    scene.board.pick_option(LOCK, 2)
    scene.session.flush()
    scene.line.events.append(Event("refused", LOCK))
    scene.session.tick()
    assert scene.board.message == "The interface did not take /hardware/lockkeys"
    assert held(scene.board, LOCK) == "Off"
    scene.pass_time(2.0)
    assert scene.line.reads == 0


@pytest.mark.parametrize(("path", "place", "question"), [
    (SOURCE, 4, ("Take the clock from Optical? Without a clock at that input the sound stops or "
                 "crackles until another source is chosen.")),
    (OPTICAL, 1, ("Send SPDIF at the optical output? What is connected there has to take that "
                  "format.")),
    (MIX, 3, ("Play by the preset 20ch? The interface then maps the playback channels by itself, "
              "and the playback sends set here may not act.")),
])
def test_a_value_that_can_stop_the_sound_is_asked_about_first(path, place, question):
    scene = connected()
    scene.board.pick_option(path, place)
    assert scene.board.option_question() == question
    assert windowviews.device_window(scene.board)["question"] == question
    scene.board.answer_option(False)
    assert scene.board.option_question() == ""
    scene.board.answer_option(True)
    scene.session.flush()
    assert scene.line.written == []
    scene.board.pick_option(path, place)
    scene.board.answer_option(True)
    scene.session.flush()
    assert scene.line.written == [(path, "i", (place,))]


def test_only_these_three_are_asked_about_and_the_way_back_is_not():
    asked = {path for path in device.SETTABLE for place in range(len(device.words(path)))
             if device.question(path, place)}
    assert asked == {SOURCE, OPTICAL, MIX}
    assert [device.question(path, 0) for path in asked] == ["", "", ""]


def test_a_question_the_interface_has_answered_meanwhile_is_over():
    scene = connected()
    scene.board.pick_option(SOURCE, 2)
    scene.line.say({SOURCE: (2, "SPDIF")})
    scene.session.tick()
    assert scene.board.option_question() == ""
    scene.board.answer_option(True)
    scene.session.flush()
    assert scene.line.written == []


def test_another_press_takes_the_place_of_the_question():
    scene = connected()
    scene.board.pick_option(SOURCE, 2)
    scene.board.pick_option("/clock/wckout", 1)
    assert scene.board.option_question() == ""
    scene.board.answer_option(True)
    scene.session.flush()
    assert scene.line.written == [("/clock/wckout", "i", (1,))]


@pytest.mark.parametrize(("path", "place", "why"), [
    ("/clock/samplerate", 1, "The interface has no such value"),
    ("/hardware/ccmode", 0, "The interface has no such value"),
    ("/hardware/dspvers", 0, "The interface has no such value"),
    (SOURCE, 5, "The interface has no such value"),
    (SOURCE, -1, "The interface has no such value"),
])
def test_what_the_interface_does_not_take_is_not_sent(path, place, why):
    scene = connected()
    scene.board.pick_option(path, place)
    scene.session.flush()
    assert (scene.board.message, scene.line.written) == (why, [])


def test_the_value_that_holds_is_not_sent_again():
    scene = connected()
    scene.board.pick_option(LOCK, 0)
    scene.session.flush()
    assert (scene.line.written, scene.board.message) == ([], "")


def test_an_option_the_interface_has_not_reported_is_not_set():
    scene = Scene()
    scene.connect()
    scene.board.pick_option(SOURCE, 0)
    scene.session.flush()
    assert scene.board.message == "Clock source: the interface has not reported it"
    assert scene.line.written == []


def test_nothing_is_set_or_asked_without_an_interface_or_while_the_desk_holds_it():
    scene = connected()
    scene.board.pick_option(SOURCE, 2)
    scene.line.events.append(Event("busy", ""))
    scene.session.tick()
    assert scene.board.option_question() == ""
    scene.board.pick_option(LOCK, 1)
    assert scene.board.message == "The interface is not ready yet"
    scene.line.events.append(Event("absent", "gone"))
    scene.session.tick()
    scene.board.pick_option(LOCK, 1)
    assert scene.board.message == "No interface to command"
    scene.session.flush()
    assert scene.line.written == []


def test_the_example_desk_takes_an_option_itself():
    board = demo.demo_board()
    board.pick_option(LOCK, 1)
    assert held(board, LOCK) == "Keys"
    assert board.device[LOCK] == (1, "Keys")
    board.pick_option(SOURCE, 1)
    assert held(board, SOURCE) == "Internal"
    board.answer_option(True)
    assert held(board, SOURCE) == "Word Clock"
    assert board.orders == []


# -- the desk's value, from the Desk window ------------------------------

def pinned(scene, tmp_path, text):
    """The Desk window over a desk that pins an option."""
    (tmp_path / "routing.conf").write_text("[route:main]\nplayback = 1/2\noutput = 1/2\n" + text)
    scene.board.desks = ServiceDesks(lambda: tmp_path / "routing.conf")
    scene.board.windows.append("desk")
    scene.board.watch_desk(0.0)
    return scene.board


def test_the_desk_s_value_of_an_option_goes_out_after_its_own_question(tmp_path):
    scene = connected()
    board = pinned(scene, tmp_path, "[clock]\nsource = SPDIF\n")
    board.choose_line(SOURCE)
    board.ask_desk(deskline.USE)
    assert board.desk_question == (
        "Set /clock/source to the desk's SPDIF? The interface holds Internal. It acts at once, "
        "and Undo does not take it back. Without a clock at that input the sound stops or "
        "crackles until another source is chosen.")
    board.answer_desk(True)
    assert board.desk_done == Done("The app wrote the desk's SPDIF to /clock/source", "ok")
    scene.session.flush()
    assert scene.line.written == [(SOURCE, "i", (2,))]
    assert board.history.undo_label == ""


def test_the_desk_s_value_of_an_option_does_not_wait_for_a_solo_to_end(tmp_path):
    scene = connected()
    board = pinned(scene, tmp_path, "[hardware]\nlockkeys = All\n")
    board.mixer.channel("input", 0).solo = True
    board.choose_line(LOCK)
    board.ask_desk(deskline.USE)
    assert board.desk_question == (
        "Set /hardware/lockkeys to the desk's All? The interface holds Off. It acts at once, and "
        "Undo does not take it back.")
    board.answer_desk(True)
    assert board.orders[0][:3] == (LOCK, "i", (2,))


def test_the_desk_s_value_of_an_option_is_not_sent_to_an_interface_that_went_meanwhile(tmp_path):
    scene = connected()
    board = pinned(scene, tmp_path, "[hardware]\nlockkeys = All\n")
    board.choose_line(LOCK)
    board.ask_desk(deskline.USE)
    board.presence = "waiting"
    board.answer_desk(True)
    assert (board.orders, board.desk_done) == ([], None)
    assert board.message == "The interface is not ready yet"

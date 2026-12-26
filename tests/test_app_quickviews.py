"""What the effects panel and the control room panel show for the board:
every text and every position. No window is involved.
"""

import pytest

from oscmix_desk_app import demo, panels, quickviews
from oscmix_desk_app.controlroom import ControlRoom
from oscmix_desk_app.effects import Reverb


@pytest.fixture
def board():
    return demo.demo_board()


def test_the_effects_panel_shows_both_effects_of_the_example(board):
    view = quickviews.effects_view(board)
    assert (view["reverb_on"], view["reverb_type"], view["reverb_at"]) == (
        True, "Medium Room", 1)
    assert (view["echo_on"], view["echo_type"], view["echo_at"]) == (False, "Stereo Echo", 0)
    assert view["reverb1"] == {
        "path": "reverb.roomscale", "name": "Reverb room scale", "caption": "Room scale",
        "unit": "", "text": "1.00", "value": "1.00", "position": pytest.approx(0.2)}
    assert view["reverb2"] == {
        "path": "reverb.predelay", "name": "Reverb pre-delay", "caption": "Pre-delay",
        "unit": "ms", "text": "18", "value": "18 ms", "position": pytest.approx(18 / 999)}
    assert [view["reverb%d" % number]["caption"] for number in (3, 4, 5)] == [
        "Low cut", "High cut", "Smooth"]
    assert view["reverb4"]["position"] == pytest.approx(0.6532, abs=0.0001)
    assert view["reverb_volume"] == {
        "path": "reverb.volume", "name": "Reverb volume", "caption": "Volume", "unit": "dB",
        "text": "\u22126.0", "value": "\u22126.0 dB", "position": pytest.approx(59 / 71)}
    assert view["echo_delay"] == {
        "path": "echo.delay", "name": "Echo delay", "caption": "Delay", "unit": "s",
        "text": "0.420", "value": "0.420 s", "position": pytest.approx(0.21)}
    assert (view["echo_feedback"]["text"], view["echo_volume"]["text"]) == ("35", "\u221212.0")
    assert len(view) == 15


def test_the_knobs_of_the_reverb_follow_its_type(board):
    board.pick_effect("reverb.type", 14)
    view = quickviews.effects_view(board)
    assert [view["reverb%d" % number]["name"] for number in range(1, 6)] == [
        "Reverb time", "Reverb pre-delay", "Reverb low cut", "Reverb high cut",
        "Reverb high damp"]
    assert (view["reverb1"]["text"], view["reverb1"]["value"]) == ("1.2", "1.2 s")
    assert view["reverb5"]["text"] == "8k"


def test_a_type_the_app_does_not_know_is_shown_and_marks_no_choice(board):
    board.mixer.reverb = Reverb(kind="Cathedral")
    view = quickviews.effects_view(board)
    assert (view["reverb_type"], view["reverb_at"]) == ("Cathedral", -1)


def test_the_control_room_shows_both_volumes_and_its_keys(board):
    assert quickviews.room_view(board) == {
        "has_main": True,
        "main": {"index": 0, "name": "Control room main volume", "text": "\u221212.0",
                 "value": "\u221212.0 dB", "position": pytest.approx(0.5008, abs=0.0001)},
        "main_name": "Monitors (1/2)", "main_short": "Monitors", "main_at": 0,
        "has_phones": True,
        "phones": {"index": 3, "name": "Control room phones volume", "text": "\u221218.0",
                   "value": "\u221218.0 dB", "position": pytest.approx(0.3978, abs=0.0001)},
        "phones_name": "Phones (7/8)",
        "dim": False, "dim_text": "Dim \u221220", "recalled": False,
        "recall_text": "Recall \u221218", "mono": False, "muteenable": True,
        # The four the app does itself: off, and lacking nothing.
        "speakerb": False, "speakerb_needs": "", "extinput": False, "extinput_needs": "",
        "mutefx": False, "mutefx_needs": "", "talkback": False, "talkback_needs": "",
    }


def test_without_a_main_out_its_knob_has_nothing_to_show(board):
    board.pick_main(10)
    view = quickviews.room_view(board)
    assert (view["has_main"], view["main_name"], view["main_at"]) == (False, "None", 10)
    assert view["main"] == {"index": 0, "name": "Control room main volume", "text": "\u2014",
                            "value": "no output", "position": 0.0}
    assert view["recalled"] is False
    assert view["has_phones"] is True


def test_the_phones_on_the_main_out_have_no_knob_of_their_own(board):
    board.pick_main(3)
    view = quickviews.room_view(board)
    assert (view["main_name"], view["has_phones"], view["phones_name"]) == (
        "Phones (7/8)", False, "")


def test_recall_is_lit_while_the_main_out_stands_at_its_volume(board):
    board.press_room("recall")
    assert quickviews.room_view(board)["recalled"] is True
    board.step_fader("output", 0, 1)
    assert quickviews.room_view(board)["recalled"] is False


def test_the_keys_name_the_reduction_and_the_volume_they_stand_for(board):
    board.mixer.room = ControlRoom(mainout=0, dimreduction=-17.5, recallvolume=0.0)
    view = quickviews.room_view(board)
    assert (view["dim_text"], view["recall_text"]) == ("Dim \u221217.5", "Recall 0")


def test_the_main_out_is_chosen_among_the_outputs_and_none(board):
    assert quickviews.main_choices(board) == [
        "Monitors (1/2)", "Out 3/4 (3/4)", "Speakers B (5/6)", "Phones (7/8)", "SPDIF (9/10)",
        "AES (11/12)", "Stream (13/14)", "ADAT 3/4 (15/16)", "ADAT 5/6 (17/18)",
        "ADAT 7/8 (19/20)", "None"]


def test_the_strips_of_the_main_out_and_the_phones_are_marked(board):
    roles = [view["role"] for view in panels.strip_views(board, "output")]
    assert roles == ["MAIN", "", "SPK B", "PH", "", "", "", "", "", ""]
    assert {view["role"] for row in ("input", "playback")
            for view in panels.strip_views(board, row)} == {""}
    board.pick_main(3)
    roles = [view["role"] for view in panels.strip_views(board, "output")]
    assert roles == ["", "", "SPK B", "MAIN", "", "", "", "", "", ""]


def test_a_volume_knob_wears_the_marks_of_a_fader_at_the_places_of_its_law():
    scale = quickviews.volume_scale()
    marks = scale["marks"].split(" M ")
    # Twelve marks beside a fader; the one of 0 dB is drawn apart and longer.
    assert len(marks) == 11
    assert marks[0] == "M 79.10 78.88 L 82.65 82.41"        # +6 dB, the upper end
    assert marks[-1] == "21.01 78.99 L 17.47 82.53"         # silence, the lower end
    assert scale["unity"] == "M 88.32 42.76 L 97.17 41.09"

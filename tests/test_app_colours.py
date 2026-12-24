"""The colour a channel is marked by: what a hand chose, what the desk's
file states, and which of the two a strip wears. No window is involved.
"""

import pytest
from app_session import NAME, dump
from support import short_directory

from oscmix_desk.model import Config
from oscmix_desk_app import panels
from oscmix_desk_app.board import Board
from oscmix_desk_app.deskstate import Found
from oscmix_desk_app.preferences import Preferences
from oscmix_desk_app.reports import desk


class File:
    """The desk in effect, as a test last wrote it."""

    def __init__(self):
        self.looks = 0
        self.write({})

    def write(self, colours):
        self.found = Found(Config(colours=colours), "routing.conf", "")

    def current(self):
        self.looks += 1
        return self.found


@pytest.fixture
def board():
    shown = Board(desk(dump()))
    shown.desks = File()
    return shown


def state(board, at, **colours):
    """The file states colours of inputs: ``i1="red"``."""
    board.desks.write({("input", int(name[1:])): colour for name, colour in colours.items()})
    return board.look_at_colours(at)


def worn(board, index=0):
    return board.colour(board.mixer.channel("input", index))


def choose(board, which, index=0):
    board.choose("input", index)
    board.wear(which)


def test_a_hand_marks_a_channel_and_takes_the_mark_away(board):
    assert worn(board) == ""
    choose(board, 2)
    assert (worn(board), worn(board, 1)) == ("red", "")
    views = panels.strip_views(board, "input")
    assert [view["colour"] for view in views][:3] == [2, 0, 0]
    choose(board, 0)
    assert worn(board) == ""
    assert board.chosen == {}
    # A mark is no value of the interface: nothing to undo, nothing said to it.
    assert board.history.undo_label == ""


def test_with_no_channel_selected_nothing_is_marked(board):
    board.mixer.selected = None
    board.wear(3)
    assert board.chosen == {}


def test_the_files_colour_is_worn_until_a_hand_chooses_another(board):
    assert state(board, 0.0, i1="blue", i2="pink") is True
    assert (worn(board), worn(board, 1), worn(board, 2)) == ("blue", "pink", "")
    choose(board, 4)
    assert worn(board) == "yellow"
    # None is a choice too, against a file that states a colour.
    choose(board, 0, index=1)
    assert worn(board, 1) == ""
    # Back at what the file says, the hand says nothing of its own.
    choose(board, 6)
    assert worn(board) == "blue"
    assert ("input", 1) not in board.chosen


def test_a_choice_rests_while_the_file_says_something_else(board):
    state(board, 0.0, i1="blue")
    choose(board, 4)
    assert state(board, 2.0, i1="green") is True
    assert worn(board) == "green"
    assert state(board, 4.0) is True
    assert worn(board) == ""
    # The desk it was chosen in is back, and so is the choice.
    assert state(board, 6.0, i1="blue") is True
    assert worn(board) == "yellow"


def test_the_file_is_looked_at_once_a_second_and_tells_only_news(board):
    assert board.look_at_colours(10.0) is False
    assert state(board, 10.9, i1="red") is False
    assert (board.desks.looks, worn(board)) == (1, "")
    assert board.look_at_colours(11.0) is True
    assert worn(board) == "red"
    assert board.look_at_colours(12.0) is False
    assert board.desks.looks == 3


def test_a_file_that_cannot_be_read_changes_no_colour(board):
    state(board, 0.0, i1="red")
    board.desks.found = Found(None, "routing.conf", "", "The desk cannot be read: x")
    assert board.look_at_colours(2.0) is False
    assert worn(board) == "red"


def test_a_colour_stays_with_its_channel_when_the_desk_is_built_anew(board):
    choose(board, 3, index=2)
    choose(board, 5, index=3)
    linked = dump()
    linked["/input/3/stereo"] = (1,)
    linked["/input/4/stereo"] = (1,)
    board.reshape(desk(linked))
    assert [worn(board, index) for index in range(4)] == ["", "", "orange", ""]
    # The second channel's own mark waits until it is a strip again.
    board.reshape(desk(dump()))
    assert [worn(board, index) for index in range(4)] == ["", "", "orange", "green"]


def test_a_kept_choice_comes_back_with_what_the_file_said_then(board):
    path = short_directory() / "app" / "preferences.json"
    kept = Preferences(path)
    kept.apply_desk(board, NAME)
    state(board, 0.0, i1="blue")
    choose(board, 4)
    kept.keep(board, NAME)
    again = Board(desk(dump()))
    again.desks = File()
    Preferences(path).apply_desk(again, NAME)
    # Before the file is read the choice has nothing to stand against.
    assert worn(again) == ""
    state(again, 0.0, i1="blue")
    assert worn(again) == "yellow"

"""The desk's window as the board and its views give it: the filters,
the heads of the apply's parts, the shown part of a long list, what is
said above it, and when the board looks at the desk again. No window is
involved."""

from oscmix_desk_app import demo, deskexample, deskview
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.deskstate import Found, Judged

#: Twelve lines of a desk, as the example desk is held by the example interface.
JUDGED = (
    Judged("/playback/1/stereo", "links", "1", "-", "never", True),
    Judged("/output/1/stereo", "links", "1", "1", "matches", True),
    Judged("/input/1/stereo", "links", "1", "0", "pin", True),
    Judged("/output/1/volume", "mix matrix", "-10.0", "-12.0", "remember", False),
    Judged("/mix/7/input/1", "mix matrix", "-6.0 C", "-3.0 C", "pin", True),
    Judged("/input/1/gain", "channel and global state", "40.0", "32.0", "autoset", True),
    Judged("/input/2/gain", "channel and global state", "10.0", "-", "missing", True),
) + tuple(Judged("/input/%d/hi-z" % channel, "channel and global state", "on", "on",
                 "matches", True) for channel in (3, 4, 5, 6, 7))
FOUND = Found(object(), "tracking", "/home/u/.config/oscmix/profiles/tracking.conf")


def paths(rows):
    return [row["title"] if row["head"] else row["path"] for row in rows]


def test_each_part_of_the_apply_has_a_head_with_its_count():
    assert paths(deskview.flat(JUDGED, "all")) == [
        "Links · 3", "/playback/1/stereo", "/output/1/stereo", "/input/1/stereo",
        "Mix matrix · 2", "/output/1/volume", "/mix/7/input/1",
        "Channel and global state · 7", "/input/1/gain", "/input/2/gain",
        "/input/3/hi-z", "/input/4/hi-z", "/input/5/hi-z", "/input/6/hi-z", "/input/7/hi-z"]
    line = deskview.flat(JUDGED, "all")[4 + 1]
    assert line == {"head": False, "title": "", "path": "/output/1/volume", "desk": "-10.0",
                    "device": "-12.0", "state": "remember",
                    "label": "Differs · kept by REMEMBER",
                    "effect": "Remembered: the interface's value stays until the next start "
                              "or a switch."}


def test_a_filter_keeps_the_lines_it_asks_for_and_a_part_without_one_has_no_head():
    assert paths(deskview.flat(JUDGED, "differs")) == [
        "Links · 1", "/input/1/stereo", "Mix matrix · 2", "/output/1/volume",
        "/mix/7/input/1", "Channel and global state · 2", "/input/1/gain",
        "/input/2/gain"]
    assert paths(deskview.flat(JUDGED, "autoset")) == [
        "Channel and global state · 1", "/input/1/gain"]
    assert paths(deskview.flat(JUDGED, "never")) == ["Links · 1", "/playback/1/stereo"]
    pinned = paths(deskview.flat(JUDGED, "pinned"))
    assert "/output/1/volume" not in pinned
    assert len(pinned) == 14


def test_another_value_written_last_is_a_difference_and_the_desk_s_own_is_not():
    group = "channel and global state"
    judged = (Judged("/input/1/name", group, "Vocal", "Guitar", "written", False),
              Judged("/input/2/name", group, "Bass", "Bass", "never", False),
              Judged("/input/3/name", group, "Keys", "-", "never", False),
              Judged("/output/1/loopback", group, "on", "off", "written", True))
    assert paths(deskview.flat(judged, "differs")) == [
        "Channel and global state · 2", "/input/1/name", "/output/1/loopback"]
    assert deskview.view(FOUND, judged, "all", 0)["sum"] == (
        "2 differ · 2 not reported · 0 match")
    assert [(row["label"], row["effect"]) for row in deskview.flat(judged, "all")[1:]] == [
        ("Differs · written last",
         "Never reported: a start or a switch writes the desk's value."),
        ("Written last", "Never reported: a start or a switch writes the desk's value."),
        ("Not reported", "Never reported: a start or a switch writes the desk's value."),
        ("Differs · written last", "Never reported: every apply writes the desk's value.")]


def test_a_long_list_shows_fourteen_lines_from_its_first_and_stops_at_its_end():
    assert deskview.ROWS == 14
    assert deskview.furthest(JUDGED, "all") == 1
    board = demo.demo_board()
    board.judged = JUDGED
    board.put_desk(0)
    assert paths(board.desk_lines())[0] == "Links · 3"
    board.put_desk(1)
    assert paths(board.desk_lines())[-1] == "/input/7/hi-z"
    last = paths(board.desk_lines())
    board.put_desk(9)
    assert paths(board.desk_lines()) == last
    board.filter_desk(1)
    board.put_desk(3)
    assert len(board.desk_lines()) == 8


def test_above_the_list_stand_the_desk_its_file_and_how_the_interface_holds_it():
    assert deskview.view(FOUND, JUDGED, "differs", 0) == {
        "name": "Profile tracking", "where": "/home/u/.config/oscmix/profiles/tracking.conf",
        "note": "",
        "sum": "3 differ · 1 kept by AutoSet · 1 missing · 1 not reported"
               " · 6 match",
        "filter": 1, "count": 8, "first": 0, "rows": 14, "empty": ""}


def test_before_a_read_the_window_says_so_and_with_no_desk_why():
    unread = tuple(Judged(line.path, line.group, line.desk, "-", "unread") for line in JUDGED)
    assert deskview.view(FOUND, unread, "all", 0)["sum"] == (
        "12 declared · the interface has not been read")
    broken = Found(None, "routing.conf", "/etc/oscmix/routing.conf", "The desk cannot be read: x")
    shown = deskview.view(broken, (), "all", 0)
    assert (shown["name"], shown["note"], shown["sum"], shown["empty"]) == (
        "", "", "", "The desk cannot be read: x")
    assert deskview.view(FOUND, (), "all", 0)["empty"] == "The desk declares no register"
    assert deskview.view(FOUND, JUDGED[1:2], "differs", 0)["empty"] == (
        "No line of the desk is different on the interface")


def opened_board():
    board = demo.demo_board()
    board.open_window("desk")
    return board


class Looked:
    """The example's routing.conf, with a note of every look at the desk in effect."""

    def __init__(self, looks):
        self.looks = looks

    def current(self):
        self.looks.append(1)
        return deskexample.example()

    def names(self):
        return ["routing.conf"]


def test_the_board_looks_at_the_desk_when_its_window_opens_and_then_once_a_second():
    board, looks = demo.demo_board(), []
    board.desks = Looked(looks)
    assert board.watch_desk(10.0) is False
    assert looks == []
    board.open_window("desk")
    assert board.watch_desk(10.0) is True
    assert board.watch_desk(10.9) is False
    assert looks == [1]
    # Nothing changed: a look, but nothing new to show.
    assert board.watch_desk(11.0) is False
    assert looks == [1, 1]
    board.mixer.channel("output", 0).level = -10.0
    assert board.watch_desk(12.0) is True
    assert [line.state for line in board.judged][5:7] == ["matches", "matches"]
    # Shut, and opened again: looked at at once, though nothing changed.
    board.close_window("desk")
    assert board.watch_desk(12.1) is False
    assert looks == [1, 1, 1]
    board.open_window("desk")
    assert board.watch_desk(12.2) is False
    assert looks == [1, 1, 1, 1]


def test_a_real_interface_is_judged_only_once_it_was_read_and_while_it_is_there():
    board = opened_board()
    board.example, board.unread, board.presence = False, True, "waiting"
    board.watch_desk(0.0)
    assert {line.state for line in board.judged} == {"unread"}
    board.unread = False
    board.watch_desk(1.0)
    assert "unread" not in {line.state for line in board.judged}
    board.presence = "absent"
    board.watch_desk(2.0)
    assert {line.state for line in board.judged} == {"unread"}


def test_a_filter_starts_the_list_at_its_top_and_the_list_stops_at_its_ends():
    board = opened_board()
    board.judged = JUDGED
    board.move_desk(5)
    assert board.desk_first == 1
    board.move_desk(-3)
    assert board.desk_first == 0
    board.put_desk(1)
    board.filter_desk(2)
    assert (board.desk_filter, board.desk_first) == ("autoset", 0)


def test_the_desk_menu_opens_the_window_and_chooses_its_filter():
    board = demo.demo_board()
    app = Commands(board)
    desk = next(found for found in app.menus() if found["title"] == "Desk")
    pinned = next(item for item in desk["items"] if item["name"] == "Show pinned")
    app.run(pinned["command"], pinned["argument"])
    assert (board.windows, board.desk_filter) == (["desk"], "pinned")
    desk = next(found for found in app.menus() if found["title"] == "Desk")
    assert [item["name"] for item in desk["items"] if item.get("checked")] == ["Show pinned"]

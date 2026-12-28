"""The size and the state a hand gave the window: what of its looks is
kept, the file, and the opening it leads to on the screen of the next run."""

import json
import os

import pytest
from support import short_directory

from oscmix_desk_app import screens, windowsize
from oscmix_desk_app.screens import Left, Room
from oscmix_desk_app.windowsize import Watch, keep, kept

OPENED = (1700, 1000)
SMALLER = (1300, 800)
#: The room of a maximized window under a title and a bar.
FULL = (2560, 1390)


def looks(watch, *stands, start=0.0):
    """The window stands so for a second each: a size, or a size with
    "maximized" or "full screen"."""
    now = start
    for stand in stands:
        size, how = stand if isinstance(stand[1], str) else (stand, "")
        for _ in range(11):
            watch.look(size, how == "maximized", how == "full screen", now)
            now += 0.1


def left(*stands, before=None, **known):
    watch = Watch(before or Left(), **known)
    looks(watch, *stands)
    return watch.left()


@pytest.mark.parametrize("before", [Left(), Left((1500, 900)), Left(SMALLER, True)])
def test_a_window_nobody_changed_leaves_what_was_kept(before):
    standing = (OPENED, "maximized") if before.maximized else OPENED
    assert left(standing, before=before) == before
    assert Watch(before).left() == before


def test_the_size_a_hand_gave_the_window_is_kept():
    assert left(OPENED, SMALLER) == Left(SMALLER)
    assert left(OPENED, SMALLER, (1500, 900), before=Left(OPENED)) == Left((1500, 900))


def test_a_size_given_just_before_the_end_counts_too():
    watch = Watch(Left())
    looks(watch, OPENED)
    watch.look(SMALLER, False, False, 5.0)
    assert watch.left() == Left(SMALLER)


def test_a_window_put_back_as_it_opened_keeps_what_was_kept_before():
    # On a small screen the window opens smaller than it was left elsewhere.
    assert left(OPENED, SMALLER, OPENED, before=Left((2000, 1200))) == Left((2000, 1200))


def test_a_maximized_window_keeps_the_size_it_goes_back_to():
    assert left(OPENED, (FULL, "maximized")) == Left(None, True)
    assert left(OPENED, SMALLER, (FULL, "maximized")) == Left(SMALLER, True)
    assert left(OPENED, (FULL, "maximized"), before=Left(OPENED)) == Left(OPENED, True)


def test_a_size_told_just_before_the_word_maximized_is_not_a_hands():
    watch = Watch(Left())
    looks(watch, OPENED)
    watch.look(FULL, False, False, 2.0)
    watch.look(FULL, False, False, 2.4)
    looks(watch, (FULL, "maximized"), start=2.42)
    assert watch.left() == Left(None, True)


def test_a_window_that_is_maximized_no_more_opens_so_the_next_time():
    before = Left(SMALLER, True)
    assert left((FULL, "maximized"), SMALLER, before=before) == Left(SMALLER)
    assert left((FULL, "maximized"), SMALLER, (1500, 900), before=before) == Left((1500, 900))


def test_a_desktop_that_calls_every_window_maximized_does_not_hide_a_hands_size():
    # Hyprland does, whether a window floats, is tiled or fills the screen.
    always = "maximized"
    assert left((OPENED, always), (SMALLER, always)) == Left(SMALLER)
    assert left((OPENED, always), ((1500, 900), always), before=Left(SMALLER)) == Left((1500, 900))
    assert left((OPENED, always), before=Left(SMALLER)) == Left(SMALLER)
    assert left((OPENED, always), (SMALLER, always), ((2560, 1440), "full screen"),
                (SMALLER, always)) == Left(SMALLER)


def test_a_window_the_desktop_maximized_by_itself_tells_no_size_of_a_hands():
    # GNOME maximizes a new window that takes most of the screen.
    assert left((FULL, "maximized")) == Left()
    assert left((FULL, "maximized"), OPENED) == Left()
    assert left((FULL, "maximized"), OPENED, SMALLER) == Left(SMALLER)
    assert left((FULL, "maximized"), OPENED, (FULL, "maximized")) == Left(None, True)


def test_a_size_told_just_after_the_word_maximized_is_gone_is_not_a_hands():
    watch = Watch(Left())
    looks(watch, (FULL, "maximized"))
    watch.look(FULL, False, False, 1.2)
    watch.look(FULL, False, False, 1.6)
    looks(watch, OPENED, start=1.65)
    assert watch.left() == Left()


def test_a_window_opened_maximized_keeps_its_size_on_another_screen():
    before = Left(SMALLER, True)
    assert left((FULL, "maximized"), ((1920, 1040), "maximized"), before=before) == before


def test_a_desktop_that_does_not_maximize_takes_nothing_from_what_was_kept():
    assert left(OPENED, before=Left(SMALLER, True)) == Left(SMALLER, True)


def test_a_window_that_fills_the_screen_is_kept_as_it_was_before_that():
    screen = (2560, 1440)
    assert left(OPENED, SMALLER, (screen, "full screen")) == Left(SMALLER)
    assert left(OPENED, (screen, "full screen"), SMALLER) == Left(SMALLER)
    assert left((FULL, "maximized"), (screen, "full screen"), before=Left(SMALLER, True)) == Left(
        SMALLER, True)


def test_on_x11_a_size_that_is_a_whole_screens_is_no_hands_size():
    known = {"pixel": 0.978, "whole": ((1366.0, 768.0), (2560.0, 1440.0))}
    # The first screen in the window's own pixels.
    assert left((1356, 688), (1397, 785), **known) == Left()
    assert left((1356, 688), (2618, 1472), **known) == Left()
    # As wide or as high as the screen alone, a window is one a hand made.
    assert left((1356, 688), (1397, 700), **known) == Left((1366, 685))
    assert left((1356, 688), (900, 785), **known) == Left((880, 768))


def test_the_size_is_kept_in_the_desktops_pixels():
    assert left((1356, 688), (1125, 716), pixel=0.978) == Left((1100, 700))


@pytest.fixture
def path():
    return short_directory() / "state" / "app" / windowsize.FILE


@pytest.mark.parametrize("window", [Left(SMALLER, True), Left(None, True), Left(OPENED)])
def test_the_file_gives_back_what_was_kept(path, window):
    keep(path, window)
    assert kept(path) == window
    keep(path, Left((900, 700)))
    assert kept(path) == Left((900, 700))
    assert [one.name for one in path.parent.iterdir()] == [windowsize.FILE]


@pytest.mark.parametrize("text", [
    "", "[]", "{", "3", '{"size": [1300, 800], "maximized": true}',
    '{"version": 2, "size": [1300, 800], "maximized": true}', '{"version": 1, "maximized": true}',
    '{"version": 1, "size": [1300, 800]}'])
def test_a_file_the_app_did_not_write_is_passed_over(path, text):
    path.parent.mkdir(parents=True)
    path.write_text(text)
    assert kept(path) == Left()


@pytest.mark.parametrize("size", [
    None, 5, "1300x800", [1300], [1300, 800, 1], [1300.0, 800], ["1300", "800"], [True, 800],
    [1300, 800.0], [1300, True], [1300, 0], [-1300, 800], [1300, 40000]])
def test_a_size_no_window_has_is_none(path, size):
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 1, "size": size, "maximized": True}))
    assert kept(path) == Left(None, True)


def test_what_is_no_yes_or_no_does_not_maximize(path):
    path.parent.mkdir(parents=True)
    path.write_text('{"version": 1, "size": [1300, 800], "maximized": "no"}')
    assert kept(path) == Left(SMALLER)


def test_a_file_that_cannot_be_written_stops_nothing(path):
    path.parent.parent.write_text("a file where the folder should be")
    keep(path, Left(SMALLER))
    assert kept(path) == Left()


def test_a_kept_size_opens_again_on_the_same_screen():
    room = Room(2560, 1413, whole=((2560, 1440),))
    opened = screens.again(screens.fitted(room), Left(SMALLER, True), room)
    assert (opened.width, opened.height, opened.held, opened.scale) == (1300, 800, True, None)
    assert opened.maximized
    assert opened.whole == room.whole
    # No desktop makes it larger while it opens.
    assert opened.most == SMALLER
    # A larger one than the app takes by itself is a hand's to choose.
    assert screens.again(screens.fitted(room), Left((2400, 1350)), room).width == 2400


def test_without_a_kept_size_the_window_opens_as_the_screen_has_it():
    room = Room(2560, 1413)
    fitted = screens.fitted(room)
    assert screens.again(fitted, Left(), room) == fitted
    assert fitted.most is None
    maximized = screens.again(fitted, Left(None, True), room)
    assert (maximized.width, maximized.height, maximized.maximized) == (
        fitted.width, fitted.height, True)


@pytest.mark.parametrize("first", [1, 1.5])
def test_a_smaller_screen_takes_what_it_has_room_for(first):
    # The toolkit counts at the desktop's scale on X11 while it creates the window.
    room = Room(1280, 688, scale=1.5, first_scale=first)
    opened = screens.again(screens.fitted(room), Left((2400, 1350)), room)
    drawn = opened.scale / first
    assert (opened.width * drawn, opened.height * drawn) == pytest.approx((1240, 640), abs=2)
    assert opened.pixel == pytest.approx(opened.scale / 1.5)
    # The largest it may be is told in the pixels it has once it stands.
    assert [one * opened.pixel for one in opened.most] == pytest.approx((1240, 640), abs=1)


def test_a_screen_smaller_than_the_window_can_be_is_not_opened_past():
    room = Room(640, 480)
    fitted = screens.fitted(room)
    large = screens.again(fitted, Left((2400, 1350)), room)
    assert (large.width, large.height) == (fitted.width, fitted.height)
    small = screens.again(fitted, Left((300, 200)), room)
    assert small.width == pytest.approx(screens.SMALLEST[0], abs=1)
    assert small.height == fitted.height


def test_bars_that_may_lie_in_the_room_are_left_free():
    room = Room(1920, 1080, bars=True)
    assert screens.again(screens.fitted(room), Left((1920, 1080)), room).height == 984


def test_the_window_never_opens_smaller_than_it_can_be():
    room = Room(2560, 1413)
    opened = screens.again(screens.fitted(room), Left((300, 200)), room)
    assert (opened.width, opened.height) == screens.SMALLEST


def test_without_an_answer_of_the_screen_the_kept_size_is_not_insisted_on():
    opened = screens.again(screens.unknown(), Left(SMALLER))
    assert (opened.width, opened.height, opened.held, opened.whole) == (1300, 800, False, ())


def test_the_file_lies_beside_the_apps_notes(monkeypatch):
    from oscmix_desk_app import __main__

    state = short_directory()
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.setitem(os.environ, "SLINT_BACKEND", "headless")
    keep(state / "oscmix-desk" / "app" / "window.json", Left(SMALLER, True))
    opened = __main__.as_left(None)
    assert (opened.width, opened.height, opened.maximized) == (1300, 800, True)
    # A size on the command line is meant for this run alone.
    asked = __main__.as_left((1440, 900))
    assert (asked.width, asked.height, asked.maximized) == (1440, 900, False)

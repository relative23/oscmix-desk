"""The size the app's window opens with, for the screens people have."""

from types import SimpleNamespace

import pytest
from support import signed

from oscmix_desk_app import opening, screens, waylandscreen, x11screen
from oscmix_desk_app.screens import Left, Opening, Room

#: A screen's free part in the desktop's pixels, its scale, and the window on
#: it: its size in the desktop's pixels, and how large the picture is drawn.
SCREENS = [
    ("a laptop's 1280 x 720 (Full HD at 150 %) under GNOME", (1280, 688), 1.5, (1240, 640), 0.952),
    ("a laptop's 1366 x 768 under KDE", (1366, 724), 1, (1326, 676), 0.978),
    ("1280 x 800", (1280, 800), 2, (1240, 752), 1),
    ("1440 x 900", (1440, 900), 1, (1400, 852), 0.904),
    ("1504 x 1003 (a 3:2 laptop at 150 %)", (1504, 971), 1.5, (1464, 923), 0.945),
    ("1536 x 864 (Full HD at 125 %)", (1536, 832), 1.25, (1496, 784), 1),
    ("Full HD", (1920, 1080), 1, (1700, 1000), 1),
    ("Full HD under GNOME", (1920, 1048), 1, (1700, 1000), 1),
    ("WQHD", (2560, 1440), 1, (1843, 1109), 1),
    ("a wide WQHD", (3440, 1440), 1, (1940, 1109), 1),
    ("4K at 160 % under a bar", (2400, 1324), 1.6, (1728, 1019), 1),
    ("4K", (3840, 2160), 1, (1940, 1300), 1),
    ("Full HD on its side", (1080, 1920), 1, (1040, 1300), 1),
    ("an old 1024 x 768", (1024, 768), 1, (984, 720), 1),
]


@pytest.mark.parametrize(("free", "scale", "window", "picture"),
                         [screen[1:] for screen in SCREENS], ids=[screen[0] for screen in SCREENS])
def test_the_window_fits_the_screen_and_takes_what_it_has(free, scale, window, picture):
    # The toolkit counts at the desktop's scale while it creates the window on
    # X11, and at one on Wayland: the window must come out the same.
    for first in (1, scale):
        opened = screens.fitted(Room(*free, scale=scale, first_scale=first))
        assert opened.held
        drawn = (opened.scale or first) / first
        size = (opened.width * drawn, opened.height * drawn)
        assert size == pytest.approx(window, abs=2)
        assert size[0] <= free[0] - 38
        assert size[1] <= free[1] - 46
        assert (opened.scale or scale) / scale == pytest.approx(picture, abs=0.001)
        assert (opened.scale is None) == (picture == 1)
        assert opened.pixel == pytest.approx(picture, abs=0.001)
        # In the window's own pixels nothing of it is cut off.
        assert window[1] / picture >= 672


def test_a_screen_whose_bars_are_not_known_leaves_room_for_them():
    assert screens.fitted(Room(1920, 1080, bars=True)) == Opening(1700, 984)
    assert screens.fitted(Room(1920, 1080)) == Opening(1700, 1000)


def test_the_picture_stays_large_enough_to_read():
    # The window draws its parts at seven eighths by itself: 0.6 of all in all.
    assert screens.fitted(Room(640, 480)) == Opening(876, 631, 0.685, pixel=0.685)


def test_a_size_that_is_asked_for_is_held_but_never_under_the_smallest():
    assert screens.asked((1440, 900)) == Opening(1440, 900, most=(1440, 900))
    assert screens.asked((300, 200)) == Opening(840, 672, most=(840, 672))


def test_without_an_answer_the_window_asks_for_its_usual_size_and_does_not_insist():
    assert screens.unknown() == Opening(1700, 1000, held=False)


@pytest.fixture
def desktops(monkeypatch):
    """Both kinds of desktop, each with a screen of its own; which were asked."""
    asked = []

    def stand_in(module, name, room):
        def answer():
            asked.append(name)
            return room

        return SimpleNamespace(room=signed(module.room, body=answer))

    monkeypatch.setattr(opening, "waylandscreen",
                        stand_in(waylandscreen, "Wayland", Room(2400, 1324, 1.6)))
    monkeypatch.setattr(opening, "x11screen", stand_in(x11screen, "X11", Room(1366, 741)))
    return asked


WINIT = {"SLINT_BACKEND": "winit"}


def test_the_desktop_the_toolkit_takes_is_the_one_that_is_asked(desktops):
    both = {**WINIT, "WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":0"}
    assert opening.chosen(both) == Opening(1728, 1019)
    assert "SLINT_SCALE_FACTOR" not in both
    # A line that is handed over is Wayland too, though nothing can be asked on it.
    opening.chosen({**WINIT, "WAYLAND_SOCKET": "5", "DISPLAY": ":0"})
    assert desktops == ["Wayland", "Wayland"]


def test_a_smaller_picture_is_told_to_the_toolkit(desktops):
    small = {**WINIT, "WAYLAND_DISPLAY": "", "DISPLAY": ":0"}
    opened = opening.chosen(small)
    assert (opened.scale, small["SLINT_SCALE_FACTOR"]) == (0.978, "0.978")
    assert desktops == ["X11"]


def test_a_window_that_was_left_another_size_opens_so_on_either_desktop(desktops):
    left = Left((1300, 800), True)
    opened = opening.chosen({**WINIT, "WAYLAND_DISPLAY": "wayland-1"}, left=left)
    assert opened == Opening(1300, 800, most=(1300, 800), maximized=True)
    small = {**WINIT, "DISPLAY": ":0"}
    opened = opening.chosen(small, left=left)
    # The screen of 1366 x 768 has 693 pixels of height for it, drawn at its own scale.
    assert (opened.height, opened.maximized, small["SLINT_SCALE_FACTOR"]) == (709, True, "0.978")


@pytest.mark.parametrize("environment", [
    {"SLINT_BACKEND": "headless", "WAYLAND_DISPLAY": "wayland-1"},
    {"WAYLAND_DISPLAY": "wayland-1"},
    {**WINIT, "WAYLAND_DISPLAY": "wayland-1", "SLINT_SCALE_FACTOR": "2"},
])
def test_no_desktop_is_asked_where_its_answer_would_not_count(desktops, environment):
    before = dict(environment)
    assert opening.chosen(environment) == screens.unknown()
    assert environment == before
    assert desktops == []


def test_a_size_on_the_command_line_needs_no_screen(desktops):
    assert opening.chosen({**WINIT, "DISPLAY": ":0"}, (1200, 800)) == Opening(
        1200, 800, most=(1200, 800))
    assert desktops == []


def test_a_desktop_that_does_not_answer_gets_the_usual_size(monkeypatch):
    monkeypatch.setattr(opening, "x11screen", SimpleNamespace(room=signed(x11screen.room)))
    environment = {**WINIT, "DISPLAY": ":0"}
    assert opening.chosen(environment) == screens.unknown()
    assert opening.chosen(environment, left=Left((1300, 800))) == Opening(
        1300, 800, held=False, most=(1300, 800))
    assert "SLINT_SCALE_FACTOR" not in environment

"""What the app hears of a Wayland desktop's screen, from desktops that
answer as the real ones do, over a real socket."""

import contextlib
import os
import socket
import struct
import threading
from dataclasses import dataclass, field

import pytest
from support import short_directory

from oscmix_desk_app import waylandscreen
from oscmix_desk_app.screens import Room

BROKEN = "wp_fractional_scale_manager_v1"
LAYERS = "zwlr_layer_shell_v1"


@dataclass
class Screen:
    mode: tuple
    logical: tuple = ()
    scale: int = 1
    turned: int = 0


@dataclass
class Compositor:
    """A desktop: its screens, and how it answers a surface that has no picture."""

    screens: list
    layer: tuple = None
    bounds: tuple = None
    windows: int = 6
    broken: bool = True
    described: bool = True
    #: What it does wrong: "silent", "refuses", "closes" or "garbles".
    fault: str = ""
    #: Every answer is cut into pieces of this size.
    piece: int = 4096
    requests: list = field(default_factory=list)

    def offers(self):
        yield "wl_compositor", 6
        for _ in self.screens:
            yield "wl_output", 4
        if self.described:
            yield "zxdg_output_manager_v1", 3
        if self.broken:
            yield BROKEN, 1
        if self.layer:
            yield LAYERS, 5
        if self.windows:
            yield "xdg_wm_base", self.windows

    def serve(self, server):
        line, _ = server.accept()
        # The app hangs up as soon as it knows enough, or when it is refused.
        with line, contextlib.suppress(ConnectionError):
            self.line, self.kinds, self.heard = line, {1: "wl_display"}, b""
            self.outputs = {}
            while data := line.recv(65536):
                self.heard += data
                while len(self.heard) >= 8:
                    number, request, size = struct.unpack_from("=IHH", self.heard)
                    if len(self.heard) < size:
                        break
                    body, self.heard = self.heard[8:size], self.heard[size:]
                    if not self.request(self.kinds[number], number, request, body):
                        return

    def say(self, number, event, body=b""):
        told = struct.pack("=IHH", number, event, 8 + len(body)) + body
        for at in range(0, len(told), self.piece):
            self.line.sendall(told[at:at + self.piece])

    def request(self, kind, number, request, body):
        words = struct.unpack("=%dI" % (len(body) // 4), body[:len(body) // 4 * 4])
        self.requests.append((kind, request))
        if (kind, request) == ("wl_display", 1):
            self.kinds[words[0]] = "wl_registry"
            for name, (offer, version) in enumerate(self.offers(), 1):
                raw = offer.encode() + b"\0"
                self.say(words[0], 0, struct.pack("=II", name, len(raw)) + raw
                         + b"\0" * (-len(raw) % 4) + struct.pack("=I", version))
        elif (kind, request) == ("wl_display", 0):
            self.say(words[0], 0, struct.pack("=I", 0))
        elif kind == "wl_registry":
            offer, version = list(self.offers())[words[0] - 1]
            told, bound = words[-2:]
            assert told <= version
            self.kinds[bound] = offer
            if offer == "wl_output":
                self.output(bound, self.screens[len(self.outputs)])
            elif offer == "xdg_wm_base":
                # A ping, which a window that is there for good would answer.
                self.say(bound, 0, struct.pack("=I", 77))
        elif (kind, request) == ("zxdg_output_manager_v1", 1):
            screen = self.outputs[words[1]]
            self.kinds[words[0]] = "zxdg_output_v1"
            self.say(words[0], 0, struct.pack("=ii", 50, 60))
            self.say(words[0], 1, struct.pack("=ii", *screen.logical))
        else:
            return self.surface(kind, number, request, words)
        return True

    def output(self, bound, screen):
        self.outputs[bound] = screen
        name = struct.pack("=I", 4) + b"one\0"
        self.say(bound, 0, struct.pack("=5i", 0, 0, 600, 340, 0) + name + name
                 + struct.pack("=i", screen.turned))
        self.say(bound, 1, struct.pack("=Iiii", 2, 640, 480, 60000))
        self.say(bound, 1, struct.pack("=Iiii", 1, *screen.mode, 60000))
        self.say(bound, 1, struct.pack("=Iiii", 0, 800, 600, 60000))
        self.say(bound, 3, struct.pack("=i", screen.scale))

    def surface(self, kind, number, request, words):
        """The surfaces: created, given a role, and answered at their commit."""
        if (kind, request) == ("wl_compositor", 0):
            self.kinds[words[0]] = "wl_surface"
        elif (kind, request) == (LAYERS, 0):
            assert words[2:4] == (0, 0), "a screen or a layer above the background was named"
            self.kinds[words[0]] = "layer"
            self.roles = {**getattr(self, "roles", {}), words[1]: words[0]}
        elif (kind, request) == ("layer", 1):
            assert words == (15,)
        elif (kind, request) == ("xdg_wm_base", 2):
            self.kinds[words[0]] = "xdg_surface"
            self.roles = {**getattr(self, "roles", {}), words[1]: words[0]}
        elif (kind, request) == ("xdg_surface", 1):
            self.kinds[words[0]] = "xdg_toplevel"
            self.window = words[0]
        elif (kind, request) == ("wl_surface", 6):
            return self.commit(self.roles[number])
        else:
            raise AssertionError("a request no test expects: %s %d" % (kind, request))
        return True

    def commit(self, role):
        if self.fault == "closes":
            return False
        if self.fault == "refuses":
            self.say(1, 0, struct.pack("=III", role, 4, 4) + b"bad\0")
        elif self.fault == "garbles":
            # An event that is read on and on if its length is believed.
            self.line.sendall(struct.pack("=IHH", role, 1, 0))
        elif self.fault != "silent":
            if self.kinds[role] == "layer":
                self.say(role, 0, struct.pack("=III", 9, *self.layer))
            else:
                if self.bounds:
                    self.say(self.window, 2, struct.pack("=ii", *self.bounds))
                self.say(self.window, 0, struct.pack("=iiI", 0, 0, 0))
                self.say(role, 0, struct.pack("=I", 9))
        return True


@pytest.fixture
def ask():
    """Ask a desktop, as the app does at its start."""
    threads = []

    def asked(desktop, by_path=False):
        folder = short_directory("wl-")
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(folder / "wayland-7"))
        server.listen(1)
        thread = threading.Thread(target=desktop.serve, args=(server,), daemon=True)
        thread.start()
        threads.append((thread, server))
        if by_path:
            return waylandscreen.room({"WAYLAND_DISPLAY": str(folder / "wayland-7")})
        return waylandscreen.room({"XDG_RUNTIME_DIR": str(folder), "WAYLAND_DISPLAY": "wayland-7"})

    yield asked
    for thread, server in threads:
        thread.join(5)
        server.close()
        assert not thread.is_alive()


LAPTOP = Screen((1920, 1080), (1280, 720), 2)
FOUR_K = Screen((3840, 2160), (2400, 1350), 2)


def test_hyprland_and_sway_say_what_their_bars_leave_of_the_screen_in_use(ask):
    desktop = Compositor([FOUR_K, Screen((3840, 2160), (3840, 2160))], layer=(2400, 1324))
    assert ask(desktop) == Room(2400, 1324, scale=1.6)
    # A surface is never given a picture, so nothing is ever seen of it.
    assert ("wl_surface", 1) not in desktop.requests


def test_the_scale_is_the_one_of_the_screen_that_answers(ask):
    screens = [FOUR_K, LAPTOP]
    assert ask(Compositor(screens, layer=(1280, 694))) == Room(1280, 694, scale=1.5)


def test_gnome_says_it_to_a_window(ask):
    assert ask(Compositor([LAPTOP], bounds=(1280, 688))) == Room(1280, 688, scale=1.5)


def test_of_the_two_answers_of_kde_the_smaller_is_the_true_one(ask):
    below = Compositor([Screen((1366, 768), (1366, 768))], layer=(1366, 768),
                       bounds=(1366, 724), windows=4)
    assert ask(below) == Room(1366, 724)
    beside = Compositor([Screen((1366, 768), (1366, 768))], layer=(1366, 768),
                        bounds=(1300, 768), windows=4)
    assert ask(beside) == Room(1300, 768)


def test_the_answer_is_read_however_it_is_cut(ask):
    desktop = Compositor([LAPTOP], layer=(1280, 720), bounds=(1280, 688), piece=3)
    assert ask(desktop) == Room(1280, 688, scale=1.5)


@pytest.mark.parametrize("desktop", [
    Compositor([FOUR_K, LAPTOP]),
    Compositor([FOUR_K, LAPTOP], windows=3),
    Compositor([FOUR_K, LAPTOP], bounds=(0, 0)),
    Compositor([FOUR_K, LAPTOP], bounds=(1280, 688), fault="silent"),
], ids=["no size named", "an old protocol", "an empty size", "silence"])
def test_without_an_answer_the_smallest_screen_counts_and_its_bars_are_unknown(
        ask, desktop, monkeypatch):
    if desktop.fault:
        monkeypatch.setattr(waylandscreen, "PATIENCE", 0.2)
    assert ask(desktop) == Room(1280, 720, scale=1.5, bars=True)


def test_a_desktop_that_names_its_whole_screen_may_show_a_bar_yet(ask):
    # KDE in the first second after the login: both answers are the screen.
    desktop = Compositor([LAPTOP], layer=(1280, 720), bounds=(1280, 720))
    assert ask(desktop) == Room(1280, 720, scale=1.5, bars=True)


def test_without_the_protocol_for_broken_scales_the_whole_one_counts(ask):
    assert ask(Compositor([LAPTOP], layer=(1280, 694), broken=False)) == Room(1280, 694, scale=2)


def test_a_screen_without_a_mode_has_its_whole_scale(ask):
    virtual = Screen((0, 0), (1280, 720), scale=2)
    assert ask(Compositor([virtual], layer=(1280, 694))) == Room(1280, 694, scale=2)


def test_a_screen_that_is_not_described_is_measured_by_its_mode(ask):
    turned = Screen((2160, 1440), scale=2, turned=1)
    assert ask(Compositor([turned], described=False, windows=3)) == Room(
        720, 1080, scale=2, bars=True)


def test_a_room_larger_than_every_screen_is_taken_at_its_word(ask):
    assert ask(Compositor([LAPTOP], layer=(5000, 700))) == Room(5000, 700)


@pytest.mark.parametrize("fault", ["refuses", "closes", "garbles"])
def test_a_desktop_that_fails_at_the_question_says_nothing(ask, fault):
    assert ask(Compositor([LAPTOP], layer=(1280, 720), windows=0, fault=fault)) is None


def test_no_desktop_is_there_to_be_asked(tmp_path):
    folder = str(tmp_path)
    assert waylandscreen.room({}) is None
    assert waylandscreen.room({"WAYLAND_DISPLAY": "wayland-7"}) is None
    assert waylandscreen.room({"XDG_RUNTIME_DIR": folder, "WAYLAND_DISPLAY": "wayland-7"}) is None
    assert not os.listdir(folder)


def test_a_desktop_named_by_its_path_needs_no_folder(ask):
    desktop = Compositor([LAPTOP], layer=(1280, 694))
    assert ask(desktop, by_path=True) == Room(1280, 694, scale=1.5)

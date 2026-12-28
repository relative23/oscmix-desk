"""What the app hears of an X11 desktop's screen, from a server that
answers as a real one does, over a real socket."""

import socket
import struct
import threading
from dataclasses import dataclass, field, replace

import pytest
from support import short_directory

from oscmix_desk_app import x11screen
from oscmix_desk_app.screens import Room

ROOT = 0x2A
WORKAREA = 301
KEY = bytes(range(16))


def usual(size):
    """The millimetres of a panel with 96 pixels an inch, which is not scaled."""
    return tuple(round(pixels * 25.4 / 96) for pixels in size)


@dataclass
class Monitor:
    place: tuple
    millimetres: tuple = ()
    outputs: int = 1


@dataclass
class Server:
    """An X server: its screen, its monitors and what its window manager says."""

    size: tuple
    millimetres: tuple = ()
    monitors: tuple = ()
    pointer: tuple = (0, 0)
    workarea: tuple = ()
    resources: bytes = b""
    version: tuple = (1, 6)
    key: bytes = b""
    #: It lets nobody in, or hangs up at the first request.
    fault: str = ""
    requests: list = field(default_factory=list)

    def serve(self, server):
        line, _ = server.accept()
        with line:
            self.line = line
            order, major, name, data = struct.unpack("=BxH2xHH2x", self.read(12))
            assert (order, major) == (ord("l"), 11)
            kind = self.read(name + -name % 4)[:name]
            shown = self.read(data + -data % 4)[:data]
            if self.fault == "refuses" or shown != self.key:
                reason = b"Authorization required, but no authorization protocol specified\n"
                line.sendall(struct.pack("=BBHHH", 0, len(reason), 11, 0, 16) + reason)
                return
            assert kind == (b"MIT-MAGIC-COOKIE-1" if self.key else b"")
            vendor, formats = b"A maker's name", 3
            screen = struct.pack("=5I4H12x", ROOT, 0, 0, 0, 0, *self.size,
                                 *(self.millimetres or usual(self.size)))
            said = (struct.pack("=4IHH8B4x", 1, 0, 0, 0, len(vendor), 65535, 1, formats,
                                0, 0, 32, 32, 8, 255)
                    + vendor + bytes(-len(vendor) % 4) + bytes(8 * formats) + screen)
            line.sendall(struct.pack("=BxHHH", 1, 11, 0, len(said) // 4) + said)
            while head := line.recv(4, socket.MSG_WAITALL):
                request, detail, length = struct.unpack("=BBH", head)
                body = self.read(length * 4 - 4)
                self.requests.append(request)
                if self.fault == "hangs up":
                    return
                # An event nobody asked for, and then the answer.
                line.sendall(struct.pack("=B31x", 28) + self.answer(request, detail, body))

    def read(self, size):
        return self.line.recv(size, socket.MSG_WAITALL) if size else b""

    @staticmethod
    def told(fields, data=b"", detail=0):
        data += bytes(-len(data) % 4)
        return struct.pack("=BBHI", 1, detail, 0, len(data) // 4) + fields.ljust(24, b"\0") + data

    def answer(self, request, detail, body):
        refused = struct.pack("=BB30x", 0, 1)
        if request == 98:
            length, = struct.unpack_from("=H", body)
            assert body[4:4 + length] == b"RANDR"
            return self.told(struct.pack("=BB", *((1, 140) if self.monitors else (0, 0))))
        if request == 140 and detail == 0:
            assert struct.unpack("=II", body) == (1, 5)
            return self.told(struct.pack("=II", *self.version))
        if request == 140 and detail == 42:
            assert struct.unpack("=IB3x", body) == (ROOT, 1)
            data = b"".join(struct.pack("=IBBHhhHHII", 70, 0, 1, one.outputs, *one.place,
                                        *(one.millimetres or usual(one.place[2:])))
                            + bytes(4 * one.outputs)
                            for one in self.monitors)
            return self.told(struct.pack("=III", 5, len(self.monitors), 0), data)
        if request == 38:
            return self.told(struct.pack("=IIhh", ROOT, 0, *self.pointer), detail=1)
        if request == 16:
            length, = struct.unpack_from("=H", body)
            assert (detail, body[4:4 + length]) == (1, b"_NET_WORKAREA")
            return self.told(struct.pack("=I", WORKAREA if self.workarea else 0))
        assert request == 20
        window, atom, kind, start, _ = struct.unpack("=5I", body)
        assert (window, kind, start) == (ROOT, 0, 0)
        if atom == WORKAREA:
            data = struct.pack("=%dI" % len(self.workarea), *self.workarea)
            return self.told(struct.pack("=III", 6, 0, len(self.workarea)), data, detail=32)
        if atom != 23:
            return refused
        return self.told(struct.pack("=III", 31, 0, len(self.resources)), self.resources, detail=8)


@pytest.fixture
def ask(monkeypatch):
    """Ask a server, as the app does at its start."""
    threads = []

    def asked(server, display=":7", whole=False, **environment):
        folder = short_directory("x1-")
        monkeypatch.setattr(x11screen, "SOCKETS", str(folder))
        listening = socket.socket(socket.AF_UNIX)
        listening.bind(str(folder / "X7"))
        listening.listen(1)
        thread = threading.Thread(target=server.serve, args=(listening,), daemon=True)
        thread.start()
        threads.append((thread, listening))
        room = x11screen.room({"DISPLAY": display, "HOME": str(folder), **environment})
        # The screens' own sizes have a test of their own.
        return room if whole or room is None else replace(room, whole=())

    yield asked
    for thread, listening in threads:
        thread.join(5)
        listening.close()
        assert not thread.is_alive()


def test_the_window_manager_says_what_its_bars_leave(ask):
    server = Server((1366, 768), workarea=(0, 27, 1366, 741))
    assert ask(server) == Room(1366, 741)


def test_a_monitor_taller_than_the_x_screen_cannot_size_the_window(ask):
    # Xvfb 26.1 on Arch retained the default monitor after -screen 0 1440x900x24.
    server = Server((1440, 900), monitors=(Monitor((0, 0, 1280, 1024)),))
    assert ask(server) == Room(1440, 900, bars=True)


def test_the_screen_under_the_pointer_counts_and_not_the_room_of_all(ask):
    monitors = (Monitor((0, 0, 2560, 1440), outputs=2), Monitor((2560, 100, 1366, 768)))
    server = Server((3926, 1440), monitors=monitors, pointer=(2600, 200),
                    workarea=(0, 27, 3926, 1413))
    # The bar is on the first screen: none of the second lies under it.
    assert ask(server) == Room(1366, 768, bars=True)
    first = Server((3926, 1440), monitors=monitors, pointer=(5, 5), workarea=(0, 27, 3926, 1413))
    assert ask(first) == Room(2560, 1413)


def test_every_screen_is_named_whole_in_the_desktops_pixels(ask):
    monitors = (Monitor((0, 0, 2560, 1440)), Monitor((2560, 0, 1366, 768)))
    server = Server((3926, 1440), monitors=monitors, workarea=(0, 27, 3926, 1413))
    assert ask(server, whole=True, WINIT_X11_SCALE_FACTOR="2").whole == ((1280, 720), (683, 384))


def test_a_room_that_says_nothing_of_the_screen_in_use_is_left_aside(ask):
    beside = (Monitor((0, 0, 2560, 1440)), Monitor((2560, 0, 1366, 768)))
    elsewhere = Server((3926, 1440), monitors=beside, pointer=(2600, 200),
                       workarea=(0, 27, 2560, 1413))
    assert ask(elsewhere) == Room(1366, 768, bars=True)
    assert ask(Server((1440, 900), workarea=(0, 27))) == Room(1440, 900, bars=True)


def test_a_bar_that_is_not_there_or_not_there_yet_is_given_room(ask):
    assert ask(Server((1440, 900))) == Room(1440, 900, bars=True)
    # Xfce in the first second after the login.
    assert ask(Server((1440, 900), workarea=(0, 0, 1440, 900))) == Room(1440, 900, bars=True)


@pytest.mark.parametrize(("resources", "environment", "scale"), [
    (b"Xcursor.size:\t24\nXft.dpi:\t192\nXft.hinting:\t1\n", {}, 2),
    (b"Xft.dpi: 144.0\n", {}, 1.5),
    (b"Xft.dpi: 192\n", {"WINIT_X11_SCALE_FACTOR": "1.25"}, 1.25),
    # The panel's own density: 2880 x 1800 on 331 x 207 mm, in twelfths.
    (b"", {}, 28 / 12),
    (b"Xft.dpi: 96\n", {"WINIT_X11_SCALE_FACTOR": "randr"}, 28 / 12),
], ids=["the desktop's dots", "a broken number", "the toolkit's own", "the panel's", "asked for"])
def test_the_scale_is_found_as_the_toolkit_finds_it(ask, resources, environment, scale):
    server = Server((2880, 1800), millimetres=(331, 207), resources=resources,
                    workarea=(0, 60, 2880, 1740))
    room = ask(server, **environment)
    assert (room.scale, room.first_scale) == (scale, scale)
    assert (room.width, room.height) == (2880 / scale, 1740 / scale)


def test_a_panel_that_does_not_know_its_size_is_not_scaled(ask):
    assert ask(Server((1920, 1080), millimetres=(0, 0))).scale == 1


@pytest.mark.parametrize("server", [
    Server((1920, 1080), version=(1, 4), monitors=(Monitor((0, 0, 800, 600)),)),
    Server((1920, 1080)),
], ids=["an old extension", "none"])
def test_a_server_that_cannot_list_its_screens_is_taken_as_one(ask, server):
    assert ask(server) == Room(1920, 1080, bars=True)


def entry(family, address, number, kind, key):
    fields = b"".join(struct.pack(">H", len(one)) + one for one in (address, number, kind, key))
    return struct.pack(">H", family) + fields


def test_the_key_to_the_display_is_shown(ask, tmp_path):
    kept = tmp_path / "authority"
    kept.write_bytes(entry(256, b"host", b"1", b"MIT-MAGIC-COOKIE-1", b"x" * 16)
                     + entry(256, b"host", b"7", b"XDM-AUTHORIZATION-1", b"y" * 16)
                     + entry(256, b"host", b"7", b"MIT-MAGIC-COOKIE-1", KEY))
    server = Server((1440, 900), key=KEY)
    assert ask(server, XAUTHORITY=str(kept)) == Room(1440, 900, bars=True)
    assert ask(Server((1440, 900), key=KEY)) is None


def test_a_key_file_that_is_cut_off_gives_no_key(tmp_path):
    whole = entry(256, b"host", b"7", b"MIT-MAGIC-COOKIE-1", KEY)
    (tmp_path / ".Xauthority").write_bytes(whole[:5])
    assert x11screen.cookie({"HOME": str(tmp_path)}, "7") == b""
    (tmp_path / ".Xauthority").write_bytes(entry(65535, b"", b"", b"MIT-MAGIC-COOKIE-1", KEY))
    assert x11screen.cookie({"HOME": str(tmp_path)}, "7") == KEY


@pytest.mark.parametrize("fault", ["refuses", "hangs up"])
def test_a_server_that_fails_at_the_question_says_nothing(ask, fault):
    assert ask(Server((1440, 900), fault=fault)) is None


@pytest.mark.parametrize("display", ["", "localhost:10.0", "elsewhere:0", "nonsense", ":8"])
def test_a_display_that_is_not_here_is_not_asked(display, monkeypatch, tmp_path):
    monkeypatch.setattr(x11screen, "SOCKETS", str(tmp_path))
    assert x11screen.room({"DISPLAY": display}) is None


def test_a_display_is_found_by_its_number(ask):
    assert ask(Server((1440, 900)), display="unix:7.0") == Room(1440, 900, bars=True)

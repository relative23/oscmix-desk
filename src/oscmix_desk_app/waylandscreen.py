"""What a Wayland desktop says of the screen a new window opens on.

The toolkit does not tell, so the desktop is asked directly, before the
toolkit is loaded, over its socket and in its own protocol. Nothing appears
on the screen: a surface without a picture is never shown, and the desktop
answers it with the room it has.

It is asked in two ways, because no desktop answers both and the smaller
answer is the true one. Where surfaces can be laid on the desktop itself
(``zwlr_layer_shell_v1``: Hyprland, Sway, KDE), one that reaches for all
four edges is told the size of the screen in use, as a rule without its
bars. GNOME and KDE tell a window the largest size it should have. A
desktop that says neither has its screens listed, and the smallest of them
is taken: the window fits there, so it fits everywhere.
"""

import contextlib
import os
import select
import socket
import struct
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .screens import Room

#: How long the desktop may take in all; it answers in a few milliseconds.
PATIENCE = 0.5
#: The versions of the protocol's parts this file speaks.
SPOKEN = {"wl_output": 4, "wl_compositor": 4, "zxdg_output_manager_v1": 3,
          "zwlr_layer_shell_v1": 1, "xdg_wm_base": 4}
DISPLAY = 1
ALL_EDGES = 15
CURRENT_MODE = 1


@dataclass
class Output:
    """A screen as the desktop lists it."""

    mode: tuple[int, int] = (0, 0)
    scale: int = 1
    turned: bool = False
    logical: tuple[int, int] = (0, 0)

    def size(self) -> tuple[float, float]:
        """Its size in the desktop's pixels."""
        if min(self.logical) > 0:
            return self.logical
        width, height = reversed(self.mode) if self.turned else self.mode
        return width / self.scale, height / self.scale

    def exact_scale(self) -> float:
        """Its scale in the steps the protocol has for a broken one; the
        whole one where the screen, such as a virtual one, names no mode."""
        width = self.mode[1] if self.turned else self.mode[0]
        return round(width / self.size()[0] * 120) / 120 or float(self.scale)


class Desktop:
    """The line to the desktop, with what it has said so far."""

    def __init__(self, path: str) -> None:
        self._until = time.monotonic() + PATIENCE
        self._line = socket.socket(socket.AF_UNIX)
        self._line.settimeout(PATIENCE)
        self._line.connect(path)
        self._heard = b""
        self._kinds = {DISPLAY: "wl_display"}
        self._ready: set[int] = set()
        self.offers: list[tuple[int, str, int]] = []
        self.outputs: dict[int, Output] = {}
        self._described: dict[int, Output] = {}
        #: The sizes the desktop has named as the room there is.
        self.rooms: list[tuple[int, int]] = []
        self._answers = 0
        self._registry = self.create("wl_registry")
        self.send(DISPLAY, 1, self._registry)

    def close(self) -> None:
        self._line.close()

    def create(self, kind: str) -> int:
        number = len(self._kinds) + 1
        self._kinds[number] = kind
        return number

    def send(self, target: int, request: int, *words: int | str) -> None:
        body = b"".join(_text(word) if isinstance(word, str) else struct.pack("=I", word)
                        for word in words)
        self._line.sendall(struct.pack("=IHH", target, request, 8 + len(body)) + body)

    def bind(self, kind: str) -> list[int]:
        """Every object of a kind the desktop offers."""
        bound = []
        for name, offered, version in self.offers:
            if offered == kind:
                number = self.create(kind)
                self.send(self._registry, 0, name, kind, min(version, SPOKEN[kind]), number)
                bound.append(number)
        return bound

    def settle(self) -> None:
        """Wait until everything asked so far is answered."""
        mark = self.create("wl_callback")
        self.send(DISPLAY, 0, mark)
        self.wait(lambda: mark in self._ready)

    def wait(self, done: Callable[[], bool]) -> None:
        while not done():
            left = self._until - time.monotonic()
            if left <= 0 or not select.select([self._line], [], [], left)[0]:
                raise TimeoutError("the desktop does not answer")
            said = self._line.recv(65536)
            if not said:
                raise ConnectionError("the desktop closed the line")
            self._heard += said
            self._take()

    def _take(self) -> None:
        while len(self._heard) >= 8:
            sender, event, size = struct.unpack_from("=IHH", self._heard)
            if size < 8:
                raise ValueError("a message shorter than its head")
            if len(self._heard) < size:
                return
            body, self._heard = self._heard[8:size], self._heard[size:]
            self._event(self._kinds.get(sender, ""), sender, event, body)

    def _event(self, kind: str, sender: int, event: int, body: bytes) -> None:
        if (kind, event) == ("wl_display", 0):
            raise ConnectionError("the desktop refuses a request")
        if kind == "wl_callback":
            self._ready.add(sender)
        elif (kind, event) == ("wl_registry", 0):
            length, = struct.unpack_from("=I", body, 4)
            name, = struct.unpack_from("=I", body)
            version, = struct.unpack_from("=I", body, 8 + length + -length % 4)
            self.offers.append((name, body[8:8 + length - 1].decode(), version))
        elif kind == "wl_output":
            self._output(self.outputs[sender], event, body)
        elif (kind, event) == ("zxdg_output_v1", 1):
            self._described[sender].logical = struct.unpack_from("=ii", body)
        elif (kind, event) == ("zwlr_layer_surface_v1", 0):
            self.rooms.append(struct.unpack_from("=ii", body, 4))
            self._answers += 1
        elif (kind, event) == ("xdg_toplevel", 2):
            self.rooms.append(struct.unpack_from("=ii", body))
        elif kind in ("zwlr_layer_surface_v1", "xdg_surface"):
            self._answers += 1

    @staticmethod
    def _output(output: Output, event: int, body: bytes) -> None:
        if event == 0:
            output.turned = struct.unpack_from("=i", body, len(body) - 4)[0] % 2 == 1
        elif event == 1:
            flags, width, height = struct.unpack_from("=Iii", body)
            if flags & CURRENT_MODE:
                output.mode = (width, height)
        elif event == 3:
            output.scale = max(1, *struct.unpack_from("=i", body))

    def list_outputs(self) -> None:
        for number in self.bind("wl_output"):
            self.outputs[number] = Output()
        for manager in self.bind("zxdg_output_manager_v1")[:1]:
            for number, output in self.outputs.items():
                described = self.create("zxdg_output_v1")
                self._described[described] = output
                self.send(manager, 1, described, number)
        self.settle()

    def ask_for_room(self) -> None:
        """Offer surfaces that have no picture, and hear what room they are given."""
        compositor, = self.bind("wl_compositor")
        asked = []
        for shell in self.bind("zwlr_layer_shell_v1")[:1]:
            surface, layer = self._surface(compositor), self.create("zwlr_layer_surface_v1")
            self.send(shell, 0, layer, surface, 0, 0, "oscmix-desk-app")
            self.send(layer, 1, ALL_EDGES)
            asked.append(surface)
        for shell in self.bind("xdg_wm_base")[:1]:
            surface, window = self._surface(compositor), self.create("xdg_surface")
            self.send(shell, 2, window, surface)
            self.send(window, 1, self.create("xdg_toplevel"))
            asked.append(surface)
        for surface in asked:
            self.send(surface, 6)
        self.wait(lambda: self._answers >= len(asked))

    def _surface(self, compositor: int) -> int:
        surface = self.create("wl_surface")
        self.send(compositor, 0, surface)
        return surface


def _text(word: str) -> bytes:
    raw = word.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def room(environment: Mapping[str, str]) -> Room | None:
    """The room on the screen in use, or None where the desktop does not say."""
    # A name may be a whole path; one that is missing leads to no socket.
    path = os.path.join(environment.get("XDG_RUNTIME_DIR", ""),
                        environment.get("WAYLAND_DISPLAY", ""))
    try:
        desktop = Desktop(path)
    except OSError:
        return None
    try:
        desktop.settle()
        desktop.list_outputs()
        with contextlib.suppress(TimeoutError):
            desktop.ask_for_room()
        return _room(desktop)
    except (OSError, ValueError, struct.error):
        return None
    finally:
        desktop.close()


def _room(desktop: Desktop) -> Room | None:
    outputs = [output for output in desktop.outputs.values() if min(output.size()) > 0]
    rooms = [room for room in desktop.rooms if min(room) > 0]
    if rooms:
        width: float = min(room[0] for room in rooms)
        height: float = min(room[1] for room in rooms)
        # The screen the answer is about is the one it leaves the least of.
        outputs = [output for output in outputs
                   if output.size()[0] >= width and output.size()[1] >= height]
        if not outputs:
            return Room(width, height)
    elif not outputs:
        return None
    output = min(outputs, key=lambda one: one.size()[0] * one.size()[1])
    if not rooms:
        width, height = output.size()
    # Without the protocol for broken scales the toolkit draws at the whole one.
    broken = any(kind == "wp_fractional_scale_manager_v1" for _, kind, _ in desktop.offers)
    return Room(width, height, scale=output.exact_scale() if broken else float(output.scale),
                bars=(width, height) == output.size())

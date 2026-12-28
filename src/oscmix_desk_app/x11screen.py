"""What an X11 desktop says of the screen a new window opens on.

Asked over the X server's own socket before the toolkit is loaded, as
``waylandscreen`` does for Wayland. A window manager opens a new window on
the screen the pointer is on, so that is the one measured; of it counts
what the window manager says is free of its bars.
"""

import re
import socket
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from .screens import Room

PATIENCE = 0.5
#: Where every X server and every program before one keeps the socket.
SOCKETS = "/tmp/.X11-unix"  # noqa: S108
COOKIE = b"MIT-MAGIC-COOKIE-1"
#: The X protocol's own numbers.
INTERN_ATOM, GET_PROPERTY, QUERY_POINTER, QUERY_EXTENSION = 16, 20, 38, 98
RESOURCE_MANAGER = 23
RANDR_VERSION, RANDR_MONITORS = 0, 42
#: Pixels an inch where nothing is scaled, and the desktop's word for more.
USUAL_DPI = 96
DOTS = re.compile(rb"^Xft\.dpi:\s*(\d+(?:\.\d+)?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Area:
    x: int
    y: int
    width: int
    height: int

    def holds(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def shared(self, other: "Area") -> "Area":
        x, y = max(self.x, other.x), max(self.y, other.y)
        return Area(x, y, min(self.x + self.width, other.x + other.width) - x,
                    min(self.y + self.height, other.y + other.height) - y)


class Server:
    """The line to the X server: a request, and its answer."""

    def __init__(self, path: str, cookie: bytes) -> None:
        self._line = socket.socket(socket.AF_UNIX)
        self._line.settimeout(PATIENCE)
        self._line.connect(path)
        name = COOKIE if cookie else b""
        self._line.sendall(struct.pack("=BxHHHH2x", _order(), 11, 0, len(name), len(cookie))
                           + _padded(name) + _padded(cookie))
        accepted, length = struct.unpack("=B5xH", self._read(8))
        said = self._read(length * 4)
        if accepted != 1:
            raise ConnectionError("the X server refuses the line")
        vendor, = struct.unpack_from("=H", said, 16)
        # The first screen follows the maker's name and the picture formats.
        at = 32 + len(_padded(bytes(vendor))) + 8 * said[21]
        self.root, = struct.unpack_from("=I", said, at)
        self.size = struct.unpack_from("=HH", said, at + 20)
        self.millimetres = struct.unpack_from("=HH", said, at + 24)

    def close(self) -> None:
        self._line.close()

    def _read(self, size: int) -> bytes:
        read = b""
        while len(read) < size:
            part = self._line.recv(size - len(read))
            if not part:
                raise ConnectionError("the X server closed the line")
            read += part
        return read

    def ask(self, request: int, detail: int, body: bytes) -> bytes | None:
        """The answer to a request, or None when it is refused."""
        self._line.sendall(struct.pack("=BBH", request, detail, 1 + len(body) // 4) + body)
        while True:
            answer = self._read(32)
            if answer[0] == 0:
                return None
            if answer[0] == 1:
                return answer + self._read(struct.unpack_from("=I", answer, 4)[0] * 4)

    def named(self, request: int, detail: int, name: bytes) -> bytes | None:
        return self.ask(request, detail, struct.pack("=H2x", len(name)) + _padded(name))

    def property(self, atom: int) -> bytes:
        """A property of the root window, empty when it has none."""
        answer = self.ask(GET_PROPERTY, 0, struct.pack("=IIIII", self.root, atom, 0, 0, 65536))
        if not answer:
            return b""
        return answer[32:32 + struct.unpack_from("=I", answer, 16)[0] * (answer[1] // 8)]


def _order() -> int:
    """How this machine orders the bytes of a number, as the protocol says it."""
    return ord("l" if struct.pack("=H", 1)[0] else "B")


def _padded(raw: bytes) -> bytes:
    return raw + b"\0" * (-len(raw) % 4)


def _cookies(raw: bytes) -> Iterator[tuple[str, bytes, bytes]]:
    """The display's number, the kind and the key of every entry of an Xauthority file."""
    at = 0
    while at + 2 <= len(raw):
        at += 2
        fields = []
        for _ in range(4):
            length, = struct.unpack_from(">H", raw, at)
            fields.append(raw[at + 2:at + 2 + length])
            at += 2 + length
        yield fields[1].decode("latin-1"), fields[2], fields[3]


def cookie(environment: Mapping[str, str], number: str) -> bytes:
    """The key to a display, empty when none is kept."""
    kept = environment.get("XAUTHORITY") or "%s/.Xauthority" % environment.get("HOME", "")
    try:
        return next((key for display, kind, key in _cookies(Path(kept).read_bytes())
                     if kind == COOKIE and display in ("", number)), b"")
    except (OSError, struct.error):
        return b""


def _monitors(server: Server) -> list[tuple[Area, tuple[int, int]]]:
    """Every screen with its place and its size in millimetres."""
    root = Area(0, 0, *server.size)
    whole = [(root, server.millimetres)]
    randr = server.named(QUERY_EXTENSION, 0, b"RANDR")
    if not randr or not randr[8]:
        return whole
    version = server.ask(randr[9], RANDR_VERSION, struct.pack("=II", 1, 5))
    if not version or struct.unpack_from("=II", version, 8) < (1, 5):
        return whole
    answer = server.ask(randr[9], RANDR_MONITORS, struct.pack("=IB3x", server.root, 1))
    if not answer:
        return whole
    found, at = [], 32
    for _ in range(struct.unpack_from("=I", answer, 12)[0]):
        outputs, x, y, width, height, across, down = struct.unpack_from("=HhhHHII", answer, at + 6)
        # RandR can retain a previous mode after the X screen was resized.
        # A window fitted to that monitor could extend past the root window.
        area = Area(x, y, width, height)
        if width and height and area.shared(root) == area:
            found.append((area, (across, down)))
        at += 24 + 4 * outputs
    return found or whole


def _scale(environment: Mapping[str, str], server: Server, size: Area,
           millimetres: tuple[int, int]) -> float:
    """The scale the toolkit draws at, by its own rule: the one that is
    set for it, the desktop's dots an inch, or the panel's real ones."""
    chosen = environment.get("WINIT_X11_SCALE_FACTOR", "")
    if re.fullmatch(r"\d+(\.\d+)?", chosen) and float(chosen) > 0:
        return float(chosen)
    dots = DOTS.search(server.property(RESOURCE_MANAGER))
    if dots and float(dots[1]) > 0 and not chosen:
        return float(dots[1]) / USUAL_DPI
    if min(millimetres) <= 0:
        return 1.0
    density = (size.width * size.height / (millimetres[0] * millimetres[1])) ** 0.5
    scale = max(1.0, round(density * 12 * 25.4 / USUAL_DPI) / 12)
    return scale if scale <= 20 else 1.0


def _room(environment: Mapping[str, str], server: Server) -> Room:
    monitors = _monitors(server)
    pointer = server.ask(QUERY_POINTER, 0, struct.pack("=I", server.root))
    place = struct.unpack_from("=hh", pointer, 16) if pointer else (0, 0)
    screen, millimetres = next((one for one in monitors if one[0].holds(*place)), monitors[0])
    atom = server.named(INTERN_ATOM, 1, b"_NET_WORKAREA")
    said = server.property(struct.unpack_from("=I", atom, 8)[0]) if atom else b""
    free = screen.shared(Area(*struct.unpack_from("=4I", said))) if len(said) >= 16 else screen
    area = free if min(free.width, free.height) > 0 else screen
    scale = _scale(environment, server, screen, millimetres)
    whole = tuple((one.width / scale, one.height / scale) for one, _ in monitors)
    return Room(area.width / scale, area.height / scale, scale, scale, bars=area == screen,
                whole=whole)


def room(environment: Mapping[str, str]) -> Room | None:
    """The room on the screen in use, or None where the server does not say."""
    display = re.fullmatch(r"(?:unix)?:(\d+)(?:\.\d+)?", environment.get("DISPLAY", ""))
    if not display:
        return None
    try:
        server = Server("%s/X%s" % (SOCKETS, display[1]), cookie(environment, display[1]))
    except (OSError, struct.error):
        return None
    try:
        return _room(environment, server)
    except (OSError, ValueError, IndexError, struct.error):
        return None
    finally:
        server.close()

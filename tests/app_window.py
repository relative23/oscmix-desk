"""The app's window for tests: started without a display, looked at and
driven as a hand would.

The app runs as its own process on Slint's headless backend, which draws
the window into memory, and on the development binary's local interface
to the running window. Through it a test reads the elements with their
place, role, name and value, takes a picture, and sends pointer and key
events: the events of a hand, not calls into the app's functions. A
suite that calls functions cannot see a view that redraws under the
hand, a lost focus or a swallowed key.

Both come from the ``slint-dev`` package (requirements-dev.txt). Without
it these tests are skipped, and the plain ones still run.
"""

import base64
import http.client
import importlib.util
import json
import os
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path

from support import PROJECT_ROOT, short_directory

#: How long an answer of the window may take, in seconds: a bound for one that
#: hangs, not a measure of speed. A drag moves at a set pace, so a long one
#: takes 7 s on an idle machine.
ANSWER = 60.0
AVAILABLE = (importlib.util.find_spec("slint") is not None
             and importlib.util.find_spec("slint_dev_native") is not None)
REASON = "needs the slint and slint-dev packages of requirements-dev.txt"
_START_SECONDS = 20.0

#: Keys without a letter, as Slint names them in a key event.
UP = "\uf700"
DOWN = "\uf701"
LEFT = "\uf702"
RIGHT = "\uf703"
END = "\uf72b"
BACKSPACE = "\u0008"
RETURN = "\n"
ESCAPE = "\u001b"
F2 = "\uf705"
F5 = "\uf708"
F11 = "\uf70e"
_SHIFT = "\u0010"
_CONTROL = "\u0011"


def headless_environment() -> dict[str, str]:
    """The environment of an app process that needs and touches no display."""
    if os.environ.get("OSCMIX_NO_WINDOWS"):
        # The part of the suite without its window tests (tests/suite_parts.py).
        raise RuntimeError("a window started in the suite's part without windows: "
                           "skip this test with app_window.REASON where Slint is missing")
    environment = dict(os.environ)
    for name in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DISPLAY"):
        environment.pop(name, None)
    environment["SLINT_BACKEND"] = "headless"
    # The variable makes Slint load its development binary, which holds the
    # headless backend. Its interface listens on this port, and 0 has the system
    # choose one as it is opened: one chosen before could be taken in between.
    environment["SLINT_MCP_PORT"] = "0"
    environment["SLINT_EMIT_DEBUG_INFO"] = "1"
    environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    # What the app keeps on disk stays out of the folders of whoever runs the tests.
    environment["XDG_STATE_HOME"] = environment["XDG_CONFIG_HOME"] = str(short_directory())
    return environment


def port_of(process: int) -> int:
    """The TCP port a process listens on. A ConnectionError while there is none."""
    folder = Path("/proc/%d" % process)
    try:
        own = {os.readlink(entry) for entry in (folder / "fd").iterdir()}
        table = (folder / "net" / "tcp").read_text().splitlines()[1:]
    except OSError:  # it has ended, or closed a file while its folder was read
        own, table = set(), []
    for fields in map(str.split, table):
        if fields[3] == "0A" and "socket:[%s]" % fields[9] in own:  # 0A: it listens
            return int(fields[1].split(":")[1], 16)
    raise ConnectionError("process %d listens on no port" % process)


@dataclass(frozen=True)
class Element:
    """One element of the window, as the interface reports it."""

    handle: dict[str, str]
    kind: str
    role: str
    label: str
    value: str
    description: str
    checked: bool
    enabled: bool
    x: float
    y: float
    width: float
    height: float

    @property
    def centre(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


class Picture:
    """A screenshot: its size and the colour of any pixel."""

    def __init__(self, png: bytes) -> None:
        self.width, self.height, self._rows = _decode_png(png)

    def pixel(self, x: int, y: int) -> tuple[int, int, int]:
        row = self._rows[y]
        return row[x * 4], row[x * 4 + 1], row[x * 4 + 2]


class Window:
    """A running app window."""

    def __init__(self, port: int) -> None:
        self._url = "http://127.0.0.1:%d/mcp" % port
        self._request = 0
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                 "clientInfo": {"name": "oscmix-desk tests", "version": "1"}})
        self._window = self._tool("list_windows")["windowHandles"][0]
        properties = self._tool("get_window_properties", windowHandle=self._window)
        self._root = properties["rootElementHandle"]
        self.width = int(properties["size"]["width"])
        self.height = int(properties["size"]["height"])
        self._known: dict[str, list[dict[str, str]]] = {}
        #: The app's process, for a test that ends it.
        self.process: subprocess.Popen[bytes] | None = None

    def _rpc(self, method: str, params: dict[str, object]) -> dict[str, object]:
        self._request += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._request, "method": method,
                           "params": params}).encode()
        request = urllib.request.Request(  # noqa: S310 -- a fixed http URL on localhost
            self._url, data=body, headers={"Content-Type": "application/json",
                                           "Accept": "application/json, text/event-stream"})
        with urllib.request.urlopen(request, timeout=ANSWER) as answer:  # noqa: S310
            try:
                said = answer.read()
            except http.client.IncompleteRead as error:
                raise ConnectionError("the app ended in the middle of an answer") from error
        reply: dict[str, object] = json.loads(said.decode())
        if "error" in reply:
            raise RuntimeError("%s failed: %s" % (method, reply["error"]))
        return reply

    def _content(self, name: str, arguments: dict[str, object]) -> list[dict[str, str]]:
        reply = self._rpc("tools/call", {"name": name, "arguments": arguments})
        result = reply["result"]
        assert isinstance(result, dict)
        content: list[dict[str, str]] = result.get("content", [])
        if result.get("isError"):
            raise RuntimeError("%s failed: %s" % (name, content))
        return content

    def _tool(self, name: str, **arguments: object) -> dict[str, object]:
        texts = [part["text"] for part in self._content(name, arguments)
                 if part.get("type") == "text"]
        parsed: dict[str, object] = json.loads(texts[0]) if texts else {}
        return parsed

    def element(self, handle: dict[str, str]) -> Element:
        """One element as it is now."""
        return _element(handle, self._tool("get_element_properties", elementHandle=handle))

    def _part(self, name: str) -> list[dict[str, str]]:
        found = self._tool("find_elements_by_id", windowHandle=self._window, elementsId=name)
        handles = found.get("elementHandles") or []
        assert isinstance(handles, list)
        return handles

    def _read(self) -> list[Element]:
        """Every element of the window, read part by part.

        One read of the tree stops at 1000 elements and the window has
        more, so the tree is read where its parts begin: the toolbar, the
        side column, the status bar, each row (the row alone), each strip and each panel
        of a row, the parts of the matrix while it is shown, and each
        window that stands open over the mixer.
        """
        elements: list[Element] = []
        for name, limit in (("AppWindow::bar", 1000), ("AppWindow::side", 1000),
                            ("AppWindow::status", 1000),
                            ("AppWindow::first", 1), ("AppWindow::second", 1),
                            ("AppWindow::third", 1), ("Row::strip-of-row", 1000),
                            ("Row::settings-of-row", 1000), ("Row::eq-of-row", 1000),
                            ("Row::dynamics-of-row", 1000), ("Row::effects-of-row", 1000),
                            ("Row::room-of-row", 1000), ("AppWindow::matrix", 1),
                            ("MatrixView::bar", 1000), ("MatrixView::heads", 1000),
                            ("MatrixView::sources", 1000), ("MatrixView::cells", 1000),
                            ("WindowLayer::effects-window", 1000),
                            ("WindowLayer::roomeq-window", 1000),
                            ("WindowLayer::device-window", 1000),
                            ("WindowLayer::preferences-window", 1000),
                            ("WindowLayer::keys-window", 1000),
                            ("WindowLayer::files-window", 1000),
                            ("WindowLayer::desk-window", 1000),
                            ("WindowLayer::deskfiles-window", 1000),
                            ("WindowLayer::desksettings-window", 1000)):
            for handle in self._part(name):
                tree = self._tool("get_element_tree", elementHandle=handle, maxElements=limit)
                entries = tree.get("elements") or []
                assert isinstance(entries, list)
                assert not (limit > 1 and tree.get("truncated")), "%s has too many elements" % name
                elements += [_element(entry.get("handle") or {}, entry) for entry in entries]
        # An element without a role is nobody's to find: a word beside a
        # control, which the control itself carries as its name.
        elements = [element for element in elements if element.role or not element.label]
        self._known = {}
        for element in elements:
            if element.label:
                self._known.setdefault(element.label, []).append(element.handle)
        return elements

    def _search(self, label: str) -> list[Element]:
        """The elements with this name anywhere in the window: slow, and the
        only way to an element outside the parts above, such as a popup's."""
        found = self._tool("query_element_descendants", elementHandle=self._root,
                           queryStack=[{"matchDescendants": True},
                                       {"matchElementAccessibleLabel": label}], findAll=True)
        handles = found.get("elementHandles") or []
        assert isinstance(handles, list)
        unique = {(handle.get("index", "0"), handle.get("generation", "0")): handle
                  for handle in handles}
        found = [self.element(handle) for handle in unique.values()]
        return [element for element in found if element.role]

    def named(self, label: str) -> Element:
        """The one element with this accessible name, as it is now.

        An element keeps its handle while it lives, so a name that was seen
        before is read again by its handle; a new name costs one read of
        the window.
        """
        handles = self._known.get(label, [])
        if len(handles) == 1:
            try:
                element = self.element(handles[0])
            except RuntimeError:
                element = None
            if element is not None and element.label == label:
                return element
        found = [element for element in self._read() if element.label == label]
        if not found:
            found = self._search(label)
        assert len(found) == 1, "%d elements are named %r" % (len(found), label)
        return found[0]

    def inside(self, part: Element, label: str) -> Element:
        """The one element with this accessible name inside a part of the
        window: for a control that stands twice, in a panel and in a
        window over it."""
        found = [element for element in self.within(part)
                 if element.label == label and element.role]
        assert len(found) == 1, "%d elements in %r are named %r" % (
            len(found), part.label, label)
        return found[0]

    def within(self, part: Element) -> list[Element]:
        """Every element of a part of the window, by one question."""
        tree = self._tool("get_element_tree", elementHandle=part.handle, maxElements=1000)
        entries = tree.get("elements") or []
        assert isinstance(entries, list)
        assert not tree.get("truncated"), "%s has too many elements" % part.label
        return [_element(entry.get("handle") or {}, entry) for entry in entries]

    def in_row(self, row: str, label: str) -> Element:
        """The one element with this accessible name that stands in a row
        of the mixer: an interface names an input and an output alike."""
        frame = self.named(row)
        found = [element for element in self._read()
                 if element.label == label and frame.y <= element.y <= frame.bottom]
        assert len(found) == 1, "%d elements in %r are named %r" % (len(found), row, label)
        return found[0]

    def has(self, label: str) -> bool:
        """Whether an element with this accessible name is shown now."""
        return any(element.label == label for element in self._read()) or bool(
            self._search(label))

    def of_kind(self, kind: str) -> list[Element]:
        """Every shown element of a component, such as ``Strip`` or ``Fader``."""
        return [element for element in self._read() if element.kind == kind]

    def click(self, element: Element, double: bool = False, right: bool = False) -> None:
        """Press and release on the element's centre: once or twice with
        the left button, or once with the right one."""
        self._tool("click_element", elementHandle=element.handle,
                   action="DoubleClick" if double else "SingleClick",
                   button="Right" if right else "Left")

    def act(self, element: Element) -> None:
        """What a screen reader's press does: the element's own action."""
        self._tool("invoke_accessibility_action", elementHandle=element.handle,
                   action="Default_")

    def drag(self, element: Element, x: float, y: float, shift: bool = False,
             right: bool = False) -> None:
        """Press on the element's centre, move to a place in the window,
        release: with the left button, or with the right one."""
        self._tool("drag_element", elementHandle=element.handle,
                   target={"x": x, "y": y}, modifiers={"shift": shift},
                   button="Right" if right else "Left")

    def scroll(self, element: Element, up: bool, shift: bool = False) -> None:
        self._tool("scroll_element", elementHandle=element.handle, deltaX=0,
                   deltaY=120 if up else -120, modifiers={"shift": shift})

    def stroke(self, element: Element, x: float, y: float = 0) -> None:
        """A wheel that turns sideways or a stroke on a touchpad, over the
        element's centre: a negative x shows what lies further right."""
        self._tool("scroll_element", elementHandle=element.handle, deltaX=x, deltaY=y)

    def point(self, x: float, y: float) -> None:
        """Move the pointer to a place in the window, no button held."""
        self._tool("move_pointer", windowHandle=self._window, position={"x": x, "y": y})

    def key(self, text: str, control: bool = False, shift: bool = False) -> None:
        """Press and release a key, with Control or Shift held where asked."""
        held = [name for name, wanted in ((_CONTROL, control), (_SHIFT, shift)) if wanted]
        for name in held:
            self._tool("dispatch_key_event", windowHandle=self._window, text=name,
                       eventType="Press")
        self._tool("dispatch_key_event", windowHandle=self._window, text=text)
        for name in reversed(held):
            self._tool("dispatch_key_event", windowHandle=self._window, text=name,
                       eventType="Release")

    def picture(self) -> Picture:
        for part in self._content("take_screenshot", {"windowHandle": self._window,
                                                      "imageMimeType": "image/png"}):
            if part.get("type") == "image":
                return Picture(base64.b64decode(part["data"]))
        raise RuntimeError("the screenshot holds no image")


def _element(handle: dict[str, str], found: dict[str, object]) -> Element:
    """An element from what the interface says of it."""
    names = found.get("typeNamesAndIds") or [{}]
    place = found.get("absolutePosition") or {}
    size = found.get("size") or {}
    assert isinstance(names, list)
    assert isinstance(place, dict)
    assert isinstance(size, dict)
    return Element(handle=handle, kind=str(names[0].get("typeName", "")),
                   role=str(found.get("accessibleRole", "")),
                   label=str(found.get("accessibleLabel", "")),
                   value=str(found.get("accessibleValue", "")),
                   description=str(found.get("accessibleDescription", "")),
                   checked=bool(found.get("accessibleChecked", False)),
                   enabled=bool(found.get("accessibleEnabled", False)),
                   x=float(place.get("x", 0.0)), y=float(place.get("y", 0.0)),
                   width=float(size.get("width", 0.0)), height=float(size.get("height", 0.0)))


def running(width: int = 1600, height: int = 1000, moment: float = 1.0
            ) -> AbstractContextManager[Window]:
    """The app with its example desk, its signal held at one moment."""
    return started(["-m", "oscmix_desk_app", "--demo", "--demo-time", str(moment),
                    "--size", "%dx%d" % (width, height)])


#: The interface of a scripted peer and of the simulated MIDI, by the name it is kept under.
INTERFACE = "Fireface UCX II (00000000)"


def live(endpoint: Path, holder: int, width: int = 1600, height: int = 1000,
         environment: dict[str, str] | None = None, met: bool = True
         ) -> AbstractContextManager[Window]:
    """The app behind a control socket: the backend there belongs to the
    process ``holder``. The interface is one the app has ``met`` before: it
    asked then what the playback channels shall do, and was told to leave
    them, so its question does not stand over the mixer."""
    own = {"XDG_CONFIG_HOME": str(short_directory()), **(environment or {})}
    kept = Path(own["XDG_CONFIG_HOME"], "oscmix-desk", "app", "preferences.json")
    if met and not kept.exists():
        kept.parent.mkdir(parents=True)
        kept.write_text(json.dumps({"version": 1, "view": {}, "interfaces": {
            INTERFACE: {"desk": {"playback": "keep"}}}}))
    return started([str(PROJECT_ROOT / "tests" / "app_live.py"), str(endpoint), str(holder),
                    "%dx%d" % (width, height)], own)


@contextmanager
def started(arguments: list[str], environment: dict[str, str] | None = None
            ) -> Iterator[Window]:
    """The app as a process of its own, started with these arguments."""
    process = subprocess.Popen(
        [sys.executable, *arguments], env={**headless_environment(), **(environment or {})},
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        shown = _connect(process)
        shown.process = process
        yield shown
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.stderr is not None:
            process.stderr.close()


def _connect(process: "subprocess.Popen[bytes]") -> Window:
    deadline = time.monotonic() + _START_SECONDS
    while True:
        if process.poll() is not None:
            assert process.stderr is not None
            raise RuntimeError("the app ended at start: %s" % process.stderr.read().decode())
        try:
            return Window(port_of(process.pid))
        except (urllib.error.URLError, ConnectionError, IndexError):
            if time.monotonic() > deadline:
                raise
            time.sleep(0.05)


def _decode_png(data: bytes) -> tuple[int, int, list[bytes]]:
    """The rows of an 8-bit RGBA or RGB PNG, as RGBA bytes."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    offset, packed, width, height, channels = 8, b"", 0, 0, 4
    while offset < len(data):
        length, kind = struct.unpack(">I4s", data[offset:offset + 8])
        chunk = data[offset + 8:offset + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour = struct.unpack(">IIBB", chunk[:10])
            assert depth == 8, "only 8 bits per channel are read"
            assert colour in (2, 6), "only RGB and RGBA are read"
            channels = 4 if colour == 6 else 3
        elif kind == b"IDAT":
            packed += chunk
        offset += 12 + length
    raw = zlib.decompress(packed)
    stride = width * channels
    rows: list[bytes] = []
    previous = bytearray(stride)
    for line in range(height):
        start = line * (stride + 1)
        row = _unfilter(raw[start], bytearray(raw[start + 1:start + 1 + stride]),
                        previous, channels)
        previous = row
        if channels == 4:
            rows.append(bytes(row))
        else:
            rgba = bytearray()
            for at in range(0, stride, 3):
                rgba += row[at:at + 3] + b"\xff"
            rows.append(bytes(rgba))
    return width, height, rows


def _unfilter(kind: int, row: bytearray, above: bytearray, step: int) -> bytearray:
    """Undo one row's PNG filter in place."""
    for at in range(len(row)):
        left = row[at - step] if at >= step else 0
        up = above[at]
        corner = above[at - step] if at >= step else 0
        if kind == 1:
            row[at] = (row[at] + left) & 0xFF
        elif kind == 2:
            row[at] = (row[at] + up) & 0xFF
        elif kind == 3:
            row[at] = (row[at] + (left + up) // 2) & 0xFF
        elif kind == 4:
            guess = left + up - corner
            near = min((abs(guess - left), 0, left), (abs(guess - up), 1, up),
                       (abs(guess - corner), 2, corner))
            row[at] = (row[at] + near[2]) & 0xFF
    return row

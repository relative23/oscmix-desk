"""What a menu or a key can ask of the app: every command once, with its
word, its key and whether it can be done now.

The menu bar, the keys and the window that lists the keys are built from
the tables here, so they cannot disagree with each other. A command acts
on the board; the two that reach beyond it (leaving the app, the full
screen) are told to whoever owns the window. Nothing here knows the
toolkit.
"""

from collections.abc import Callable

from .board import GROUP_KINDS, GROUPS_PER_KIND, LAYOUT_NAMES, PANELS, SNAPSHOT_NAMES, Board
from .boardparts import WINDOWS
from .colours import CHOICES
from .deskeditor import EXPORT
from .deskview import FILTERS as DESK_FILTERS

#: Keys without a letter, as a key event names them, and the words the
#: menus and the list of keys use for them.
_NAMED = {
    "\uf700": "Up", "\uf701": "Down", "\uf702": "Left", "\uf703": "Right",
    "\uf705": "F2", "\uf708": "F5", "\uf70e": "F11", "\u001b": "Esc",
}

#: The windows by the words in their title bars.
WINDOW_TITLES = {
    "effects": "Effects: reverb and echo", "roomeq": "Room EQ", "device": "Device",
    "preferences": "Preferences", "keys": "Keyboard and mouse",
    "files": "Recorder files", "about": "About oscmix-desk", "desk": "Desk",
    "deskfiles": "Desk files",
    "desksettings": "Desk settings", "playback": "Playback channels",
    "updates": "Updates",
}

#: The line that starts the interface's stopped service.
START = "Start oscmix.service"
#: Every key the app takes when no control wants it: the chord, the
#: command and its argument.
SHORTCUTS: dict[str, tuple[str, int]] = {
    "Ctrl+Z": ("undo", 0), "Ctrl+Shift+Z": ("redo", 0), "Ctrl+Y": ("redo", 0),
    "Ctrl+C": ("copy", 0), "Ctrl+V": ("paste", 0), "F2": ("rename", 0),
    "Ctrl+,": ("window", WINDOWS.index("preferences")),
    "X": ("toggle-view", 0), "F11": ("full-screen", 0), "F5": ("read-again", 0),
    "Ctrl+W": ("close-window", 0), "Ctrl+Q": ("quit", 0), "Esc": ("escape", 0),
    **{"Ctrl+%d" % (slot + 1): ("snapshot", slot) for slot in range(len(SNAPSHOT_NAMES))},
    "M": ("mute", 0), "S": ("solo", 0), "Left": ("select", -1), "Right": ("select", 1),
    "Up": ("fader", 1), "Down": ("fader", -1),
}
#: The keys that belong to the selected strip, and so to the mixer only.
_STRIP_COMMANDS = ("mute", "solo", "select", "fader")

#: The keys as the window that lists them words them, in its order.
KEY_LINES = (
    (("Ctrl+Z",), "Undo"),
    (("Ctrl+Shift+Z", "Ctrl+Y"), "Redo"),
    (("X",), "Switch between the mixer and the matrix"),
    (("Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+4", "Ctrl+5", "Ctrl+6", "Ctrl+7", "Ctrl+8"),
     "Recall snapshot 1 to 8"),
    (("Left", "Right"), "Select the previous or the next channel"),
    (("Up", "Down"), "Move the selected channel's fader by 0.5 dB"),
    (("M",), "Mute the selected channel"),
    (("S",), "Solo the selected channel"),
    (("F2",), "Rename the selected channel"),
    (("Ctrl+C",), "Copy the selected channel's settings"),
    (("Ctrl+V",), "Paste them onto the selected channel"),
    (("F5",), "Read the interface again"),
    (("Ctrl+,",), "Preferences"),
    (("F11",), "Full screen"),
    (("Ctrl+W",), "Close the window in front"),
    (("Esc",), "End choosing a group or storing; else close the window in front"),
    (("Ctrl+Q",), "Quit"),
)
#: What the pointer does, in the same window.
MOUSE_LINES = (
    ("Wheel on a fader or a cell", "Steps of 0.5 dB"),
    ("Double-click a fader", "0 dB"),
    ("Click the level below a fader", "Type a level; so does Return or a digit on the fader"),
    ("Drag a knob up or right", "Turn it"),
    ("Wheel or arrow keys on a knob", "One step; with Shift a fine one"),
    ("Double-click a knob", "Its neutral value, where it has one"),
    ("Return or a digit on a knob", "Type its value"),
    ("Drag a point of a curve", "Frequency and gain; the wheel sets its width"),
    ("Arrow keys on a point of a curve", "Frequency and gain"),
    ("Double-click a cell of the matrix", "0 dB, or off"),
    ("Sideways wheel, Shift and wheel", "Move a row that is wider than the window"),
    ("Drag a window's title", "Move the window"),
    ("Right-click a strip", "The channel's menu"),
)


def chord(text: str, control: bool, shift: bool) -> str:
    """A key event as the tables name it: Ctrl+Shift+Z, X, F2. Shift
    counts with Control only: a letter is the same key either way."""
    # A key without a sign that the tables do not name is no chord:
    # Shift and Control come as such keys of their own.
    name = _NAMED.get(text) or (text.upper() if len(text) == 1 and text.isprintable() else "")
    if not name:
        return ""
    return ("Ctrl+" if control else "") + ("Shift+" if control and shift else "") + name


#: How high a line of each kind stands in a menu, in pixels, and the
#: padding above and below the lines.
LINE_HEIGHTS = {"item": 26, "separator": 9, "heading": 22, "choices": 26, "swatches": 26}
MENU_PADDING = 5


def _item(label: str, command: str, argument: int = 0, checked: bool = False,
          enabled: bool = True, key: str | None = None, name: str = "") -> dict[str, object]:
    """A line that stands for a command. ``name`` is what it is called
    where its word alone does not tell it apart from another line."""
    return {"kind": "item", "label": label, "name": name or label,
            "key": _key_of(command, argument) if key is None else key,
            "checked": checked, "enabled": enabled, "command": command, "argument": argument}


def _choices(label: str, command: str, argument: int, marks: list[bool]) -> dict[str, object]:
    """A line of small keys under one word: the first key is the command
    with this argument, each further one with the next. ``marks`` says
    which of them are lit."""
    return {"kind": "choices", "label": label, "name": label, "key": "", "checked": False,
            "enabled": True, "command": command, "argument": argument, "marks": marks}


def _swatches(marks: list[bool]) -> dict[str, object]:
    """The line of the colours: a swatch for each, the first for none."""
    return {**_choices("Colour", "colour", 0, marks), "kind": "swatches",
            "names": [colour or "none" for colour in CHOICES]}


def _plain(kind: str, label: str = "") -> dict[str, object]:
    """A line that is no command: a separator or a heading."""
    return {"kind": kind, "label": label, "name": label, "key": "", "checked": False,
            "enabled": False, "command": "", "argument": 0}


def _key_of(command: str, argument: int) -> str:
    """The first key a command has, to print beside it in a menu."""
    return next((key for key, bound in SHORTCUTS.items() if bound == (command, argument)), "")


class Commands:
    """The commands of the app, for one board."""

    def __init__(self, board: Board, leave: Callable[[], None] | None = None,
                 read: Callable[[], None] | None = None,
                 start: Callable[[], None] | None = None) -> None:
        self.board = board
        self._leave = leave
        #: Asks the interface for its state once more, and starts its
        #: stopped service; None where the board stands before no interface.
        self._read = read
        self._start = start
        #: Whether the window is to fill the screen.
        self.full_screen = False

    # -- doing ---------------------------------------------------------------

    def run(self, command: str, argument: int = 0) -> None:
        """Do a command by its name; ``argument`` says which one of a kind."""
        actions = self._actions()
        if command not in actions:
            raise ValueError("no such command: %s" % command)
        actions[command](argument)

    def press(self, text: str, control: bool, shift: bool) -> bool:
        """A key that no control wanted. True if it is one of the app's:
        then it is done, as far as it can be done now."""
        bound = SHORTCUTS.get(chord(text, control, shift))
        if bound is None:
            return False
        command, argument = bound
        if command in _STRIP_COMMANDS and self.board.view != "mixer":
            return False
        self.run(command, argument)
        return True

    def _actions(self) -> dict[str, Callable[[int], None]]:
        board = self.board
        return {
            "undo": lambda _: board.undo(),
            "redo": lambda _: board.redo(),
            "copy": lambda _: board.copy_settings(),
            "paste": lambda _: board.paste_settings(),
            "reset-channel": lambda _: board.reset_channel(),
            "rename": lambda _: board.name_selected(),
            "window": lambda which: board.open_window(WINDOWS[which]),
            "updates": lambda _: self._updates(),
            "desk-filter": self._desk_filter,
            "desk-page": self._desk_page,
            "desk-capture": lambda _: self._desk_capture(),
            "desk-files": lambda which: board.open_files(("", EXPORT)[which]),
            "desk-settings": lambda _: board.open_settings(),
            "close-window": lambda _: self._close_front(),
            "close-windows": lambda _: board.windows.clear(),
            "quit": lambda _: self._quit(),
            "read-again": lambda _: self._read() if self._read is not None else None,
            "start-service": lambda _: self._start() if self._start is not None else None,
            "view": lambda which: board.show(("mixer", "matrix")[which]),
            "toggle-view": lambda _: board.show("mixer" if board.view == "matrix" else "matrix"),
            "rows": lambda rows: self._option("two-rows", board.two_rows, rows == 2),
            "meters": lambda rms: self._option("rms", board.show_rms, rms == 1),
            "record-view": lambda _: board.switch_option("record-view"),
            "full-screen": lambda _: setattr(self, "full_screen", not self.full_screen),
            "clear-solo": lambda _: board.clear_solo(),
            "snapshot": board.press_snapshot,
            "store-snapshot": lambda _: board.store_mode(),
            "layout": board.press_layout,
            "show-all": lambda _: board.show_all(),
            "hide-selected": lambda _: board.hide_selected(),
            "panel": lambda which: board.toggle_selected_panel(PANELS[which]),
            "group": lambda which: board.toggle_selected_group(
                GROUP_KINDS[which // GROUPS_PER_KIND], which % GROUPS_PER_KIND),
            "colour": board.wear,
            "monitor-input": lambda _: self._monitor(),
            "show-in-matrix": lambda _: board.show_in_matrix(),
            "mute": lambda _: self._strip_key("mute"),
            "solo": lambda _: self._strip_key("solo"),
            "select": board.select_beside,
            "fader": self._strip_fader,
            "escape": lambda _: self._escape(),
        }

    def _option(self, option: str, now: bool, wanted: bool) -> None:
        if now != wanted:
            self.board.switch_option(option)

    def _updates(self) -> None:
        """Show the window and check at once, as the line says."""
        self.board.open_window("updates")
        self.board.ask_updates()

    def _desk_filter(self, which: int) -> None:
        self.board.filter_desk(which)
        self.board.open_window("desk")

    def _desk_page(self, which: int) -> None:
        self.board.page_desk(which)
        self.board.open_window("desk")

    def _desk_capture(self) -> None:
        self.board.open_window("desk")
        self.board.ask_capture()

    def _quit(self) -> None:
        """End the app, once no edit of a desk's file would go unsaid."""
        if self._leave is not None and self.board.may_leave():
            self._leave()

    def _close_front(self) -> None:
        if self.board.windows:
            self.board.close_window(self.board.windows[-1])

    def _strip_key(self, key: str) -> None:
        selected = self.board.selected_place()
        if selected is not None:
            self.board.press(*selected, key)

    def _monitor(self) -> None:
        if self.board.example or self.board.presence == "ready":
            self.board.monitor_input()
        else:
            self.board.say("Wait for the interface before monitoring")

    def _strip_fader(self, steps: int) -> None:
        selected = self.board.selected_place()
        if selected is not None:
            self.board.step_fader(*selected, steps)

    def _escape(self) -> None:
        """Leave what is being done: choosing a group's members, then
        storing a snapshot; with neither, close the window in front."""
        board = self.board
        if board.groups.editing is not None:
            board.edit_groups()
        elif board.storing:
            board.store_mode()
        else:
            self._close_front()

    # -- showing -------------------------------------------------------------

    def menus(self) -> list[dict[str, object]]:
        """The menu bar: each menu with its lines as they stand now."""
        return [_laid_out(title, items) for title, items in (
            ("File", self._file()), ("Edit", self._edit()), ("View", self._view()),
            ("Desk", self._desk()), ("Mixer", self._mixer()), ("Device", self._device()),
            ("Window", self._window()), ("Help", self._help()))]

    def _file(self) -> list[dict[str, object]]:
        return [
            _item("Close window", "close-window", enabled=bool(self.board.windows)),
            _plain("separator"),
            _item("Quit", "quit"),
        ]

    def _edit(self) -> list[dict[str, object]]:
        board = self.board
        history = board.history
        can = board.can_copy()
        return [
            _item("Undo %s" % history.undo_label if history.undo_label else "Undo", "undo",
                  enabled=bool(history.undo_label)),
            _item("Redo %s" % history.redo_label if history.redo_label else "Redo", "redo",
                  enabled=bool(history.redo_label)),
            _plain("separator"),
            _item("Copy channel settings", "copy", enabled=can),
            _item("Paste channel settings", "paste",
                  enabled=can and board.clipboard is not None),
            _item("Reset channel", "reset-channel", enabled=can),
            _item("Rename channel\u2026", "rename", enabled=board.selected() is not None),
            _plain("separator"),
            _item("Preferences\u2026", "window", WINDOWS.index("preferences")),
        ]

    def _view(self) -> list[dict[str, object]]:
        board = self.board
        return [
            _item("Mixer", "view", 0, checked=board.view == "mixer", key="X"),
            _item("Matrix", "view", 1, checked=board.view == "matrix", key="X"),
            _plain("separator"),
            _item("Three rows", "rows", 3, checked=not board.two_rows),
            _item("Two rows (hide playback)", "rows", 2, checked=board.two_rows),
            _plain("separator"),
            _plain("heading", "Meters"),
            _item("Peak and RMS", "meters", 1, checked=board.show_rms),
            _item("Peak only", "meters", 0, checked=not board.show_rms),
            _plain("separator"),
            _item("Record view", "record-view", checked=board.record_view),
            _plain("separator"),
            _item("Full screen", "full-screen", checked=self.full_screen),
        ]

    def _desk(self) -> list[dict[str, object]]:
        board = self.board
        return [
            _item("Desk against the interface\u2026", "desk-page", 0),
            _item("Compare two desks\u2026", "desk-page", 1),
            _item("Check the desk's files\u2026", "desk-page", 2),
            _item("Add to the desk\u2026", "desk-page", 3),
            _item("Desk settings\u2026", "desk-settings"),
            _item("Edit the desk's files\u2026", "desk-files", 0),
            _plain("separator"),
            _item("Save the interface as a profile\u2026", "desk-capture"),
            _item("Show the interface as a config\u2026", "desk-files", 1),
            _plain("separator"),
            _plain("heading", "Show"),
            *[_item(words, "desk-filter", which, checked=board.desk_filter == key,
                    name="Show %s" % words.lower())
              for which, (key, words) in enumerate(DESK_FILTERS)],
        ]

    def _mixer(self) -> list[dict[str, object]]:
        board = self.board
        selected = board.mixer.selected
        return [
            _item("Clear solo", "clear-solo", enabled=board.solo_count() > 0),
            _plain("separator"),
            _plain("heading", "Snapshots"),
            *[_item(name, "snapshot", slot, checked=board.snapshot_selected == slot,
                    enabled=board.storing or board.snapshots[slot] is not None,
                    name="Snapshot %s" % name)
              for slot, name in enumerate(SNAPSHOT_NAMES)],
            _item("Store into a slot\u2026", "store-snapshot", checked=board.storing),
            _plain("separator"),
            _plain("heading", "Layouts"),
            *[_item(name, "layout", slot, checked=board.layout_selected == slot,
                    name="Layout %s" % name)
              for slot, name in enumerate(LAYOUT_NAMES)],
            _item("Show all channels", "show-all", enabled=bool(board.hidden)),
            _item("Hide the selected channel", "hide-selected",
                  enabled=selected is not None and selected not in board.hidden),
            _plain("separator"),
            _item("Effects\u2026", "window", WINDOWS.index("effects")),
            _item("Room EQ\u2026", "window", WINDOWS.index("roomeq")),
        ]

    def _device(self) -> list[dict[str, object]]:
        return [_item("Control room settings\u2026", "window", WINDOWS.index("device")),
                _item("Playback channels\u2026", "window", WINDOWS.index("playback")),
                _item("Recorder files\u2026", "window", WINDOWS.index("files")),
                _plain("separator"),
                _item("Read the interface again", "read-again", enabled=self._read is not None),
                _item(START, "start-service",
                      enabled=self._start is not None and self.board.startable)]

    def _window(self) -> list[dict[str, object]]:
        board = self.board
        # The window in front first.
        listed = [_item(WINDOW_TITLES[name], "window", WINDOWS.index(name),
                        checked=name == board.windows[-1])
                  for name in reversed(board.windows)]
        return [
            *(listed or [_item("No open windows", "", enabled=False)]),
            _plain("separator"),
            _item("Close all windows", "close-windows", enabled=bool(board.windows)),
        ]

    def _help(self) -> list[dict[str, object]]:
        return [_item("Keyboard and mouse", "window", WINDOWS.index("keys")),
                _plain("separator"),
                _item("Check for updates\u2026", "updates"),
                _item("About oscmix-desk", "window", WINDOWS.index("about"))]

    def strip_menu(self) -> dict[str, object]:
        """The menu of a strip: what a right press on it offers for its
        channel, which that press has selected."""
        board = self.board
        place = board.mixer.selected
        if place is None:
            return _laid_out("Channel", [])
        channel = board.mixer.channel(*place)
        shown = board.open.get(place, set())
        has = board.can_copy()
        monitor = []
        if channel.row == "input":
            monitor.append(_item("Monitor on Phones 7/8", "monitor-input",
                                 checked=board.monitored(channel)))
        return _laid_out("Channel", [
            _item("Rename\u2026", "rename"),
            _plain("separator"),
            # A playback channel has its settings panel only.
            *[_item(word, "panel", which, checked=PANELS[which] in shown)
              for which, word in enumerate(("Settings", "EQ", "Dynamics")) if has or which == 0],
            _plain("separator"),
            _item("Solo", "solo", checked=channel.solo),
            _item("Mute", "mute", checked=channel.mute),
            _plain("separator"),
            *[_choices("%s group" % kind.capitalize(), "group", which * GROUPS_PER_KIND,
                       [place in members for members in board.groups.members[kind]])
              for which, kind in enumerate(GROUP_KINDS)],
            _swatches([board.colour(channel) == colour for colour in CHOICES]),
            _item("Hide channel", "hide-selected"),
            _plain("separator"),
            _item("Copy settings", "copy", enabled=has),
            _item("Paste settings", "paste", enabled=has and board.clipboard is not None),
            _item("Reset channel", "reset-channel", enabled=has),
            _plain("separator"),
            _item("Show in matrix", "show-in-matrix"),
            *monitor,
        ])


def _laid_out(title: str, items: list[dict[str, object]]) -> dict[str, object]:
    """A menu as the window lays it out: where each line stands, and for
    the arrow keys which line that can be chosen comes before and after
    each one, round and round."""
    ready = [place for place, item in enumerate(items)
             if item["kind"] in ("item", "choices", "swatches") and item["enabled"]]
    top = MENU_PADDING
    for place, item in enumerate(items):
        item["top"] = top
        top += LINE_HEIGHTS[str(item["kind"])]
        after = [other for other in ready if other > place]
        before = [other for other in ready if other < place]
        item["next"] = (after[0] if after else ready[0]) if ready else -1
        item["previous"] = (before[-1] if before else ready[-1]) if ready else -1
    return {"title": title, "items": items, "height": top + MENU_PADDING,
            "first": ready[0] if ready else -1, "last": ready[-1] if ready else -1}


def key_lines() -> list[dict[str, str]]:
    """The window that lists the keys: every key and what it does. Two
    keys for one thing share a line, and a run of keys names its ends."""
    return [{"keys": " / ".join(chords) if len(chords) < 3
             else "%s \u2026 %s" % (chords[0], chords[-1]), "text": text}
            for chords, text in KEY_LINES]


def mouse_lines() -> list[dict[str, str]]:
    """The same window's second list: what the pointer does."""
    return [{"keys": gesture, "text": text} for gesture, text in MOUSE_LINES]

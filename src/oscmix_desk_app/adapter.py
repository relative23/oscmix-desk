"""The one module that knows the toolkit.

It loads the window from the ``.slint`` files, fills it from the board,
passes every request of a control on to the board and draws the answer.
Nothing is decided here; Slint calls its Python API a beta, and an update
of it should touch this file and no other.
"""

import datetime
import math
import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import slint

from . import (
    about,
    channelviews,
    device,
    effects,
    matrixviews,
    panels,
    processing,
    quickviews,
    roomviews,
    startup,
    windowviews,
)
from .board import Board
from .commands import Commands, key_lines, mouse_lines
from .meters import Levels, Meters
from .mixer import ROWS, scale_marks
from .screens import SMALLEST
from .session import Session
from .windowsize import Watch

#: The directory of the window's files; its project file names the main one.
UI = Path(__file__).parent / "ui"
#: The window's properties that hold a row's strips, its levels and the
#: number of its shown strips.
_STRIPS = {"input": "inputs", "playback": "playback", "output": "outputs"}
_LEVELS = {"input": "input_levels", "playback": "playback_levels",
           "output": "output_levels"}
_SHOWN = {"input": "inputs_shown", "playback": "playback_shown", "output": "outputs_shown"}
#: The window's properties that hold a row's open panels of each kind, and
#: the function that says what each of them shows. The playback row has
#: settings only.
_PANELS: dict[str, tuple[str, Callable[[Board, str], list[dict[str, object]]]]] = {
    "settings": ("%s_settings", channelviews.settings_views),
    "eq": ("%s_equalizers", channelviews.eq_views),
    "dynamics": ("%s_dynamics", channelviews.dynamics_views),
}
#: The requests of keys that go from the window once they are pressed: a
#: panel's own closing key, and the answers to a question.
_LEAVING = ("panel_closed", "phantom_answered", "recorder_answered", "option_answered",
            "setting_answered", "desk_answered", "capture_answered", "desk_folder_answered")
#: How often the window takes in what the interface said and sends what a
#: hand changed.
FRAME = datetime.timedelta(milliseconds=16)
#: How often the meters are written: thirty times a second. Each change of
#: a meter has the whole window drawn again.
METERS = datetime.timedelta(milliseconds=33)
#: After this the window stands at its size and a hand may make it smaller.
STANDS = datetime.timedelta(seconds=1)


def shaped(view: object) -> Any:
    """A view as the window takes it: every list in it becomes a model."""
    if isinstance(view, dict):
        return {name: shaped(value) for name, value in view.items()}
    if isinstance(view, list):
        return slint.ListModel([shaped(entry) for entry in view])
    return view


class Rows:
    """A list the window shows, rewritten row by row where it changed.

    A row that stays keeps its element in the window, so a control under
    the hand is not drawn anew while the hand moves it. Where rows come and
    go in the middle, ``name`` is the value that tells which is which: a new
    one gets a new element at its place, and the others keep theirs.
    """

    def __init__(self, make: Callable[..., Any], views: Sequence[dict[str, object]],
                 name: str = "") -> None:
        self._make = make
        self._views = list(views)
        self._name = name
        self.model: Any = slint.ListModel([make(**view) for view in views])

    def _follow(self, views: Sequence[dict[str, object]]) -> None:
        """Take out the rows that went and put in those that came."""
        names = [view[self._name] for view in views]
        for row in reversed(range(len(self._views))):
            if self._views[row][self._name] not in names:
                del self._views[row]
                del self.model[row]
        held = [view[self._name] for view in self._views]
        for row, view in enumerate(views):
            if view[self._name] not in held:
                self._views.insert(row, view)
                self.model.insert(row, self._make(**view))

    def show(self, views: Sequence[dict[str, object]]) -> None:
        if self._name:
            self._follow(views)
        for row, view in enumerate(views[:len(self._views)]):
            if self._views[row] != view:
                self._views[row] = view
                self.model[row] = self._make(**view)
        for view in views[len(self._views):]:
            self._views.append(view)
            self.model.append(self._make(**view))
        while len(self._views) > len(views):
            self._views.pop()
            del self.model[len(self._views)]


class Values:
    """Single values the window shows, each written only when it changed:
    a list that is written anew closes the chooser that shows it, and a
    panel that is written anew is drawn anew."""

    def __init__(self, window: Any) -> None:
        self._window = window
        self._shown: dict[str, object] = {}

    def show(self, name: str, value: object) -> None:
        if name not in self._shown or self._shown[name] != value:
            self._shown[name] = value
            setattr(self._window, name, shaped(value))


class MixerWindow:
    """The main window, bound to a board and to a source of levels. With
    a session, what the board holds is kept the same as an interface."""

    def __init__(self, board: Board, levels: Levels,
                 clock: Callable[[], float] = time.monotonic,
                 session: Session | None = None, version: str = "") -> None:
        # The id counts only when it is set before the window is there.
        slint.set_xdg_app_id(startup.APP_ID)
        self._ui = slint.load_file(UI)
        self.window: Any = self._ui.AppWindow()
        self._board = board
        self._session = session
        self._levels = Meters(board, levels, clock)
        self.window.marks = slint.ListModel(
            [self._ui.ScaleMark(**mark) for mark in scale_marks()])
        self.window.reverb_types = slint.ListModel(list(effects.REVERB_TYPES))
        self.window.echo_types = slint.ListModel(list(effects.ECHO_TYPES))
        self.window.echo_highcuts = slint.ListModel(list(effects.ECHO_HIGHCUTS))
        self.window.hold_choices = slint.ListModel(windowviews.hold_choices())
        self.window.room_marks = shaped(roomviews.marks())
        self.window.key_lines = shaped(key_lines())
        self.window.mouse_lines = shaped(mouse_lines())
        self.window.about_window = shaped(
            about.about_window(version or "not known", Path(__file__).parent))
        self._commands = Commands(board, leave=slint.quit_event_loop,
                                  read=session.read_again if session is not None else None,
                                  start=session.start_service if session is not None else None)
        #: Counts up when the window's own keys take the keyboard: a strip was
        #: chosen, or the part that had it is gone; and with every menu of a
        #: strip that was asked for. And the view and the windows drawn last.
        self._chosen = 0
        #: Who is told how the window stands, and whether it does yet.
        self._standing: Watch | None = None
        self._stands = self._maximize = False
        self._most: tuple[int, int] | None = None
        self._stood = board.view, len(board.windows)
        self._asked = 0
        self.window.volume_scale = quickviews.volume_scale()
        self._values = Values(self.window)
        self._strips = {row: Rows(self._ui.StripData, panels.strip_views(board, row))
                        for row in ROWS}
        self._meters = {row: Rows(self._ui.Level, views)
                        for row, views in self._levels.frame().items()}
        for row in ROWS:
            setattr(self.window, _STRIPS[row], self._strips[row].model)
            setattr(self.window, _LEVELS[row], self._meters[row].model)
        self._snapshots = Rows(self._ui.SlotData, panels.snapshot_views(board))
        self._layouts = Rows(self._ui.SlotData, panels.layout_views(board))
        self._groups = Rows(self._ui.GroupData, panels.group_views(board))
        self.window.snapshots = self._snapshots.model
        self.window.layouts = self._layouts.model
        self.window.groups = self._groups.model
        self.window.plot_marks = shaped(channelviews.plot_marks())
        self.window.presets = slint.ListModel(list(processing.PRESETS))
        self._panels: dict[tuple[str, str], Rows] = {}
        for row in ROWS:
            for kind, (name, _) in _PANELS.items():
                if row == "playback" and kind != "settings":
                    continue
                self._panels[row, kind] = Rows(lambda **view: shaped(view), [], "index")
                setattr(self.window, name % row, self._panels[row, kind].model)
        self._matrix = {part: Rows(lambda **view: shaped(view), [])
                        for part in ("heads", "lines", "cells")}
        for part, rows in self._matrix.items():
            setattr(self.window, "matrix_%s" % part, rows.model)
        self._fx = {part: Rows(lambda **view: shaped(view), []) for part in ("sends", "returns")}
        for part, rows in self._fx.items():
            setattr(self.window, "fx_%s" % part, rows.model)
        self._room = {part: Rows(lambda **view: shaped(view), []) for part in ("outputs", "bands")}
        for part, rows in self._room.items():
            setattr(self.window, "room_%s" % part, rows.model)
        self._files = Rows(lambda **view: shaped(view), [])
        self.window.file_lines = self._files.model
        self._desk = Rows(lambda **view: shaped(view), [])
        self.window.desk_lines = self._desk.model
        self._desk_files = Rows(lambda **view: shaped(view), [])
        self.window.deskfile_lines = self._desk_files.model
        self._settings = Rows(lambda **view: shaped(view), [], "key")
        self.window.setting_lines = self._settings.model
        self._facts = {card: Rows(lambda **view: shaped(view), [], "path")
                       for card in device.CARDS}
        for card, rows in self._facts.items():
            setattr(self.window, "%s_lines" % card, rows.model)
        self._bind()
        self._draw()
        self._timer = slint.Timer()
        self._timer.start(slint.TimerMode.Repeated, FRAME, self._tick)
        self._meter_timer = slint.Timer()
        self._meter_timer.start(slint.TimerMode.Repeated, METERS, self._show_meters)

    def _bind(self) -> None:
        """Pass every request of a control to the board and draw the answer."""
        board = self._board
        requests: dict[str, Callable[..., None]] = {
            "fader_moved": board.move_fader, "fader_stepped": board.step_fader,
            "fader_reset": board.reset_fader, "fader_typed": board.type_fader,
            "knob_typed": board.type_knob, "effect_typed": board.type_effect,
            "room_typed": board.type_room, "cell_knob_typed": board.type_cell_knob,
            "knob_turned": board.turn,
            "knob_stepped": board.step_knob, "knob_reset": board.reset_knob,
            "key_pressed": board.press, "held": board.hold,
            "undo": board.undo, "redo": board.redo, "mix_for": board.mix_for,
            "clear_solo": board.clear_solo, "snapshot_pressed": board.press_snapshot,
            "snapshot_store": board.store_mode, "group_pressed": board.press_group,
            "group_edit": board.edit_groups, "group_clear": board.clear_groups,
            "layout_pressed": board.press_layout, "layout_store": board.store_layout,
            "layout_show_all": board.show_all, "option_pressed": board.switch_option,
            "panel_toggled": board.toggle_panel, "panel_closed": board.toggle_panel,
            "picked": board.pick,
            "handle_moved": board.move_handle, "handle_stepped": board.step_handle,
            "handle_reset": board.reset_handle, "renamed": board.rename,
            "phantom_asked": board.ask_phantom, "phantom_answered": board.answer_phantom,
            "recorder_pressed": board.press_recorder,
            "recorder_answered": board.answer_recorder,
            "recorder_file_chosen": board.choose_file,
            "recorder_files_moved": board.move_files, "recorder_files_put": board.put_files,
            "desk_filter_chosen": board.filter_desk, "desk_moved": board.move_desk,
            "desk_put": board.put_desk, "desk_chosen": board.choose_desk,
            "desk_asked": board.ask_desk, "desk_answered": board.answer_desk,
            "desk_paged": board.page_desk, "desk_compared": board.compare_desk,
            "desk_line_chosen": board.choose_line, "desk_add_filter_chosen": board.filter_extras,
            "capture_asked": board.ask_capture, "capture_named": board.name_capture,
            "capture_answered": board.answer_capture,
            "desk_file_chosen": board.choose_file_line, "desk_file_edited": board.edit_file,
            "desk_file_asked": board.ask_file, "desk_export_written": board.choose_written,
            "desk_folder_asked": board.ask_folder, "desk_folder_named": board.name_folder,
            "desk_folder_answered": board.answer_folder,
            "settings_paged": board.page_settings, "settings_filed": board.file_settings,
            "setting_switched": board.switch_setting, "setting_picked": board.pick_setting,
            "option_picked": board.pick_option, "option_answered": board.answer_option,
            "setting_typed": board.type_setting, "setting_answered": board.answer_setting,
            "effect_turned": board.turn_effect, "effect_stepped": board.step_effect,
            "effect_switched": board.switch_effect, "effect_picked": board.pick_effect,
            "room_pressed": board.press_room, "room_picked": board.pick_main,
            "room_assigned": board.assign_room,
            "view_chosen": board.show, "column_chosen": board.choose_column,
            "cell_chosen": board.choose_cell, "cell_stepped": board.step_cell,
            "cell_toggled": board.toggle_cell, "cell_knob_turned": board.turn_cell,
            "cell_knob_stepped": board.step_cell_knob,
            "cell_knob_reset": board.reset_cell_knob, "cell_pressed": board.press_cell,
            "window_toggled": board.toggle_window, "window_asked": board.open_window,
            "updates_asked": board.ask_updates, "updates_copied": board.copied_updates,
            "update_pressed": board.press_update,
            "window_raised": board.raise_window,
            "window_closed": board.close_window, "playback_answered": board.answer_playback,
            "room_turned": board.turn_room,
            "room_stepped": board.step_room, "phones_picked": board.pick_phones,
            "hold_picked": board.pick_hold, "room_output_chosen": board.choose_room_output,
            "menu_chosen": self._commands.run, "naming_done": board.naming_done,
            "page_opened": lambda address, started: board.say(about.opened(address, started)),
        }
        for name, request in requests.items():
            setattr(self.window.Desk, name, self._answering(request, name in _LEAVING))
        self.window.Desk.chosen = self._choosing
        self.window.Desk.menu_asked = self._asking
        self.window.Desk.key_pressed_anywhere = self._pressing

    def _answering(self, request: Callable[..., None], leaving: bool) -> Callable[..., None]:
        board = self._board

        def answer(*arguments: object) -> None:
            request(*arguments)
            if leaving and board.capture_name is None and board.folder_asked is None:
                self._chosen += 1
            self._draw()
        return answer

    def _choosing(self, row: str, index: int) -> None:
        """A strip was chosen: the window is told, so that its keys go on
        from that strip."""
        self._chosen += 1
        self._board.choose(row, index)
        self._draw()

    def _asking(self, row: str, index: int, x: float, y: float) -> None:
        """A strip is asked for its menu: the window is told where, and
        that it was asked."""
        self._asked += 1
        self._board.ask_menu(row, index)
        self.window.strip_menu_x = x
        self.window.strip_menu_y = y
        self._draw()

    def _pressing(self, text: str, control: bool, shift: bool) -> bool:
        """A key that no control wanted: true if it was one of the app's."""
        taken = self._commands.press(text, control, shift)
        if taken:
            self._draw()
        return taken

    def _draw(self) -> None:
        """Write everything the board shows; only what changed reaches the
        window. What a request changed in the mix goes to the interface first."""
        board, window = self._board, self.window
        if self._session is not None:
            self._session.flush()
        self._draw_mixer()
        if board.view == "matrix":
            # The matrix is filled before it is shown, and only while it is.
            self._draw_matrix()
        self._values.show("view", board.view)
        self._draw_windows()
        self._draw_desk_windows()
        self._draw_settings()
        self._draw_frame()
        toolbar = self._ui.ToolbarData(**panels.toolbar_view(board))
        for name, value in {"toolbar": toolbar, **panels.window_state(board)}.items():
            setattr(window, name, value)

    def _draw_mixer(self) -> None:
        """The three rows, their panels and the side column."""
        board, window = self._board, self.window
        for row in ROWS:
            views = panels.strip_views(board, row)
            self._strips[row].show(views)
            setattr(window, _SHOWN[row], sum(1 for view in views if view["shown"]))
            setattr(window, "%s_open" % row, channelviews.panel_counts(board, row))
        for (row, kind), rows in self._panels.items():
            rows.show(_PANELS[kind][1](board, row))
        self._snapshots.show(panels.snapshot_views(board))
        self._layouts.show(panels.layout_views(board))
        self._groups.show(panels.group_views(board))
        self._values.show("input_choices", windowviews.input_choices(board))
        for name, value in panels.side_values(board).items():
            self._values.show(name, value)

    def _draw_matrix(self) -> None:
        board = self._board
        self._matrix["heads"].show(matrixviews.heads(board))
        self._matrix["lines"].show(matrixviews.lines(board))
        self._matrix["cells"].show(matrixviews.cells(board))
        self._values.show("matrix_bar", matrixviews.bar(board))
        self._values.show("matrix_inputs", len(board.mixer.row("input")))

    def _draw_windows(self) -> None:
        """The windows that show more of the mix, and the recorder's files."""
        board = self._board
        if "effects" in board.windows:
            self._values.show("effects_window", windowviews.effects_window(board))
            self._fx["sends"].show(windowviews.fx_levels(board, "input"))
            self._fx["returns"].show(windowviews.fx_levels(board, "output"))
        if "roomeq" in board.windows:
            self._room["outputs"].show(roomviews.outputs(board))
            self._room["bands"].show(roomviews.bands(board))
            self._values.show("roomeq_window", roomviews.window(board))
        if "files" in board.windows:
            self._files.show(windowviews.file_lines(board))
            self._values.show("files_window", windowviews.files_window(board))

    def _draw_desk_windows(self) -> None:
        board = self._board
        if "desk" in board.windows:
            board.watch_desk(time.monotonic())
            self._desk.show(board.desk_lines())
            self._values.show("desk_names", board.desk_choices())
            self._values.show("desk_window", board.desk_view())
        if "deskfiles" in board.windows:
            board.watch_desk(time.monotonic())
            self._desk_files.show(board.file_lines())
            self._values.show("deskfiles_window", board.files_view())
        if "desksettings" in board.windows:
            board.watch_desk(time.monotonic())
            self._settings.show(board.setting_lines())
            self._values.show("settings_files", board.settings_files())
            self._values.show("settings_window", board.settings_view())

    def _draw_settings(self) -> None:
        """The windows of the interface's and the app's own settings."""
        board = self._board
        self._values.show("device_window", windowviews.device_window(board))
        for card, lines in windowviews.device_facts(board).items():
            self._facts[card].show(lines)
        if "preferences" in board.windows:
            self._values.show("preferences_window", windowviews.preferences_window(board))
        self._values.show("playback_window", windowviews.playback_window(board))
        if "updates" in board.windows:
            self._values.show("updates_window", board.updates_view())

    def _draw_frame(self) -> None:
        """What stands around the mixer: the windows' order, menus, status bar and recorder."""
        board = self._board
        self._values.show("window_order", windowviews.order(board))
        self._values.show("menus", self._commands.menus())
        self._values.show("strip_menu", self._commands.strip_menu())
        self._values.show("strip_menu_asked", self._asked)
        for name, value in panels.foot_values(board).items():
            self._values.show(name, value)
        stands = board.view, len(board.windows)
        if stands[0] != self._stood[0] or stands[1] < self._stood[1]:
            self._chosen += 1
        self._stood = stands
        self._values.show("selection", self._chosen)
        self._values.show("wants_full_screen", self._commands.full_screen)

    def _tick(self) -> None:
        """One frame: what the interface had to tell is drawn."""
        told = self._session is not None and self._session.tick()
        # The desk is looked at again while its window is open, by the
        # time that passes: the example's signal may stand at one moment.
        now = time.monotonic()
        self._look(now)
        coloured = self._board.look_at_colours(now)
        looked = self._board.watch_updates()
        if self._board.watch_desk(now) or coloured or looked or told:
            self._draw()

    def _show_meters(self) -> None:
        """Every meter whose picture changed is written again."""
        for row, views in self._levels.frame().items():
            self._meters[row].show(views)

    def open_at(self, width: int, height: int, held: bool = True,
                maximized: bool = False, most: tuple[int, int] | None = None) -> None:
        """Set the size the window opens with; of no effect once it is shown.
        A held size is the smallest, too, until the window stands: a desktop
        that gives its windows a size of its own keeps to the smallest. One
        pixel is left to grow: the toolkit makes the window as small as it can
        be before it can draw, and ``app.slint`` has the texts measured anew
        when the width changes after that. A window the desktop makes larger
        than ``most`` is told that this is the largest, see ``_look``."""
        self.window.start_width = width
        self.window.start_height = height
        self.window.stands_maximized = self._maximize = maximized
        if held:
            self.window.least_width = width - 1
            self.window.least_height = height
        self._most = None if maximized else most

    def run(self) -> None:
        slint.Timer.single_shot(STANDS, self._release)
        self.window.run()

    def follow(self, standing: Watch) -> None:
        """Have it told how the window stands, once it does."""
        self._standing = standing

    def _release(self) -> None:
        self.window.least_width, self.window.least_height = SMALLEST
        self.window.most_width = self.window.most_height = 0
        self._stands = True
        startup.pass_on(os.environ)

    def _look(self, now: float) -> None:
        """How the window stands now, for the one that keeps it. An X11 desktop
        maximizes only a window that is there: until it stands it is asked again.
        And only a window that is too large is given a largest size: GNOME counts
        the title in it. It is a pixel more than was asked for, because a window
        that can have one size only is a dialog to some desktops."""
        window = self.window
        if not self._stands:
            if self._maximize and not window.stands_maximized:
                window.stands_maximized = True
            width, height = self._most or (math.inf, math.inf)
            if window.stands_width > width + 1 or window.stands_height > height + 1:
                window.most_width, window.most_height = width + 1, height + 1
        elif self._standing is not None:
            self._standing.look((round(window.stands_width), round(window.stands_height)),
                                window.stands_maximized, window.fills_screen, now)

    def close(self) -> None:
        """End the run, as the Quit command does."""
        slint.quit_event_loop()

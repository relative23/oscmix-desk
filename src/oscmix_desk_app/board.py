"""Everything around the mixer that the window shows and a hand can use:
undo and redo, the output the mix is made for, groups, snapshots,
layouts, the effects, the control room and the view options.

The board is the one object the window talks to. Every request ends in a
method here; what changed the mix becomes one step of the history, so it
can be undone, and a gesture that sends many requests (a drag, a run of
wheel clicks) becomes one step, not many.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import controlroom, effects, handles, knobs, matrix, processing, values
from .history import History
from .mixer import KEYS, Channel, Mixer, State
from .values import SILENT

GROUP_KINDS = ("mute", "solo", "fader")
GROUPS_PER_KIND = 4
SNAPSHOT_NAMES = ("Tracking", "Mixing", "Podcast", "Snapshot 4", "Snapshot 5",
                  "Snapshot 6", "Snapshot 7", "Snapshot 8")
LAYOUT_NAMES = ("All channels", "Tracking", "Podcast", "Layout 4", "Layout 5", "Layout 6")
#: The panels that open beside a strip, in the order they stand.
PANELS = ("settings", "eq", "dynamics")
#: What the window shows left of the side column.
VIEWS = ("mixer", "matrix")

Member = tuple[str, int]


@dataclass
class Groups:
    """Mute, solo and fader groups: four of each, with their members."""

    members: dict[str, list[set[Member]]] = field(default_factory=lambda: {
        kind: [set() for _ in range(GROUPS_PER_KIND)] for kind in GROUP_KINDS})
    on: dict[str, list[bool]] = field(default_factory=lambda: {
        kind: [False] * GROUPS_PER_KIND for kind in GROUP_KINDS})
    #: The group whose members are being chosen, or None.
    editing: tuple[str, int] | None = None

    def badges(self, member: Member) -> str:
        """The groups a channel belongs to, as they read on its strip: F1 M2."""
        return " ".join("%s%d" % (kind[0].upper(), number + 1)
                        for kind in ("fader", "mute", "solo")
                        for number, group in enumerate(self.members[kind]) if member in group)

    def partners(self, member: Member) -> set[Member]:
        """The channels whose faders move with this one."""
        found: set[Member] = set()
        for number, group in enumerate(self.members["fader"]):
            if self.on["fader"][number] and member in group:
                found |= group
        found.discard(member)
        return found


class Board:
    """The mixer with its history, groups, snapshots, layouts and options."""

    def __init__(self, mixer: Mixer, clock: Callable[[], float] = time.monotonic) -> None:
        self.mixer = mixer
        self.history = History(clock)
        self.groups = Groups()
        self.snapshots: list[State | None] = [None] * len(SNAPSHOT_NAMES)
        self.snapshot_selected: int | None = None
        self.storing = False
        self.layouts: list[set[Member]] = [set() for _ in LAYOUT_NAMES]
        self.layout_selected = 0
        self.hidden: set[Member] = set()
        self.show_rms = True
        self.two_rows = False
        #: The panels that stand open beside each strip.
        self.open: dict[Member, set[str]] = {}
        #: The channel whose phantom power waits for a yes or a no.
        self.confirming: Member | None = None
        self.view = "mixer"
        #: The cell of the matrix that is chosen, once one was.
        self.cell: matrix.Cell | None = None
        self._base: State | None = None

    # -- the mix, one step of the history per change --------------------

    def _step(self, label: str, control: object, change: Callable[[], object]) -> None:
        before = self.mixer.state()
        change()
        self.history.record(label, control, before, self.mixer.state())

    def hold(self, held: bool) -> None:
        """A hand takes a control (True) or lets it go."""
        self._base = self.mixer.state() if held else None
        self.history.hold(held)

    def move_fader(self, row: str, index: int, place: float) -> None:
        channel = self.mixer.channel(row, index)
        self._step("%s %s" % (channel.name, _fader_word(row)), ("fader", row, index),
                   lambda: self._set_fader(channel, values.fader_level(place)))

    def step_fader(self, row: str, index: int, steps: int) -> None:
        channel = self.mixer.channel(row, index)
        self._step("%s %s" % (channel.name, _fader_word(row)), ("fader", row, index),
                   lambda: self._set_fader(channel, values.step_fader(channel.level, steps)))

    def reset_fader(self, row: str, index: int) -> None:
        channel = self.mixer.channel(row, index)
        self._step("%s %s to 0 dB" % (channel.name, _fader_word(row)), None,
                   lambda: self._set_fader(channel, 0.0))

    def _set_fader(self, lead: Channel, level: float) -> None:
        """Set a fader; the faders of its active groups move by as much."""
        partners = self.groups.partners((lead.row, lead.index))
        if partners:
            start = self._start_levels()
            moved = _floor(level) - _floor(start[lead.row, lead.index])
            for row, index in partners:
                partner = self.mixer.channel(row, index)
                partner.level = _settle(_floor(start[row, index]) + moved)
        lead.level = level

    def _start_levels(self) -> dict[Member, float]:
        """The levels the group's move is counted from: those at the start
        of the held gesture, or the present ones."""
        if self._base is None:
            return {(c.row, c.index): c.level for c in self.mixer.channels()}
        return {(c.row, c.index): kept.level
                for c, kept in zip(self.mixer.channels(), self._base.channels, strict=True)}

    def turn(self, row: str, index: int, knob: str, place: float) -> None:
        self._step(self._label(row, index, knob), ("knob", row, index, knob),
                   lambda: self.mixer.turn(row, index, knob, place))

    def step_knob(self, row: str, index: int, knob: str, steps: int, fine: bool) -> None:
        self._step(self._label(row, index, knob), ("knob", row, index, knob),
                   lambda: self.mixer.step_knob(row, index, knob, steps, fine))

    def reset_knob(self, row: str, index: int, knob: str) -> None:
        self._step("%s reset" % self._label(row, index, knob), None,
                   lambda: self.mixer.reset_knob(row, index, knob))

    def press(self, row: str, index: int, key: str) -> None:
        self._step(self._label(row, index, key), None,
                   lambda: self.mixer.press(row, index, key))

    def _label(self, row: str, index: int, what: str) -> str:
        """A step's name: the channel and what was touched on it."""
        plain = what in KEYS or what in ("pan", "gain")
        word = what if plain else processing.name(what, row)
        return "%s %s" % (self.mixer.channel(row, index).name, word)

    # -- the panels beside a strip ------------------------------------------

    def toggle_panel(self, row: str, index: int, panel: str) -> None:
        """Open a panel beside its strip, or close it."""
        channel = self.mixer.channel(row, index)
        if panel not in PANELS:
            raise ValueError("no such panel: %s" % panel)
        if panel != "settings" and channel.eq is None:
            return
        shown = self.open.setdefault((row, index), set())
        shown ^= {panel}
        if panel == "settings" and self.confirming == (row, index):
            self.confirming = None

    def pick(self, row: str, index: int, what: str, choice: int) -> None:
        """Take one of a list: an EQ preset, a reference level, a crossfeed."""
        channel = self.mixer.channel(row, index)

        def take() -> None:
            if what == "preset":
                processing.apply_preset(channel, tuple(processing.PRESETS)[choice])
            else:
                processing.choose(channel, what, choice)
        self._step(self._label(row, index, what), None, take)

    def move_handle(self, row: str, index: int, handle: str, x: float, y: float) -> None:
        channel = self.mixer.channel(row, index)
        if handles.exists(channel, handle):
            self._step("%s %s" % (channel.name, handles.name(handle)),
                       ("handle", row, index, handle),
                       lambda: handles.move(channel, handle, x, y))

    def step_handle(self, row: str, index: int, handle: str, axis: str, steps: int,
                    fine: bool) -> None:
        channel = self.mixer.channel(row, index)
        if handles.exists(channel, handle):
            self._step("%s %s" % (channel.name, handles.name(handle)),
                       ("handle", row, index, handle),
                       lambda: handles.step(channel, handle, axis, steps, fine))

    def reset_handle(self, row: str, index: int, handle: str) -> None:
        channel = self.mixer.channel(row, index)
        if handles.exists(channel, handle):
            self._step("%s %s to 0 dB" % (channel.name, handles.name(handle)), None,
                       lambda: handles.reset(channel, handle))

    def rename(self, row: str, index: int, name: str) -> None:
        """A channel's name is no part of the mix: no step of the history."""
        self.mixer.rename(row, index, name)

    def ask_phantom(self, row: str, index: int) -> None:
        """The 48V key: nothing is switched yet, the panel asks first."""
        if self.mixer.channel(row, index).phantom is not None:
            self.confirming = (row, index)

    def answer_phantom(self, switch: bool) -> None:
        """The answer to the question: switch the phantom power, or leave it.

        Phantom power stays out of the history and out of the snapshots,
        so that every change of it passes this question.
        """
        if self.confirming is not None and switch:
            channel = self.mixer.channel(*self.confirming)
            channel.phantom = not channel.phantom
        self.confirming = None

    # -- the effects and the control room ----------------------------------

    def turn_effect(self, knob: str, place: float) -> None:
        spec = _effect(knob)
        self._step(effects.name(knob), ("effect", knob),
                   lambda: knobs.turn(self.mixer, spec, place))

    def step_effect(self, knob: str, steps: int, fine: bool) -> None:
        spec = _effect(knob)
        self._step(effects.name(knob), ("effect", knob),
                   lambda: knobs.step(self.mixer, spec, steps, fine))

    def switch_effect(self, effect: str) -> None:
        self._step(effects.name(effect), None, lambda: effects.switch(self.mixer, effect))

    def pick_effect(self, what: str, choice: int) -> None:
        """Take one of an effect's lists: a type, the echo's high cut."""
        self._step(effects.name(what), None,
                   lambda: effects.choose(self.mixer, what, choice))

    def press_room(self, key: str) -> None:
        """A key of the control room. Recall is no switch: it sets the main
        out to the recall volume, and the faders grouped with it follow."""
        if key != "recall":
            self._step(controlroom.SWITCHES.get(key, key), None,
                       lambda: controlroom.switch(self.mixer, key))
            return
        main = self.mixer.main_out()
        if main is not None:
            self._step("Recall %s volume" % main.name, None,
                       lambda: self._set_fader(main, self.mixer.room.recallvolume))

    def pick_main(self, choice: int) -> None:
        """Make an output the main out; the choice after the last output
        is none of them."""
        outputs = len(self.mixer.row("output"))
        self._step("Main out", None, lambda: controlroom.choose_main(
            self.mixer, choice if 0 <= choice < outputs else None))

    # -- the matrix: every send in a cell of its own -------------------------

    def show(self, view: str) -> None:
        """Show the mixer or the matrix."""
        if view not in VIEWS:
            raise ValueError("no such view: %s" % view)
        self.view = view

    def choose_column(self, column: int) -> None:
        """A click on a column's head: make the mix for that output and
        show it in the mixer."""
        self.mixer.mix_for(column)
        self.view = "mixer"

    def chosen_cell(self) -> matrix.Cell | None:
        """The cell the bar above the matrix shows: the one that was
        chosen, or the first source's send to the output mixed for."""
        if self.cell is None and matrix.sources(self.mixer) and self.mixer.row("output"):
            return matrix.at(self.mixer, 0, self.mixer.submix)
        return self.cell

    def choose_cell(self, line: int, column: int) -> None:
        self.cell = matrix.at(self.mixer, line, column)

    def step_cell(self, line: int, column: int, steps: int) -> None:
        """The wheel on a cell: it becomes the chosen one and moves."""
        self.choose_cell(line, column)
        self._cell_step("level", lambda cell: matrix.step(self.mixer, cell, steps), joins=True)

    def toggle_cell(self, line: int, column: int) -> None:
        """A double-click on a cell: 0 dB where it was off, off otherwise."""
        self.choose_cell(line, column)
        self._cell_step("level", lambda cell: matrix.toggle(self.mixer, cell))

    def turn_cell(self, knob: str, place: float) -> None:
        self._cell_step(knob, lambda cell: matrix.turn(self.mixer, cell, knob, place),
                        joins=True)

    def step_cell_knob(self, knob: str, steps: int, fine: bool) -> None:
        self._cell_step(knob, lambda cell: matrix.step_knob(self.mixer, cell, knob, steps, fine),
                        joins=True)

    def reset_cell_knob(self, knob: str) -> None:
        self._cell_step(knob, lambda cell: matrix.reset(self.mixer, cell, knob))

    def press_cell(self, key: str) -> None:
        """A key of the bar above the matrix, for the chosen cell."""
        self._cell_step("level", lambda cell: matrix.press(self.mixer, cell, key))

    def _cell_step(self, knob: str, change: Callable[[matrix.Cell], None],
                   joins: bool = False) -> None:
        """One step of the history for the chosen cell. The requests of a
        wheel or a drag on one knob of one cell join; a key or a
        double-click stands alone."""
        cell = self.chosen_cell()
        if cell is None:
            return
        label = matrix.name(self.mixer, cell) + (" pan" if knob == "pan" else "")
        self._step(label, ("cell", cell, knob) if joins else None, lambda: change(cell))

    def clear_solo(self) -> None:
        def clear() -> None:
            for channel in self.mixer.channels():
                channel.solo = False
            self.groups.on["solo"] = [False] * GROUPS_PER_KIND
        self._step("Clear solo", None, clear)

    def solo_count(self) -> int:
        return sum(channel.solo for channel in self.mixer.channels())

    def undo(self) -> None:
        state = self.history.undo()
        if state is not None:
            self.mixer.restore(state)

    def redo(self) -> None:
        state = self.history.redo()
        if state is not None:
            self.mixer.restore(state)

    # -- choosing: a strip, the output the mix is made for --------------

    def choose(self, row: str, index: int) -> None:
        """A click on a strip: select it, or, while a group is edited, put
        it into the group or take it out. An output becomes the mix's target."""
        if self.groups.editing is not None:
            kind, number = self.groups.editing
            self.groups.members[kind][number] ^= {(row, index)}
            return
        self.mixer.select(row, index)
        if row == "output":
            self.mixer.mix_for(index)

    def mix_for(self, output: int) -> None:
        self.mixer.mix_for(output)

    # -- groups -----------------------------------------------------------

    def press_group(self, kind: str, number: int) -> None:
        """A group key: switch the group, or choose it while editing."""
        if self.groups.editing is not None:
            self.groups.editing = (kind, number)
            return
        on = not self.groups.on[kind][number]
        self.groups.on[kind][number] = on
        if kind == "fader":
            return

        def switch() -> None:
            for row, index in self.groups.members[kind][number]:
                setattr(self.mixer.channel(row, index), kind, on)
        self._step("%s group %d %s" % (kind.capitalize(), number + 1, "on" if on else "off"),
                   None, switch)

    def edit_groups(self) -> None:
        """Start or end choosing the members of a group."""
        self.groups.editing = None if self.groups.editing is not None else ("fader", 0)

    def clear_groups(self) -> None:
        self.groups = Groups(editing=self.groups.editing)

    # -- snapshots and layouts ---------------------------------------------

    def store_mode(self) -> None:
        """The next snapshot slot that is pressed takes the mix."""
        self.storing = not self.storing

    def press_snapshot(self, slot: int) -> None:
        if self.storing:
            self.snapshots[slot] = self.mixer.state()
            self.snapshot_selected, self.storing = slot, False
            return
        kept = self.snapshots[slot]
        if kept is None:
            return
        self.snapshot_selected = slot
        # A snapshot is a mix. The control room is how the room listens
        # to it, and stays as it is.
        self._step("Recall snapshot %s" % SNAPSHOT_NAMES[slot], None,
                   lambda: self.mixer.restore(kept._replace(room=self.mixer.room)))

    def press_layout(self, slot: int) -> None:
        self.layout_selected = slot
        self.hidden = set(self.layouts[slot])

    def store_layout(self) -> None:
        self.layouts[self.layout_selected] = set(self.hidden)

    def show_all(self) -> None:
        self.hidden = set()
        self.layout_selected = 0

    def switch_option(self, option: str) -> None:
        if option == "rms":
            self.show_rms = not self.show_rms
        elif option == "two-rows":
            self.two_rows = not self.two_rows
        else:
            raise ValueError("no such option: %s" % option)


def _effect(knob: str) -> knobs.Parameter:
    spec = effects.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such knob: %s" % knob)
    return spec


def _fader_word(row: str) -> str:
    return "volume" if row == "output" else "send"


def _floor(level: float) -> float:
    """A level to count with: silence stands at the fader's floor."""
    return values.FADER_FLOOR if level == SILENT else level


def _settle(level: float) -> float:
    """A counted level as a fader holds it: in its steps, within its ends."""
    level = round(level / values.FADER_STEP) * values.FADER_STEP
    if level <= values.FADER_FLOOR:
        return SILENT
    return min(values.FADER_TOP, level)

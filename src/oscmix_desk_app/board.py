"""Everything around the mixer that the window shows and a hand can use:
undo and redo, the output the mix is made for, groups, snapshots,
layouts and the view options. The effects, the control room, the matrix
and the windows are parts of it, written in ``boardparts``.

The board is the one object the window talks to. Every request ends in a
method here; what changed the mix becomes one step of the history, so it
can be undone, and a gesture that sends many requests (a drag, a run of
wheel clicks) becomes one step, not many.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import handles, pairs, processing, roomeq, values
from .boardparts import (
    HOLD_CHOICES,
    EffectRequests,
    LinkRequests,
    MatrixRequests,
    RoomRequests,
    SelectedRequests,
    WindowRequests,
    fader_word,
)
from .colours import ColourRequests
from .desksettings import SettingRequests
from .history import History
from .mixer import KEYS, SIDES, Channel, Mixer, State
from .optionkeys import OptionRequests
from .playbackmix import PlaybackRequests
from .typed import TypedRequests
from .updatekeys import UpdateRequests
from .values import SILENT

GROUP_KINDS = ("mute", "solo", "fader")
GROUPS_PER_KIND = 4
SNAPSHOT_NAMES = ("Tracking", "Mixing", "Podcast", "Snapshot 4", "Snapshot 5",
                  "Snapshot 6", "Snapshot 7", "Snapshot 8")
LAYOUT_NAMES = ("All channels", "Tracking", "Podcast", "Layout 4", "Layout 5", "Layout 6")
#: The panels that open beside a strip, in the order they stand.
PANELS = ("settings", "eq", "dynamics")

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


class Board(EffectRequests, RoomRequests, OptionRequests, SettingRequests, LinkRequests,
            MatrixRequests, TypedRequests, SelectedRequests, ColourRequests, PlaybackRequests,
            WindowRequests, UpdateRequests):
    """The mixer with its history, groups, snapshots, layouts and options.

    What a hand asks of the effects, the control room, the matrix and the
    windows is written in ``boardparts``; the board gives those parts the
    mixer and the step of the history.
    """

    def __init__(self, mixer: Mixer, clock: Callable[[], float] = time.monotonic) -> None:
        self.history = History(clock)
        self.show_rms = True
        self.two_rows = False
        #: Whether every input and output shows its REC key.
        self.record_view = False
        self.view = "mixer"
        self.windows = []
        self.hold_seconds = HOLD_CHOICES[1]
        #: What the app said last, for the status bar, and how often it
        #: has spoken: the same words said again are news again.
        self.message = ""
        self.said = 0
        #: Whether the desk is one of invented values, with no interface;
        #: and whether it is the one assumed until an interface is read.
        self.example = False
        self.unread = False
        #: What the status bar says of the interface, and how the app
        #: stands before it: "absent", "waiting" or "ready".
        self.interface = "No interface connected"
        self.presence = "absent"
        #: Whether the status bar offers to start the interface's stopped service.
        self.startable = False
        #: What the interface says of itself (its clock, its options, its
        #: DSP), by path, as far as it has said it.
        self.device: dict[str, tuple[float | int | str, ...]] = {}
        #: What the interface says of its recorder, by path, a file's
        #: description by path and place (``recorder.place``).
        self.recorder: dict[str, tuple[float | int | str, ...]] = {}
        #: The recorder's key that waits for an answer, and its commands
        #: that wait to go out (``recorderkeys``).
        self.asking = self.option_asked = None
        self.orders = []
        self.files_first = None
        self.relink = None
        self.start_desk()
        self.start_colours()
        self.start_playback()
        self.start_updates()
        self.load(mixer)

    def load(self, mixer: Mixer) -> None:
        """Take a desk: at the start, and the one an interface turns out
        to have. What belonged to the channels of the desk before goes
        with it: the steps of the history, the groups, the snapshots, the
        layouts and what stood open or was chosen."""
        self.mixer = mixer
        self.monitor_levels = {}
        self.unconfirmed.clear()
        self.history.clear()
        self.groups = Groups()
        self.snapshots: list[State | None] = [None] * len(SNAPSHOT_NAMES)
        self.snapshot_selected: int | None = None
        self.storing = False
        self.layouts: list[set[Member]] = [set() for _ in LAYOUT_NAMES]
        self.layout_selected = 0
        self.hidden: set[Member] = set()
        #: The panels that stand open beside each strip.
        self.open: dict[Member, set[str]] = {}
        #: The channel whose phantom power waits for a yes or a no.
        self.confirming: Member | None = None
        self.cell = None
        self.room_output = 0
        self.clipboard = None
        self.naming = None
        self._base: State | None = None

    def reshape(self, mixer: Mixer) -> None:
        """Take the desk an interface has once its channels are linked
        another way. What stood on a strip goes to the strips that have
        its channels now: the groups, the layouts, what is hidden and
        what stands open, the selection and the output the mix is made
        for. The snapshots and the steps of the history were of the desk
        before and end with it."""
        old, where = self.mixer, pairs.places(self.mixer, mixer)

        def moved(members: set[Member]) -> set[Member]:
            return {now for member in members for now in where.get(member, ())}
        groups, layouts, chosen = self.groups, self.layouts, self.layout_selected
        hidden, shown = self.hidden, self.open
        self.load(mixer)
        for kind in GROUP_KINDS:
            groups.members[kind] = [moved(group) for group in groups.members[kind]]
        groups.editing = None
        self.groups, self.layout_selected = groups, chosen
        self.layouts, self.hidden = [moved(layout) for layout in layouts], moved(hidden)
        for member, panels in shown.items():
            for now in where.get(member, ())[:1]:
                self.open.setdefault(now, set()).update(panels)
        if old.selected is not None and where.get(old.selected):
            mixer.select(*where[old.selected][0])
        for _, output in where.get(("output", old.submix), ())[:1]:
            mixer.mix_for(output)

    def has_snapshots(self) -> bool:
        return any(kept is not None for kept in self.snapshots)

    def say(self, message: str) -> None:
        """Tell what was done, where the window does not show it by itself."""
        self.message = message
        self.said += 1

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
        self._step("%s %s" % (channel.name, fader_word(row)), ("fader", row, index),
                   lambda: self._set_fader(channel, values.fader_level(place)))

    def step_fader(self, row: str, index: int, steps: int) -> None:
        channel = self.mixer.channel(row, index)
        self._step("%s %s" % (channel.name, fader_word(row)), ("fader", row, index),
                   lambda: self._set_fader(channel, values.step_fader(channel.level, steps)))

    def reset_fader(self, row: str, index: int) -> None:
        channel = self.mixer.channel(row, index)
        self._step("%s %s to 0 dB" % (channel.name, fader_word(row)), None,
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
        if key == "record":
            self.mark(row, index)
        elif key == "link":
            self.link(row, index)
        else:
            self._step(self._label(row, index, key), None,
                       lambda: self.mixer.press(row, index, key))

    def _label(self, row: str, index: int, what: str) -> str:
        """A step's name: the channel and what was touched on it."""
        plain = what in KEYS or what in ("pan", "gain")
        if what in roomeq.PARAMETERS or what in roomeq.KEYS:
            word = roomeq.name(what)
        elif what in SIDES:
            word = SIDES[what][1]
        else:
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

    def toggle_selected_panel(self, panel: str) -> None:
        """Open one of the selected channel's panels, or close it."""
        place = self.selected_place()
        if place is not None:
            self.toggle_panel(*place, panel)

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
            self.say("48V %s for %s" % ("on" if channel.phantom else "off", channel.name))
        self.confirming = None

    def clear_solo(self) -> None:
        def clear() -> None:
            for channel in self.mixer.channels():
                channel.solo = False
            self.groups.on["solo"] = [False] * GROUPS_PER_KIND
        self._step("Clear solo", None, clear)
        self.say("Solo cleared")

    def solo_count(self) -> int:
        return sum(channel.solo for channel in self.mixer.channels())

    def undo(self) -> None:
        label = self.history.undo_label
        state = self.history.undo()
        if state is not None:
            self.mixer.restore(state)
        self.say("Undid: %s" % label if state is not None else "Nothing to undo")

    def redo(self) -> None:
        label = self.history.redo_label
        state = self.history.redo()
        if state is not None:
            self.mixer.restore(state)
        self.say("Redid: %s" % label if state is not None else "Nothing to redo")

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
        self.note_mix()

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
        self.say("Choose a group, then click the strips that belong to it"
                 if self.groups.editing is not None else "The groups keep their members")

    def clear_groups(self) -> None:
        self.groups = Groups(editing=self.groups.editing)

    def toggle_selected_group(self, kind: str, number: int) -> None:
        """Put the selected channel into a group, or take it out."""
        place = self.selected_place()
        if place is None:
            return
        members = self.groups.members[kind][number]
        members ^= {place}
        self.say("%s %s %s group %d" % (
            self.mixer.channel(*place).name, "joins" if place in members else "leaves",
            kind, number + 1))

    # -- snapshots and layouts ---------------------------------------------

    def store_mode(self) -> None:
        """The next snapshot slot that is pressed takes the mix."""
        self.storing = not self.storing
        self.say("Press the snapshot that is to take the mix" if self.storing
                 else "Nothing was stored")

    def press_snapshot(self, slot: int) -> None:
        if self.storing:
            self.snapshots[slot] = self.mixer.state()
            self.snapshot_selected, self.storing = slot, False
            self.say("Stored the mix in %s" % _called("snapshot", SNAPSHOT_NAMES[slot]))
            return
        kept = self.snapshots[slot]
        if kept is None:
            self.say("%s is empty" % _called("Snapshot", SNAPSHOT_NAMES[slot]))
            return
        self.snapshot_selected = slot
        self.say("Recalled %s" % _called("snapshot", SNAPSHOT_NAMES[slot]))
        # A snapshot is a mix. The control room is how the room listens
        # to it, and stays as it is.
        self._step("Recall snapshot %s" % SNAPSHOT_NAMES[slot], None,
                   lambda: self.mixer.restore(kept._replace(room=self.mixer.room)))

    def press_layout(self, slot: int) -> None:
        self.layout_selected = slot
        self.hidden = set(self.layouts[slot])
        self.say("%s: %s" % (_called("Layout", LAYOUT_NAMES[slot]),
                             _hidden_words(len(self.hidden))))

    def store_layout(self) -> None:
        self.layouts[self.layout_selected] = set(self.hidden)
        self.say("%s now has %s" % (_called("Layout", LAYOUT_NAMES[self.layout_selected]),
                                    _hidden_words(len(self.hidden))))

    def show_all(self) -> None:
        self.hidden = set()
        self.layout_selected = 0
        self.say("Every channel is shown")

    def switch_option(self, option: str) -> None:
        if option == "rms":
            self.show_rms = not self.show_rms
        elif option == "two-rows":
            self.two_rows = not self.two_rows
        elif option == "record-view":
            self.record_view = not self.record_view
        elif option == "updates":
            self.check_for_updates = not self.check_for_updates
        else:
            raise ValueError("no such option: %s" % option)


def _called(kind: str, name: str) -> str:
    """A slot by its kind and its name; a name that says the kind itself
    stands alone: snapshot Mixing, but Snapshot 5."""
    return name if name.lower().startswith(kind.lower()) else "%s %s" % (kind, name)


def _hidden_words(count: int) -> str:
    """How many channels a layout hides, in words."""
    if count == 0:
        return "every channel shown"
    return "%d channel%s hidden" % (count, "" if count == 1 else "s")


def _floor(level: float) -> float:
    """A level to count with: silence stands at the fader's floor."""
    return values.FADER_FLOOR if level == SILENT else level


def _settle(level: float) -> float:
    """A counted level as a fader holds it: in its steps, within its ends."""
    level = round(level / values.FADER_STEP) * values.FADER_STEP
    if level <= values.FADER_FLOOR:
        return SILENT
    return min(values.FADER_TOP, level)

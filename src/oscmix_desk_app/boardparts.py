"""Parts of the board: what a hand asks of the effects, of the control
room, of the matrix and of the windows.

Each part is a class the board inherits from, so every request is still
a method of the one object the window talks to. A part works on the
mixer and makes each change one step of the history; the board gives it
both. Nothing here knows the toolkit.
"""

from collections.abc import Callable
from dataclasses import replace

from . import controlroom, effects, knobs, matrix, monitoring, pairs
from .mixer import Channel, Mixer
from .processing import AutoLevel, Dynamics, Eq, LowCut

#: What the window shows left of the side column.
VIEWS = ("mixer", "matrix")
#: The windows that open over the mixer, in the order their keys stand.
WINDOWS = ("effects", "roomeq", "device", "preferences", "keys", "files", "about", "desk",
           "deskfiles", "desksettings", "playback", "updates")
#: How long a meter may hold its highest peak, in seconds.
HOLD_CHOICES = (1.0, 2.0, 5.0, 10.0)


def fader_word(row: str) -> str:
    """What a fader sets: an output's volume, or a send to the output the
    mix is made for."""
    return "volume" if row == "output" else "send"


class Part:
    """What a part finds on the board."""

    mixer: Mixer
    monitor_levels: dict[int, float]

    def _step(self, label: str, control: object, change: Callable[[], object]) -> None:
        raise NotImplementedError

    def _set_fader(self, lead: Channel, level: float) -> None:
        raise NotImplementedError

    def say(self, message: str) -> None:
        raise NotImplementedError

    def note_mix(self) -> None:
        raise NotImplementedError

    def selected_place(self) -> tuple[str, int] | None:
        """Where the selected channel stands; with none selected, the app
        says so."""
        if self.mixer.selected is None:
            self.say("Select a channel first")
        return self.mixer.selected


class EffectRequests(Part):
    """The reverb and the echo."""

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


class RoomRequests(Part):
    """The control room."""

    def press_room(self, key: str) -> None:
        """A key of the control room. Recall is no switch: it sets the main
        out to the recall volume, and the faders grouped with it follow.
        One of the four the app does itself says what it lacks and
        switches nothing, or switches and says what it does now."""
        own = key in monitoring.KEYS
        lacks = monitoring.needs(self.mixer, key) if own else ""
        if lacks:
            self.say(lacks)
        elif key != "recall":
            self._step(controlroom.SWITCHES.get(key, key), None,
                       lambda: controlroom.switch(self.mixer, key))
            if own:
                self.say(monitoring.told(self.mixer, key))
        else:
            self._recall()

    def _recall(self) -> None:
        main = self.mixer.main_out()
        if main is not None:
            self._step("Recall %s volume" % main.name, None,
                       lambda: self._set_fader(main, self.mixer.room.recallvolume))

    def pick_main(self, choice: int) -> None:
        """Make an output the main out; the choice after the last output
        is none of them."""
        self._step("Main out", None, lambda: controlroom.choose_main(
            self.mixer, self._output(choice)))

    def pick_phones(self, choice: int) -> None:
        """Say which output carries the phones; the choice after the last
        output is none of them."""
        self._step("Phones output", None, lambda: controlroom.choose_phones(
            self.mixer, self._output(choice)))

    def assign_room(self, what: str, choice: int) -> None:
        """Give one of the app's four its place: Speaker B an output, the
        external input and talkback an input; the choice after the last
        is none of them."""
        if what not in controlroom.PLACES:
            raise ValueError("no such place of the control room: %s" % what)
        row = self.mixer.row("output" if what == "speakerbout" else "input")
        place = choice if 0 <= choice < len(row) else None
        self._step(controlroom.PLACES[what], None,
                   lambda: controlroom.assign(self.mixer, what, place))
        note = monitoring.second_pair_note(self.mixer)
        if what == "speakerbout" and note:
            self.say(note)

    def note_mix(self) -> None:
        """Where the mix is made for the second pair of speakers, say
        that this mix of its own is not what it plays."""
        second = monitoring.second_pair(self.mixer)
        if second is not None and second.index == self.mixer.submix:
            self.say(monitoring.second_pair_note(self.mixer))

    def turn_room(self, knob: str, place: float) -> None:
        """A setting of the control room: how far Dim reduces, the volume
        Recall returns to, the external input's gain, or how far talkback
        lowers the rest."""
        spec = _room(knob)
        self._step(controlroom.NAMES[knob], ("room", knob),
                   lambda: knobs.turn(self.mixer, spec, place))

    def step_room(self, knob: str, steps: int, fine: bool) -> None:
        spec = _room(knob)
        self._step(controlroom.NAMES[knob], ("room", knob),
                   lambda: knobs.step(self.mixer, spec, steps, fine))

    def _output(self, choice: int) -> int | None:
        return choice if 0 <= choice < len(self.mixer.row("output")) else None


class LinkRequests(Part):
    """The link of two channels to a pair. It is the interface's to
    hold: the key asks for it, and the desk is built anew from what the
    interface says then. A link is no step of the history, and the steps
    before it end there."""

    example: bool
    presence: str
    #: The link that waits to be asked of the interface.
    relink: pairs.Change | None

    def reshape(self, mixer: Mixer) -> None:
        raise NotImplementedError

    def has_snapshots(self) -> bool:
        raise NotImplementedError

    def link(self, row: str, index: int) -> None:
        """A strip's Stereo key: link the channel with the one beside
        it, or part the pair; or say why neither is asked."""
        lacks, asked = pairs.change(self.mixer, row, index)
        room = self.mixer.room
        if asked is None:
            self.say(lacks)
        elif any(channel.solo for channel in self.mixer.channels()) or any(
                monitoring.on(self.mixer, key) for key in monitoring.KEYS):
            # What stands in the mix's place then would be read as the mix.
            self.say(pairs.STANDS_IN)
        elif row == "output" and not asked.linked and index in (
                room.mainout, room.phones, room.speakerbout):
            self.say(pairs.ROOMS_PAIR % self.mixer.channel(row, index).name)
        elif self.example:
            lost = pairs.SNAPSHOTS if self.has_snapshots() else ""
            self.reshape(pairs.answered(self.mixer, asked))
            self.say(asked.done + lost)
        elif self.presence != "ready":
            self.say(pairs.NOT_READY)
        else:
            self.relink = asked
            self.say(asked.asking)


class MatrixRequests(Part):
    """The matrix: every send in a cell of its own."""

    view: str
    #: The cell of the matrix that is chosen, once one was.
    cell: matrix.Cell | None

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
        self.note_mix()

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

    def show_in_matrix(self) -> None:
        """Show the matrix with the selected channel's send to the output
        the mix is made for; for an output, with the first send to it."""
        place = self.selected_place()
        if place is None:
            return
        row, index = place
        self.cell = ("input", 0, index) if row == "output" else (row, index, self.mixer.submix)
        self.view = "matrix"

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


#: What a channel's settings are when they are copied: its equalizer,
#: its low cut, its dynamics and its auto level.
Copied = tuple[Eq, LowCut, Dynamics, AutoLevel]


class SelectedRequests(Part):
    """What is asked of the selected channel as a whole: by a menu or by
    a key, with no control of the channel under the hand."""

    hidden: set[tuple[str, int]]
    #: The panels that stand open beside each strip.
    open: dict[tuple[str, int], set[str]]
    #: The settings that were copied last, to paste them elsewhere.
    clipboard: Copied | None
    #: The channel whose name field waits for the keyboard.
    naming: tuple[str, int] | None

    def selected(self) -> Channel | None:
        """The channel that is selected, where one is."""
        if self.mixer.selected is None:
            return None
        return self.mixer.channel(*self.mixer.selected)

    def ask_menu(self, row: str, index: int) -> None:
        """A strip is asked for its menu: the menu is about that channel,
        so it becomes the selected one. Unlike a click, this leaves the
        output alone that the mix is made for."""
        self.mixer.select(row, index)

    def monitored(self, mic: Channel) -> bool:
        return monitoring.direct_level(self.mixer, mic) is not None

    def monitor_input(self) -> None:
        """Toggle just this send. Moving the input fader now adjusts its headphone level."""
        mic, phones = self.selected(), monitoring.headphone_pair(self.mixer)
        if mic is None or mic.row != "input":
            return
        if mic.width != 1:
            self.say("Separate the input pair with Stereo before monitoring one input")
            return
        if phones is None:
            self.say("Link Phones 7/8 with Stereo before monitoring")
            return
        if phones.index in (self.mixer.room.mainout, self.mixer.room.speakerbout):
            self.say("Phones 7/8 is assigned to the speakers")
            return
        if any(c.solo for c in self.mixer.channels()) or any(
                monitoring.on(self.mixer, key) for key in monitoring.KEYS):
            self.say("End solo and control room overrides before monitoring")
            return
        self._step("Monitor on Phones 7/8", None, lambda: monitoring.toggle_direct(
            self.mixer, mic, phones, self.monitor_levels))
        self.mixer.mix_for(phones.index)
        send = monitoring.direct_level(self.mixer, mic)
        self.say(f"{mic.name} to Phones 7/8 " + (
            "off" if send is None else f"at {send:g} dB, centered. Adjust the input fader."))

    def _needs_settings(self) -> Channel | None:
        """The selected channel, if it has settings to copy or to take;
        without one, the app says why not."""
        place = self.selected_place()
        if place is None:
            return None
        channel = self.mixer.channel(*place)
        if channel.eq is None:
            self.say("%s is a playback channel: it has no equalizer or dynamics" % channel.name)
            return None
        return channel

    def can_copy(self) -> bool:
        """Whether the selected channel has settings to copy or to take:
        an input or an output, not a playback channel."""
        channel = self.selected()
        return channel is not None and channel.eq is not None

    def copy_settings(self) -> None:
        """Keep the selected channel's equalizer, low cut, dynamics and
        auto level, to paste them onto another channel."""
        channel = self._needs_settings()
        if (channel is not None and channel.eq is not None and channel.lowcut is not None
                and channel.dynamics is not None and channel.autolevel is not None):
            self.clipboard = (channel.eq, channel.lowcut, channel.dynamics, channel.autolevel)
            self.say("Copied the settings of %s" % channel.name)

    def paste_settings(self) -> None:
        """Give the selected channel the settings that were copied."""
        channel = self._needs_settings()
        kept = self.clipboard
        if channel is None:
            return
        if kept is None:
            self.say("No settings were copied yet")
            return

        def paste() -> None:
            channel.eq, channel.lowcut, channel.dynamics, channel.autolevel = kept
        self._step("Paste settings to %s" % channel.name, None, paste)
        self.say("Pasted the copied settings onto %s" % channel.name)

    def reset_channel(self) -> None:
        """Switch the selected channel's equalizer, low cut and dynamics
        off. What they were set to stays, to switch them on again."""
        channel = self._needs_settings()
        if channel is None:
            return

        def switch_off() -> None:
            for part in ("eq", "lowcut", "dynamics"):
                setattr(channel, part, replace(getattr(channel, part), on=False))
        self._step("Reset %s" % channel.name, None, switch_off)
        self.say("%s: equalizer, low cut and dynamics are off" % channel.name)

    def hide_selected(self) -> None:
        """Take the selected channel out of its row; Show all brings it back."""
        place = self.selected_place()
        if place is not None:
            self.hidden.add(place)
            self.say("%s is hidden; Mixer \u203a Show all channels brings it back"
                     % self.mixer.channel(*place).name)

    def select_beside(self, steps: int) -> None:
        """Select the shown channel some places further in the row of the
        selected one. The ends of the row are where the way ends."""
        if self.mixer.selected is None:
            return
        row, index = self.mixer.selected
        shown = [channel.index for channel in self.mixer.row(row)
                 if (row, channel.index) not in self.hidden]
        if not shown:
            return
        place = shown.index(index) if index in shown else 0
        self.mixer.select(row, shown[max(0, min(len(shown) - 1, place + steps))])

    def name_selected(self) -> None:
        """Ask for the selected channel's name: its settings panel opens,
        and its name field takes the keyboard."""
        place = self.selected_place()
        if place is not None:
            self.open.setdefault(place, set()).add("settings")
            self.naming = place

    def naming_done(self) -> None:
        """The name field has the keyboard."""
        self.naming = None


class WindowRequests:
    """The windows over the mixer, and what the preferences keep. None of
    it is part of the mix: no step of the history."""

    mixer: Mixer
    #: The open windows, the one in front last.
    windows: list[str]
    #: How long a meter holds its highest peak.
    hold_seconds: float
    #: The output whose room correction its window shows.
    room_output: int

    def toggle_window(self, name: str) -> None:
        """A window's key: open the window in front of the others; bring
        it there if it stands behind one; close it if it is in front."""
        _window(name)
        in_front = bool(self.windows) and self.windows[-1] == name
        if name in self.windows:
            self.windows.remove(name)
        if not in_front:
            self.windows.append(name)

    def open_window(self, name: str) -> None:
        """A window's line in a menu: open the window, or bring it to the
        front if it stands open."""
        if _window(name) in self.windows:
            self.windows.remove(name)
        self.windows.append(name)

    def raise_window(self, name: str) -> None:
        """Bring an open window in front of the others."""
        if _window(name) in self.windows:
            self.windows.remove(name)
            self.windows.append(name)

    def close_window(self, name: str) -> None:
        if _window(name) in self.windows:
            self.windows.remove(name)

    def choose_room_output(self, output: int) -> None:
        """Show another output's room correction in its window."""
        self.mixer.channel("output", output)
        if output < 0:
            raise IndexError("no such output: %d" % output)
        self.room_output = output

    def pick_hold(self, choice: int) -> None:
        """Take one of the times a meter may hold its peak."""
        self.hold_seconds = HOLD_CHOICES[max(0, min(len(HOLD_CHOICES) - 1, choice))]


def _effect(knob: str) -> knobs.Parameter:
    spec = effects.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such knob: %s" % knob)
    return spec


def _room(knob: str) -> knobs.Parameter:
    spec = controlroom.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such setting of the control room: %s" % knob)
    return spec


def _window(name: str) -> str:
    if name not in WINDOWS:
        raise ValueError("no such window: %s" % name)
    return name

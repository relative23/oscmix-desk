"""The mixer as the window shows it, and what a hand may do to it.

Three rows of channels (inputs, playback, outputs). An output has a
volume and a balance of its own. An input or a playback channel has a
send and a pan to every output; the strips show those to one output at a
time, the one the mix is made for. The two effects and the control room
belong to the whole desk.

Every change a control asks for arrives here as a plain call; this
module clamps it, moves it in the control's own steps and says how the
strip reads afterwards. The window draws what ``strip_view`` returns and
decides nothing itself, so all of this is tested without a window.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import NamedTuple

from . import knobs, processing, roomeq, values
from .controlroom import ControlRoom
from .effects import Echo, Reverb
from .processing import AutoLevel, Dynamics, Eq, LowCut, Play, Settings
from .roomeq import RoomEq
from .values import SILENT

ROWS = ("input", "playback", "output")
KEYS = ("mute", "solo", "phase")
#: The keys of a pair's two sides: the field each sets, and its word.
SIDES = {"phase-left": ("phase", "phase L"), "phase-right": ("phase_right", "phase R")}
#: The type keys of the equalizer's three bands.
BAND_KEYS = ("band1type", "band2type", "band3type")
#: A channel's name on the device holds eleven characters.
NAME_LENGTH = 11

#: A pan knob runs from full left to full right.
PAN_LIMIT = 100
#: One step of a pan knob, and a fine one (with Shift).
PAN_STEP = 5
PAN_FINE = 1


#: The sends of the example or of a device: the level from a channel of the
#: input or playback row to an output, by (row, index, output).
Sends = Mapping[tuple[str, int, int], float]

class Kept(NamedTuple):
    """One channel's part of a kept mix."""

    level: float
    pan: int
    gain: int | None
    mute: bool
    solo: bool
    phase: bool
    sends: tuple[float, ...]
    pans: tuple[int, ...]
    settings: Settings
    eq: Eq | None
    lowcut: LowCut | None
    dynamics: Dynamics | None
    autolevel: AutoLevel | None
    roomeq: RoomEq | None
    gain_offset: int = 0
    phase_right: bool = False


class State(NamedTuple):
    """Everything an undo step or a snapshot holds: one entry per channel,
    row by row, the two effects and the control room."""

    channels: tuple[Kept, ...]
    reverb: Reverb
    echo: Echo
    room: ControlRoom


@dataclass
class Channel:
    """One strip. ``gain`` is None where the channel has no input gain.
    The interface keeps a gain for each channel of a linked pair: ``gain``
    is the first one's, and ``gain_offset`` is how far the second one's
    lies above it. The phase is each channel's too: ``phase_right`` is the
    second one's.

    For an input or a playback channel ``level`` and ``pan`` are the send
    and the pan to the output the mix is made for. Equalizer, low cut,
    dynamics and auto level are None on a channel that has none: the
    playback row; the room correction is an output's. ``phantom`` is
    None where there is no phantom power; it, the name, ``record``, the
    mark the interface's recorder takes an input or an output by, and
    ``play``, the tracks it plays there, are no part of a kept mix.
    ``width`` is 2 for a linked pair of the interface's channels and 1
    for a single one; ``first`` is the channel the strip begins at as the
    interface counts them, which the mixer says.
    """

    row: str
    index: int
    name: str
    kind: str
    level: float = SILENT
    pan: int = 0
    gain: int | None = None
    gain_max: int = 0
    gain_offset: int = 0
    mute: bool = False
    solo: bool = False
    phase: bool = False
    phase_right: bool = False
    settings: Settings = field(default_factory=Settings)
    eq: Eq | None = None
    lowcut: LowCut | None = None
    dynamics: Dynamics | None = None
    autolevel: AutoLevel | None = None
    roomeq: RoomEq | None = None
    phantom: bool | None = None
    record: bool = False
    play: Play | None = None
    width: int = 2
    first: int = field(default=1, init=False, compare=False)

    @property
    def numbers(self) -> str:
        """The strip's channels as the interface counts them: 5/6 for a
        pair, 5 for a single channel."""
        if self.width == 1:
            return "%d" % self.first
        return "%d/%d" % (self.first, self.first + 1)


class Mixer:
    """The channels of the three rows and the changes a strip can ask for."""

    def __init__(self, channels: Iterable[Channel], sends: Sends | None = None) -> None:
        self._rows: dict[str, list[Channel]] = {row: [] for row in ROWS}
        for channel in channels:
            placed = self._rows[channel.row]
            channel.first = placed[-1].first + placed[-1].width if placed else 1
            placed.append(channel)
        self.selected: tuple[str, int] | None = None
        #: The output the input and playback strips show their sends to.
        self.submix = 0
        self.reverb = Reverb()
        self.echo = Echo()
        self.room = ControlRoom()
        outputs = max(1, len(self._rows["output"]))
        self._sends: dict[tuple[str, int], list[float]] = {}
        self._pans: dict[tuple[str, int], list[int]] = {}
        for channel in self._rows["input"] + self._rows["playback"]:
            key = (channel.row, channel.index)
            self._sends[key] = [channel.level] + [SILENT] * (outputs - 1)
            self._pans[key] = [channel.pan] + [0] * (outputs - 1)
        for (row, index, output), level in (sends or {}).items():
            self._sends[row, index][output] = level
        self._load()

    def row(self, row: str) -> list[Channel]:
        return self._rows[row]

    def channel(self, row: str, index: int) -> Channel:
        return self._rows[row][index]

    def channels(self) -> list[Channel]:
        """Every channel, row by row."""
        return [channel for row in ROWS for channel in self._rows[row]]

    def main_out(self) -> Channel | None:
        """The output the control room acts on, where one is chosen."""
        return self._output(self.room.mainout)

    def phones_out(self) -> Channel | None:
        """The output of the phones, unless it is the main out as well."""
        if self.room.phones == self.room.mainout:
            return None
        return self._output(self.room.phones)

    def _output(self, index: int | None) -> Channel | None:
        outputs = self._rows["output"]
        return outputs[index] if index is not None and 0 <= index < len(outputs) else None

    def select(self, row: str, index: int) -> None:
        self.channel(row, index)
        self.selected = (row, index)

    def _keep(self) -> None:
        """Put the shown sends and pans back where they belong."""
        for key, levels in self._sends.items():
            channel = self.channel(*key)
            levels[self.submix] = channel.level
            self._pans[key][self.submix] = channel.pan

    def _load(self) -> None:
        for key, levels in self._sends.items():
            channel = self.channel(*key)
            channel.level = levels[self.submix]
            channel.pan = self._pans[key][self.submix]

    def mix_for(self, output: int) -> None:
        """Show the sends to another output."""
        self.channel("output", output)
        self._keep()
        self.submix = output
        self._load()

    def send(self, row: str, index: int, output: int) -> tuple[float, int]:
        """What a channel of the input or the playback row sends to an
        output: the level and the pan."""
        key = self._source(row, index, output)
        self._keep()
        return self._sends[key][output], self._pans[key][output]

    def mix(self, output: int) -> list[tuple[str, int, float, int]]:
        """Every send to one output, silent ones too: the row and the
        place of the channel that sends, its level and its pan."""
        self._keep()
        return [(row, index, levels[output], self._pans[row, index][output])
                for (row, index), levels in self._sends.items()]

    def set_send(self, row: str, index: int, output: int, level: float | None = None,
                 pan: int | None = None) -> None:
        """Set the level, the pan or both of one send. The strips follow
        where they show that output."""
        key = self._source(row, index, output)
        self._keep()
        if level is not None:
            self._sends[key][output] = level
        if pan is not None:
            self._pans[key][output] = pan
        self._load()

    def _source(self, row: str, index: int, output: int) -> tuple[str, int]:
        """The key of a channel that sends, after a look at all three places."""
        if (row, index) not in self._sends:
            raise ValueError("no channel that sends: %s %d" % (row, index))
        if not 0 <= output < len(self._rows["output"]):
            raise ValueError("no such output: %d" % output)
        return row, index

    def state(self) -> State:
        """The whole mix as plain values, to keep and to give back."""
        self._keep()
        channels = tuple(
            Kept(channel.level, channel.pan, channel.gain, channel.mute, channel.solo,
                 channel.phase, tuple(self._sends.get((channel.row, channel.index), ())),
                 tuple(self._pans.get((channel.row, channel.index), ())),
                 channel.settings, channel.eq, channel.lowcut, channel.dynamics,
                 channel.autolevel, channel.roomeq, channel.gain_offset, channel.phase_right)
            for channel in self.channels())
        return State(channels, self.reverb, self.echo, self.room)

    def restore(self, state: State) -> None:
        """Set the mix to a state taken earlier; the output mixed for stays."""
        self.reverb, self.echo, self.room = state.reverb, state.echo, state.room
        for channel, kept in zip(self.channels(), state.channels, strict=True):
            channel.level, channel.pan, channel.gain = kept.level, kept.pan, kept.gain
            channel.mute, channel.solo, channel.phase = kept.mute, kept.solo, kept.phase
            channel.settings, channel.eq, channel.lowcut = kept.settings, kept.eq, kept.lowcut
            channel.dynamics, channel.autolevel = kept.dynamics, kept.autolevel
            channel.roomeq, channel.gain_offset = kept.roomeq, kept.gain_offset
            channel.phase_right = kept.phase_right
            key = (channel.row, channel.index)
            if key in self._sends:
                self._sends[key] = list(kept.sends)
                self._pans[key] = list(kept.pans)
        self._load()

    def move_fader(self, row: str, index: int, place: float) -> Channel:
        """Set a fader from the place of its cap, 0 at the bottom to 1."""
        channel = self.channel(row, index)
        channel.level = values.fader_level(place)
        return channel

    def step_fader(self, row: str, index: int, steps: int) -> Channel:
        channel = self.channel(row, index)
        channel.level = values.step_fader(channel.level, steps)
        return channel

    def reset_fader(self, row: str, index: int) -> Channel:
        """A double-click on a fader: unity gain."""
        channel = self.channel(row, index)
        channel.level = 0.0
        return channel

    def turn(self, row: str, index: int, knob: str, place: float) -> Channel:
        """Set a knob from its position, 0 at the left end to 1.

        ``knob`` is "pan", "gain" or the name of a panel's knob; a knob
        the channel does not have is ignored.
        """
        channel = self.channel(row, index)
        place = max(0.0, min(1.0, place))
        if knob == "pan":
            channel.pan = round((place * 2.0 - 1.0) * PAN_LIMIT)
        elif knob == "gain":
            if channel.gain is not None:
                channel.gain = round(place * channel.gain_max)
        elif has_knob(channel, knob):
            knobs.turn(channel, _spec(knob), place)
            _pair_tracks(channel, knob)
        return channel

    def step_knob(self, row: str, index: int, knob: str, steps: int,
                  fine: bool) -> Channel:
        channel = self.channel(row, index)
        if knob == "pan":
            moved = channel.pan + steps * (PAN_FINE if fine else PAN_STEP)
            channel.pan = max(-PAN_LIMIT, min(PAN_LIMIT, moved))
        elif knob == "gain":
            if channel.gain is not None:
                channel.gain = max(0, min(channel.gain_max, channel.gain + steps))
        elif has_knob(channel, knob):
            knobs.step(channel, _spec(knob), steps, fine)
            _pair_tracks(channel, knob)
        return channel

    def put(self, row: str, index: int, knob: str, value: float) -> Channel:
        """Set a knob to a value, inside its range and in its steps."""
        channel = self.channel(row, index)
        if knob == "pan":
            channel.pan = round(max(-PAN_LIMIT, min(PAN_LIMIT, value)))
        elif knob == "gain":
            if channel.gain is not None:
                channel.gain = round(max(0, min(channel.gain_max, value)))
        elif has_knob(channel, knob):
            knobs.write(channel, _spec(knob), value)
            _pair_tracks(channel, knob)
        return channel

    def reset_knob(self, row: str, index: int, knob: str) -> Channel:
        """A double-click on a knob: its neutral value, where it has one."""
        channel = self.channel(row, index)
        if knob == "pan":
            channel.pan = 0
        elif knob == "gain":
            if channel.gain is not None:
                channel.gain, channel.gain_offset = 0, 0
        elif has_knob(channel, knob):
            knobs.reset(channel, _spec(knob))
            _pair_tracks(channel, knob)
        return channel

    def press(self, row: str, index: int, key: str) -> Channel:
        """A key of the strip, a switch of a panel or a band's type key."""
        channel = self.channel(row, index)
        if key in SIDES and channel.width == 2:
            setattr(channel, SIDES[key][0], not getattr(channel, SIDES[key][0]))
        elif key == "phase" and channel.width == 2:
            # A pair's key sets both sides: on where neither is, off otherwise.
            channel.phase = channel.phase_right = not (channel.phase or channel.phase_right)
        elif key in KEYS:
            setattr(channel, key, not getattr(channel, key))
        elif key == "record":
            # The recorder takes inputs and outputs: playback has no mark.
            channel.record = row != "playback" and not channel.record
        elif key in processing.SWITCHES:
            # The interface corrects no more channels than it has room for:
            # a switch that asks for one more changes nothing.
            if key != "roomeq" or channel.settings.roomeq or self.roomeq_room():
                processing.switch(channel, key)
        elif key in BAND_KEYS:
            processing.next_kind(channel, BAND_KEYS.index(key))
        elif key in roomeq.KEYS:
            if channel.roomeq is not None:
                roomeq.next_kind(channel, roomeq.KEYS.index(key))
        else:
            raise ValueError("no such key: %s" % key)
        return channel

    def roomeq_channels(self) -> int:
        """How many output channels the room correction runs on: two for
        a pair, one for a single output."""
        return sum(channel.width for channel in self._rows["output"]
                   if channel.settings.roomeq)

    def roomeq_room(self) -> bool:
        """Whether one more output can have its room corrected."""
        return self.roomeq_channels() + 2 <= roomeq.CHANNELS

    def rename(self, row: str, index: int, name: str) -> Channel:
        """Give a channel a name as ``fitted`` makes it. An empty name
        changes nothing."""
        channel = self.channel(row, index)
        kept = fitted(name)
        if kept:
            channel.name = kept
        return channel


def fitted(name: str) -> str:
    """A channel's name as the device holds it: printable ASCII, eleven
    characters at most, with no space at either end."""
    return "".join(sign for sign in name if " " <= sign <= "~")[:NAME_LENGTH].strip()


def _spec(knob: str) -> knobs.Parameter:
    """The row of a knob: one of a channel's panels, or of an output's
    room correction."""
    spec = processing.PARAMETERS.get(knob) or roomeq.PARAMETERS.get(knob)
    if spec is None:
        raise ValueError("no such knob: %s" % knob)
    return spec


def _pair_tracks(channel: Channel, knob: str) -> None:
    """A pair plays two tracks beside each other: the second channel's
    goes with the one a hand sets."""
    if knob == "playchan" and channel.play is not None:
        channel.play = channel.play.following(channel.width)


def typed_value(knob: str, text: str) -> float | None:
    """The value a typed text means for a knob of a channel, or None
    where it names none."""
    if knob == "playchan" and text.strip().lower() == "off":
        return 0.0
    if knob == "pan":
        return values.typed_pan(text)
    if knob == "gain":
        number = values.typed_number(text)
        return None if number == SILENT else number
    return knobs.typed(_spec(knob), text)


def has_knob(channel: Channel, knob: str) -> bool:
    """Whether a knob exists on this channel."""
    return getattr(channel, _spec(knob).family) is not None


def strip_view(channel: Channel, selected: bool = False, badges: str = "",
               target: bool = False, slot: int | None = 0) -> dict[str, object]:
    """What a strip shows for a channel: every text and every position.

    ``badges`` names the groups the channel belongs to, ``target`` marks
    the output the mix is made for, and ``slot`` is the strip's place among
    the shown strips of its row (None hides it).
    """
    has_gain = channel.gain is not None
    gain, right = channel.gain or 0, second_gain(channel)
    output = channel.row == "output"
    return {
        "index": channel.index,
        "name": channel.name,
        "kind": channel.kind,
        "badges": badges,
        "target": target,
        "shown": slot is not None,
        "slot": slot if slot is not None else 0,
        "has_gain": has_gain,
        "gain_text": str(gain),
        "gain_name": "%s gain" % channel.name,
        "gain_position": gain / channel.gain_max if has_gain and channel.gain_max else 0.0,
        # Where the second channel of a pair stands elsewhere, the knob says so.
        "gain_caption": "Gain" if right == gain else "R %d dB" % right,
        "pan_text": values.format_pan(channel.pan),
        "pan_position": (channel.pan + PAN_LIMIT) / (2.0 * PAN_LIMIT),
        "pan_caption": "Balance" if output else "Pan",
        "pan_name": "%s %s" % (channel.name, "balance" if output else "pan"),
        "fader_position": values.fader_position(channel.level),
        "fader_text": values.format_level(channel.level),
        "fader_name": "%s %s" % (channel.name, "volume" if output else "send"),
        "mute": channel.mute,
        "solo": channel.solo,
        "phase": channel.phase and (channel.width == 1 or channel.phase_right),
        # Of a pair whose sides differ, the one that is turned: -1 left, 1 right.
        "phase_part": channel.phase_right - channel.phase if channel.width == 2 else 0,
        "has_phase": channel.row != "playback",
        "selected": selected,
    }


def scale_marks() -> list[dict[str, object]]:
    """The marks of every fader's scale, top to bottom.

    ``room`` is the length of a fader's way, in px, from which a mark's
    number is shown: two numbers never stand closer than a number is
    high, and a short fader keeps the ones that say most.
    """
    place = {level: 1.0 - values.fader_position(level) for level in values.FADER_MARKS}
    room = dict.fromkeys(values.FADER_MINOR, values.FADER_ROOMY)
    for at, level in enumerate(values.FADER_NUMBER_ORDER):
        near = min((abs(place[level] - place[other])
                    for other in values.FADER_NUMBER_ORDER[:at]), default=0.0)
        room[level] = values.FADER_NUMBER_GAP / near if near else 0.0
    return [{
        "place": place[level],
        "label": values.format_level(level, 0) if level in values.FADER_NUMBERED else "",
        "unity": level == 0.0,
        "room": room.get(level, 0.0),
    } for level in values.FADER_MARKS]


def second_gain(channel: Channel) -> int:
    """The gain of a pair's second channel, inside the range of its kind."""
    return max(0, min(channel.gain_max, (channel.gain or 0) + channel.gain_offset))

"""A desk of example data, so the window runs with no interface connected.

The channels are those of a Fireface UCX II at single speed: twelve input
strips (four single channels, eight pairs), ten playback pairs and ten
output pairs, with its reverb, its echo and its control room. Every
value is invented; the signal on the meters is a slow
sine per channel, the same on every run, so a test can say what a meter
shows at a given moment.
"""

import math
from dataclasses import replace

from . import curves, wire
from .board import Board
from .controlroom import ControlRoom
from .deskexample import ExampleDesks
from .deskops import Took
from .effects import Echo, Reverb
from .mixer import Channel, Mixer
from .processing import AutoLevel, Band, Dynamics, Eq, LowCut, Play, Settings
from .roomeq import RoomEq
from .values import SILENT

_INPUTS = (
    ("Vocal Mic", "Mic", 32, 75, -6.0), ("Mic 2", "Mic", 0, 75, SILENT),
    ("Guitar DI", "Inst", 18, 24, -9.0), ("Inst 4", "Inst", 0, 24, SILENT),
    ("Synth", "Line", 0, 24, -14.0), ("Line 7/8", "Line", 0, 24, SILENT),
    ("SPDIF", "SPDIF", None, 0, SILENT), ("AES", "AES", None, 0, SILENT),
    ("ADAT 1/2", "ADAT", None, 0, SILENT), ("ADAT 3/4", "ADAT", None, 0, SILENT),
    ("ADAT 5/6", "ADAT", None, 0, SILENT), ("ADAT 7/8", "ADAT", None, 0, SILENT),
)
_PLAYBACK = (
    ("DAW \u00b7 main-out", 0.0), ("out-34", SILENT), ("Playback 5/6", SILENT),
    ("Calls \u00b7 phones", -10.0), ("Playback 9/10", SILENT),
    ("Playback 11/12", SILENT), ("stream", SILENT), ("Playback 15/16", SILENT),
    ("Playback 17/18", SILENT), ("Playback 19/20", SILENT),
)
_OUTPUTS = (
    ("Monitors", "Analog", -12.0), ("Out 3/4", "Analog", -10.0),
    ("Speakers B", "Analog", -14.0), ("Phones", "Phones", -18.0),
    ("SPDIF", "SPDIF", SILENT), ("AES", "AES", SILENT), ("Stream", "ADAT", 0.0),
    ("ADAT 3/4", "ADAT", SILENT), ("ADAT 5/6", "ADAT", SILENT),
    ("ADAT 7/8", "ADAT", SILENT),
)

#: The channels that carry a signal in the example, with its loudest peak
#: in dBFS. Every other meter stays dark.
_SIGNALS = {
    ("input", 0): -11.0, ("input", 2): -24.0, ("input", 4): -21.0,
    ("playback", 0): -12.0, ("playback", 3): -27.0,
    ("output", 0): -12.0, ("output", 1): -12.5, ("output", 2): -17.0,
    ("output", 3): -19.0, ("output", 6): -13.5,
}


#: Sends to the outputs other than Monitors: (row, index, output) -> level.
#: The phones get the DAW and the vocal, the stream the vocal alone, and
#: Speakers B carries what Monitors carries.
_SENDS = {
    ("playback", 1, 1): 0.0, ("playback", 3, 3): 0.0, ("playback", 6, 6): 0.0,
    ("playback", 0, 3): -4.0, ("input", 5, 3): -12.0, ("input", 0, 3): -3.0,
    ("input", 0, 6): 0.0, ("input", 2, 3): -12.0,
    ("input", 0, 2): -6.0, ("input", 2, 2): -9.0, ("input", 4, 2): -14.0,
    ("playback", 0, 2): 0.0, ("playback", 3, 2): -10.0,
}
#: What an interface says of itself, invented like the rest.
_DEVICE = {
    "/clock/source": (0, "Internal"), "/clock/samplerate": (48000,), "/clock/wckout": (0,),
    "/clock/wckterm": (0,), "/clock/wcksingle": (0,),
    "/hardware/opticalout": (0, "ADAT"), "/hardware/spdifout": (0, "Consumer"),
    "/hardware/ccmode": (1,), "/hardware/ccmix": (0, "TotalMix App"),
    "/hardware/standalonearc": (2, "Normal"), "/hardware/standalonemidi": (1,),
    "/hardware/lockkeys": (0, "Off"), "/hardware/remapkeys": (0,),
    "/hardware/dspvers": (36,), "/hardware/dspload": (27,),
}
#: The channels two example layouts hide.
_TRACKING = (1, 3, 7, 9, 10, 11)
_PODCAST = (4, 5, 6, 7, 8, 9, 10, 11)


#: The kinds of input that are one channel in the example; every other
#: strip is a pair.
_SINGLE = ("Mic", "Inst")


def _input(index: int, name: str, kind: str, gain: int | None, gain_max: int,
           level: float) -> Channel:
    """An input as the interface has it: phantom power on the two
    microphone inputs, Hi-Z on the two instrument inputs, AutoSet on all
    four, a reference level on the instrument and line inputs."""
    settings = Settings(
        autoset=False if kind in ("Mic", "Inst") else None,
        hiz=False if kind == "Inst" else None,
        reflevel="+13dBu" if kind in ("Inst", "Line") else "",
        reflevels=("+13dBu", "+19dBu") if kind in ("Inst", "Line") else ())
    return Channel("input", index, name, kind, level=level, gain=gain, gain_max=gain_max,
                   settings=settings, eq=Eq(), lowcut=LowCut(), dynamics=Dynamics(),
                   autolevel=AutoLevel(), play=Play(), phantom=False if kind == "Mic" else None,
                   width=1 if kind in _SINGLE else 2)


def _output(index: int, name: str, kind: str, level: float) -> Channel:
    levels = {"Analog": ("+4dBu", "+13dBu", "+19dBu"), "Phones": ("Low", "High")}.get(kind, ())
    settings = Settings(reflevel=levels[0] if levels else "", reflevels=levels)
    return Channel("output", index, name, kind, level=level, settings=settings, eq=Eq(),
                   lowcut=LowCut(freq=40, slope=0), dynamics=Dynamics(),
                   autolevel=AutoLevel(), roomeq=RoomEq(), play=Play())


def _dress(channels: list[Channel]) -> None:
    """What the example has set on a few channels: a vocal with low cut,
    equalizer and compressor that is marked for the recorder, a guitar
    with an equalizer, monitors with a room correction and phones with a
    crossfeed."""
    vocal, guitar, synth = channels[0], channels[2], channels[4]
    vocal.phantom = True
    vocal.record = True
    vocal.settings = replace(vocal.settings, autoset=True, fx=-18.0)
    vocal.eq = Eq(True, (Band(curves.LOW_SHELF, 120, -2.5), Band(curves.PEAK, 2800, 3.0, 1.4),
                         Band(curves.HIGH_SHELF, 9500, 2.0)))
    vocal.lowcut = LowCut(True, 90, 2)
    vocal.dynamics = Dynamics(True, gain=4.0, attack=8, release=160, compthres=-22.0,
                              compratio=3.0, expthres=-55.0, expratio=2.0)
    guitar.settings = replace(guitar.settings, hiz=True, fx=-30.0)
    guitar.eq = Eq(True, (Band(curves.LOW_SHELF, 90, 1.5), Band(curves.PEAK, 650, -3.5, 2.2),
                          Band(curves.HIGH_SHELF, 6000, 1.0)))
    synth.settings = replace(synth.settings, reflevel="+19dBu")
    monitors, phones = channels[22], channels[25]
    monitors.settings = replace(monitors.settings, fx=-6.0, roomeq=True, roomdelay=0.6)
    # A room with a mode at 80 Hz and a little too much in the low mids.
    monitors.roomeq = RoomEq((
        Band(curves.LOW_SHELF, 45, -3.0, 0.7), Band(curves.PEAK, 80, -4.5, 4.0),
        Band(curves.PEAK, 125, 2.0, 3.0), Band(curves.PEAK, 200, -2.0, 2.5),
        Band(curves.PEAK, 320, 0.0, 2.0), Band(curves.PEAK, 600, -1.5, 2.0),
        Band(curves.PEAK, 1500, 0.0, 1.5), Band(curves.PEAK, 4000, 1.0, 1.0),
        Band(curves.HIGH_SHELF, 12000, -1.0, 0.7)))
    phones.settings = replace(phones.settings, fx=-10.0, crossfeed=2)


def demo_mixer() -> Mixer:
    """The example desk."""
    channels = [_input(index, *row) for index, row in enumerate(_INPUTS)]
    channels += [Channel("playback", index, name, "Playback", level=level)
                 for index, (name, level) in enumerate(_PLAYBACK)]
    channels += [_output(index, *row) for index, row in enumerate(_OUTPUTS)]
    _dress(channels)
    mixer = Mixer(channels, _SENDS)
    # A room on the vocal, an echo that waits switched off, and a control
    # room with the monitors as its main out and the phones on 7/8. What
    # the app does itself has all it needs: Speakers B as the second pair,
    # SPDIF as the external input, and the second microphone for talkback.
    mixer.reverb = Reverb(True, "Medium Room", predelay=18, lowcut=100, highcut=9000,
                          highdamp=8000, attack=5, hold=40, release=400, smooth=50,
                          roomscale=1.0, time=1.2, width=1.0, volume=-6.0)
    mixer.echo = Echo(False, "Stereo Echo", delay=0.42, feedback=35, highcut="8kHz",
                      width=1.0, volume=-12.0)
    mixer.room = ControlRoom(mainout=0, phones=3, dimreduction=-20.0, recallvolume=-18.0,
                             speakerbout=2, extsource=6, talksource=1, talkdim=-20.0)
    return mixer


#: A recorder that stands still before a medium with three takes on it.
_RECORDER: dict[str, tuple[float | int | str, ...]] = {
    "/durec/commands": (1,),
    "/durec/status": (5, "Stopped"), "/durec/position": (0,), "/durec/time": (0,),
    "/durec/usbload": (4,), "/durec/usberrors": (0,),
    "/durec/totalspace": (32.0,), "/durec/freespace": (29.8,),
    "/durec/numfiles": (3,), "/durec/file": (2,),
    "/durec/playmode": (0, "Single"), "/durec/next": (-1,),
    "/durec/name 0": (0, "UCX_0005"), "/durec/length 0": (0, 222),
    "/durec/samplerate 0": (0, 48000), "/durec/channels 0": (0, 12),
    "/durec/name 1": (1, "UCX_0006"), "/durec/length 1": (1, 665),
    "/durec/samplerate 1": (1, 48000), "/durec/channels 1": (1, 12),
    "/durec/name 2": (2, "UCX_0007"), "/durec/length 2": (2, 58),
    "/durec/samplerate 2": (2, 48000), "/durec/channels 2": (2, 8),
}


def demo_board() -> Board:
    """The example desk with groups, three snapshots and two layouts."""
    board = Board(demo_mixer())
    board.example = True
    board.device = dict(_DEVICE)
    board.recorder = dict(_RECORDER)
    board.groups.members["mute"][0] = {("playback", 0), ("playback", 3)}
    board.groups.members["fader"][0] = {("input", 0), ("input", 2)}
    board.groups.members["fader"][1] = {("output", 0), ("output", 2)}
    board.groups.on["fader"][0] = board.groups.on["fader"][1] = True
    # Three snapshots: the mix as it stands, one with quieter monitors, and
    # one with the vocal at unity on the phones.
    mixer = board.mixer
    as_it_stands = mixer.state()
    board.snapshots[0] = as_it_stands
    mixer.channel("output", 0).level = -9.0
    board.snapshots[1] = mixer.state()
    mixer.restore(as_it_stands)
    mixer.mix_for(3)
    mixer.channel("input", 0).level = 0.0
    board.snapshots[2] = mixer.state()
    mixer.mix_for(0)
    mixer.restore(as_it_stands)
    board.snapshot_selected = 0
    board.layouts[1] = {("input", index) for index in _TRACKING}
    board.layouts[2] = {("input", index) for index in _PODCAST}
    board.desks = ExampleDesks()
    board.desk_said = lambda: demo_said(board)
    start = wire.render(board.mixer, plain=True)
    board.desk_took = lambda: demo_took(board, start)
    board.desk_written = lambda: demo_written(board, start)
    return board


def demo_took(board: Board, start: dict[str, wire.Value]) -> Took:
    """What a backend would have taken from the app since the example's
    start, and the links of the playback pairs, which it keeps itself."""
    taken: Took = {
        "/playback/%d/stereo" % each: ("i", (int(strip.width == 2),), "")
        for strip in board.mixer.channels() if strip.row == "playback"
        for each in range(strip.first, strip.first + strip.width)}
    taken.update({path: (value.tags, value.args, "")
                  for path, value in wire.render(board.mixer, plain=True).items()
                  if start.get(path) != value})
    return taken


def demo_written(board: Board, start: dict[str, wire.Value]) -> Took:
    """What was written last where an interface never says it: the
    example's playback mix, and what the app wrote since."""
    return {path: (value.tags, value.args, "")
            for path, value in wire.render(board.mixer, plain=True).items()
            if "/playback/" in path} | demo_took(board, start)


def demo_said(board: Board) -> dict[str, tuple[float | int | str, ...]]:
    """What an interface with the example mixer would report: its values,
    the link flags of each input and output strip,
    and what it says of itself."""
    said: dict[str, tuple[float | int | str, ...]] = {
        path: value.args for path, value in wire.render(board.mixer, plain=True).items()
        if not wire.never_said(path)}
    for strip in board.mixer.channels():
        if strip.row != "playback":
            said["/%s/%d/stereo" % (strip.row, strip.first)] = (int(strip.width == 2),)
    said.update(board.device)
    return said


def demo_levels(row: str, index: int, seconds: float) -> tuple[float, ...]:
    """The peak and the RMS level of a channel at a moment, in dBFS, and
    behind them those of the second channel where the example has a pair:
    one to three dB under the first, so the two bars are told apart."""
    loudest = _SIGNALS.get((row, index))
    if loudest is None:
        return SILENT, SILENT
    phase = index * 1.7 + (0.0 if row == "input" else 2.1)
    swing = 0.5 + 0.5 * math.sin(seconds * 2.4 + phase)
    peak = loudest - 14.0 * (1.0 - swing)
    if row == "input" and _INPUTS[index][1] in _SINGLE:
        return peak, peak - 6.0
    right = peak - 2.0 - math.sin(seconds * 1.1 + phase)
    return peak, peak - 6.0, right, right - 6.0

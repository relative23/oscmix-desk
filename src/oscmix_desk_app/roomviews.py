"""What the room correction's window shows: the outputs to choose from,
the chosen output's curve, its nine bands with their handles, and how
many of the channels the interface can correct are in use.

Each function returns plain values; the window draws them. Nothing here
knows the toolkit.
"""

import math
from functools import lru_cache

from . import channelviews, curves, knobs, roomeq
from .board import Board
from .mixer import Channel
from .roomeq import RoomEq

#: The box the curve is drawn in: the plot's screen has this shape.
BOX = (840, 180)
#: The lines of the plot: octaves from 31 Hz, and levels.
FREQUENCIES = (31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
LEVELS = (12, 6, 0, -6, -12)


def marks() -> dict[str, list[dict[str, object]]]:
    """The lines and numbers of the plot, each with its place from 0 to 1."""
    return {
        "frequencies": [{"place": curves.frequency_place(freq), "minor": False,
                         "label": knobs.format_frequency(freq)} for freq in FREQUENCIES],
        "levels": [{"place": 0.5 - level / (2.0 * roomeq.RANGE), "minor": False,
                    "label": "%s%d" % ("+" if level > 0 else "\u2212" if level < 0 else "",
                                       abs(level))} for level in LEVELS],
    }


def outputs(board: Board) -> list[dict[str, object]]:
    """The outputs, each with whether its room is corrected."""
    return [{"name": channel.name, "on": channel.settings.roomeq}
            for channel in board.mixer.row("output")]


@lru_cache(maxsize=64)
def paths(room: RoomEq) -> tuple[str, str]:
    """The curve of a correction, and the area between it and the middle."""
    width, height = BOX
    curve = channelviews.trace(lambda freq: roomeq.response(room, freq), BOX, roomeq.RANGE)
    return curve, curve + " L %d %d L 0 %d Z" % (width, height // 2, height // 2)


def _chosen(board: Board) -> Channel | None:
    row = board.mixer.row("output")
    return row[board.room_output] if 0 <= board.room_output < len(row) else None


def window(board: Board) -> dict[str, object]:
    """The window's head and plot: whose correction it shows, whether it
    is on, its curve, its delay, and the channels in use."""
    mixer = board.mixer
    channel = _chosen(board)
    used = "%d of %d channels in use" % (mixer.roomeq_channels(), roomeq.CHANNELS)
    if channel is None or channel.roomeq is None:
        return {"has_output": False, "index": 0, "channel": "", "on": False, "curve": "",
                "area": "", "used": used, "full": False,
                "delay": {"path": "", "name": "", "text": "", "value": "", "position": 0.0}}
    curve, area = paths(channel.roomeq)
    on = channel.settings.roomeq
    return {
        "has_output": True,
        "index": channel.index,
        "channel": channel.name,
        "on": on,
        "curve": curve,
        "area": area,
        "delay": channelviews.knob_view(channel, "roomdelay"),
        "used": used,
        # No further output can be switched on; this one could not either.
        "full": not on and not mixer.roomeq_room(),
    }


def bands(board: Board) -> list[dict[str, object]]:
    """The nine bands of the chosen output: each with its type, its three
    knobs and the place of its handle on the curve."""
    channel = _chosen(board)
    if channel is None or channel.roomeq is None:
        return []
    room = channel.roomeq
    return [_band(channel, room, band) for band in range(len(room.bands))]


def _knob(channel: Channel, path: str) -> dict[str, object]:
    spec = roomeq.PARAMETERS[path]
    return {"path": path, "name": "%s %s" % (channel.name, roomeq.name(path)),
            "text": knobs.text(channel, spec), "value": knobs.spoken(channel, spec),
            "position": knobs.position(channel, spec)}


def _band(channel: Channel, room: RoomEq, band: int) -> dict[str, object]:
    chosen = room.bands[band]
    number = band + 1
    passing = chosen.kind in (curves.LOW_PASS, curves.HIGH_PASS)
    gain = _knob(channel, "roomeq.band%dgain" % number)
    reading = ["%d Hz" % chosen.freq]
    if not passing:
        reading.append("%s dB" % gain["text"])
    reading.append("Q %.1f" % chosen.q)
    level = roomeq.response(room, chosen.freq)
    # A peak shows its width: the octaves between its half-gain points,
    # as a part of the plot's three decades.
    octaves = math.asinh(1.0 / (2.0 * chosen.q)) / math.log(2.0)
    return {
        "kind": chosen.kind,
        "steps": len(roomeq.KINDS[band]) > 1,
        "has_gain": not passing,
        "x": curves.frequency_place(chosen.freq),
        "y": max(0.0, min(1.0, 0.5 - level / (2.0 * roomeq.RANGE))),
        "whisker": octaves * math.log10(2.0) / 3.0 if chosen.kind == curves.PEAK else 0.0,
        "value": ", ".join(reading),
        "gain": gain,
        "freq": _knob(channel, "roomeq.band%dfreq" % number),
        "q": _knob(channel, "roomeq.band%dq" % number),
    }

"""What the panels beside a strip show: a channel's settings, its
equalizer with the curve, and its dynamics with the transfer line.

Each function returns plain values for one panel; the window draws them.
A curve is a path in a box of fixed shape, and every place of a handle
is a part of its plot from 0 to 1, so nothing here depends on how large
the window draws a panel. Nothing here knows the toolkit.
"""

import math
from collections.abc import Callable
from functools import lru_cache

from . import curves, handles, knobs, processing
from .board import PANELS, Board
from .mixer import PAN_LIMIT, Channel, second_gain
from .processing import AutoLevel, Dynamics, Eq, LowCut
from .values import format_pan

#: The box an equalizer's curve is drawn in: three wide to two high.
EQ_BOX = (300, 200)
#: The box of the small curve on a strip's EQ key.
MINI_BOX = (40, 20)
#: The lines of the equalizer's plot: frequencies and levels. The minor
#: frequencies lose their number in a narrow plot, the minor levels in a low one.
EQ_FREQUENCIES = ((50, True), (100, False), (200, True), (500, True), (1000, False),
                  (2000, True), (5000, True), (10000, False))
EQ_LEVELS = ((12, False), (6, True), (0, False), (-6, True), (-12, False))
#: The lines of the dynamics' plot, the same for both of its axes.
DYNAMICS_LEVELS = (-48, -36, -24, -12)


def trace(level_at: Callable[[float], float], box: tuple[int, int],
          reach: float = handles.EQ_RANGE) -> str:
    """A response as a path across a box: a point every two units. The
    box shows ``reach`` dB above and below its middle; a level beyond it
    is not bent to its edge, the plot clips it."""
    width, height = box
    points = []
    for step in range(width // 2 + 1):
        x = step * 2.0
        level = level_at(curves.place_frequency(x / width))
        y = height / 2.0 * (1.0 - level / reach)
        points.append("%.1f %.1f" % (x, max(-height, min(2.0 * height, y))))
    return "M " + " L ".join(points)


class _Curve:
    """The summed response of an equalizer and a low cut, or of one band."""

    def __init__(self, eq: Eq, lowcut: LowCut | None, band: int | None = None) -> None:
        self._eq, self._lowcut, self._band = eq, lowcut, band

    def __call__(self, freq: float) -> float:
        if self._band is None:
            return processing.response(self._eq, self._lowcut, freq)
        band = self._eq.bands[self._band]
        return curves.band_gain(band.kind, band.freq, band.gain, band.q, freq)


def _acts(eq: Eq, band: int) -> bool:
    chosen = eq.bands[band]
    return chosen.gain != 0.0 or chosen.kind in (curves.LOW_PASS, curves.HIGH_PASS)


@lru_cache(maxsize=64)
def eq_paths(eq: Eq, lowcut: LowCut | None) -> tuple[str, str, tuple[str, str, str]]:
    """The equalizer's curve, the area between it and the middle line,
    and the area of each band that acts."""
    width, height = EQ_BOX
    close = " L %d %d L 0 %d Z" % (width, height // 2, height // 2)
    curve = trace(_Curve(eq, lowcut), EQ_BOX)
    first, second, third = (
        trace(_Curve(eq, None, band), EQ_BOX) + close if eq.on and _acts(eq, band) else ""
        for band in range(3))
    return curve, curve + close, (first, second, third)


@lru_cache(maxsize=256)
def mini_curve(eq: Eq, lowcut: LowCut | None) -> str:
    """The curve as a strip's EQ key shows it while something of it is on."""
    if not (eq.on or (lowcut is not None and lowcut.on)):
        return ""
    return trace(_Curve(eq, lowcut), MINI_BOX)


def plot_marks() -> dict[str, list[dict[str, object]]]:
    """The lines and numbers of both plots, each with its place from 0 to 1."""
    return {
        "eq_frequencies": [
            {"place": curves.frequency_place(freq), "minor": minor,
             "label": knobs.format_frequency(freq)} for freq, minor in EQ_FREQUENCIES],
        "eq_levels": [
            {"place": 0.5 - level / (2.0 * handles.EQ_RANGE), "minor": minor,
             "label": "%s%d" % ("+" if level > 0 else "\u2212" if level < 0 else "", abs(level))}
            for level, minor in EQ_LEVELS],
        "dynamics_levels": [
            {"place": level / handles.DYNAMICS_FLOOR, "minor": False,
             "label": "\u2212%d" % -level} for level in DYNAMICS_LEVELS],
    }


def knob_view(channel: Channel, path: str, name: str = "") -> dict[str, object]:
    """One knob of a panel: where it stands and how it reads."""
    word = name or processing.name(path, channel.row)
    return {
        "path": path,
        "name": "%s %s" % (channel.name, word),
        "text": processing.text(channel, path),
        "value": processing.spoken(channel, path),
        "position": processing.position(channel, path),
    }


def _places(board: Board, row: str) -> dict[tuple[int, str], dict[str, int]]:
    """Where every strip of a row and every open panel stands: its slot
    among the shown strips, and how many panels of each kind stand to its
    left. A hidden strip has no place, and its panels have none."""
    places: dict[tuple[int, str], dict[str, int]] = {}
    before = dict.fromkeys(PANELS, 0)
    slot = 0
    for channel in board.mixer.row(row):
        member = (row, channel.index)
        if member in board.hidden:
            continue
        for part in ("strip", *PANELS):
            if part == "strip" or part in board.open.get(member, ()):
                places[channel.index, part] = {
                    "slot": slot, **{"%s_before" % panel: before[panel] for panel in PANELS}}
                if part != "strip":
                    before[part] += 1
        slot += 1
    places[-1, "row"] = {panel: before[panel] for panel in PANELS}
    return places


def panel_counts(board: Board, row: str) -> dict[str, int]:
    """How many panels of each kind stand open in a row."""
    return _places(board, row)[-1, "row"]


def side_views(board: Board, row: str) -> list[dict[str, object]]:
    """What each strip of a row adds for its panels: the three keys at its
    side with their lamps, and its place among the open panels."""
    places = _places(board, row)
    views: list[dict[str, object]] = []
    for channel in board.mixer.row(row):
        shown = board.open.get((row, channel.index), set())
        eq, dynamics = channel.eq, channel.dynamics
        place = places.get((channel.index, "strip"), {"%s_before" % panel: 0 for panel in PANELS})
        views.append({
            "has_eq": eq is not None,
            "eq_on": eq is not None and (eq.on or bool(channel.lowcut and channel.lowcut.on)),
            "dynamics_on": dynamics is not None and dynamics.on,
            "eq_curve": mini_curve(eq, channel.lowcut) if eq is not None else "",
            **{"%s_open" % panel: panel in shown for panel in PANELS},
            **{name: count for name, count in place.items() if name != "slot"},
        })
    return views


def _open(board: Board, row: str, panel: str) -> list[tuple[Channel, dict[str, object]]]:
    """The channels of a row whose panel of a kind is shown, each with
    what every panel carries: whose it is and where it stands."""
    places = _places(board, row)
    found: list[tuple[Channel, dict[str, object]]] = []
    for channel in board.mixer.row(row):
        place = places.get((channel.index, panel))
        if place is not None:
            found.append((channel, {"index": channel.index, "channel": channel.name, **place}))
    return found


def settings_views(board: Board, row: str) -> list[dict[str, object]]:
    """The settings panels of a row. What a channel does not have is left
    out by a flag, so the panel keeps its places."""
    views = []
    for channel, view in _open(board, row, "settings"):
        settings = channel.settings
        output, playback = row == "output", row == "playback"
        asking = board.confirming == (row, channel.index)
        view.update({
            "linked": channel.width == 2,
            "has_phantom": channel.phantom is not None, "phantom": bool(channel.phantom),
            "has_autoset": settings.autoset is not None, "autoset": bool(settings.autoset),
            "has_hiz": settings.hiz is not None, "hiz": bool(settings.hiz),
            "has_msproc": row == "input", "msproc": settings.msproc,
            "has_phase": not playback, "phase": channel.phase,
            "phase_pair": not playback and channel.width == 2,
            "phase_right": channel.phase_right,
            "has_loopback": output, "loopback": settings.loopback,
            "has_roomeq": output, "roomeq": settings.roomeq,
            "has_mute": playback, "mute": channel.mute,
            "has_gain": channel.gain is not None,
            "gain": _gain_view(channel),
            "gain_caption": _gain_caption(channel),
            "has_fx": not playback,
            "fx": knob_view(channel, "fx") if not playback else _no_knob(),
            "fx_caption": processing.name("fx", row),
            "has_play": channel.play is not None, "play": _play_view(channel),
            "has_output": output,
            "volumecal": knob_view(channel, "volumecal") if output else _no_knob(),
            "balance": _balance_view(channel) if output else _no_knob(),
            "roomdelay": knob_view(channel, "roomdelay") if output else _no_knob(),
            "reflevels": list(settings.reflevels),
            "reflevel": settings.reflevel,
            "reflevel_at": (settings.reflevels.index(settings.reflevel)
                            if settings.reflevel in settings.reflevels else -1),
            "has_crossfeed": output,
            "crossfeed": processing.CROSSFEEDS[settings.crossfeed],
            "crossfeed_at": settings.crossfeed,
            "naming": board.naming == (row, channel.index),
            "asking": asking,
            "question": "Switch 48V phantom power %s for %s?" % (
                "off" if channel.phantom else "on", channel.name) if asking else "",
            "answer": ("Switch off" if channel.phantom else "Switch on") if asking else "",
        })
        views.append(view)
    return views


def _no_knob() -> dict[str, object]:
    return {"path": "", "name": "", "text": "", "value": "", "position": 0.0}


def _gain_caption(channel: Channel) -> str:
    """The gain's caption in the settings: the strip's, which names a pair's
    second channel where it stands elsewhere, and whether AutoSet holds the
    gain. Both in one line would be wider than the knob's column."""
    right = second_gain(channel)
    words = "Gain" if right == (channel.gain or 0) else "R %d dB" % right
    return words + (" (AutoSet)" if channel.settings.autoset else "")


def _gain_view(channel: Channel) -> dict[str, object]:
    """The input gain in the settings panel: the strip's knob once more."""
    if channel.gain is None:
        return _no_knob()
    return {"path": "gain", "name": "%s settings gain" % channel.name,
            "text": str(channel.gain), "value": "%d dB" % channel.gain,
            "position": channel.gain / channel.gain_max if channel.gain_max else 0.0}


def _play_view(channel: Channel) -> dict[str, object]:
    """The track the recorder plays on the channel: a pair's knob reads
    the tracks of both sides."""
    if channel.play is None:
        return _no_knob()
    said = channel.play.text(channel.width)
    return {**knob_view(channel, "playchan"), "text": said, "value": said}


def _balance_view(channel: Channel) -> dict[str, object]:
    return {"path": "pan", "name": "%s settings balance" % channel.name,
            "text": format_pan(channel.pan), "value": format_pan(channel.pan),
            "position": (channel.pan + PAN_LIMIT) / (2.0 * PAN_LIMIT)}


def eq_views(board: Board, row: str) -> list[dict[str, object]]:
    """The equalizer panels of a row."""
    views = []
    for channel, view in _open(board, row, "eq"):
        eq, lowcut = channel.eq, channel.lowcut
        if eq is None or lowcut is None:
            continue
        curve, area, fills = eq_paths(eq, lowcut)
        view.update({
            "on": eq.on, "curve": curve, "area": area,
            "fill1": fills[0], "fill2": fills[1], "fill3": fills[2],
            "band1": _band_view(channel, eq, lowcut, 0),
            "band2": _band_view(channel, eq, lowcut, 1),
            "band3": _band_view(channel, eq, lowcut, 2),
            "cut_on": lowcut.on,
            "cut_x": curves.frequency_place(lowcut.freq),
            "cut_value": "%d Hz" % lowcut.freq,
            "cut_freq": knob_view(channel, "lowcut.freq"),
            "cut_slope": knob_view(channel, "lowcut.slope"),
        })
        views.append(view)
    return views


def _band_view(channel: Channel, eq: Eq, lowcut: LowCut, band: int) -> dict[str, object]:
    """One band: its knobs and its handle. The handle sits on the drawn
    curve at the band's frequency; while the equalizer is off the curve
    shows the bypass, and the handle sits on the band's own curve."""
    chosen = eq.bands[band]
    number = band + 1
    passing = chosen.kind in (curves.LOW_PASS, curves.HIGH_PASS)
    level = (processing.response(eq, lowcut, chosen.freq) if eq.on
             else _Curve(eq, None, band)(chosen.freq))
    reading = ["%d Hz" % chosen.freq]
    if not passing:
        reading.append("%s dB" % processing.text(channel, "eq.band%dgain" % number))
    reading.append("Q %.1f" % chosen.q)
    # A peak filter shows its width: the octaves between its half-gain
    # points, as a part of the plot's three decades.
    octaves = math.asinh(1.0 / (2.0 * chosen.q)) / math.log(2.0)
    return {
        "kind": chosen.kind,
        "steps": len(processing.BAND_KINDS[band]) > 1,
        "has_gain": not passing,
        "x": curves.frequency_place(chosen.freq),
        "y": max(0.0, min(1.0, 0.5 - level / (2.0 * handles.EQ_RANGE))),
        "whisker": octaves * math.log10(2.0) / 3.0 if chosen.kind == curves.PEAK else 0.0,
        "value": ", ".join(reading),
        "gain": knob_view(channel, "eq.band%dgain" % number),
        "freq": knob_view(channel, "eq.band%dfreq" % number),
        "q": knob_view(channel, "eq.band%dq" % number),
    }


def dynamics_views(board: Board, row: str) -> list[dict[str, object]]:
    """The dynamics panels of a row."""
    views = []
    for channel, view in _open(board, row, "dynamics"):
        if channel.dynamics is not None and channel.autolevel is not None:
            view.update(_dynamics_view(channel, channel.dynamics, channel.autolevel))
            views.append(view)
    return views


def _dynamics_view(channel: Channel, dynamics: Dynamics, auto: AutoLevel) -> dict[str, object]:
    """One dynamics panel.

    The transfer line is its corner points: it runs from the left edge
    over the expander's and the compressor's knee to the right edge. A
    threshold outside the plot puts its knee on the edge.
    """
    floor = handles.DYNAMICS_FLOOR

    def across(level: float) -> float:
        return 1.0 - level / floor

    def out(level: float) -> float:
        return 1.0 - across(curves.transfer(
            level, dynamics.compthres, dynamics.compratio, dynamics.expthres,
            dynamics.expratio, dynamics.gain))

    comp = max(floor, min(0.0, dynamics.compthres))
    exp = max(floor, min(0.0, dynamics.expthres))
    low, high = min(comp, exp), max(comp, exp)
    return {
        "on": dynamics.on,
        "start_y": out(floor), "end_y": out(0.0),
        "knee1_x": across(low), "knee1_y": out(low),
        "knee2_x": across(high), "knee2_y": out(high),
        "comp_x": across(comp), "comp_y": max(0.0, min(1.0, out(comp))),
        "comp_value": "%s, %s" % (processing.spoken(channel, "dynamics.compthres"),
                                  processing.text(channel, "dynamics.compratio")),
        "exp_x": across(exp), "exp_y": max(0.0, min(1.0, out(exp))),
        "exp_value": "%s, %s" % (processing.spoken(channel, "dynamics.expthres"),
                                 processing.text(channel, "dynamics.expratio")),
        "autolevel": auto.on,
        **{path.split(".")[1]: knob_view(channel, path) for path in (
            "dynamics.compthres", "dynamics.compratio", "dynamics.expthres",
            "dynamics.expratio", "dynamics.gain", "dynamics.attack", "dynamics.release",
            "autolevel.maxgain", "autolevel.headroom", "autolevel.risetime")},
    }

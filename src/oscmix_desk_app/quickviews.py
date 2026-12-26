"""What the two panels at the end of a row show: the effects beside the
playback row and the control room beside the outputs.

Each function returns plain values for one panel; the window draws them.
Nothing here knows the toolkit.
"""

import math

from . import effects, knobs, monitoring, values
from .board import Board
from .mixer import Channel

#: The marks around a volume knob of the control room, in a box of 100:
#: where they begin and end, counted from the middle, and how much longer
#: the mark of 0 dB is at either end.
SCALE_INNER = 41.0
SCALE_OUTER = 46.0
SCALE_UNITY = 2.0
#: A knob's way: from seven o'clock over the top to five o'clock.
_START_DEGREES = 135.0
_SWEEP_DEGREES = 270.0


def _knob(board: Board, path: str) -> dict[str, object]:
    """One knob of an effect: where it stands and how it reads."""
    spec = effects.PARAMETERS[path]
    return {
        "path": path,
        "name": effects.name(path),
        "caption": effects.caption(path),
        "unit": spec.unit,
        "text": knobs.text(board.mixer, spec),
        "value": knobs.spoken(board.mixer, spec),
        "position": knobs.position(board.mixer, spec),
    }


def _at(choices: tuple[str, ...], chosen: str) -> int:
    return choices.index(chosen) if chosen in choices else -1


def effects_view(board: Board) -> dict[str, object]:
    """The effects panel: each effect's switch, its type and its knobs.
    The reverb shows the five values its type uses first, then its volume."""
    reverb, echo = board.mixer.reverb, board.mixer.echo
    view: dict[str, object] = {
        "reverb_on": reverb.on,
        "reverb_type": reverb.kind,
        "reverb_at": _at(effects.REVERB_TYPES, reverb.kind),
        "reverb_volume": _knob(board, "reverb.volume"),
        "echo_on": echo.on,
        "echo_type": echo.kind,
        "echo_at": _at(effects.ECHO_TYPES, echo.kind),
        "echo_delay": _knob(board, "echo.delay"),
        "echo_feedback": _knob(board, "echo.feedback"),
        "echo_volume": _knob(board, "echo.volume"),
    }
    for number, path in enumerate(effects.quick(reverb.kind), start=1):
        view["reverb%d" % number] = _knob(board, path)
    return view


def _volume(channel: Channel | None, name: str) -> dict[str, object]:
    """A volume knob of the control room: the fader of its output once more."""
    if channel is None:
        return {"index": 0, "name": name, "text": "\u2014", "value": "no output",
                "position": 0.0}
    level = values.format_level(channel.level)
    return {"index": channel.index, "name": name, "text": level, "value": level + " dB",
            "position": values.fader_position(channel.level)}


def _named(channel: Channel) -> str:
    """An output as a list of the control room names it: Monitors (1/2)."""
    return "%s (%s)" % (channel.name, channel.numbers)


def _short(level: float) -> str:
    """A level on a key: whole where it is whole, -20 and -17.5."""
    return values.format_level(level, 0 if float(level).is_integer() else 1)


def room_view(board: Board) -> dict[str, object]:
    """The control room panel: the two volumes with their outputs, and
    the keys. Recall is lit while the main out stands at its volume. Each
    of the four the app does itself is lit while it is at work, and says
    what it lacks where it cannot be."""
    mixer = board.mixer
    room = mixer.room
    main, phones = mixer.main_out(), mixer.phones_out()
    view: dict[str, object] = {
        "has_main": main is not None,
        "main": _volume(main, "Control room main volume"),
        "main_name": _named(main) if main is not None else "None",
        "main_short": main.name if main is not None else "None",
        "main_at": main.index if main is not None else len(mixer.row("output")),
        "has_phones": phones is not None,
        "phones": _volume(phones, "Control room phones volume"),
        "phones_name": _named(phones) if phones is not None else "",
        "dim": room.dim,
        "dim_text": "Dim %s" % _short(room.dimreduction),
        "recalled": main is not None and main.level == room.recallvolume,
        "recall_text": "Recall %s" % _short(room.recallvolume),
        "mono": room.mono,
        "muteenable": room.muteenable,
    }
    for key in monitoring.KEYS:
        view[key] = monitoring.on(mixer, key)
        view[key + "_needs"] = monitoring.needs(mixer, key)
    return view


def main_choices(board: Board) -> list[str]:
    """The outputs a main out can be, and none of them as the last."""
    return [_named(channel) for channel in board.mixer.row("output")] + ["None"]


def role(board: Board, channel: Channel) -> str:
    """What the control room uses an output for, as its strip is marked:
    the main out, the second pair of speakers, the phones."""
    if channel is board.mixer.main_out():
        return "MAIN"
    if channel is monitoring.second_pair(board.mixer):
        return "SPK B"
    if channel is board.mixer.phones_out():
        return "PH"
    return ""


def role_silent(board: Board, channel: Channel) -> bool:
    """Whether an output is the one of the two speaker pairs that plays
    nothing now."""
    return channel is monitoring.silenced(board.mixer)


def volume_scale() -> dict[str, str]:
    """The marks around a volume knob: one at each mark of a fader's
    scale, at the place the fader's law gives it, so knob and fader agree.
    The mark of 0 dB is drawn apart, to stand out."""
    marks = []
    unity = ""
    for level in values.FADER_MARKS:
        angle = math.radians(_START_DEGREES + values.fader_position(level) * _SWEEP_DEGREES)
        reach = SCALE_UNITY if level == 0.0 else 0.0
        stroke = "M %.2f %.2f L %.2f %.2f" % (
            50.0 + (SCALE_INNER - reach) * math.cos(angle),
            50.0 + (SCALE_INNER - reach) * math.sin(angle),
            50.0 + (SCALE_OUTER + reach) * math.cos(angle),
            50.0 + (SCALE_OUTER + reach) * math.sin(angle))
        if level == 0.0:
            unity = stroke
        else:
            marks.append(stroke)
    return {"marks": " ".join(marks), "unity": unity}

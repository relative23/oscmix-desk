"""What the windows over the mixer show: which of them are open, the
effects with every value, the device's settings of the control room,
the preferences, the files on the recorder's medium, and the question what
the playback channels shall do.

Each function returns plain values for one window; the window draws
them. Nothing here knows the toolkit.
"""

from collections.abc import Mapping

from . import controlroom, device, effects, knobs, recorderfiles, transport, values
from .board import Board
from .boardparts import HOLD_CHOICES, WINDOWS
from .mixer import Channel
from .values import SILENT

#: The reverb's values a type may leave unused, by the name of the flag
#: the window reads.
_OPTIONAL = ("roomscale", "attack", "hold", "release", "time", "highdamp")


def order(board: Board) -> dict[str, int]:
    """Where each window stands: 0 while it is closed, else its place
    from the back, so the highest number is in front."""
    return {name: board.windows.index(name) + 1 if name in board.windows else 0
            for name in WINDOWS}


def _knob(holder: object, spec: knobs.Parameter, path: str, name: str,
          caption: str) -> dict[str, object]:
    return {
        "path": path, "name": name, "caption": caption, "unit": spec.unit,
        "text": knobs.text(holder, spec), "value": knobs.spoken(holder, spec),
        "position": knobs.position(holder, spec),
    }


def effects_window(board: Board) -> dict[str, object]:
    """The effects window: every value of the reverb and of the echo. A
    value the reverb's type does not use is told, so its knob can wait."""
    mixer = board.mixer
    reverb, echo = mixer.reverb, mixer.echo
    view: dict[str, object] = {
        "reverb_on": reverb.on,
        "reverb_type": reverb.kind,
        "reverb_at": _at(effects.REVERB_TYPES, reverb.kind),
        "echo_on": echo.on,
        "echo_type": echo.kind,
        "echo_at": _at(effects.ECHO_TYPES, echo.kind),
        "echo_highcut": echo.highcut,
        "echo_highcut_at": _at(effects.ECHO_HIGHCUTS, echo.highcut),
    }
    for path, spec in effects.PARAMETERS.items():
        view[path.replace(".", "_")] = _knob(mixer, spec, path, effects.name(path),
                                             effects.caption(path))
    for field in _OPTIONAL:
        view["uses_" + field] = effects.uses(reverb.kind, field)
    return view


def _at(choices: tuple[str, ...], chosen: str) -> int:
    return choices.index(chosen) if chosen in choices else -1


def fx_levels(board: Board, row: str) -> list[dict[str, object]]:
    """The channels of a row whose FX send or return is on, each with its
    level: the inputs that feed the effects, the outputs that take them
    back."""
    return [{"name": channel.name, "text": values.format_level(channel.settings.fx),
             "position": (channel.settings.fx + 65.0) / 65.0}
            for channel in board.mixer.row(row) if channel.settings.fx != SILENT]


def device_window(board: Board) -> dict[str, object]:
    """The device window: the control room's settings that describe the
    room, and what the four the app does itself are given. Its switches
    are the keys of the control room panel once more."""
    mixer = board.mixer
    room = mixer.room
    main = mixer.main_out()
    outputs, inputs = mixer.row("output"), mixer.row("input")
    second = _at_place(outputs, room.speakerbout)
    external, mic = _at_place(inputs, room.extsource), _at_place(inputs, room.talksource)
    view: dict[str, object] = {
        "has_main": main is not None,
        "main_name": _named(main),
        "main_at": main.index if main is not None else len(outputs),
        "dim": room.dim,
        "mono": room.mono,
        "muteenable": room.muteenable,
        "speakerb_name": _named(second),
        "speakerb_at": second.index if second is not None else len(outputs),
        "ext_name": external.name if external is not None else "None",
        "ext_at": external.index if external is not None else len(inputs),
        "talk_name": mic.name if mic is not None else "None",
        "talk_at": mic.index if mic is not None else len(inputs),
        "question": board.option_question(),
    }
    for path, spec in controlroom.PARAMETERS.items():
        view[path] = _knob(mixer, spec, path, controlroom.NAMES[path],
                           controlroom.NAMES[path])
    return view


def _fact(fact: device.Fact, known: Mapping[str, device.Args]) -> dict[str, object]:
    """A line: what it is called, the word before it, how its value reads
    and, where a hand can set it, the control for it."""
    reads = device.text(fact, known)
    settable = fact.path in device.SETTABLE and reads != device.UNKNOWN
    words = list(device.words(fact.path)) if settable else []
    return {"path": fact.path, "name": fact.name or fact.label, "label": fact.label,
            "text": reads, "at": words.index(reads) if settable else -1,
            "kind": "word" if not settable else "switch" if fact.reads == "switch" else "choice",
            "choices": words}


def device_facts(board: Board) -> dict[str, list[dict[str, object]]]:
    """What the interface says of itself, card by card, a line each."""
    return {card: [_fact(fact, board.device) for fact in facts]
            for card, facts in device.CARDS.items()}


def preferences_window(board: Board) -> dict[str, object]:
    """The preferences: how long a meter holds its peak, whether it shows
    the RMS level, which output carries the phones, and whether the app
    checks for updates."""
    outputs = board.mixer.row("output")
    phones = board.mixer.room.phones
    channel = outputs[phones] if phones is not None and 0 <= phones < len(outputs) else None
    on, held = board.updates_switch()
    return {
        "hold_at": HOLD_CHOICES.index(board.hold_seconds),
        "show_rms": board.show_rms,
        "phones_name": _named(channel),
        "phones_at": channel.index if channel is not None else len(outputs),
        "updates_on": on,
        "updates_held": held,
    }


def playback_window(board: Board) -> dict[str, object]:
    """The question about the playback channels: why it is asked, whether an
    answer can be taken now, and what Undo can do about it."""
    known = board.example or board.playback_known
    return {
        "why": "Sets every send of the playback channels at once. The inputs and the volumes "
               "of the outputs stay as they are." if known else
               "The interface does not say what its playback channels send, and nobody has "
               "noted it since the computer was started. The faders show them as off, and "
               "nothing is written before you choose.",
        "undo": "Undo brings the sends back as the faders show them now." if known else
                "What plays now is not known, so Undo cannot bring it back.",
        "ready": board.example or board.presence == "ready",
    }


def files_window(board: Board) -> dict[str, object]:
    """The window of the recorder's files, around its lines: how long
    the list is and where its shown part lies, the order of play, and
    why no file can be chosen now."""
    return recorderfiles.view(board.recorder, board.files_first,
                              transport.choosing(board.recorder, board.recorder_line()))


def file_lines(board: Board) -> list[dict[str, object]]:
    """The lines of that window: the shown part of the list."""
    return recorderfiles.lines(board.recorder, board.files_first)


def input_choices(board: Board) -> list[str]:
    """The inputs the external input or talkback can be, and none of them
    as the last."""
    return [channel.name for channel in board.mixer.row("input")] + ["None"]


def _at_place(row: list[Channel], place: int | None) -> Channel | None:
    return row[place] if place is not None and 0 <= place < len(row) else None


def hold_choices() -> list[str]:
    """The times a meter may hold its peak, as their keys read."""
    return ["%d s" % seconds for seconds in HOLD_CHOICES]


def _named(channel: Channel | None) -> str:
    """An output as a list names it: Monitors (1/2), or None."""
    if channel is None:
        return "None"
    return "%s (%s)" % (channel.name, channel.numbers)

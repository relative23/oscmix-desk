"""What a client of the OSC remote control may ask for, and what it becomes on the way.

The addresses are upstream oscmix's, so a layout made for it works here. A client is a
program on a network, though, and the backend takes any number it is sent: an output set to
127 by a fader on the MIDI scale would be sent on as 127 dB. So every value is held against
the interface's own table (``devices``) before it goes out:

- An address the table does not have, a channel the interface does not have, and a value
  outside its register's range are refused. A level below its scale is silence, as in oscmix.
- The number's type is made the register's: control surfaces send a key as 1.0 or True and
  a whole number as a float, and the backend refuses those without a word.
- The clock and the hardware options are not a client's to set, phantom power needs
  ``phantom = true``, and a recording is never deleted: the desktop app asks before each of
  them, and a client cannot be asked.

Nothing here talks to anything.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

from .constants import LEVEL_MAX, LEVEL_MIN
from .names import name_value
from .numeric import finite, integer, number_value
from .osc import Args, Message, decode_osc, iter_osc_messages
from .registers import (
    ENUM,
    GLOBAL,
    NUMBER,
    TEXT,
    VERIFIABLE,
    Device,
    Register,
    register_at,
)

#: Asks for a read of the whole interface; the backend runs it, not a register.
REFRESH = "/refresh"
#: The recorder's keys: no value, and nothing to be made up for later.
TRANSPORT = ("/durec/play", "/durec/stop", "/durec/record")
#: What oscmix takes beyond the desk's table.
RECORDER = (
    Register("/durec/file", "i", VERIFIABLE, GLOBAL, NUMBER, lo=0.0, hi=32767.0),
)
#: Families only the desk file sets.
DESK_ALONE = ("clock", "hardware")
#: The table names no bounds for it, as oscmix does not; the echo's, its twin on the device.
REVERB_VOLUME = "/reverb/volume"


#: A send nobody has noted: the backend begins with silence, and that has no side.
SILENT = "fi", (LEVEL_MIN, 0), ""


class Refused(ValueError):
    """Why a command is not passed on, in words for the log."""


#: What a client asked for one path: tags, values, and who asked or when it was written.
Asked = tuple[str, Args, str]


class Commands(NamedTuple):
    """One datagram, read: what to write, in order, and what was refused and why."""

    accepted: tuple[Message, ...]
    refused: tuple[tuple[str, str], ...]


def surface(device: Device) -> Device:
    """The interface as a client may work it: its table with the recorder's rows."""
    return replace(device, registers=device.registers + RECORDER)


def read_commands(datagram: bytes, device: Device, *, phantom: bool) -> Commands:
    """Read one datagram for ``surface(device)``; ValueError where it is not OSC.

    A datagram that is no OSC to its end is refused whole. In one that is, a refused message
    does not take the others of its bundle with it: they are values of their own.
    """
    messages = [decode_osc(raw, flags=True) for raw in iter_osc_messages(datagram)]
    accepted: list[Message] = []
    refused: list[tuple[str, str]] = []
    for path, _tags, args in messages:
        try:
            command = _command(path, args, device, phantom=phantom)
        except ValueError as exc:
            refused.append((path, str(exc)))
        else:
            if command is not None:
                accepted.append(command)
    return Commands(tuple(accepted), tuple(refused))


def joined(path: str, earlier: Asked | None, later: Asked) -> Asked:
    """The later of two writes of one register, with what it leaves as it stands.

    A client may send the level of a send alone. The backend keeps the pan then, and forgets
    it where the send was silent.
    """
    tags, args, about = later
    if tags != "f" or not path.startswith("/mix/") or earlier is None:
        return later
    level, *pan = earlier[1]
    if isinstance(level, (int, float)) and level <= LEVEL_MIN:
        pan = [0]
    return ("fi", (*args, *pan), about) if pan else later


def _command(path: str, args: Args, device: Device, *, phantom: bool) -> Message | None:
    """The message the backend takes, or None for a key that was let go."""
    if path == REFRESH or path in TRANSPORT:
        # A surface's key says 1 when pressed and 0 when let go; oscmix sends no value.
        return (path, "", ()) if not args or _switch(args) else None
    if path.split("/")[1:2] and path.split("/")[1] in DESK_ALONE:
        raise Refused("the clock and the hardware options are set in the desk's file")
    if path == "/durec/delete":
        raise Refused("a recording is deleted in the desktop app, which asks first")
    register = register_at(device, path)
    if register is None or not _named_once(register, path, device):
        raise Refused("%s has no such address" % device.name)
    if path.endswith("/48v") and not phantom:
        raise Refused("phantom power is off limits; [remote] phantom = true allows it")
    if register.mix_level:
        return _mix(path, args)
    return path, register.tags[0], (_value(path, args, register),)


def _named_once(register: Register, path: str, device: Device) -> bool:
    """Whether every channel is one the interface has, written as oscmix writes it.

    ``register_at`` judges the first number of a path alone. And ``007`` would be a second
    name for channel 7: endless names of one value, each waiting for its turn.
    """
    second = {"{in_}": "input", "{pb}": "playback"}
    for want, got in zip(register.template.split("/"), path.split("/"), strict=True):
        if not want.startswith("{"):
            continue
        if got != str(int(got)) or (want in second and not device.has(second[want], int(got))):
            return False
    return True


def _one(args: Args) -> int | float | str:
    if len(args) != 1:
        raise Refused("expected one value, got %d" % len(args))
    return args[0]


def _number(value: int | float | str) -> int | float:
    if isinstance(value, str):
        raise Refused("expected a number, got %r" % value)
    return value


def _switch(args: Args) -> int:
    value = integer(_number(_one(args)))
    if value not in (0, 1):
        raise Refused("expected 0 or 1, got %d" % value)
    return value


def _level(value: float, check: Callable[[float], float]) -> float:
    """A level in dB, where all below the scale is silence: a report of oscmix says -inf."""
    return LEVEL_MIN if value < LEVEL_MIN else check(finite(value))


def _mix(path: str, args: Args) -> Message:
    """One cell of the matrix: its level, and its pan where the client sends one."""
    if len(args) not in (1, 2):
        raise Refused("expected a level and a pan, got %d values" % len(args))

    def within(level: float) -> float:
        if level > LEVEL_MAX:
            raise Refused("%.9g out of range %s..%s dB" % (level, LEVEL_MIN, LEVEL_MAX))
        return level

    level = _level(_number(args[0]), within)
    if len(args) == 1:
        return path, "f", (level,)
    pan = round(finite(_number(args[1])))
    if not -100 <= pan <= 100:
        raise Refused("pan %d out of range -100..100" % pan)
    return path, "fi", (level, pan)


def _value(path: str, args: Args, register: Register) -> int | float | str:
    """The one value of a register, as its row of the table holds it."""
    value = _one(args)
    if register.domain == TEXT:
        return name_value(value)
    if register.domain == ENUM:
        return _choice(value, register)
    if register.domain != NUMBER:
        # A switch, or a link: the table gives a link no domain, since a desk's routes set it.
        return _switch(args)
    value = _number(value)
    if register.tags.startswith("i"):
        return int(number_value(round(finite(value)), register))
    # ``reported``: the value came as a Float32, whose 9.9 is not quite the table's.
    if path == REVERB_VOLUME:
        register = replace(register, lo=LEVEL_MIN, hi=LEVEL_MAX)
    if register.lo == LEVEL_MIN:
        return _level(value, lambda level: number_value(level, register, reported=True))
    return number_value(value, register, reported=True)


def _choice(value: int | float | str, register: Register) -> int:
    """A setting with names: by name as the interface reports it, or by its number."""
    numbers = register.values or tuple(range(len(register.choices)))
    if isinstance(value, str):
        names = [name.lower() for name in register.choices]
        if value.lower() not in names:
            raise Refused("expected one of %s" % ", ".join(register.choices))
        return numbers[names.index(value.lower())]
    number = integer(value)
    if number not in numbers:
        raise Refused("expected one of %s" % ", ".join(str(one) for one in numbers))
    return number

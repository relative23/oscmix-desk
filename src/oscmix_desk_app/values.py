"""Numbers as the app shows them, and the laws between a level and a place.

A fader, a meter and a scale all answer the same question: where on its
way does this control stand for this level? The answers live here once,
so the cap of a fader, the mark beside it and the number in its field can
never disagree. Nothing here knows the toolkit.
"""

import math
import re

MINUS = "\u2212"
SILENT = float("-inf")

#: A fader ends at +6 dB; below -65 dB it is silent and shows the sign.
FADER_TOP = 6.0
FADER_FLOOR = -65.0
FADER_STEP = 0.5

#: A meter is linear in dB from full scale down to this level.
METER_FLOOR = -60.0

#: The marks beside a fader, top to bottom. The scale spans the whole way
#: of the cap's centre: its first mark is the top end, its last the bottom.
FADER_MARKS = (6.0, 3.0, 0.0, -3.0, -6.0, -9.0, -12.0, -18.0, -24.0, -36.0,
               -48.0, SILENT)
#: The marks that carry a number, and those of them a short fader leaves
#: unnumbered for want of room.
FADER_NUMBERED = (6.0, 0.0, -6.0, -12.0, -24.0, -48.0, SILENT)
FADER_MINOR = (-6.0, -24.0)
#: The other numbers in the order a fader keeps them as it gets shorter:
#: unity, the two ends, then the rest. A number stands only where it is
#: this many px from every number before it in the order. The minor ones
#: wait for a fader whose way is this long.
FADER_NUMBER_ORDER = (0.0, SILENT, 6.0, -12.0, -48.0)
FADER_NUMBER_GAP = 11.0
FADER_ROOMY = 170.0


def fader_position(level: float) -> float:
    """The place of a fader's cap for a level: 0 at the bottom, 1 at the top.

    The cube root gives the upper third of the way to the levels a mix is
    made at: 0 dB stands at 0.79, -12 dB in the middle.
    """
    if level < -90.0:
        return 0.0
    return min(1.0, math.cbrt(math.pow(10.0, level / 20.0) / 2.0))


def fader_level(position: float) -> float:
    """The level a fader sets at a place of its cap, in its own steps."""
    if position <= 0.003:
        return SILENT
    level = 20.0 * math.log10(2.0 * position ** 3)
    level = round(level / FADER_STEP) * FADER_STEP
    if level < FADER_FLOOR:
        return SILENT
    return min(FADER_TOP, level)


def step_fader(level: float, steps: int) -> float:
    """A fader's level some steps of 0.5 dB further up or down."""
    start = FADER_FLOOR - FADER_STEP if level == SILENT else level
    moved = round((start + steps * FADER_STEP) / FADER_STEP) * FADER_STEP
    if moved < FADER_FLOOR:
        return SILENT
    return min(FADER_TOP, moved)


def meter_position(level: float) -> float:
    """How far a meter is filled for a level, from 0 to 1."""
    if level == SILENT:
        return 0.0
    return max(0.0, min(1.0, (level - METER_FLOOR) / -METER_FLOOR))


def format_level(level: float, digits: int = 1) -> str:
    """A level in dB with a true minus sign; silence is the infinity sign."""
    if level < -120.0:
        return MINUS + "\u221e"
    sign = "+" if level > 0 else MINUS if level < 0 else ""
    return "%s%.*f" % (sign, digits, abs(level))


def typed_number(text: str) -> float | None:
    """The number in a typed value, read as the app writes its own:
    "-12,5", "+3 dB", "2.8k", "3:1", and "-inf" or the infinity sign for
    silence. None where the text begins with no number."""
    plain = text.lower().replace(MINUS, "-").replace(",", ".")
    if re.match(r"-?\s*(inf|\u221e)", plain):
        return SILENT
    found = re.match(r"([+-]?)\s*(\d*\.?\d+)\s*(k?)", plain)
    if found is None:
        return None
    number = float(found.group(1) + found.group(2))
    return number * 1000.0 if found.group(3) else number


def typed_level(text: str) -> float | None:
    """A level typed for a fader: to the tenth of a decibel its field
    shows, finer than the steps of the wheel, inside the fader's range
    and silent below it."""
    level = typed_number(text)
    if level is None:
        return None
    level = round(level, 1)
    return SILENT if level < FADER_FLOOR else min(FADER_TOP, level)


def typed_pan(text: str) -> float | None:
    """A typed pan: "C", "L30", "R 12", or a number from -100 to 100."""
    plain = text.strip().upper()
    if plain in ("C", "<C>"):
        return 0.0
    found = re.match(r"([LR])\s*(\d+)", plain)
    if found is not None:
        return (-1.0 if found.group(1) == "L" else 1.0) * float(found.group(2))
    number = typed_number(plain)
    return None if number == SILENT else number


def format_pan(pan: float) -> str:
    """A pan position from -100 (left) to 100 (right); the centre is C."""
    whole = round(pan)
    if whole == 0:
        return "C"
    return "%s%d" % ("L" if whole < 0 else "R", abs(whole))

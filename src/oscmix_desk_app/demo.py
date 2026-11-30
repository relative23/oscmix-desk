"""A desk of example data, so the window runs with no interface connected.

The channels are those of a Fireface UCX II at single speed: twelve input
strips (four single channels, eight pairs), ten playback pairs and ten
output pairs. Every value is invented; the signal on the meters is a slow
sine per channel, the same on every run, so a test can say what a meter
shows at a given moment.
"""

import math

from .mixer import Channel, Mixer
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


def demo_mixer() -> Mixer:
    """The example desk."""
    channels = [Channel("input", index, name, kind, level=level, gain=gain, gain_max=gain_max)
                for index, (name, kind, gain, gain_max, level) in enumerate(_INPUTS)]
    channels += [Channel("playback", index, name, "Playback", level=level)
                 for index, (name, level) in enumerate(_PLAYBACK)]
    channels += [Channel("output", index, name, kind, level=level)
                 for index, (name, kind, level) in enumerate(_OUTPUTS)]
    return Mixer(channels)


def demo_levels(row: str, index: int, seconds: float) -> tuple[float, float]:
    """The peak and the RMS level of a channel at a moment, in dBFS."""
    loudest = _SIGNALS.get((row, index))
    if loudest is None:
        return SILENT, SILENT
    phase = index * 1.7 + (0.0 if row == "input" else 2.1)
    swing = 0.5 + 0.5 * math.sin(seconds * 2.4 + phase)
    peak = loudest - 14.0 * (1.0 - swing)
    return peak, peak - 6.0

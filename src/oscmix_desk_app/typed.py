"""Values a hand types: a level into the field at a strip's foot, a number
into a knob that has the keyboard.

A typed text is read as the control writes its own value ("-12,5",
"2.8k", "L30", "-inf"), laid on the control's range and steps, and is one
step of the history. A text that names no value changes nothing, and the
board says so. This is a part of the board, as those of ``boardparts``
are. Nothing here knows the toolkit.
"""

from . import controlroom, effects, knobs, matrix, values
from .boardparts import Part, fader_word
from .mixer import typed_value

#: What the board says of a text that names no value: the control, the text.
NOT_A_VALUE = '%s: "%s" is not a value'


class TypedRequests(Part):
    """The typed values of faders and knobs."""

    def _label(self, row: str, index: int, what: str) -> str:
        raise NotImplementedError

    def chosen_cell(self) -> matrix.Cell | None:
        raise NotImplementedError

    def _refuse(self, control: str, text: str) -> None:
        self.say(NOT_A_VALUE % (control, text.strip()))

    def type_fader(self, row: str, index: int, text: str) -> None:
        """A level typed for a fader. The faders of its groups move by as
        much, as they do under a hand."""
        channel = self.mixer.channel(row, index)
        label = "%s %s" % (channel.name, fader_word(row))
        level = values.typed_level(text)
        if level is None:
            self._refuse(label, text)
        else:
            self._step(label, None, lambda: self._set_fader(channel, level))

    def type_knob(self, row: str, index: int, knob: str, text: str) -> None:
        """A value typed for a knob of a strip or of a channel's panel."""
        label = self._label(row, index, knob)
        value = typed_value(knob, text)
        if value is None:
            self._refuse(label, text)
        else:
            self._step(label, None, lambda: self.mixer.put(row, index, knob, value))

    def type_effect(self, knob: str, text: str) -> None:
        self._type(effects.name(knob), effects.PARAMETERS[knob], text)

    def type_room(self, knob: str, text: str) -> None:
        self._type(controlroom.NAMES[knob], controlroom.PARAMETERS[knob], text)

    def _type(self, label: str, spec: knobs.Parameter, text: str) -> None:
        """A value typed for a knob whose value the mixer itself holds."""
        value = knobs.typed(spec, text)
        if value is None:
            self._refuse(label, text)
        else:
            self._step(label, None, lambda: knobs.write(self.mixer, spec, value))

    def type_cell_knob(self, knob: str, text: str) -> None:
        """A value typed for a knob of the matrix' chosen cell."""
        cell = self.chosen_cell()
        if cell is None:
            return
        label = matrix.name(self.mixer, cell) + (" pan" if knob == "pan" else "")
        value = matrix.typed(knob, text)
        if value is None:
            self._refuse(label, text)
        else:
            self._step(label, None, lambda: matrix.put(self.mixer, cell, knob, value))

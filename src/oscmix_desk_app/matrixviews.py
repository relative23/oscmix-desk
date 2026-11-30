"""What the matrix shows: its columns, its lines, its cells, and the bar
of the chosen cell.

Each function returns plain values for one part; the window draws them.
The cells come as one list, line after line, so the window can lay them
out by their number. Nothing here knows the toolkit.
"""

from . import controlroom, matrix, values
from .board import Board
from .mixer import PAN_LIMIT
from .values import SILENT


def heads(board: Board) -> list[dict[str, object]]:
    """The columns: the outputs, with the one the mix is made for marked."""
    return [{"name": channel.name, "pair": controlroom.pair(channel.index),
             "target": channel.index == board.mixer.submix}
            for channel in board.mixer.row("output")]


def lines(board: Board) -> list[dict[str, object]]:
    """The lines: the inputs with their kind, then the playback channels
    with the pair they play."""
    return [{"name": channel.name,
             "detail": channel.kind if channel.row == "input" else controlroom.pair(channel.index)}
            for channel in matrix.sources(board.mixer)]


def cells(board: Board) -> list[dict[str, object]]:
    """Every cell, line after line. A send that is off shows nothing."""
    mixer = board.mixer
    outputs = mixer.row("output")
    views: list[dict[str, object]] = []
    for source in matrix.sources(mixer):
        for output in outputs:
            level, _ = mixer.send(source.row, source.index, output.index)
            on = level != SILENT
            shown = values.format_level(level) if on else ""
            views.append({
                "on": on,
                "text": shown,
                "position": values.fader_position(level) if on else 0.0,
                "name": "%s to %s" % (source.name, output.name),
                "value": shown + " dB" if on else "off",
            })
    return views


def bar(board: Board) -> dict[str, object]:
    """The bar above the matrix: the chosen cell with its two knobs."""
    cell = board.chosen_cell()
    if cell is None:
        nothing = {"name": "", "text": "", "value": "", "position": 0.0}
        return {"has_cell": False, "title": "", "line": 0, "column": 0,
                "level": nothing, "pan": dict(nothing)}
    mixer = board.mixer
    row, index, output = cell
    level, pan = mixer.send(row, index, output)
    shown = values.format_level(level)
    side = values.format_pan(pan)
    return {
        "has_cell": True,
        "title": "%s \u2192 %s" % (mixer.channel(row, index).name,
                                   mixer.channel("output", output).name),
        "line": matrix.line_of(mixer, cell),
        "column": output,
        "level": {"name": "Cell level", "text": shown,
                  "value": "off" if level == SILENT else shown + " dB",
                  "position": values.fader_position(level)},
        "pan": {"name": "Cell pan", "text": side, "value": side,
                "position": (pan + PAN_LIMIT) / (2.0 * PAN_LIMIT)},
    }

"""What the window shows around the strips: the toolbar and the side
column, and the strips themselves as the board presents them.

Each function returns plain values for one part of the window. The
window draws them; nothing here knows the toolkit.
"""

from . import channelviews, quickviews, recorder, transport
from .board import (
    GROUP_KINDS,
    GROUPS_PER_KIND,
    LAYOUT_NAMES,
    SNAPSHOT_NAMES,
    Board,
)
from .colours import CHOICES
from .mixer import strip_view


def strip_views(board: Board, row: str) -> list[dict[str, object]]:
    """The strips of a row: a hidden one keeps its entry and loses its place."""
    views = []
    slot = 0
    sides = channelviews.side_views(board, row)
    for channel, side in zip(board.mixer.row(row), sides, strict=True):
        member = (row, channel.index)
        hidden = member in board.hidden
        view = strip_view(
            channel,
            selected=board.mixer.selected == member,
            badges=board.groups.badges(member),
            target=row == "output" and channel.index == board.mixer.submix,
            slot=None if hidden else slot)
        view.update(side)
        view["role"] = quickviews.role(board, channel)
        view["role_silent"] = quickviews.role_silent(board, channel)
        # The record view gives every input and output its REC key.
        view["record"] = channel.record
        view["record_shown"] = board.record_view and row != "playback"
        view["colour"] = CHOICES.index(board.colour(channel))
        views.append(view)
        slot += 0 if hidden else 1
    return views


def toolbar_view(board: Board) -> dict[str, object]:
    """The toolbar: undo and redo with what they would do, the output the
    mix is made for, and how many channels are soloed."""
    history = board.history
    outputs = board.mixer.row("output")
    return {
        "can_undo": bool(history.undo_label),
        "undo_text": "Undo %s" % history.undo_label if history.undo_label else "Nothing to undo",
        "can_redo": bool(history.redo_label),
        "redo_text": "Redo %s" % history.redo_label if history.redo_label else "Nothing to redo",
        "mix_for": outputs[board.mixer.submix].name if outputs else "",
        "solo_count": board.solo_count(),
    }


def window_state(board: Board) -> dict[str, object]:
    """What the window itself keeps of the board, by the name of its property."""
    return {
        "submix": board.mixer.submix,
        "storing": board.storing,
        "group_editing": board.groups.editing is not None,
        "hidden_count": len(board.hidden),
        "show_rms": board.show_rms,
        "two_rows": board.two_rows,
        "record_view": board.record_view,
    }


def status_view(board: Board) -> dict[str, object]:
    """The status bar: the interface, what the app said last (with a
    number that tells the same words said again from words that stay),
    a newer release that is out, and what kind of values the window shows.
    Until the app has said something it says that it is ready, where it is:
    before an interface that has been read, and on the example desk."""
    resting = "Ready" if board.example or board.presence == "ready" else ""
    return {"interface": board.interface, "presence": board.presence,
            "startable": board.startable, "message": board.message or resting,
            "said": board.said, "update": board.update_notice(),
            "notice": "Example data" if board.example else "Not read yet" if board.unread else ""}


def output_names(board: Board) -> list[str]:
    """The outputs a mix can be made for, in their order."""
    return [channel.name for channel in board.mixer.row("output")]


def snapshot_views(board: Board) -> list[dict[str, object]]:
    return [{"name": name, "filled": board.snapshots[slot] is not None,
             "selected": board.snapshot_selected == slot}
            for slot, name in enumerate(SNAPSHOT_NAMES)]


def layout_views(board: Board) -> list[dict[str, object]]:
    return [{"name": name, "filled": True, "selected": board.layout_selected == slot}
            for slot, name in enumerate(LAYOUT_NAMES)]


def group_views(board: Board) -> list[dict[str, object]]:
    """The twelve group keys, row by row: M1 S1 F1, M2 S2 F2 and so on."""
    views = []
    for number in range(GROUPS_PER_KIND):
        for kind in GROUP_KINDS:
            count = len(board.groups.members[kind][number])
            views.append({
                "kind": kind,
                "number": number,
                "label": "%s%d" % (kind[0].upper(), number + 1),
                "name": "%s group %d, %d channel%s" % (
                    kind.capitalize(), number + 1, count, "" if count == 1 else "s"),
                "on": board.groups.on[kind][number],
                "empty": count == 0,
                "editing": board.groups.editing == (kind, number),
            })
    return views


def recorder_view(board: Board) -> dict[str, str | float | bool]:
    """The side column's recorder: what the interface says of it."""
    return recorder.view(board.recorder)


def transport_view(board: Board) -> dict[str, str | bool]:
    """The recorder's keys: which of them can do something now, and the
    question that waits for its answer."""
    return transport.view(board.recorder, board.recorder_line(), board.recorder_asked(),
                          board.marked())


def side_values(board: Board) -> dict[str, object]:
    """The panels at the rows' ends and the lists they choose from, by property."""
    return {"output_names": output_names(board),
            "main_choices": quickviews.main_choices(board),
            "effects": quickviews.effects_view(board),
            "room": quickviews.room_view(board)}


def foot_values(board: Board) -> dict[str, object]:
    """The status bar, and the recorder's section with its keys, by property."""
    return {"status": status_view(board), "recorder": recorder_view(board),
            "transport": transport_view(board)}

"""The desk's files as text: the board's part for the window "Desk files".

The window lists routing.conf, every profile beside it and, last, the
interface as a config. A file shows its text, which a hand edits; each file
keeps its edit while another is shown, and a file not edited follows the
disk. ``Check`` asks the service whether the edit would stand
(``deskfiles.check_edit``), ``Save`` puts it in the file's place once it
does, and ``Revert`` shows the disk's text again and keeps what it put away
for one press more. The interface as a config is the text of
``oscmix-session --dump-config``, of what the app heard since its last
read, with the writes of the service and the app where a hand asks for
them; it can be copied, and it is saved nowhere. Nothing here writes to the
interface.
"""

import time
from dataclasses import dataclass, replace

from . import deskops
from .deskextras import AdditionRequests
from .deskkeys import BUSY, LOOK_SECONDS
from .deskops import Done, Heard, Opened
from .deskstate import MAIN

#: The window's name among the windows.
WINDOW = "deskfiles"
#: The windows that show a desk file: its text, and its settings as a form.
SHOWING = {WINDOW, "desksettings"}
#: The list's last line, as a name no desk has: a profile's begins with a
#: letter or a digit.
EXPORT = "=interface"
EXPORT_LABEL = "Interface as config"
EXPORT_WHERE = ("What oscmix-session --dump-config writes, of what the app heard since its last "
                "read")
EXAMPLE_WHERE = "Example desk (not a file)"

NOT_READ = "The interface is written as a config once it was read"
MADE = "Made at %s; its head names what it leaves out"
WRITES = "; what was written stands at its end"
NO_WRITES = "; no playback write is known to add"
STANDING = "; it holds the mix of the solo or the control room key that is on"
WAITING = "; what this app has just set is being read back, and it is made again then"
UNEDITED = "There is nothing to save: the text is as on disk"
EDITED = "Edited, not saved"
MOVED = "Edited, and the file changed on disk since it was opened: a save is refused"
LEAVING = "%s holds an edit that is not saved: Quit once more leaves without it"


@dataclass(frozen=True)
class Kept:
    """A file as the window holds it: as it was opened (None where it cannot
    be read, and why), its text with a hand's changes, the edit the last
    Revert put away, and what the service said of it last."""

    opened: Opened | None
    why: str
    text: str
    away: str | None = None
    note: Done | None = None

    @property
    def edited(self) -> bool:
        return self.opened is not None and self.text != self.opened.text


def label(name: str) -> str:
    """A line of the list by its name."""
    if name == EXPORT:
        return EXPORT_LABEL
    return name if name == MAIN else "profiles/%s.conf" % name


class FileRequests(AdditionRequests):
    """The window of the desk's files, and its keys."""

    #: The files of the desk by their desk's name, the chosen line, and how
    #: often the window was given another text than the one in its editor.
    kept: dict[str, Kept]
    file_chosen: str
    file_turn: int
    #: The desks the list shows, the one in effect, and when both were
    #: looked at (None while the window is shut), and whether the edited
    #: file had changed on disk then.
    file_names: list[str]
    file_effect: str
    files_looked: float | None
    file_moved: bool
    #: Whether the config of the interface holds the writes, its text, how
    #: it was made, and whether it waits for a read of what this app set.
    export_written: bool
    exported: str
    export_done: Done
    export_waits: bool
    #: The edits a Quit was held up for, by their desk's name.
    left_behind: dict[str, str]

    def start_desk(self) -> None:
        super().start_desk()
        self.kept, self.file_chosen, self.file_turn = {}, "", 0
        self.file_names, self.file_effect, self.files_looked = [], "", None
        self.file_moved = False
        self.export_written, self.exported, self.export_done = False, "", Done("", deskops.OK)
        self.export_waits = False
        self.left_behind = {}

    def open_files(self, name: str = "") -> None:
        """Open the window on a file or on the interface as a config; by
        its own name, where it stood before, or on the desk in effect."""
        self.windows[:] = [*(window for window in self.windows if window != WINDOW), WINDOW]
        self.files_looked = None
        self._list_files()
        self.show_file(name or self.file_chosen or self.file_effect or MAIN)

    def choose_line(self, path: str) -> None:
        """A press on a line of the check's page opens the file it names."""
        if self.desk_page == "check":
            names = [name for name in self.desks.names() if label(name) == path]
            if names:
                self.open_files(names[0])
            return
        super().choose_line(path)

    def choose_file_line(self, place: int) -> None:
        """A press on a line of the window's list."""
        names = [*self.file_names, EXPORT]
        if 0 <= place < len(names):
            self.show_file(names[place])

    def show_file(self, name: str) -> None:
        """Show a file as it stands here, read again where no hand changed
        it, or the interface as a config, made now."""
        same, self.file_chosen = name == self.file_chosen, name
        if name == EXPORT:
            self.export()
        elif not self._follow() and not same:
            self.file_turn += 1

    def _list_files(self) -> None:
        """The files of the desk, and one that is gone while it holds an edit."""
        names = self.desks.names()
        self.file_names = [*names, *(name for name in self._edits() if name not in names)]
        self.file_effect = self.desks.current().name

    def _edits(self) -> dict[str, str]:
        """What a hand wrote and did not save, by the file's desk."""
        return {name: kept.text for name, kept in self.kept.items() if kept.edited}

    def may_leave(self) -> bool:
        """Whether the app may end at a Quit. An edit that is not saved is
        shown and said first; the next Quit leaves without it. The example's
        edits are no one's work."""
        edits = self._edits()
        if self.example or not edits or edits == self.left_behind:
            return True
        self.left_behind = edits
        self.open_files(next(iter(edits)))
        self.say(LEAVING % label(self.file_chosen))
        return False

    def _open(self, name: str) -> Kept:
        opened, why = self.desks.text(name)
        return Kept(opened, why, opened.text if opened is not None else "")

    def _follow(self) -> bool:
        """Read the chosen file again where no hand changed it and the disk
        holds another; whether its text is another now."""
        name = self.file_chosen
        kept = self.kept.get(name)
        if kept is not None and (kept.edited or (
                kept.opened is not None and not self.desks.stale(kept.opened))):
            return False
        found = self._open(name)
        if kept is not None and (found.text, found.why) == (kept.text, kept.why):
            self.kept[name] = replace(kept, opened=found.opened)
            return False
        self.kept[name] = found if kept is None else replace(found, away=kept.away)
        self.file_turn += 1
        return True

    def watch_desk(self, now: float) -> bool:
        files = self._watch_files(now)
        return super().watch_desk(now) or files

    def _watch_files(self, now: float) -> bool:
        """Look at the files again while their window is open, once a second."""
        if SHOWING.isdisjoint(self.windows):
            self.files_looked = None
            return False
        if self.files_looked is not None and now - self.files_looked < LOOK_SECONDS:
            return False
        self.files_looked = now
        before = self.file_names, self.file_effect, self.file_moved
        self._list_files()
        if not self.file_chosen:
            self.show_file(self.file_effect or MAIN)
        followed = self.file_chosen not in ("", EXPORT) and self._follow()
        if self.file_chosen == EXPORT and self.export_waits and not self.unheard:
            self.export()
            followed = True
        kept = self._shown()
        self.file_moved = (kept is not None and kept.opened is not None and kept.edited
                           and self.desks.stale(kept.opened))
        return followed or before != (self.file_names, self.file_effect, self.file_moved)

    def edit_file(self, text: str) -> None:
        """What the editor holds now; what was said of the last text goes."""
        kept = self.kept.get(self.file_chosen)
        if kept is not None and kept.opened is not None and text != kept.text:
            self.kept[self.file_chosen] = replace(kept, text=text, note=None)

    def ask_file(self, what: str) -> None:
        """A key of the window."""
        keys = {"check": self.check_file, "save": self.save_file,
                "revert": self.revert_file, "export": self.export}
        if what not in keys:
            raise ValueError("no such key of the desk's files: %s" % what)
        keys[what]()

    def _shown(self) -> Kept | None:
        """The chosen file, if one is shown that can be read."""
        kept = self.kept.get(self.file_chosen)
        return None if kept is None or kept.opened is None else kept

    def check_file(self) -> None:
        """Whether the edit would stand, in the service's words."""
        kept = self._shown()
        if kept is None:
            return
        if self.desk_job is not None:
            self.say(BUSY)
            return
        done = self.desks.check_text(self.file_chosen, kept.text)
        self.kept[self.file_chosen] = replace(kept, note=done)
        self.say(done.words)

    def save_file(self) -> None:
        """Put the edit in the file's place; a refusal keeps it here."""
        kept = self._shown()
        if kept is None or kept.opened is None:
            return
        if self.desk_job is not None or not kept.edited:
            self.say(BUSY if self.desk_job is not None else UNEDITED)
            return
        done = self.desks.save_text(self.file_chosen, kept.opened, kept.text)
        self.say(done.words)
        if done.tone == deskops.BAD:
            self.kept[self.file_chosen] = replace(kept, note=done)
            return
        saved = self._open(self.file_chosen)
        if saved.text != kept.text:
            self.file_turn += 1
        self.kept[self.file_chosen] = replace(saved, note=done)
        # The Desk window looks again at the next draw.
        self.desk_looked = None

    def revert_file(self) -> None:
        """Show the disk's text again and keep the edit for one press more,
        or bring that edit back."""
        kept = self._shown()
        if kept is None:
            return
        if kept.edited:
            found = self._open(self.file_chosen)
            self.kept[self.file_chosen] = replace(found, away=kept.text)
        elif kept.away is not None:
            self.kept[self.file_chosen] = replace(kept, text=kept.away, away=None, note=None)
        else:
            return
        self.file_turn += 1

    def choose_written(self, written: bool) -> None:
        """Whether the interface as a config holds the writes, too."""
        self.export_written = written
        self.export()

    def export(self) -> None:
        """Make the interface as a config anew, of what the app heard."""
        self.file_turn += 1
        self.export_waits = self.unheard
        if not self.desk_read():
            self.exported, self.export_done = "", Done(NOT_READ, deskops.BAD)
            return
        heard = Heard(dict(self.desk_said()), self.heard_from, self.desk_took())
        self.exported, why = self.desks.export(heard, self.export_written)
        if why:
            self.export_done = Done(why, deskops.BAD)
            return
        words = MADE % time.strftime("%H:%M:%S")
        if self.export_written:
            words += WRITES if deskops.writes_in(self.exported) else NO_WRITES
        standing = self._standing()
        words += (STANDING if standing else "") + (WAITING if self.unheard else "")
        self.export_done = Done(words, deskops.WAIT if standing or self.unheard else deskops.OK)

    def _said(self, kept: Kept) -> tuple[str, str]:
        """What stands under the editor of a file, and how it stands."""
        if kept.opened is None:
            return kept.why, deskops.BAD
        if kept.note is not None:
            return kept.note.words, kept.note.tone
        if not kept.edited:
            return "", ""
        stale = self.desks.stale(kept.opened)
        return (MOVED, deskops.BAD) if stale else (EDITED, deskops.WAIT)

    def files_view(self) -> dict[str, object]:
        """What the window shows beside its list."""
        name = self.file_chosen
        shown: dict[str, object] = {"title": label(name), "turn": self.file_turn,
                                    "written": self.export_written, "revert": ""}
        if name == EXPORT:
            return shown | {"where": EXPORT_WHERE, "text": self.exported, "export": True,
                            "editable": False, "edited": False, "state": self.export_done.words,
                            "tone": self.export_done.tone}
        kept = self.kept.get(name, Kept(None, "", ""))
        words, tone = self._said(kept)
        where = "" if kept.opened is None else (
            EXAMPLE_WHERE if self.example else str(kept.opened.file))
        return shown | {
            "where": where, "text": kept.text, "export": False,
            "editable": kept.opened is not None, "edited": kept.edited,
            "revert": "Revert" if kept.edited else "Restore edit" if kept.away is not None else "",
            "state": words, "tone": tone}

    def file_lines(self) -> list[dict[str, object]]:
        """The window's list: every file of the desk, and the interface as
        a config."""
        lines = []
        for name in [*self.file_names, EXPORT]:
            kept = self.kept.get(name)
            effect, edited = name == self.file_effect, kept is not None and kept.edited
            words = [*(["in effect"] if effect else []), *(["edited"] if edited else [])]
            lines.append({"name": label(name), "says": ", ".join(words), "effect": effect,
                          "edited": edited, "chosen": name == self.file_chosen,
                          "export": name == EXPORT})
        return lines

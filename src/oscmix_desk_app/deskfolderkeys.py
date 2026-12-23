"""The files of the desk's folder: the board's part for the keys under the
list of the window of the desk's files.

``Rename…`` asks for a profile's new name, ``Remove…`` asks before a
profile is put away; where there is no routing.conf yet, a key creates one
that sets nothing. The service does it (``deskfolder``): no file is
replaced and none is deleted, and a renamed profile that is the desk in
effect stays it. A file with an edit that is not saved keeps its name
until the edit is saved or reverted. Nothing is written to the interface.
"""

from . import deskops
from .deskeditor import EXPORT, FileRequests, label
from .deskkeys import BUSY
from .deskstate import MAIN

RENAME, REMOVE = "rename", "remove"
PROFILES = "Rename and Remove are for profiles: choose one in the list"
UNSAVED = "Save or revert the edit of %s first"
IN_EFFECT = "%s is the desk in effect: switch to another one first"
#: What the keys ask, and the word of the key that answers it yes.
QUESTIONS = {
    RENAME: "A new name for %s. No file is replaced.",
    REMOVE: "Remove %s? No list and no switch offers it any more. Its file stays beside the "
            "others, with .removed after its name."}
ANSWERS = {RENAME: "Rename", REMOVE: "Remove"}


class FolderRequests(FileRequests):
    """The keys that create, rename and put away files of the desk."""

    #: What is asked (a key, and the profile it is about), the name the
    #: field holds, and why the service refused the last answer ("" for none).
    folder_asked: tuple[str, str] | None
    folder_name: str
    folder_note: str

    def start_desk(self) -> None:
        super().start_desk()
        self.folder_asked, self.folder_name, self.folder_note = None, "", ""

    def show_file(self, name: str) -> None:
        """Another file takes the question about the last one away."""
        if name != self.file_chosen:
            self._leave_folder()
        super().show_file(name)

    def _leave_folder(self) -> None:
        self.folder_asked, self.folder_name, self.folder_note = None, "", ""

    def folder_refusal(self, what: str) -> str:
        """Why a key does nothing now ("" when it may ask)."""
        name = self.file_chosen
        if self.desk_job is not None:
            return BUSY
        if name in ("", MAIN, EXPORT):
            return PROFILES
        if name in self._edits():
            return UNSAVED % label(name)
        if what == REMOVE and name == self.file_effect:
            return IN_EFFECT % label(name)
        return ""

    def ask_folder(self, what: str) -> None:
        """A key under the list."""
        if what == "create":
            self.create_main()
            return
        if what not in QUESTIONS:
            raise ValueError("no such key of the desk's folder: %s" % what)
        why = self.folder_refusal(what)
        if why:
            self.say(why)
            return
        self.folder_asked = what, self.file_chosen
        self.folder_name = self.file_chosen if what == RENAME else ""

    def name_folder(self, text: str) -> None:
        """What the field holds now; a reason given for the last name goes."""
        if self.folder_asked is not None:
            self.folder_name, self.folder_note = text, ""

    def answer_folder(self, yes: bool) -> None:
        """Do what was asked, or leave the file as it is. What the service
        refuses keeps the question open and says why."""
        if self.folder_asked is None:
            return
        what, name = self.folder_asked
        new = self.folder_name if what == RENAME else ""
        if not yes or new == name:
            self._leave_folder()
            return
        # The service may have gone on, or the edit begun, since the key.
        why = self.folder_refusal(what)
        if why:
            self.folder_note = why
            return
        done = self.desks.rename(name, new) if what == RENAME else self.desks.remove(name)
        self.say(done.words)
        if done.tone == deskops.BAD:
            self.folder_note = done.words
            return
        self.kept.pop(name, None)
        # A choice of the desk's window goes with the file, and the question
        # goes as another file is shown.
        self.desk_compared = [new if one == name else one for one in self.desk_compared]
        self.desk_choice = new if self.desk_choice == name else self.desk_choice
        self._look_anew(new or MAIN)

    def create_main(self) -> None:
        """Make a first routing.conf and show it."""
        done = self.desks.create()
        self.say(done.words)
        if done.tone != deskops.BAD:
            self._look_anew(MAIN)

    def _look_anew(self, name: str) -> None:
        """Show a file, with the list and the desk's window as the disk is now."""
        self._list_files()
        self.show_file(name)
        self.desk_looked = None

    def files_view(self) -> dict[str, object]:
        what, name = self.folder_asked or ("", "")
        return super().files_view() | {
            "can-create": self.desks.missing(),
            "can-rename": not self.folder_refusal(RENAME),
            "can-remove": not self.folder_refusal(REMOVE),
            "asking": what, "new-name": self.folder_name,
            "answer": ANSWERS.get(what, ""),
            "question": self.folder_note or (QUESTIONS[what] % label(name) if what else ""),
            "refused": bool(self.folder_note)}

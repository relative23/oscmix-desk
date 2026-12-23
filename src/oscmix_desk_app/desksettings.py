"""The desk's settings as a form: the board's part for the window "Desk
settings".

Everything a desk file says beside the mix, with a control for each: the
base, the clock and the hardware options, who keeps a value, the mirrors,
the remote control, and how the service keeps the desk. The form works on
the text the window "Desk files" edits: what a hand sets here stands there
at once, with every comment in its place, and what is typed there is shown
here. So ``Check``, ``Save`` and ``Revert`` are the same three keys, and one
file never has two drafts. Nothing here writes to the interface: the
service does, once it reads its desk again.
"""

from dataclasses import replace

from . import deskfacts, deskops, settingsform
from .deskeditor import EXPORT, label
from .deskfolderkeys import FolderRequests
from .deskstate import MAIN

#: The window's name among the windows.
SETTINGS = "desksettings"
KEYS = tuple(key for key, _ in settingsform.PAGES)
NO_FILE = "Choose a file of the desk"
PHANTOM = "remote/phantom"
PHANTOM_QUESTION = ("Let a client switch 48V? It acts at once and without a question. 48V can "
                    "damage a ribbon microphone or a line source")


class SettingRequests(FolderRequests):
    """The form of a desk file's settings."""

    #: The page the form shows, whether the question about 48V waits, and
    #: whether the last thing asked for here was a reload of the service.
    settings_page: str
    phantom_waits: bool
    settings_reloaded: bool

    def start_desk(self) -> None:
        super().start_desk()
        self.settings_page = KEYS[0]
        self.phantom_waits, self.settings_reloaded = False, False

    def open_settings(self) -> None:
        """Open the window on the file it showed, or on the desk in effect."""
        self.windows[:] = [*(window for window in self.windows if window != SETTINGS), SETTINGS]
        self.files_looked = None
        self._list_files()
        if self.file_chosen in ("", EXPORT):
            self.show_file(self.file_effect or MAIN)

    def page_settings(self, which: int) -> None:
        """A page key, by its place. The remote control and the service are
        set in routing.conf, so their pages show that file."""
        self.settings_page, self.phantom_waits = KEYS[which], False
        if self.settings_page in settingsform.MAIN_ONLY and self.file_chosen != MAIN:
            self.show_file(MAIN)

    def file_settings(self, place: int) -> None:
        """Another file for the form, by its place among the files."""
        self.phantom_waits = False
        if 0 <= place < len(self.file_names):
            self.show_file(self.file_names[place])

    def _page(self) -> str:
        """The page that can be shown: a file chosen in the other window may
        have none of the last two."""
        main_only = self.settings_page in settingsform.MAIN_ONLY
        return KEYS[0] if main_only and self.file_chosen != MAIN else self.settings_page

    def _model(self, text: str) -> str:
        """The model this file's desk is for; a profile leaves it to routing.conf."""
        said = deskfacts.stated(text, "device").get("name")
        if said:
            return said
        config = self.desks.current().config
        return deskfacts.DEFAULT_DEVICE_NAME if config is None else config.device_name

    def _form(self) -> dict[str, settingsform.Setting]:
        """The settings of the page by their keys; none without a file."""
        kept = self._shown()
        if kept is None:
            return {}
        return {setting.key: setting
                for setting in settingsform.settings(self._page(), self._model(kept.text))}

    def _set(self, key: str, value: settingsform.Raw) -> None:
        """Set a value in the file's text, for both windows."""
        kept, setting = self._shown(), self._form().get(key)
        if kept is None or setting is None:
            return
        said = deskfacts.stated(kept.text, setting.section)
        text = deskfacts.with_options(kept.text, setting.section,
                                      settingsform.change(setting, value, said))
        self.settings_reloaded = False
        if text != kept.text:
            self.kept[self.file_chosen] = replace(kept, text=text, note=None)
            self.file_turn += 1

    def switch_setting(self, key: str) -> None:
        """A press on a switch. 48V by a client is asked first."""
        kept, setting = self._shown(), self._form().get(key)
        if kept is None or setting is None:
            return
        value = settingsform.switched(setting, deskfacts.stated(kept.text, setting.section))
        self.phantom_waits = key == PHANTOM and value == "on"
        if not self.phantom_waits:
            self._set(key, value)

    def answer_setting(self, yes: bool) -> None:
        """The answer to the question about 48V."""
        waits, self.phantom_waits = self.phantom_waits, False
        if waits and yes:
            self._set(PHANTOM, "on")

    def pick_setting(self, key: str, place: int) -> None:
        """One of a setting's choices, by its place."""
        setting = self._form().get(key)
        if setting is not None and 0 <= place < len(setting.choices):
            self._set(key, setting.choices[place][0])

    def type_setting(self, key: str, text: str) -> None:
        """What a field of the form holds now."""
        self._set(key, settingsform.typed(text))

    def answer_desk(self, yes: bool) -> None:
        reload = yes and self.desk_asked is not None and self.desk_asked[0] == "reload"
        super().answer_desk(yes)
        kept = self._shown()
        if reload and kept is not None:
            # What the reload comes to stands where the save's words stood.
            self.settings_reloaded = True
            self.kept[self.file_chosen] = replace(kept, note=None)

    def setting_lines(self) -> list[dict[str, object]]:
        """The lines of the form."""
        kept = self._shown()
        if kept is None:
            return []
        return [settingsform.line(setting, deskfacts.stated(kept.text, setting.section))
                for setting in self._form().values()]

    def _state(self) -> tuple[str, str]:
        """What stands under the form, and how it stands."""
        kept = self.kept.get(self.file_chosen)
        if kept is None:
            return NO_FILE, deskops.WAIT
        if self.phantom_waits:
            return PHANTOM_QUESTION, ""
        if self._reload_waits():
            return self.desk_question, ""
        if self.desk_job is not None:
            return self.desk_job.busy, ""
        words, tone = self._said(kept)
        if not words and self.settings_reloaded and self.desk_done is not None:
            return self.desk_done.words, self.desk_done.tone
        return words, tone

    def _reload_waits(self) -> bool:
        return self.desk_asked is not None and self.desk_asked[0] == "reload"

    def settings_view(self) -> dict[str, object]:
        """What the window shows around its lines."""
        page, kept = self._page(), self._shown()
        words, tone = self._state()
        chosen = self.file_chosen
        return {
            "page": KEYS.index(page), "title": settingsform.TITLES[page],
            "note": settingsform.NOTES[page],
            "file": "" if chosen in ("", EXPORT) else label(chosen),
            "file-at": self.file_names.index(chosen) if chosen in self.file_names else -1,
            "fixed": page in settingsform.MAIN_ONLY,
            "editable": kept is not None, "edited": kept is not None and kept.edited,
            "revert": "" if kept is None else "Revert" if kept.edited else (
                "Restore edit" if kept.away is not None else ""),
            "state": words, "tone": tone,
            "answer": "Allow" if self.phantom_waits else "Reload" if self._reload_waits() else "",
            "free": self.desk_job is None and self.desk_asked is None}

    def settings_files(self) -> list[str]:
        """The files its chooser offers."""
        return [label(name) for name in self.file_names]

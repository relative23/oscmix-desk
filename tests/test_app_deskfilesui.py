"""The window of the desk's files, without a display: an edit typed into the
text, checked, refused, saved, put away and taken back on the example desk;
the keys that stay in the text; the interface as a config, read and copied;
and, before a scripted backend, a desk on disk a test made, where a save
replaces the file and writes nothing to the interface."""

import os
import stat
import time

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_deskline import ROUTING
from test_app_desklineui import INKED, KEY, STATUS, ink
from test_app_liveui import SAYS, Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

TITLE, STATE, WHERE = "Desk files", "State of the text", "Where the text comes from"
MAIN, LATE, EXPORT = "routing.conf", "profiles/late.conf", "Interface as config"
PANE, LATE_PANE, EXPORT_PANE = ("Text of " + name for name in (MAIN, LATE, EXPORT))
CHECK, SAVE = "Check the edit", "Save the edit"
REVERT, RESTORE = "Revert to the file on disk", "Take the edit back"
HOME, END, RETURN, DOWN = "", "", "\n", ""


def opened(window, line="Edit the desk's files…"):
    window.click(window.named("Desk menu"))
    window.click(window.named("Desk menu: " + line))


def listed(window, name):
    """A line of the list: the shown file's name stands over its text, too."""
    return window.inside(window.named("Files"), name)


def typed(window, text):
    for letter in text:
        window.key(letter)


def test_an_edit_is_typed_checked_refused_put_away_and_saved_on_the_example():
    with running() as window:
        opened(window)
        first = window.named(PANE).value
        assert first.startswith("[device]\nname = Fireface UCX II\n")
        assert listed(window, MAIN).value == "in effect"
        assert window.named(WHERE).value == "Example desk (not a file)"
        assert ink(window, SAVE) == 0
        assert window.has(REVERT) is window.has(RESTORE) is False

        # To the end of the text, and a line there.
        window.click(window.named(PANE))
        window.key(END, control=True)
        typed(window, "oops")
        assert reads(window, PANE, first + "oops")
        assert reads(window, STATE, "Edited, not saved")
        assert listed(window, MAIN).value == "in effect, edited"
        assert ink(window, SAVE) > INKED

        window.click(window.named(CHECK))
        assert reads(window, STATE, "Refused: cannot read routing.conf: Source contains parsing "
                                    "errors: 'routing.conf' [line 29]: 'oops'")
        window.key("s", control=True)
        assert window.named(STATE).value.startswith("Nothing written: cannot read routing.conf")

        # The key gave the keyboard back to the text: the line is taken away
        # and a comment typed without another press.
        for _ in range(4):
            window.key("\u0008")
        typed(window, "# mine")
        assert reads(window, PANE, first + "# mine")
        window.click(window.named(REVERT))
        assert reads(window, PANE, first)
        assert window.has(REVERT) is False
        window.click(window.named(RESTORE))
        assert reads(window, PANE, first + "# mine")
        window.click(window.named(SAVE))
        said = "Example: routing.conf holds the edit now; no file was written"
        assert reads(window, STATE, said)
        assert window.named(STATUS).value == said
        assert (window.named(PANE).value, listed(window, MAIN).value) == (
            first + "# mine", "in effect")
        assert ink(window, SAVE) == 0


def test_a_long_refusal_is_read_from_its_first_word():
    def first_word(window):
        """The pixels of "Refused:", which both refusals begin with."""
        state = window.named(STATE)
        assert state.value.startswith("Refused: ")
        picture = window.picture()
        return [picture.pixel(x, y) for y in range(round(state.y), round(state.y) + 14)
                for x in range(round(state.x), round(state.x) + 45)]

    with running() as window:
        opened(window)
        window.click(window.named(PANE))
        window.key(END, control=True)
        typed(window, "oops")
        window.click(window.named(CHECK))
        reads(window, STATE, "Refused: cannot read routing.conf: Source contains parsing "
                             "errors: 'routing.conf' [line 29]: 'oops'")
        short = first_word(window)
        assert len(set(short)) > 10, "it is drawn there"
        for _ in range(4):
            window.key("\u0008")
        typed(window, "[foo]\nx = 1\n")
        window.click(window.named(CHECK))
        wait_for(lambda: "unknown section [foo]" in window.named(STATE).value, timeout=SAYS)
        assert len(window.named(STATE).value) > 400, "more than its three lines hold"
        assert first_word(window) == short


def test_each_file_keeps_its_edit_and_its_own_steps_back():
    with running() as window:
        opened(window)
        window.click(window.named(PANE))
        window.key(HOME, control=True)
        typed(window, "# one\n")
        edited = window.named(PANE).value
        assert edited.startswith("# one\n[device]\n")
        window.click(window.named(LATE))
        late = window.named(LATE_PANE).value
        assert late.startswith("[route:main-out]\n")
        window.click(window.named(LATE_PANE))
        window.key("z", control=True)
        assert window.named(LATE_PANE).value == late, "no step of the other file"
        window.click(listed(window, MAIN))
        assert window.named(PANE).value == edited


def test_the_keys_typed_into_a_text_do_not_act_on_the_mixer():
    with running() as window:
        window.click(window.named("Vocal Mic mute"))
        assert window.named("Vocal Mic mute").checked is True
        opened(window, "Show the interface as a config…")
        text = window.named(EXPORT_PANE).value
        window.click(window.named(EXPORT_PANE))
        # M and S are the mute and the solo of the chosen strip, X shows the
        # matrix in the mixer's place, Ctrl+Z takes the mute back.
        for letter in "msx":
            window.key(letter)
        assert window.named(EXPORT_PANE).value == text, "it is read only"
        window.key("z", control=True)
        window.key("v", control=True)
        assert window.named("Vocal Mic mute").checked is True
        assert window.named("Vocal Mic solo").checked is False
        assert window.named("Undo").enabled is True
        assert window.named(EXPORT_PANE).value == text
        # What closes something still does.
        window.key("\u001b")
        wait_for(lambda: not window.has(EXPORT_PANE), timeout=SAYS)


def test_the_interface_as_a_config_is_copied_whole_and_made_with_the_writes():
    with running() as window:
        opened(window, "Show the interface as a config…")
        text = window.named(EXPORT_PANE).value
        assert text.startswith("# Generated by oscmix-session --dump-config.\n")
        assert "\n[route:in5-6-out1-2]\ninput = 5/6\noutput = 1/2\nlevel = -14.0\n" in text
        assert "PLAYBACK ROUTES" not in text
        assert window.named(STATE).value.startswith("Made at ")
        assert window.has(CHECK) is window.has(SAVE) is False
        window.click(window.named("Copy the config"))
        window.click(listed(window, LATE))
        window.click(window.named(LATE_PANE))
        window.key("a", control=True)
        window.key("v", control=True)
        assert reads(window, LATE_PANE, text)
        window.click(window.named(EXPORT))
        window.click(window.named("What the config holds With the writes"))
        assert window.named("What the config holds With the writes").checked is True
        assert window.named("What the config holds Reported values").checked is False
        made = window.named(STATE).value
        time.sleep(1.1)
        window.click(window.named("Make the config again"))
        wait_for(lambda: window.named(STATE).value != made, timeout=SAYS)
        assert window.named(STATE).value.startswith("Made at ")
        window.click(window.named("Close Desk files"))
        wait_for(lambda: not window.has(EXPORT_PANE), timeout=SAYS)


def test_a_long_text_is_moved_by_the_wheel_its_bar_and_the_caret():
    with running() as window:
        opened(window, "Show the interface as a config…")
        bar = EXPORT_PANE + ", position"
        assert window.named(bar).value == "0"
        window.scroll(window.named(EXPORT_PANE), up=False)
        below = int(window.named(bar).value)
        assert below > 0
        window.scroll(window.named(EXPORT_PANE), up=True)
        assert window.named(bar).value == "0"
        window.scroll(window.named(EXPORT_PANE), up=True)
        assert window.named(bar).value == "0", "never below the room's top"
        part = window.named(bar)
        window.drag(part, part.centre[0], part.centre[1] + part.height / 4)
        middle = int(window.named(bar).value)
        # A quarter of the bar is a quarter of the text.
        assert 450 < middle < 600
        window.click(window.named(EXPORT_PANE))
        window.key(END, control=True)
        last = int(window.named(bar).value)
        assert last > middle
        window.scroll(window.named(EXPORT_PANE), up=False)
        assert int(window.named(bar).value) == last, "the caret's place is the end"
        # A text made anew is shown from its head.
        window.click(window.named("Make the config again"))
        assert reads(window, bar, "0")
        window.key(END, control=True)
        assert int(window.named(bar).value) == last
        window.key(HOME, control=True)
        assert reads(window, bar, "0")
        # A short text has no bar, and begins at its top.
        window.click(window.named(LATE))
        assert window.has(LATE_PANE + ", position") is False


def test_a_file_of_the_check_opens_by_a_press():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("Desk page Check"))
        window.click(window.named(LATE))
        wait_for(lambda: window.has(LATE_PANE), timeout=SAYS)
        assert window.named(TITLE).description == "in front"
        assert window.named("Desk").description == ""
        assert window.named(WHERE).value == "Example desk (not a file)"


def test_the_window_fits_the_smallest_one():
    with running(width=960, height=768) as window:
        opened(window)
        window.click(window.named(PANE))
        typed(window, "#")
        frame = window.named(TITLE)
        status = window.named(STATUS)
        assert frame.x >= 0
        assert frame.right <= 960
        assert frame.bottom <= status.y
        parts = {name: window.named(name) for name in (WHERE, PANE, STATE, CHECK, SAVE, REVERT)}
        parts |= {name: listed(window, name) for name in (MAIN, LATE, EXPORT)}
        for name, part in parts.items():
            assert frame.x < part.x, name
            assert part.right < frame.right, name
            assert frame.y < part.y, name
            assert part.bottom < frame.bottom, name
        pane, state, check = (window.named(name) for name in (PANE, STATE, CHECK))
        assert pane.bottom <= state.y
        assert state.bottom <= check.y
        assert listed(window, MAIN).right < pane.x


def test_before_a_scripted_backend_a_save_replaces_the_file_and_writes_nothing_else(
        monkeypatch):
    backend = Desk(short_directory() / "control", reports=(dump(
        ("/output/3/reflevel", "is", (0, "+4dBu")), ("/output/4/reflevel", "is", (0, "+4dBu"))),))
    folder, locks = short_directory(), short_directory()
    conf = folder / "routing.conf"
    conf.write_bytes(ROUTING.encode())
    conf.chmod(0o640)
    try:
        with live(backend.path, os.getpid(), environment={
                "OSCMIX_CONFIG": str(conf), "OSCMIX_LOCK_DIR": str(locks)}) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            before = backend.written()
            opened(window)
            assert window.named(PANE).value == ROUTING
            assert window.named(WHERE).value == str(conf)
            # Another program's change is followed while no hand edits the text.
            conf.write_text(ROUTING + "# by another hand\n")
            assert reads(window, PANE, ROUTING + "# by another hand\n")
            window.click(window.named(PANE))
            window.key(END, control=True)
            typed(window, "# mine\n")
            window.click(window.named(SAVE))
            assert reads(window, STATE, (
                "Saved routing.conf: oscmix.service uses it once it reads its desk again"))
            assert conf.read_text() == ROUTING + "# by another hand\n# mine\n"
            assert stat.S_IMODE(conf.stat().st_mode) == 0o640
            assert sorted(os.listdir(folder)) == ["routing.conf"]

            # A change while a hand edits: the save is refused, both texts stand.
            typed(window, "# more\n")
            conf.write_text(ROUTING)
            assert reads(window, STATE, ("Edited, and the file changed on disk since it was "
                                         "opened: a save is refused"))
            window.key("s", control=True)
            assert reads(window, STATE,
                         "routing.conf changed while it was edited; nothing written")
            assert conf.read_text() == ROUTING
            # Quit is held up once for it.
            window.key("q", control=True)
            assert reads(window, STATUS, ("routing.conf holds an edit that is not saved: Quit "
                                          "once more leaves without it"))
            assert window.named(PANE).value.endswith("# mine\n# more\n")
            assert backend.written() == before
    finally:
        backend.close()

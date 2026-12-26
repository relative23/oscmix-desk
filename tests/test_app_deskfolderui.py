"""The keys under the list of the desk's files, in the window and without a
display: a profile renamed and put away by hand on the example desk, and,
before a scripted backend, a first routing.conf and a profile on disk."""

import os

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_deskfilesui import EXPORT, LATE, PANE, STATE, TITLE, WHERE, listed, opened
from test_app_desklineui import INKED, STATUS, ink
from test_app_liveui import SAYS, Desk, dump, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

RENAME, REMOVE, CREATE = "Rename the profile", "Remove the profile", "Create a first routing.conf"
QUESTION, FIELD = "Question about the profile", "Profile name"
DO_RENAME, DO_REMOVE, CANCEL = "Rename it", "Remove it", "Leave the file as it is"
ESCAPE, RETURN = "\u001b", "\n"


def typed(window, text):
    for letter in text:
        window.key(letter)


def test_a_profile_is_renamed_by_hand_on_the_example():
    with running() as window:
        opened(window)
        # routing.conf keeps its name: the keys stand dimmed and say why.
        assert ink(window, RENAME) == ink(window, REMOVE) == 0
        assert window.has(CREATE) is False
        window.click(window.named(RENAME))
        assert reads(window, STATUS, "Rename and Remove are for profiles: choose one in the list")
        assert window.has(QUESTION) is False

        window.click(listed(window, LATE))
        wait_for(lambda: ink(window, RENAME) > INKED and ink(window, REMOVE) > INKED, timeout=SAYS)
        window.click(window.named(RENAME))
        assert reads(window, QUESTION, "A new name for profiles/late.conf. No file is replaced.")
        assert window.named(FIELD).value == "late"
        assert window.has(RENAME) is window.has(REMOVE) is False
        # The old name is chosen, so what is typed takes its place.
        typed(window, "ni/")
        assert reads(window, FIELD, "ni/")
        window.key(RETURN)
        assert reads(window, STATUS, ("'ni/' is not a profile name -- letters, digits, dot, dash "
                                      "and underscore, and it may not start with punctuation"))
        assert window.named(QUESTION).value == window.named(STATUS).value
        window.key("\u0008")
        typed(window, "ght")
        assert reads(window, QUESTION, "A new name for profiles/late.conf. No file is replaced.")
        window.click(window.named(DO_RENAME))
        assert reads(window, STATUS, ("Example: Renamed the profile late to the profile night; no "
                                      "file was written"))
        assert listed(window, "profiles/night.conf").value == ""
        assert window.has("Text of profiles/night.conf")
        assert window.has(QUESTION) is False

        window.click(window.named(RENAME))
        typed(window, "late")
        window.key(ESCAPE)
        wait_for(lambda: not window.has(QUESTION), timeout=SAYS)
        assert window.has("Text of profiles/night.conf")


def test_a_profile_is_put_away_by_hand_on_the_example():
    with running() as window:
        opened(window)
        window.click(listed(window, LATE))
        window.click(window.named(REMOVE))
        assert window.has(FIELD) is False
        assert window.named(QUESTION).value.startswith("Remove profiles/late.conf?")
        window.click(window.named(CANCEL))
        wait_for(lambda: window.has(REMOVE), timeout=SAYS)
        window.click(window.named(REMOVE))
        window.click(window.named(DO_REMOVE))
        assert reads(window, STATUS,
                     "Example: Removed the profile late; no file was written")
        assert window.has(PANE)
        assert window.has(LATE) is False


def test_the_question_fits_the_smallest_window():
    with running(width=840, height=672) as window:
        opened(window)
        window.click(listed(window, LATE))
        window.click(window.named(REMOVE))
        frame, card = window.named(TITLE), window.named("Files")
        parts = {name: window.named(name) for name in (QUESTION, DO_REMOVE, CANCEL)}
        for name, part in parts.items():
            assert card.x < part.x, name
            assert part.right < card.right, name
            assert part.bottom < min(card.bottom, frame.bottom), name
        assert listed(window, EXPORT).bottom < parts[QUESTION].y
        assert parts[QUESTION].bottom <= parts[CANCEL].y
        assert parts[DO_REMOVE].right < parts[CANCEL].x
        window.click(parts[CANCEL])
        window.click(window.named(RENAME))
        question, field, key = (window.named(name) for name in (QUESTION, FIELD, DO_RENAME))
        assert listed(window, EXPORT).bottom < question.y
        assert question.bottom <= field.y
        assert field.bottom <= key.y
        assert question.x < field.x
        assert field.right < card.right


def test_before_a_scripted_backend_the_files_change_and_the_interface_hears_nothing():
    backend = Desk(short_directory() / "control", reports=(dump(),))
    home, locks = short_directory(), short_directory()
    conf = home / "oscmix/routing.conf"
    try:
        with live(backend.path, os.getpid(), environment={
                "XDG_CONFIG_HOME": str(home), "OSCMIX_SYSTEM_CONFIG": str(home / "none"),
                "OSCMIX_CONFIG": "", "OSCMIX_LOCK_DIR": str(locks)}) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            before = backend.written()
            opened(window)
            assert reads(window, STATE, ("There is no routing.conf yet: Create routing.conf in "
                                         "the window Desk files makes one"))
            assert window.has(RENAME) is False
            window.click(window.named(CREATE))
            assert reads(window, WHERE, str(conf))
            assert window.named(PANE).value == conf.read_text()
            assert reads(window, STATUS, (
                "Created %s: it sets nothing yet. A running oscmix.service uses it once it is "
                "started again" % conf))
            wait_for(lambda: window.has(RENAME) and not window.has(CREATE), timeout=SAYS)

            profiles = conf.parent / "profiles"
            profiles.mkdir()
            (profiles / "late.conf").write_text("# mine\n")
            wait_for(lambda: window.has(LATE), timeout=SAYS)
            window.click(listed(window, LATE))
            window.click(window.named(RENAME))
            typed(window, "night")
            window.key(RETURN)
            assert reads(window, STATUS, "Renamed the profile late to the profile night")
            assert os.listdir(profiles) == ["night.conf"]
            window.click(window.named(REMOVE))
            window.click(window.named(DO_REMOVE))
            assert reads(window, STATUS, ("Removed the profile night; its file stays as "
                                          "profiles/night.conf.removed"))
            assert (profiles / "night.conf.removed").read_text() == "# mine\n"
            assert backend.written() == before
    finally:
        backend.close()

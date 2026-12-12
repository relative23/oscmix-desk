"""The interface kept as a new profile from the desk window, in the app's
window without a display: on the example desk by the key, its name field
and the keyboard, and before a scripted backend with a desk and a write
journal of a test's own, where the profile holds what the interface said,
the journal's playback send and the one a hand set in the app."""

import os
from datetime import date

import pytest
from app_window import AVAILABLE, REASON, live, running
from control_peer import wait_for
from support import short_directory
from test_app_deskline import ROUTING
from test_app_desklineui import INKED, KEY, OPERATION, STATUS, TITLE, ink
from test_app_liveui import SAYS, Desk, dump, reads

from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import journal_path, record_written
from oscmix_desk.profiles import load_profile

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

CAPTURE, FIELD = "Save the interface as a profile", "Profile name"
SAVE, CANCEL, CHOOSER = "Save the profile", "Leave the interface unsaved", "Desk to switch to"
TODAY = "captured-%s" % date.today().isoformat()
UNKNOWN = ". No playback send is in it: none was written that the app knows of"
LEFT = (". 7 input cells of the mix are left out, as no route says them: a switch to it "
        "silences them")


def typed(window, text):
    for letter in text:
        window.key(letter)


def test_the_key_asks_a_name_and_keeps_the_example_s_interface_as_a_profile():
    with running() as window:
        window.click(window.named(KEY))
        assert window.has(FIELD) is False
        assert ink(window, CAPTURE) > INKED
        window.click(window.named(CAPTURE))
        assert window.named(FIELD).value == TODAY
        assert window.named(OPERATION).value == (
            "Save what the interface holds as profiles/%s.conf: every value it reports, the "
            "playback sends written last, AutoSet's gains as comments. No file is replaced."
            % TODAY)
        assert window.has("Switch to the chosen desk") is False
        # The proposed name is chosen: what is typed takes its place.
        typed(window, "evening")
        assert reads(window, OPERATION, (
            "Save what the interface holds as profiles/evening.conf: every value it reports, "
            "the playback sends written last, AutoSet's gains as comments. No file is "
            "replaced."))
        window.key("\n")
        reads(window, OPERATION, "Example: captured profile evening; no file was written"
              + UNKNOWN + LEFT)
        assert window.has(FIELD) is False
        assert window.named(CHOOSER).value == "evening"
        assert window.named(STATUS).value.startswith("Example: captured profile evening")

        # Escape leaves everything as it was.
        window.click(window.named(CAPTURE))
        window.key("\u001b")
        wait_for(lambda: not window.has(FIELD), timeout=SAYS)
        assert window.named(OPERATION).value.startswith("Example: captured profile evening")

        # A name the service refuses keeps the field, with the reason.
        window.click(window.named(CAPTURE))
        typed(window, "late")
        window.click(window.named(SAVE))
        assert reads(window, OPERATION,
                     "Example: profile 'late' exists already; choose another name")
        assert window.named(FIELD).value == "late"
        # The key took the keyboard: a press in the field gives it back, after its text.
        window.click(window.named(FIELD))
        typed(window, "r")
        assert reads(window, OPERATION, (
            "Save what the interface holds as profiles/later.conf: every value it reports, the "
            "playback sends written last, AutoSet's gains as comments. No file is replaced."))
        window.click(window.named(CANCEL))
        wait_for(lambda: not window.has(FIELD), timeout=SAYS)
        assert window.has("Switch to the chosen desk") is True


def test_the_key_says_why_it_cannot_ask_while_a_solo_is_on():
    with running() as window:
        window.click(window.named(KEY))
        window.click(window.named("Vocal Mic solo"))
        window.click(window.named(OPERATION))
        assert ink(window, CAPTURE) == 0
        window.click(window.named(CAPTURE))
        assert window.named(STATUS).value == (
            "The interface is saved as a profile with no solo and no key of the control room on")
        assert window.has(FIELD) is False


def test_the_field_and_its_keys_fit_the_smallest_window():
    with running(width=960, height=768) as window:
        window.click(window.named(KEY))
        frame = window.named(TITLE)
        window.click(window.named(CAPTURE))
        field = window.named(FIELD)
        for part in (window.named(CAPTURE), field, window.named(SAVE), window.named(CANCEL),
                     window.named(OPERATION)):
            assert frame.x < part.x
            assert part.right < frame.right
            assert frame.y < part.y
            assert part.bottom < frame.bottom
        assert window.named("Desk in effect").y < window.named(CAPTURE).y < field.y
        assert field.bottom <= window.named(OPERATION).y


def test_before_a_scripted_backend_the_profile_holds_the_journal_s_and_the_app_s_writes(
        monkeypatch):
    backend = Desk(short_directory() / "control", reports=(dump(
        ("/output/3/reflevel", "is", (0, "+4dBu")), ("/output/4/reflevel", "is", (0, "+4dBu"))),))
    folder, locks = short_directory(), short_directory()
    conf = folder / "routing.conf"
    conf.write_text(ROUTING)
    # The journal in a folder of the test's, never in the machine's /run/oscmix-desk.
    monkeypatch.setenv("OSCMIX_LOCK_DIR", str(locks))
    # What the service wrote at its last apply: two playback sends, the
    # first one long before the app's hand.
    assert record_written(journal_path(conf, lock_key("2a39:3fd9", "00000000")), {
        "/mix/1/playback/1": ("fi", (-20.0, 0)), "/mix/3/playback/3": ("fi", (-9.0, 0))},
        now=1000.0)
    try:
        with live(backend.path, os.getpid(), environment={
                "OSCMIX_CONFIG": str(conf), "OSCMIX_LOCK_DIR": str(locks)}) as window:
            reads(window, "Interface", "Fireface UCX II · 48 kHz")
            # From silence: the first step of the wheel is the wire's silence still.
            for _ in range(3):
                window.scroll(window.named("Playback 1/2 send"), up=True)
            wait_for(lambda: backend.written() and backend.written()[-1][2][0] == -64.0,
                     timeout=SAYS)
            assert window.named("Playback 1/2 send").value == "\u221264.0"
            assert {(path, tags) for path, tags, _ in backend.written()} == {
                ("/mix/1/playback/1", "fi")}
            written = backend.written()
            window.click(window.named(KEY))
            window.click(window.named(CAPTURE))
            typed(window, "evening")
            window.key("\n")
            # Mic 1 into the linked main out: a mono input on a pair, which no route says.
            reads(window, OPERATION,
                  "Captured profiles/evening.conf: a switch to it makes it the desk in effect. "
                  "1 input cell of the mix is left out, as no route says it: a switch to it "
                  "silences it")
            profile = load_profile("evening", conf)
            assert sorted((route.source, route.output, route.level) for route in profile.routes
                          if route.playback) == [(("playback", (1, 2)), (1, 2), -64.0),
                                                 (("playback", (3, 4)), (3, 4), -9.0)]
            assert [s.value for s in profile.channels
                    if (s.family, s.channel, s.option) == ("output", 3, "reflevel")] == [
                "+4dBu"]
            assert sorted(os.listdir(folder)) == ["profiles", "routing.conf"]
            assert backend.written() == written, "nothing written by the capture"
    finally:
        backend.close()

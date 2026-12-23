"""What the interface says of itself: its clock, the options of the box
and its DSP, as the device window reads them and as the session hands
them on. What a hand sets of them is in tests/test_app_optionkeys.py.
No window is involved.
"""

import pytest
from app_session import Scene, dump

from oscmix_desk.devices import UCX2
from oscmix_desk.registers import BOOL
from oscmix_desk_app import demo, device, windowviews
from oscmix_desk_app.board import Board
from oscmix_desk_app.link import Event
from oscmix_desk_app.reports import desk

SAID = {
    "/clock/source": (2, "SPDIF"), "/clock/samplerate": (44100,), "/clock/wckout": (1,),
    "/clock/wckterm": (0,), "/clock/wcksingle": (1,),
    "/hardware/opticalout": (1, "SPDIF"), "/hardware/spdifout": (1, "Professional"),
    "/hardware/ccmode": (1,), "/hardware/ccmix": (3, "20ch"),
    "/hardware/standalonearc": (1, "1s Op"), "/hardware/standalonemidi": (0,),
    "/hardware/lockkeys": (2, "All"), "/hardware/remapkeys": (1,),
    "/hardware/dspvers": (36,), "/hardware/dspload": (27,),
}


def word(path, name, text, label=None):
    return {"path": path, "name": name, "label": label or name, "text": text, "kind": "word",
            "at": -1, "choices": []}


def switch(path, name, on):
    return {"path": path, "name": name, "label": name, "text": "On" if on else "Off",
            "kind": "switch", "at": int(on), "choices": ["Off", "On"]}


def choice(path, name, at, choices, label=None):
    return {"path": path, "name": name, "label": label or name, "text": choices[at],
            "kind": "choice", "at": at, "choices": choices}


def texts(board):
    return [said["text"] for card in windowviews.device_facts(board).values() for said in card]


def test_the_device_window_reads_what_the_interface_says_of_itself():
    board = Board(desk({}))
    board.device = dict(SAID)
    assert windowviews.device_facts(board) == {
        "clock": [
            choice("/clock/source", "Clock source", 2,
                   ["Internal", "Word Clock", "SPDIF", "AES", "Optical"], "Source"),
            word("/clock/samplerate", "Sample rate", "44.1 kHz"),
            switch("/clock/wckout", "Word clock out", True),
            switch("/clock/wckterm", "Word clock termination", False),
            switch("/clock/wcksingle", "Word clock single speed", True),
        ],
        "hardware": [
            choice("/hardware/opticalout", "Optical out", 1, ["ADAT", "SPDIF"]),
            choice("/hardware/spdifout", "SPDIF format", 1, ["Consumer", "Professional"]),
            word("/hardware/ccmode", "Class-compliant mode", "On"),
            choice("/hardware/ccmix", "Class-compliant mix", 3,
                   ["TotalMix App", "6ch + phones", "8ch", "20ch"]),
            choice("/hardware/standalonearc", "Standalone ARC", 1, ["Volume", "1s Op", "Normal"]),
            switch("/hardware/standalonemidi", "Standalone MIDI", False),
            choice("/hardware/lockkeys", "Lock keys", 2, ["Off", "Keys", "All"]),
            switch("/hardware/remapkeys", "Remap keys", True),
        ],
        "dsp": [
            word("/hardware/dspvers", "DSP version", "36", "Version"),
            word("/hardware/dspload", "DSP load", "27 %", "Load"),
        ],
    }


def test_the_example_desk_says_of_itself_what_an_interface_would():
    assert texts(demo.demo_board()) == [
        "Internal", "48 kHz", "Off", "Off", "Off",
        "ADAT", "Consumer", "On", "TotalMix App", "Normal", "On", "Off", "Off",
        "36", "27 %"]


def test_what_the_interface_has_not_said_is_not_reported():
    board = Board(desk({}))
    assert texts(board) == ["Not reported"] * 15
    # What is not known has no control: a press could only guess what it leaves.
    assert {said["kind"] for card in windowviews.device_facts(board).values()
            for said in card} == {"word"}


@pytest.mark.parametrize(("path", "args"), [
    ("/clock/source", (5, "Thunder")),      # after the list's last
    ("/clock/source", (-1, "None")),        # before its first, not its last
    ("/clock/source", ("SPDIF",)),          # a word where the place belongs
    ("/clock/samplerate", (0,)),
    ("/clock/samplerate", (48000.0,)),
    ("/clock/wckout", ()),
    ("/hardware/dspload", (27.5,)),
])
def test_a_value_that_is_none_of_its_paths_is_not_reported_either(path, args):
    fact = next(fact for facts in device.CARDS.values() for fact in facts if fact.path == path)
    assert device.text(fact, {**SAID, path: args}) == "Not reported"


@pytest.mark.parametrize(("hertz", "words"), [
    (48000, "48 kHz"), (44100, "44.1 kHz"), (88200, "88.2 kHz"), (192000, "192 kHz")])
def test_the_sample_rate_reads_as_the_status_bar_says_it(hertz, words):
    assert device.rate({"/clock/samplerate": (hertz,)}) == words
    assert device.rate({}) == ""
    assert device.rate({"/clock/samplerate": (0,)}) == ""


def test_of_everything_an_interface_reports_only_this_is_of_itself():
    seen = {**dump(), **SAID, "/hardware/eqdrecord": (1,), "/clock/other": (1,),
            "/durec/status": (5, "Stopped")}
    assert device.said(seen) == SAID
    assert device.said(dump()) == {"/clock/samplerate": (48000,)}


def test_the_cards_hold_what_the_service_knows_of_the_clock_and_the_hardware():
    declared = {row.template: row for row in UCX2.registers
                if row.template.startswith(("/clock/", "/hardware/"))}
    facts = {fact.path: fact for facts in device.CARDS.values() for fact in facts}
    assert len(facts) == 15
    assert sorted(facts) == sorted(declared)
    # A list has the words the service has, in their order.
    assert {path: fact.reads for path, fact in facts.items() if isinstance(fact.reads, tuple)} == {
        path: row.choices for path, row in declared.items() if row.choices}
    # A switch is what the service sets as one, and the mode it only reads.
    assert sorted(path for path, fact in facts.items() if fact.reads == "switch") == sorted(
        [path for path, row in declared.items() if row.domain == BOOL] + ["/hardware/ccmode"])


def test_the_session_hands_on_what_the_interface_says_of_itself_and_writes_none_of_it():
    scene = Scene()
    assert scene.board.device == {}
    scene.connect({**dump(), **SAID})
    assert scene.board.device == SAID
    assert scene.board.interface == "Fireface UCX II · 44.1 kHz"
    # A hand's step stays a step when the interface says something of itself.
    scene.board.press("input", 1, "mute")
    scene.session.flush()
    scene.settle()
    scene.line.say({"/hardware/dspload": (31,), "/clock/source": (0, "Internal")})
    assert scene.session.tick() is True
    assert scene.board.device == {**SAID, "/hardware/dspload": (31,),
                                  "/clock/source": (0, "Internal")}
    assert scene.board.history.undo_label == "Mic 2 mute"
    # Said again, it is nothing to draw.
    scene.line.say({"/hardware/dspload": (31,)})
    assert scene.session.tick() is False
    assert scene.line.written == []


def test_an_interface_that_is_gone_says_nothing_of_itself():
    scene = Scene()
    scene.connect({**dump(), **SAID})
    scene.line.events.append(Event("absent", "the connection to the backend was lost"))
    assert scene.session.tick() is True
    assert scene.board.device == {}
    assert texts(scene.board) == ["Not reported"] * 15

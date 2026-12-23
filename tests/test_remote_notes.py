"""What the OSC remote control notes of the values no read brings back, and how a send that
comes as a level alone keeps its pan: in the notes, and while it waits for its turn."""

import os
import time

import pytest
import test_remote
from control_peer import BUSY, EVENT, OK, wait_for

from oscmix_desk import remote as remote_module
from oscmix_desk.journal import read_journal, record_entries, stamp
from oscmix_desk.remotecommands import joined

SEND = "/mix/1/playback/1"
#: The backend, the clients and the lines of a test, as test_remote has them.
world = test_remote.world


def kept(path):
    """What the journal holds, without the times."""
    return {name: (tags, args) for name, (tags, args, _at) in read_journal(path).items()}


def test_what_no_read_brings_back_is_kept_for_the_app_and_a_capture(world, monkeypatch, tmp_path):
    monkeypatch.setattr(remote_module, "PAUSE", 0.4)
    monkeypatch.setattr(os, "fsync", lambda _fd: None)  # the journal's folder is in memory
    added = []
    monkeypatch.setattr(remote_module, "record_entries", lambda path, entries: (
        added.append(sorted(entries)) or record_entries(path, entries)))
    world.journal = tmp_path / "remote.json"
    world.backend()
    tablet, other = world.client(), world.client("127.0.0.2")
    server = world.start(tablet, other)
    began = stamp(time.time())
    tablet.send(server, "/output/1/volume", "f", -9.0)
    tablet.send(server, "/input/3/name", "s", "Bass")
    wait_for(lambda: kept(world.journal) == {"/input/3/name": ("s", ("Bass",))})
    assert began < read_journal(world.journal)["/input/3/name"][2] < stamp(time.time())
    # Once in a while, not for every step of a fader; the rest at the latest at the end.
    for message in (("/output/1/volume", "f", -9.0), ("/input/3/name", "s", "Bass")):
        assert other.hear() == [(message[0], message[1], message[2:])]
    for message in ((SEND, "fi", -9.0, 0), (SEND, "fi", -6.0, 0),
                    ("/output/2/loopback", "i", 1)):
        tablet.send(server, *message)
        assert other.hear()  # said to the others once it is written and noted
    assert set(kept(world.journal)) == {"/input/3/name"}
    world.control.follow(None)
    assert kept(world.journal) == {"/input/3/name": ("s", ("Bass",)),
                                   SEND: ("fi", (-6.0, 0)),
                                   "/output/2/loopback": ("i", (1,))}
    assert added == [["/input/3/name"], [SEND, "/output/2/loopback"]]


def test_a_value_an_operation_kept_out_is_not_noted(world, tmp_path):
    world.journal = tmp_path / "remote.json"
    backend, tablet = world.backend(after_hello=((EVENT, BUSY, 1, b""),)), world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests)
    tablet.send(server, "/input/3/name", "s", "Bass")
    time.sleep(0.1)
    world.control.follow(None)
    assert not world.journal.exists()


@pytest.mark.parametrize(("earlier", "becomes"), [
    (("fi", (-9.0, -30), "a"), ("fi", (-6.0, -30), "b")),
    (("fi", (-64.9, -30), "a"), ("fi", (-6.0, -30), "b")),
    # The backend forgets the pan of a silent send.
    (("fi", (-65.0, -30), "a"), ("fi", (-6.0, 0), "b")),
    (("f", (float("-inf"),), "a"), ("fi", (-6.0, 0), "b")),
    # Whether the send had a pan before is not known here.
    (("f", (-9.0,), "a"), ("f", (-6.0,), "b")),
    (None, ("f", (-6.0,), "b"))])
def test_a_level_alone_keeps_the_pan_of_its_send(earlier, becomes):
    assert joined(SEND, earlier, ("f", (-6.0,), "b")) == becomes


def test_a_write_that_says_all_of_its_register_stands_as_it_is():
    whole = "fi", (-6.0, 20), "b"
    assert joined(SEND, ("fi", (-9.0, -30), "a"), whole) == whole
    volume = "f", (-6.0,), "b"
    assert joined("/output/1/volume", ("f", (-65.0,), "a"), volume) == volume


def test_a_pan_that_waits_is_not_lost_to_the_level_after_it(world):
    backend, tablet = world.backend(after_hello=((EVENT, BUSY, 1, b""),)), world.client()
    server = world.start(tablet)
    wait_for(lambda: backend.requests)
    tablet.send(server, SEND, "fi", -9.0, -30)
    tablet.send(server, SEND, "f", -6.0)
    time.sleep(0.1)
    backend.emit(EVENT, code=OK, sequence=2)
    wait_for(lambda: world.written() == [(SEND, "fi", (-6.0, -30))])


def test_a_pan_that_is_not_noted_yet_goes_with_the_level_after_it(
        world, monkeypatch, tmp_path):
    monkeypatch.setattr(remote_module, "PAUSE", 60)
    world.journal = tmp_path / "box.remote.1000.json"
    world.backend()
    tablet, other = world.client(), world.client("127.0.0.2")
    server = world.start(tablet, other)
    tablet.send(server, "/input/3/name", "s", "Bass")
    assert other.hear()
    wait_for(lambda: kept(world.journal))
    for message in ((SEND, "fi", -9.0, -30), (SEND, "f", -6.0)):
        tablet.send(server, *message)
        assert other.hear()
    world.control.follow(None)
    assert kept(world.journal)[SEND] == ("fi", (-6.0, -30))


def test_a_level_alone_is_noted_with_the_pan_whoever_wrote_it_last(
        world, monkeypatch, tmp_path):
    monkeypatch.setattr(os, "fsync", lambda _fd: None)
    world.journal = tmp_path / "box.remote.1000.json"
    record_entries(tmp_path / "box.written.0.json", {
        SEND: ("fi", (-20.0, 50), "2026-12-23T10:00:00.000000Z"),
        "/mix/3/playback/1": ("fi", (-20.0, 50), "2026-12-23T10:00:00.000000Z")})
    record_entries(tmp_path / "box.app.1000.json", {
        SEND: ("fi", (-12.0, -30), "2026-12-23T11:00:00.000000Z")})
    record_entries(tmp_path / "other.app.1000.json", {
        SEND: ("fi", (-12.0, 99), "2026-12-23T12:00:00.000000Z")})
    world.backend()
    tablet, other = world.client(), world.client("127.0.0.2")
    server = world.start(tablet, other)
    for path in (SEND, "/mix/3/playback/1", "/mix/5/playback/1"):
        tablet.send(server, path, "f", -6.0)
        assert other.hear() == [(path, "f", (-6.0,))]
    world.control.follow(None)
    assert kept(world.journal) == {SEND: ("fi", (-6.0, -30)),
                                   "/mix/3/playback/1": ("fi", (-6.0, 50)),
                                   # Nobody set it since the backend began in silence.
                                   "/mix/5/playback/1": ("fi", (-6.0, 0))}
    assert world.written() == [(path, "f", (-6.0,)) for path in (
        SEND, "/mix/3/playback/1", "/mix/5/playback/1")]

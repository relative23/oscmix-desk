"""The note on disk of what stands on the interface in the mix's place.
No mixer, no line and no window is involved.
"""

import json
import signal
import subprocess
import sys

from support import PROJECT_ROOT, short_directory

from oscmix_desk_app.standins import Notes, Standin, directory

NAME = "Fireface UCX II (12345678)"
FILE = "standins-Fireface-UCX-II-12345678.json"
SOLO = {"/mix/1/input/1": Standin("fi", (-6.0, 0), (-65.0, 0)),
        "/output/1/fx": Standin("f", (-12.5,), (-65.0,)),
        "/controlroom/mainout": Standin("is", (0, "1/2"), (1, "3/4"))}


def test_the_notes_are_in_the_users_state_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert directory({"XDG_STATE_HOME": "/somewhere/state"}).as_posix() == (
        "/somewhere/state/oscmix-desk/app")
    home = (tmp_path / "home" / ".local" / "state" / "oscmix-desk" / "app").as_posix()
    assert directory({}).as_posix() == home
    # A relative folder is none to rely on.
    assert directory({"XDG_STATE_HOME": "state"}).as_posix() == home
    assert directory({"XDG_STATE_HOME": ""}).as_posix() == home


def test_a_note_comes_back_as_it_was_stored_and_goes_with_nothing_to_note():
    folder = short_directory() / "state" / "app"
    notes = Notes(folder)
    assert notes.load(NAME) == {}
    assert notes.claim(NAME) is True
    assert folder.stat().st_mode & 0o777 == 0o700
    notes.store(NAME, SOLO)
    assert json.loads((folder / FILE).read_text()) == {
        "version": 1, "interface": "Fireface UCX II (12345678)",
        "values": {"/mix/1/input/1": ["fi", [-6.0, 0], [-65.0, 0]],
                   "/output/1/fx": ["f", [-12.5], [-65.0]],
                   "/controlroom/mainout": ["is", [0, "1/2"], [1, "3/4"]]}}
    # Only the note and its lock are left: what was written beside is in place.
    assert sorted(found.name for found in folder.iterdir()) == [
        FILE, "standins-Fireface-UCX-II-12345678.lock"]
    back = Notes(folder).load(NAME)
    assert back == SOLO
    # A whole number stays one, a level a float.
    assert [type(value) for value in back["/mix/1/input/1"].kept] == [float, int]
    # Each interface has its own note.
    assert notes.load("Fireface UCX II (87654321)") == {}
    notes.store(NAME, {})
    assert (folder / FILE).exists() is False
    notes.store(NAME, {})


def test_a_note_that_cannot_be_read_says_nothing():
    folder = short_directory()
    notes = Notes(folder)
    good = {"version": 1, "values": {"/mix/1/input/1": ["fi", [-6.0, 0], [-65.0, 0]]}}
    (folder / FILE).write_text(json.dumps(good))
    assert notes.load(NAME) == {"/mix/1/input/1": Standin("fi", (-6.0, 0), (-65.0, 0))}
    for bad in ("", "{", "[]", json.dumps({"values": {}}),
                json.dumps({**good, "version": 2}),
                json.dumps({"version": 1}),
                json.dumps({"version": 1, "values": []}),
                json.dumps({"version": 1, "values": {"/a": ["f", [1.0]]}}),
                json.dumps({"version": 1, "values": {"/a": ["f", [True], [1.0]]}}),
                json.dumps({"version": 1, "values": {"/a": ["f", [1.0], [None]]}}),
                json.dumps({"version": 1, "values": {"/a": ["f", 1.0, [1.0]]}}),
                json.dumps({"version": 1, "values": {"/a": ["f", "ab", [1.0]]}}),
                json.dumps({"version": 1, "values": {"/a": 5}})):
        (folder / FILE).write_text(bad)
        assert notes.load(NAME) == {}, bad


HOLDER = """
import sys, time
from pathlib import Path
from oscmix_desk_app.standins import Notes
notes = Notes(Path(sys.argv[1]))
print(notes.claim(sys.argv[2]), flush=True)
time.sleep(60)
"""


def test_the_note_belongs_to_one_app_until_that_app_is_gone_however_it_went():
    folder = short_directory()
    notes = Notes(folder)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(folder), NAME],
                              env={"PYTHONPATH": str(PROJECT_ROOT / "src")},
                              stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "True"
        assert notes.claim(NAME) is False
        # Another interface's note is free.
        assert notes.claim("Fireface UCX II (87654321)") is True
    finally:
        holder.send_signal(signal.SIGKILL)
        holder.wait()
        holder.stdout.close()
    assert notes.claim(NAME) is True
    # It stays this app's: asking again is no second claim, and nobody else gets it.
    assert notes.claim(NAME) is True
    assert Notes(folder).claim(NAME) is False

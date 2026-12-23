"""A running session's next desk: which file change is seen, what each journal line names.

test_reload.py proves what a reload applies and test_reload_reporting.py what one step reports.
These run the watcher's read over a real folder, and a whole reconcile up to the point it ends.
"""

import argparse
import logging

import pytest
from support import signed, write_config
from two_boxes import DESK, lock_dir

from oscmix_desk import CommandLine
from oscmix_desk import desk as desk_mod
from oscmix_desk import reload as reload_mod
from oscmix_desk.config import load_config
from oscmix_desk.model import Config

ROUTE = "[route:%s]\nplayback = 1/2\noutput = 1/2\n"


def names(desk):
    return [route.name for route in desk.routes]


@pytest.fixture
def folder(tmp_path):
    """routing.conf and two profiles, the first name of the folder a link to nowhere, as an
    editor leaves one beside a file it has open."""
    write_config(tmp_path / "routing.conf", ROUTE % "main")
    write_config(tmp_path / "profiles" / "quiet.conf", ROUTE % "quiet")
    write_config(tmp_path / "profiles" / "studio.conf", ROUTE % "studio")
    (tmp_path / "profiles" / ".#studio.conf").symlink_to("nobody@nowhere.1:2")
    return tmp_path


def test_the_watcher_sees_every_file_its_desk_comes_from(folder):
    path = folder / "routing.conf"
    current = reload_mod.watched_desk(load_config(path), path)
    assert names(current()) == ["main"]
    path.write_text(ROUTE % "main2")
    assert names(current()) == ["main2"], "the main desk itself"
    (folder / "active-profile").write_text("studio\n")
    assert names(current()) == ["studio"], "another profile chosen"
    (folder / "profiles" / "studio.conf").write_text(ROUTE % "studio2")
    assert names(current()) == ["studio2"], "the chosen profile edited"


def test_the_watcher_judges_the_file_for_the_interface_the_session_runs_on(tmp_path):
    """--device has the say over the file's [device] name, for the watcher as for a reload:
    output 30 exists on the interface the file names and not on the one before the session."""
    path = write_config(tmp_path / "routing.conf", "[device]\nname = Fireface 802\n")
    running = load_config(path, said=CommandLine(device_name="Fireface UCX II"))
    late = "[device]\nname = Fireface 802\n[route:late]\nplayback = 1/2\noutput = %s\n"
    path.write_text(late % "29/30")
    assert reload_mod.desk_in_effect(running, path) is None
    path.write_text(late % "19/20")
    desk = reload_mod.desk_in_effect(running, path)
    assert (names(desk), desk.device_name) == (["late"], "Fireface UCX II")


class Finished:
    """A start-up verifier that ends with the first look at it."""

    alive = True

    def is_alive(self):
        return self.alive

    def join(self, timeout):
        assert timeout < 1, "a stop has to be seen while waiting"
        self.alive = False


@pytest.fixture
def reconcile(tmp_path, monkeypatch, recording_backend, caplog):
    """Run a whole reconcile asked for by the watcher; the lines it logged, with their level."""
    def run(text, failure=None, stop=False):
        stopping = {"stop": False}

        def ends():
            stopping["stop"] = stop
            if failure is not None:
                raise failure
            return True

        monkeypatch.setattr(desk_mod, "connect_backend",
                            signed(desk_mod.connect_backend, recording_backend))
        monkeypatch.setattr(desk_mod, "reconcile_now", signed(desk_mod.reconcile_now, body=ends))
        monkeypatch.setattr(reload_mod, "sd_notify", signed(reload_mod.sd_notify))
        lock_dir(tmp_path, monkeypatch)
        path = write_config(tmp_path / "routing.conf", text)
        with caplog.at_level(logging.INFO):
            reload_mod._reconcile(argparse.Namespace(config=path), Config(), stopping, Finished(),
                                  reason="watch")
        return [(record.levelname, record.getMessage()) for record in caplog.records
                if record.name == "oscmix-session"]
    return run


@pytest.mark.parametrize(("text", "failure", "said"), [
    (DESK, OSError(101, "Network is unreachable"), "Network is unreachable"),
    ("[route:broken]\nplayback = 99\n", None, "is not usable"),
], ids=["backend gone", "unusable file"])
def test_every_line_of_a_reconcile_names_what_asked_for_it(reconcile, text, failure, said):
    lines = [line for _level, line in reconcile(text, failure)]
    assert any(said in line for line in lines)
    assert [line for line in lines if "SIGHUP" in line] == []
    assert len([line for line in lines if line.startswith("watch: ")]) >= 2


def test_a_reconcile_broken_off_by_a_stop_is_no_error(reconcile):
    lines = reconcile(DESK, OSError(101, "Network is unreachable"), stop=True)
    assert "ERROR" not in [level for level, _line in lines]

"""What the service asks of the machine around it, one rule each.

The owner of a host service, the question put to systemd, the playback stream and the window's
connection each have tests of their own; here is what those left open.
"""

import json
import os
import signal

import pytest
from support import signed

from oscmix_desk import backend, diagnostics, guiclient, hostservice, streams
from oscmix_desk.guiclient import GuiControl
from oscmix_desk.model import Config, Route

UNIT = {"LoadState": "loaded", "UnitFileState": "enabled",
        "ExecStart": "{ path=/usr/bin/oscmix-session ; argv[]=/usr/bin/oscmix-session ; "
                     "ignore_errors=no ; }"}


@pytest.fixture
def manager(monkeypatch, tmp_path):
    """The user's own systemd, asked for its environment and for nothing else."""
    config = tmp_path / ".config" / "oscmix" / "routing.conf"
    config.parent.mkdir(parents=True)
    config.write_text("")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    def query(argv):
        assert argv == ["systemctl", "--user", "show-environment"]
        return "HOME=%s\nLANG=C\nnoise\n" % tmp_path

    monkeypatch.setattr(diagnostics, "query", query)
    return config


@pytest.mark.parametrize("state", ["enabled", "enabled-runtime"])
def test_a_unit_enabled_for_good_or_for_this_boot_may_be_started(manager, state):
    assert diagnostics.service_start_problem(manager, {**UNIT, "UnitFileState": state}) is None


@pytest.mark.parametrize("state", ["disabled", "masked", "static", ""])
def test_a_unit_nobody_enabled_is_not_started(manager, state):
    assert "not enabled" in diagnostics.service_start_problem(
        manager, {**UNIT, "UnitFileState": state})


def test_a_unit_of_another_configuration_is_not_started(manager, tmp_path):
    other = tmp_path / "other.conf"
    other.write_text("")
    assert "different" in diagnostics.service_start_problem(other, UNIT)


@pytest.mark.parametrize(("uid", "accepted"), [(0, False), (1, True)])
def test_a_host_service_may_belong_to_any_user_but_root(monkeypatch, uid, accepted):
    record = {"schema": 1, "installed": True, "manager": "runit", "user": "tester", "uid": uid,
              "home": "/home/tester", "config": "/home/tester/routing.conf",
              "command": "/home/tester/oscmix-session"}
    monkeypatch.setattr(hostservice, "_root_file",
                        signed(hostservice._root_file, json.dumps(record)))
    if accepted:
        assert hostservice.registered().uid == uid
    else:
        with pytest.raises(OSError, match="invalid"):
            hostservice.registered()


def test_an_incomplete_maintenance_names_its_marker(monkeypatch, tmp_path):
    monkeypatch.setattr(hostservice, "STATE", tmp_path)
    assert hostservice.maintenance_problem() is None
    (tmp_path / "package-update").touch()
    assert str(tmp_path / "package-update") in hostservice.maintenance_problem()


def test_a_reload_gives_up_at_its_deadline_and_looks_often_until_then(monkeypatch, tmp_path):
    """The desk's handler is not there yet: only the clock of the test ends the wait."""
    entry = tmp_path / "1234"
    entry.mkdir()
    (entry / "status").write_text("SigCgt:\t0000000000000000\n")
    clock, slept, sent = [100.0], [], []

    class Clock:
        @staticmethod
        def monotonic():
            return clock[0]

        @staticmethod
        def sleep(seconds):
            assert len(slept) < 1000, "the wait goes on past its deadline"
            slept.append(seconds)
            clock[0] += seconds

    service = hostservice.HostService("runit", "tester", os.getuid(), tmp_path, tmp_path,
                                      tmp_path)
    monkeypatch.setattr(hostservice, "time", Clock)
    monkeypatch.setattr(hostservice, "RELOAD_READY_TIMEOUT", 0.0625)
    monkeypatch.setattr(hostservice, "main_pid", signed(hostservice.main_pid, 1234))
    monkeypatch.setattr(hostservice, "_matches", signed(hostservice._matches, True))
    monkeypatch.setattr(os, "pidfd_open", lambda _pid: os.open(entry, os.O_RDONLY))
    monkeypatch.setattr(signal, "pidfd_send_signal", lambda fd, number: sent.append((fd, number)))
    assert hostservice.reload(service, tmp_path) == "failed"
    assert max(slept) <= 0.05, "a handler that appears is met at once"
    assert sent == []


def test_the_stream_is_named_at_the_first_check_and_not_at_the_second(monkeypatch, caplog):
    caplog.set_level("INFO", logger="oscmix-session")
    config = Config(routes=(Route("main", playback=(1, 2), output=(1, 2)),))
    for mode, said in ((streams.PlaybackMode(48000, 20, 1), "active USB playback"),
                       (None, "no active")):
        monkeypatch.setattr(streams, "read_playback", signed(
            streams.read_playback, streams.PlaybackState(12, "12345678", mode)))
        guard = streams.PlaybackGuard(config)
        caplog.clear()
        guard.check()
        assert said in caplog.text
        caplog.clear()
        guard.check()
        assert caplog.text == ""


def test_a_window_s_connection_keeps_the_config_and_hears_a_stop(monkeypatch, tmp_path):
    asked = []

    def connect(config, config_path=None, **options):
        asked.append((config, config_path, options["should_stop"]))
        return object.__new__(GuiControl)

    def stop():
        return False

    monkeypatch.setattr(guiclient, "connect_backend", connect)
    config, path = Config(), tmp_path / "routing.conf"
    guiclient.connect_gui(config, path, should_stop=stop)
    assert asked == [(config, path, stop)]
    assert backend.connect_backend is not connect

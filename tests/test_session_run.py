"""One start from the device search to the backend's end, in this process.

The complete lifecycle runs in a subprocess (test_session_integration.py), which the mutation
suite cannot observe, and the `lifecycle` fixture replaces every step of it. Here the steps
are the real ones: the device is found in a scripted /proc and sysfs, the signals are real, and
only the child process, its connection and what an operation writes are stand-ins. So what one
step hands to the next is under test.
"""

import argparse
import io
import logging
import os
import signal
import socket
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from session_doubles import RunningChild
from support import control_owner, fake_proc, short_directory, signed, write_config

from oscmix_desk import desk as desk_mod
from oscmix_desk import session as session_module
from oscmix_desk import watch as watch_module
from oscmix_desk.config import load_config
from oscmix_desk.errors import BackendControlError
from oscmix_desk.journal import journal_path
from oscmix_desk.log import log
from oscmix_desk.model import Remote

SERIAL = "12345678"
#: The section is one this version does not know: a warning, and an error under --strict.
DESK = "[desk]\nenforce = %s\n[route:x]\nplayback = 1/2\noutput = 1/2\n[later]\nkey = 1\n"


class ScriptedChild(RunningChild):
    """A backend that lives through ``events``: one is called at each of supervise()'s waits."""

    def __init__(self, events):
        super().__init__(pid=4242)
        self.events = list(events)

    def wait(self, timeout=None):
        if self.returncode is not None:
            return self.returncode
        if self.events:
            self.events.pop(0)()
        else:
            self.returncode = 0
        raise subprocess.TimeoutExpired("alsaseqio", timeout)


class RecordedWatch(watch_module.Watch):
    """What the session hands its watcher, and the thread it runs it in."""

    def __init__(self, connect, desk, request, should_stop):
        super().__init__(connect, desk, request, should_stop)
        self.connect, self.desk = connect, desk
        self.request, self.should_stop = request, should_stop
        self.forgiven = 0
        self.thread = None

    def run(self):
        self.thread = threading.current_thread()

    def forgive(self):
        self.forgiven += 1


@pytest.fixture
def machine(tmp_path, monkeypatch, recording_backend):
    """A machine with one interface, both binaries, and no shared or runtime directory."""
    proc = fake_proc(tmp_path / "proc", boxes=[(24, SERIAL)])
    monkeypatch.setenv("OSCMIX_PROC_ROOT", str(proc))
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    for name, variable in (("alsaseqio", "OSCMIX_BIN_ALSASEQIO"),
                           ("oscmix", "OSCMIX_BIN_BACKEND")):
        binary = tmp_path / name
        binary.write_text("")
        binary.chmod(0o700)
        monkeypatch.setenv(variable, str(binary))
    monkeypatch.setattr(session_module, "VERIFY_SETTLE", 0.0)
    monkeypatch.setattr(desk_mod, "connect_backend",
                        signed(desk_mod.connect_backend, recording_backend))
    monkeypatch.setattr(desk_mod, "apply_routing", signed(desk_mod.apply_routing))
    monkeypatch.setattr(desk_mod, "verify_and_repair", signed(desk_mod.verify_and_repair))
    # A session that installs no handler fails its test; it does not end the test run.
    kept = {number: signal.signal(number, lambda *_a: None)
            for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)}
    yield proc
    for number, handler in kept.items():
        signal.signal(number, handler)


@pytest.fixture
def run(machine, monkeypatch):
    """Start a session on a desk; its child listens at once and lives through ``events``."""
    def watched(*handed):
        start.watch = RecordedWatch(*handed)
        return start.watch

    monkeypatch.setattr(session_module, "Watch", watched)

    def start(*events, enforce="apply", listens=True, **options):
        path = write_config(start.folder / "routing.conf", DESK % enforce)
        child = ScriptedChild(events)
        commands = []

        def spawn(command):
            commands.append(command)
            if listens:
                control_owner(machine, command[-1], child.pid, 24)
            return child

        monkeypatch.setattr(session_module.subprocess, "Popen", spawn)
        args = argparse.Namespace(config=path, timeout=1.0, dry_run=False, **options)
        start.path, start.child, start.commands, start.args = path, child, commands, args
        return session_module.run_session(args, load_config(path))

    start.folder = short_directory()  # the endpoint's name has to fit a socket's path
    return start


def reconciles(monkeypatch):
    """Every reconcile the session asks for: its arguments by name."""
    calls = []

    def reconcile(args, config, stop_requested, verifier=None, *, reason="SIGHUP"):
        calls.append({"args": args, "serial": config.serial, "stop": stop_requested,
                      "verifier": verifier, "reason": reason})

    monkeypatch.setattr(session_module, "_reconcile", reconcile)
    return calls


def test_a_start_runs_from_the_device_to_an_orderly_stop(run, tmp_path):
    """The backend is started for the interface found, at an endpoint beside the desk where the
    machine offers no other place, and SIGTERM ends both with a clean exit."""
    assert run(lambda: signal.raise_signal(signal.SIGTERM)) == 0
    endpoint = run.folder / "2a39-3fd9-12345678.control"
    assert run.commands == [[str(tmp_path / "alsaseqio"), "-x", "24:1", str(tmp_path / "oscmix"),
                             "-c", str(endpoint)]]
    assert run.child.terminated is True


def test_sighup_reaches_a_reconcile_of_the_running_session(run, monkeypatch):
    """The signal, the loop and the reconcile share one session: its arguments, its interface,
    its stop flag and the verifier the reconcile has to wait for."""
    calls = reconciles(monkeypatch)
    assert run(lambda: signal.raise_signal(signal.SIGHUP),
               lambda: signal.raise_signal(signal.SIGTERM)) == 0
    [call] = calls
    assert call["args"] is run.args
    assert (call["serial"], call["reason"]) == (SERIAL, "SIGHUP")
    assert call["verifier"].name == "verify"
    assert call["stop"] == {"stop": True}, "the flag the stop signal sets"


def test_no_reconcile_runs_that_nobody_asked_for(run, monkeypatch):
    calls = reconciles(monkeypatch)
    assert run(lambda: None, lambda: signal.raise_signal(signal.SIGTERM)) == 0
    assert calls == []


def test_the_watcher_asks_the_running_session_for_its_reconcile(run, monkeypatch):
    """`enforce = watch`: the watcher reads the desk in effect, asks for a reconcile by its
    reason, is forgiven at a reload, and ends with the session."""
    calls = reconciles(monkeypatch)
    before = []

    def drifted():
        before.append(run.watch.should_stop())
        run.watch.request(("/output/1/volume",))

    assert run(drifted, lambda: signal.raise_signal(signal.SIGHUP),
               lambda: signal.raise_signal(signal.SIGTERM), enforce="watch") == 0
    watch = run.watch
    assert [call["reason"] for call in calls] == ["watch", "SIGHUP"]
    for call in calls:
        assert call["args"] is run.args
        assert (call["serial"], call["verifier"].name) == (SERIAL, "verify")
        assert call["stop"] == {"stop": True}
    assert watch.forgiven == 1, "by the reload alone"
    assert (before, watch.should_stop()) == ([False], True)
    assert (watch.thread.name, watch.thread.daemon) == ("watch", True)
    assert [route.name for route in watch.desk().routes] == ["x"], \
        "read from the desk's file, whose unknown section only --strict refuses"


def test_the_watcher_reads_this_session_s_backend_and_desk_file(run, monkeypatch):
    seen, connected = [], []

    def connect(config, config_path, *, reader, sources, should_stop, expected_pid):
        connected.append((config.serial, config_path, expected_pid))

    monkeypatch.setattr(watch_module, "connect_backend", connect)

    def edited():
        run.path.write_text("[desk]\nenforce = watch\n[route:edited]\n"
                            "playback = 3/4\noutput = 3/4\n")
        seen.append([route.name for route in run.watch.desk().routes])
        run.watch.connect(lambda: False)

    assert run(edited, enforce="watch") == 0
    assert seen == [["edited"]]
    assert connected == [(SERIAL, run.path, 4242)]
    assert run.watch.should_stop() is True, "the backend has ended, by itself"


class RecordedRemote:
    """What the session hands its remote control, and what it asks of it."""

    def __init__(self, connect, device_name, should_stop, desk, journal):
        self.connect, self.device_name = connect, device_name
        self.should_stop, self.desk, self.journal = should_stop, desk, journal
        self.asked = []

    def follow(self, settings):
        self.asked.append((settings, self.should_stop()))

    def reread(self):
        self.asked.append("reread")


@pytest.fixture
def remotes(monkeypatch):
    """The remote controls a session makes."""
    made = []

    def make(*handed):
        made.append(RecordedRemote(*handed))
        return made[-1]

    monkeypatch.setattr(session_module, "RemoteControl", make)
    return made


def test_the_remote_control_follows_the_desk_through_start_reload_and_stop(
        run, monkeypatch, remotes, recording_backend):
    """It begins once the desk is applied, on the backend this session started, is told of a
    reload before the reconcile and of nothing else, and ends with the session."""
    calls = []
    monkeypatch.setattr(session_module, "_reconcile", signed(
        session_module._reconcile, body=lambda: calls.append(list(remotes[0].asked))))
    lines = []
    monkeypatch.setattr(session_module, "gui_line",
                        lambda config, path, pid: lines.append((config.serial, path, pid)))
    seen = []

    def reloaded():
        seen.append(list(remotes[0].asked))
        signal.raise_signal(signal.SIGHUP)

    assert run(lambda: seen.append(recording_backend.operations[0]), reloaded,
               lambda: signal.raise_signal(signal.SIGTERM)) == 0
    [remote] = remotes
    assert seen == ["begin", [(None, False)]]
    assert remote.asked == [(None, False), "reread"]
    assert calls == [[(None, False), "reread"]], "a port the desk closes is closed at once"
    assert lines == [(SERIAL, run.path, 4242)]
    assert remote.device_name == "Fireface UCX II"
    assert remote.journal == journal_path(run.path, "2a39-3fd9-" + SERIAL, kind="remote")
    assert remote.should_stop() is True
    run.path.write_text("[remote]\nenabled = true\n[later]\nkey = 1\n")
    assert remote.desk().remote == Remote()


def test_a_drift_s_reconcile_is_no_reload_for_the_remote_control(run, monkeypatch, remotes):
    calls = reconciles(monkeypatch)
    assert run(lambda: run.watch.request(("/output/1/volume",)),
               lambda: signal.raise_signal(signal.SIGTERM), enforce="watch") == 0
    assert [call["reason"] for call in calls] == ["watch"]
    assert remotes[0].asked == [(None, False)]


def test_a_start_opens_the_port_its_desk_asks_for(run, monkeypatch, remotes):
    monkeypatch.setattr(__name__ + ".DESK", "[remote]\nenabled = true\n" + DESK)
    assert run() == 0
    assert remotes[0].asked == [(Remote(), False)]


def test_a_start_that_fails_opens_no_port(run, monkeypatch, remotes):
    monkeypatch.setattr(desk_mod, "apply_routing", signed(
        desk_mod.apply_routing, body=lambda: (_ for _ in ()).throw(BackendControlError("no"))))
    assert run() == 1
    assert remotes == []


def test_a_strict_session_reads_the_remote_control_strictly(run, monkeypatch, remotes):
    monkeypatch.setattr(__name__ + ".DESK", DESK.replace("[later]\nkey = 1\n", ""))
    assert run(strict=True) == 0
    assert remotes[0].desk().remote is None
    run.path.write_text("[remote]\nenabled = true\n[later]\nkey = 1\n")
    assert remotes[0].desk() is None


def test_a_strict_start_refuses_a_desk_it_does_not_fully_understand(run):
    """The section this version does not know is a warning in every other test here. The desk
    is read again under the lock, so --strict has to reach that read, and the watcher's too."""
    assert run(enforce="watch", strict=True) == 2
    assert run.child.terminated is True
    assert run.watch.desk() is None


def test_a_start_beside_another_backend_starts_none(run, machine):
    """The endpoint is asked for its owner before anything is started into it."""
    endpoint = run.folder / "2a39-3fd9-12345678.control"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as held:
        held.bind(str(endpoint))
        held.listen(1)
        control_owner(machine, endpoint, 101, 25)  # it bridges another sequencer client
        assert run() == 2
    assert run.commands == []


def test_the_endpoint_s_directory_is_made_for_its_owner_alone(run, monkeypatch):
    runtime = run.folder / "run" / "user"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    assert run() == 0
    assert run.commands[0][-1] == str(runtime / "oscmix-desk" / "2a39-3fd9-12345678.control")
    assert stat.S_IMODE((runtime / "oscmix-desk").stat().st_mode) == 0o700


def test_the_pinned_binaries_are_used_where_none_is_named(run, tmp_path, monkeypatch):
    pinned = tmp_path / ".local" / "bin"
    pinned.mkdir(parents=True)
    for name, variable in (("alsaseqio", "OSCMIX_BIN_ALSASEQIO"),
                           ("oscmix", "OSCMIX_BIN_BACKEND")):
        (tmp_path / name).rename(pinned / name)
        monkeypatch.delenv(variable)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert run() == 0
    assert (run.commands[0][0], run.commands[0][3]) == (str(pinned / "alsaseqio"),
                                                        str(pinned / "oscmix"))


@pytest.mark.parametrize(("ends", "code"), [(None, 1), (0, 0)])
def test_an_apply_the_backend_refuses_never_acknowledges_its_operation(
        run, monkeypatch, recording_backend, ends, code):
    """It is closed without the END that would report it as complete. The start fails, unless
    the backend had ended by then: supervise() reports that."""
    def refuse():
        run.child.returncode = ends
        raise BackendControlError("the backend refused the write")

    monkeypatch.setattr(desk_mod, "apply_routing", signed(desk_mod.apply_routing, body=refuse))
    assert run() == code
    assert recording_backend.operations == ["begin", "close"]
    assert run.child.terminated is (ends is None)


def test_the_session_ends_after_its_verifier(run, monkeypatch):
    """The process does not leave a verifier behind that may still be writing."""
    verifying, stopping, order = threading.Event(), threading.Event(), []

    def verify():
        verifying.set()
        stopping.wait(5)
        threading.Event().wait(0.2)
        order.append("verifier done")

    monkeypatch.setattr(desk_mod, "verify_and_repair",
                        signed(desk_mod.verify_and_repair, body=verify))

    def stop():
        assert verifying.wait(5), "a stop before it begins leaves nothing to wait for"
        signal.raise_signal(signal.SIGTERM)
        stopping.set()

    assert run(stop) == 0
    order.append("session done")
    assert order == ["verifier done", "session done"]


class InterruptedErr(io.RawIOBase):
    """A standard error that SIGTERM interrupts in the middle of one line."""

    def __init__(self, line):
        super().__init__()
        self.line, self.written, self.interrupted = line, b"", False

    def writable(self):
        return True

    def write(self, data):
        if self.line in bytes(data) and not self.interrupted:
            self.interrupted = True
            signal.raise_signal(signal.SIGTERM)
        self.written += bytes(data)
        return len(data)


def interrupted_log(monkeypatch, caplog, level="INFO"):
    """The log and what Python says of a line that failed go to one stream, as in the service.

    To be called in the test itself: pytest sets sys.stderr anew after the fixtures.
    """
    raw = InterruptedErr(b"half way")
    stream = io.TextIOWrapper(io.BufferedWriter(raw), line_buffering=True)
    monkeypatch.setattr(sys, "stderr", stream)
    monkeypatch.setattr(log, "handlers", [logging.StreamHandler(stream)])
    caplog.set_level(level, logger=log.name)
    return raw


def test_a_stop_in_the_middle_of_a_log_line_ends_the_backend(run, monkeypatch, caplog):
    """Python refuses a write inside a write, so a stop handler that logs breaks off there."""
    err = interrupted_log(monkeypatch, caplog)
    assert run(lambda: log.info("half way")) == 0
    assert (err.interrupted, run.child.terminated) == (True, True)
    written = err.written.decode()
    said = [line for line in written.splitlines() if line.startswith(("half", "received", "back"))]
    assert said == ["half way", "received SIGTERM; stopping backend",
                    "backend stopped (shutdown requested)"]
    assert "Traceback" not in written


def test_a_stop_nobody_can_be_told_of_ends_the_backend_too(run, monkeypatch, caplog, tmp_path):
    """--verbose logs that the notice to systemd failed, which is refused there as well."""
    monkeypatch.setenv("NOTIFY_SOCKET", str(tmp_path / "nobody"))
    err = interrupted_log(monkeypatch, caplog, "DEBUG")
    assert run(lambda: log.info("half way")) == 0
    assert (err.interrupted, run.child.terminated) == (True, True)


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGINT])
def test_a_stop_before_the_backend_listens_is_no_failed_start(run, monkeypatch, caplog, stop):
    monkeypatch.setattr(session_module, "control_socket_owner", signed(
        session_module.control_socket_owner, body=lambda: signal.raise_signal(stop)))
    with caplog.at_level("INFO"):
        assert run(listens=False) == 0
    assert "received %s; stopping backend" % stop.name in caplog.messages
    assert [record.message for record in caplog.records if record.levelname == "ERROR"] == []


@pytest.mark.parametrize(("connected", "code"), [(True, 1), (False, 0)])
def test_a_backend_that_never_listens_fails_only_a_connected_interface(
        run, monkeypatch, tmp_path, connected, code):
    def unplugged(child, endpoint, proc_root):
        if not connected:
            (Path(os.environ["OSCMIX_SYSFS_USB"]) / "5-2").rename(tmp_path / "gone")
            child.returncode = 1
        return False

    monkeypatch.setattr(session_module, "_await_backend_port", unplugged)
    assert run(listens=False) == code
    assert run.child.terminated is connected


def test_a_start_looks_in_the_kernel_s_own_places(monkeypatch):
    """Unless the environment names others, as every other test here does."""
    from oscmix_desk.model import Config

    looked = []

    def find(args, config, proc_root, sysfs_usb):
        looked.append((proc_root, sysfs_usb))
        return None, 0

    monkeypatch.setattr(session_module, "_find_client", find)
    args = argparse.Namespace(config=None, timeout=0.0, dry_run=True)
    monkeypatch.setenv("OSCMIX_PROC_ROOT", "/one")
    monkeypatch.setenv("OSCMIX_SYSFS_USB", "/two")
    assert session_module.run_session(args, Config()) == 0
    monkeypatch.delenv("OSCMIX_PROC_ROOT")
    monkeypatch.delenv("OSCMIX_SYSFS_USB")
    assert session_module.run_session(args, Config()) == 0
    assert looked == [(Path("/one"), Path("/two")), (Path("/proc"), Path("/sys/bus/usb/devices"))]

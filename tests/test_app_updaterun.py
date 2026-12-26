"""The program that has the packages changed while the app is away
(oscmix_desk_app.updaterun).

The app is a real process here, ended by a real signal. The system's
commands are stand-ins that keep what they were asked: the password dialog
with the helper behind it, the service manager, the desktop's message.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from support import repo_file, short_directory

from oscmix_desk_app import updaterun

APP = "/usr/bin/oscmix-desk-app"
KEEPS = "#!/bin/sh\necho \"$(basename \"$0\") $*\" >> '%s'\n"
#: The helper: fetches, says ready, waits for the word, and changes.
HELPER = """echo fetched
echo ready
read -r word || word=
echo "helper heard $word" >> '{told}'
[ "$word" = go ] || {{ echo 'Nothing was changed.'; exit 1; }}
{change}
"""
SERVICE = """case "$2" in
is-active) if [ -e '{active}' ]; then echo {state}; else echo inactive; exit 3; fi ;;
stop) {stop} ;;
start) touch '{active}' ;;
esac
"""


class Machine:
    """A machine with the app and the service running."""

    def __init__(self, monkeypatch, change="exit 0", helper=HELPER, stop="rm '{active}'",
                 state="active"):
        self.folder = short_directory()
        self.told = self.folder / "told"
        self.told.write_text("")
        self.active = self.folder / "active"
        self.active.touch()
        self.state = self.folder / "state" / "app"
        self.note = self.state / "updated.json"
        self.app = self.process("import time; time.sleep(60)")
        names = {"told": self.told, "active": self.active, "app": self.app.pid}
        names["change"] = change.format(**names)
        self.tool("pkexec", helper.format(**names))
        self.tool("systemctl", SERVICE.format(state=state, stop=stop.format(**names), **names))
        self.tool("notify-send", "")
        monkeypatch.setenv("PATH", "%s:%s" % (self.folder / "bin", os.environ["PATH"]))
        monkeypatch.chdir(self.folder)
        #: What took the runner's place at the end.
        self.started = []
        monkeypatch.setattr(updaterun.os, "execv", lambda path, words: self.started.append(
            (path, words, self.note.exists(), self.app.poll())))
        monkeypatch.setattr(updaterun.os, "dup2", lambda old, new: new)

    def tool(self, name, text):
        path = self.folder / "bin" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(KEEPS % self.told + text)
        path.chmod(0o755)

    def process(self, text):
        started = subprocess.Popen([sys.executable, "-c", "print(flush=True); " + text],
                                   stdout=subprocess.PIPE)
        started.stdout.readline()
        return started

    def run(self, *more):
        try:
            return updaterun.main(["0.13.0", "--app", str(self.app.pid), "--note", str(self.note),
                                   *more])
        finally:
            self.app.kill()
            self.app.wait()
            self.app.stdout.close()

    @property
    def asked(self):
        return self.told.read_text().splitlines()

    @property
    def said(self):
        return json.loads(self.note.read_text())


WHOLE = ["pkexec /usr/lib/oscmix-desk/app-update 0.13.0",
         "systemctl --user is-active oscmix.service", "systemctl --user stop oscmix.service",
         ("notify-send --app-name=oscmix-desk --icon=oscmix oscmix-desk "
          "Version 0.13.0 is being installed. The app opens again when it is done."),
         "helper heard go", "systemctl --user daemon-reload",
         "systemctl --user start --no-block oscmix.service"]


def test_the_packages_change_while_neither_the_app_nor_the_service_runs(monkeypatch, capsys):
    # The helper looks for both itself, at the moment it changes something.
    machine = Machine(monkeypatch, change=(
        "[ ! -e '{active}' ] && ! kill -0 {app} 2>/dev/null || exit 9; echo changed"))
    # A child that has ended counts as running until somebody asks for its end.
    monkeypatch.setattr(signal, "pidfd_send_signal", ended_and_collected(machine))
    assert machine.run() == 0
    assert machine.asked == WHOLE
    assert capsys.readouterr().out == "ready\n"
    assert machine.said == {"version": 1, "release": "0.13.0", "installed": True, "words": ""}
    [(path, words, noted, app)] = machine.started
    assert (path, words, noted, app) == (APP, [APP], True, -signal.SIGTERM)
    assert machine.active.exists()
    assert (machine.state / "update.log").read_text() == "fetched\nchanged\n"


def ended_and_collected(machine):
    real = signal.pidfd_send_signal

    def send(handle, number):
        real(handle, number)
        machine.app.wait(10)
    return send


def test_a_service_that_did_not_run_is_not_started(monkeypatch):
    machine = Machine(monkeypatch)
    machine.active.unlink()
    machine.run()
    assert machine.asked == [line for line in WHOLE if " stop " not in line
                             and " start " not in line]
    assert machine.said["installed"] is True


@pytest.mark.parametrize("state", ["activating", "reloading"])
def test_a_service_on_its_way_up_is_stopped_too(monkeypatch, state):
    machine = Machine(monkeypatch, state=state)
    machine.run()
    assert machine.asked == WHOLE


@pytest.mark.parametrize(("code", "output", "said"), [
    (126, "Error executing", "Nothing was changed: the password was not given."),
    (127, "", "Nothing was changed: the system does not let you install packages."),
    (1, "+ apt-get\noscmix-desk update: 0.13.0 is not there\n",
     "Nothing was changed: 0.13.0 is not there."),
    (1, "oscmix-desk update: first\nsaid otherwise\noscmix-desk update: last\n",
     "Nothing was changed: last."),
    (1, "", "Nothing was changed: the helper ended without a word.")])
def test_an_early_end_leaves_the_app_and_the_service_alone(monkeypatch, capsys, code, output,
                                                           said):
    machine = Machine(monkeypatch, helper="printf '%s'\nexit %d\n" % (output, code))
    assert machine.run() == 0
    assert machine.asked == WHOLE[:1]
    assert capsys.readouterr().out == said + "\n"
    assert (machine.started, machine.note.exists()) == ([], False)
    # Killed by the test, not ended by the program.
    assert machine.app.returncode == -signal.SIGKILL


@pytest.mark.parametrize(("change", "words"), [
    ("echo 'oscmix-desk update: apt-get ended with 100'; exit 1", "apt-get ended with 100"),
    # The guard's reason says more than the tool that failed on it.
    ("echo 'error: oscmix-desk package: still running'; "  # noqa: ISC004
     "echo 'oscmix-desk update: pacman ended with 1'; exit 1", "still running"),
    ("exit 1", "the helper ended without a word")])
def test_a_failure_brings_app_and_service_back_with_the_reason(monkeypatch, change, words):
    machine = Machine(monkeypatch, change=change)
    machine.run()
    assert machine.asked == WHOLE
    assert machine.said == {"version": 1, "release": "0.13.0", "installed": False, "words": words}
    assert len(machine.started) == 1


def test_a_service_that_does_not_stop_ends_the_update_and_the_app_comes_back(monkeypatch):
    machine = Machine(monkeypatch, stop="exit 1")
    machine.run()
    # It may have stopped half way, so it is started all the same.
    assert machine.asked == [*WHOLE[:3], *WHOLE[-2:], "helper heard "]
    assert machine.said["words"] == "oscmix.service did not stop"
    assert machine.said["installed"] is False
    assert len(machine.started) == 1


def test_an_app_that_does_not_end_is_left_running_and_nothing_changes(monkeypatch, capsys):
    machine = Machine(monkeypatch)
    machine.app.kill()
    machine.app.wait()
    machine.app.stdout.close()
    machine.app = machine.process(
        "import signal, time; signal.signal(15, signal.SIG_IGN); print(flush=True); "
        "time.sleep(60)")
    machine.app.stdout.readline()
    monkeypatch.setattr(updaterun, "PATIENCE", 0.3)
    machine.run()
    assert capsys.readouterr().out.splitlines() == [
        "ready", "Nothing was changed: the app did not end in time."]
    assert "systemctl --user stop oscmix.service" not in machine.asked
    assert "helper heard go" not in machine.asked
    assert (machine.started, machine.note.exists()) == ([], False)


def test_an_app_that_was_closed_meanwhile_does_not_stop_the_update(monkeypatch):
    machine = Machine(monkeypatch)
    real = updaterun.ready

    def closed_first(helper, kept):
        machine.app.terminate()
        machine.app.wait(10)
        return real(helper, kept)
    monkeypatch.setattr(updaterun, "ready", closed_first)
    machine.run()
    assert machine.said["installed"] is True
    assert len(machine.started) == 1


def test_a_helper_that_is_gone_at_the_word_is_a_failure_with_the_app_back(monkeypatch):
    machine = Machine(monkeypatch, helper="echo ready\nexec 0<&-\nexit 1\n")
    monkeypatch.setattr(updaterun, "show", lambda words: time.sleep(0.3))
    machine.run()
    assert machine.said["installed"] is False
    assert machine.said["words"]
    assert machine.asked[-1] == "systemctl --user start --no-block oscmix.service"
    assert len(machine.started) == 1


def test_the_packages_are_handed_on_and_taken_away_and_nothing_else(monkeypatch):
    machine = Machine(monkeypatch)
    folder = machine.folder / "files"
    folder.mkdir()
    for name in ("SHA256SUMS-arch", "SHA256SUMS-arch.asc", "oscmix-desk-0.13.0-1-x.pkg.tar.zst",
                 "oscmix-desk-app-0.13.0-1-x.pkg.tar.zst"):
        (folder / name).touch()
    machine.run("--folder", str(folder))
    assert machine.asked[0] == WHOLE[0] + " --folder %s" % folder
    assert not folder.exists()
    machine = Machine(monkeypatch)
    folder = machine.folder / "files"
    folder.mkdir()
    (folder / "SHA256SUMS-arch").touch()
    (folder / "mine").touch()
    machine.run("--folder", str(folder))
    assert [path.name for path in folder.iterdir()] == ["mine"]


def test_without_a_service_manager_or_a_desktop_the_app_still_comes_back(monkeypatch):
    machine = Machine(monkeypatch)
    (machine.folder / "bin" / "systemctl").unlink()
    (machine.folder / "bin" / "notify-send").unlink()
    (machine.folder / "bin" / "sh").symlink_to("/bin/sh")
    (machine.folder / "bin" / "basename").symlink_to("/usr/bin/basename")
    monkeypatch.setenv("PATH", str(machine.folder / "bin"))
    machine.run()
    assert machine.said["installed"] is True
    assert len(machine.started) == 1


def test_a_note_that_cannot_be_written_does_not_keep_the_app_away(monkeypatch):
    machine = Machine(monkeypatch)
    machine.note.mkdir(parents=True)
    machine.run()
    assert len(machine.started) == 1


def test_it_runs_as_the_file_it_is_without_the_app_s_package():
    """The system's Python starts it by its path, with nothing of the app on
    the module path: what it needs is loaded before the files change."""
    path = repo_file("src/oscmix_desk_app/updaterun.py")
    shown = subprocess.run([sys.executable, "-I", str(path), "--help"], check=True,
                           capture_output=True, text=True, timeout=60).stdout
    assert "--note" in shown
    imports = [line for line in path.read_text().splitlines()
               if line.lstrip().startswith(("import ", "from "))]
    assert all(not line.startswith((" ", "from .")) for line in imports)


def test_words_for_an_app_that_has_gone_are_dropped():
    """A reader that has gone must not end the program half way."""
    text = ("import os, sys\nfrom oscmix_desk_app import updaterun\n"
            "sys.stdin.read()\nupdaterun.say('ready')\nupdaterun.say('more')\n"
            "sys.stderr.write('went on')\n")
    source = str(Path(updaterun.__file__).parents[1])
    with subprocess.Popen([sys.executable, "-c", text], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          env={**os.environ, "PYTHONPATH": source}) as program:
        program.stdout.close()
        program.stdin.close()
        assert program.stderr.read().startswith("went on")

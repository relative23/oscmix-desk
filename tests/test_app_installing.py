"""The app's part of an update at a press (oscmix_desk_app.installing): the
download of a release for pacman, the start of the program that outlives the
app, and what the window is told. GitHub is a server of the test's own."""

import hashlib
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from control_peer import wait_for
from support import short_directory

from oscmix_desk_app import installing, updaterun
from oscmix_desk_app.updates import PACMAN, REPOSITORY, Way

BY_REPOSITORY, BY_FILES = Way("", (), REPOSITORY), Way("", (), PACMAN)
RELEASE = (0, 13, 0)
MACHINE = os.uname().machine
SERVICE = "oscmix-desk-0.13.0-1-%s.pkg.tar.zst" % MACHINE
APP = "oscmix-desk-app-0.13.0-1-%s.pkg.tar.zst" % MACHINE


# -- what came of it --------------------------------------------------------

def noted(**changed):
    path = short_directory() / "updated.json"
    said = {"version": 1, "release": "0.13.0", "installed": True, "words": ""}
    path.write_text(json.dumps({**said, **changed}))
    return path


@pytest.mark.parametrize(("installed", "words"), [(True, ""), (False, "no room")])
def test_the_outcome_is_read_once(installed, words):
    path = noted(installed=installed, words=words)
    assert installing.outcome(path) == (RELEASE, installed, words)
    assert not path.exists()
    assert installing.outcome(path) is None


def test_a_note_of_the_runner_is_one_this_app_reads():
    path = short_directory() / "updated.json"
    updaterun.note(path, "0.13.0", "why")
    assert installing.outcome(path) == (RELEASE, False, "why")
    updaterun.note(path, "0.13.0", "")
    assert installing.outcome(path) == (RELEASE, True, "")


@pytest.mark.parametrize("changed", [{"version": 2}, {"release": "next"}, {"release": 7}])
def test_a_note_of_another_kind_says_nothing(changed):
    assert installing.outcome(noted(**changed)) is None


@pytest.mark.parametrize("text", ["", "[]", "not JSON", '{"version": 1}'])
def test_a_broken_note_says_nothing(text):
    path = short_directory() / "updated.json"
    path.write_text(text)
    assert installing.outcome(path) is None


# -- where a press can do it ------------------------------------------------

NEEDED = ("run/systemd/system", "usr/bin/pkexec", "usr/bin/systemd-run",
          "usr/lib/oscmix-desk/app-update")


@pytest.mark.parametrize("missing", ["", *NEEDED])
def test_a_press_needs_everything_it_runs(tmp_path, missing):
    for part in NEEDED:
        if part != missing:
            (tmp_path / part).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / part).touch()
    assert installing.possible(BY_REPOSITORY, tmp_path) is not bool(missing)
    assert installing.possible(BY_FILES, tmp_path) is not bool(missing)
    assert installing.possible(Way("Do it by hand."), tmp_path) is False


# -- the files of a release -------------------------------------------------

class Page:
    """The release's page: files by their names, and what was asked."""

    def __init__(self):
        self.files = {SERVICE: b"s" * 700_000, APP: b"a" * 300_000}
        self.asked = []
        self.list()
        page = self

        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                page.asked.append((self.path, self.headers["User-Agent"]))
                body = page.files.get(self.path.rpartition("/")[2])
                self.send_response(404 if body is None else 200)
                if body is not None:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *words):
                """Nothing on the screen."""

        self.server = HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = "http://127.0.0.1:%d/download" % self.server.server_port

    def list(self):
        lines = ["%s  %s" % (hashlib.sha256(self.files[name]).hexdigest(), name)
                 for name in (SERVICE, APP)]
        self.files[installing.LIST] = "\n".join([*lines, "0" * 64 + "  notes.txt", ""]).encode()
        self.files[installing.LIST + ".asc"] = b"signed"


@pytest.fixture
def page():
    page = Page()
    yield page
    page.server.shutdown()
    page.server.server_close()


def test_a_release_s_files_arrive_as_they_are_and_the_way_is_told(page):
    folder = short_directory() / "cache" / "update"
    folder.mkdir(parents=True)
    # What an earlier try left goes, and what is not of a release stays.
    (folder / "oscmix-desk-0.12.9-1-x.pkg.tar.zst").touch()
    (folder / "mine").touch()
    told = []
    installing.fetch(RELEASE, folder, told.append, page.address)
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == {
        **page.files, "mine": b""}
    assert [path for path, _agent in page.asked] == [
        "/download/v0.13.0/" + name for name in ("SHA256SUMS-arch", "SHA256SUMS-arch.asc",
                                                 SERVICE, APP)]
    # The question names the program and nothing of the user.
    assert {agent for _path, agent in page.asked} == {"oscmix-desk-app"}
    assert told == sorted(told)
    assert (told[0], told[-1]) == (0, 100)
    assert 50 in told


@pytest.mark.parametrize("missing", ["SHA256SUMS-arch", "SHA256SUMS-arch.asc", SERVICE, APP])
def test_a_missing_file_ends_the_download(page, missing):
    del page.files[missing]
    with pytest.raises(OSError, match="404"):
        installing.fetch(RELEASE, short_directory(), lambda done: None, page.address)


def test_a_package_that_is_not_the_listed_one_is_noticed(page):
    page.files[APP] = b"b" * 300_000
    with pytest.raises(ValueError, match=r"oscmix-desk-app-.* is not the file the list names"):
        installing.fetch(RELEASE, short_directory(), lambda done: None, page.address)


def test_a_file_beyond_every_release_is_not_read_to_its_end(page, monkeypatch):
    monkeypatch.setattr(installing, "LARGEST", 400_000)
    with pytest.raises(ValueError, match=r"oscmix-desk-0\.13\.0-.* is too large"):
        installing.fetch(RELEASE, short_directory(), lambda done: None, page.address)
    monkeypatch.setattr(installing, "SHORT", 100)
    with pytest.raises(ValueError, match="SHA256SUMS-arch is too large"):
        installing.fetch(RELEASE, short_directory(), lambda done: None, page.address)


@pytest.mark.parametrize("text", ["", "0" * 64 + "  " + SERVICE, "0" * 63 + "  " + SERVICE])
def test_a_list_without_both_packages_ends_the_download(page, text):
    page.files[installing.LIST] = text.encode()
    with pytest.raises(ValueError, match="unpack"):
        installing.fetch(RELEASE, short_directory(), lambda done: None, page.address)


def test_only_this_release_and_this_machine_are_taken_from_the_list():
    other = SERVICE.replace("0.13.0", "0.13.1")
    arm = APP.replace(MACHINE, "riscv64")
    text = "".join("%s  %s\n" % (digit * 64, name)
                   for digit, name in zip("0123", (SERVICE, other, APP, arm), strict=True))
    assert installing.packages(text, "0.13.0", MACHINE) == {SERVICE: "0" * 64, APP: "2" * 64}


@pytest.mark.parametrize(("cache", "there"), [
    ("/var/cache/me", "/var/cache/me/oscmix-desk/update"),
    ("relative", "~/.cache/oscmix-desk/update"), ("", "~/.cache/oscmix-desk/update")])
def test_the_files_wait_in_the_user_s_cache(cache, there):
    assert installing.fetched_into({"XDG_CACHE_HOME": cache}) == Path(there).expanduser()


# -- from the press to the end ----------------------------------------------

class Press:
    """An installer whose program is a shell line, and what the window showed."""

    def __init__(self, line="exit 0", fetch=None, start=None):
        self.folder = short_directory()
        self.started = []
        self.fetched = []

        def fetched(number, folder, told):
            self.fetched.append((number, folder))
            told(50)

        def started(number, note, folder):
            self.started.append((number, note, folder))
            return subprocess.Popen(["/bin/sh", "-c", line], stdout=subprocess.PIPE, text=True)

        self.installer = installing.Installer(self.folder / "updated.json", self.folder / "files",
                                              fetch or fetched, start or started)

    def shown(self, way):
        """Every state the window sees, from the press to the end."""
        self.installer.install(RELEASE, way)
        states = [(self.installer.busy, self.installer.words)]
        while self.installer.busy:
            wait_for(lambda: not self.installer._news.empty())
            self.installer.busy, self.installer.words = self.installer._news.get()
            states.append((self.installer.busy, self.installer.words))
        return states


ASKS = "Checking the new version. Your system asks for your password."
CLOSES = "Installing. The app closes now and opens again by itself."


def test_from_a_repository_the_app_fetches_nothing():
    press = Press("echo ready; echo 'Nothing was changed: the app did not end in time.'")
    assert press.shown(BY_REPOSITORY) == [
        (True, ASKS), (True, CLOSES),
        (False, "Nothing was changed: the app did not end in time.")]
    assert press.fetched == []
    assert press.started == [(RELEASE, press.folder / "updated.json", None)]
    assert press.installer.log == press.folder / "update.log"


def test_for_pacman_the_files_come_first():
    press = Press("echo 'Nothing was changed: no.'")
    files = press.folder / "files"
    assert press.shown(BY_FILES) == [
        (True, "Downloading 0 %"), (True, "Downloading 50 %"), (True, ASKS),
        (False, "Nothing was changed: no.")]
    assert press.fetched == [(RELEASE, files)]
    assert press.started == [(RELEASE, press.folder / "updated.json", files)]


def test_a_download_that_fails_asks_for_no_password(capsys):
    def fetch(number, folder, told):
        raise ValueError("gone")
    press = Press(fetch=fetch)
    assert press.shown(BY_FILES)[-1] == (
        False, "Nothing was changed: the new version could not be downloaded.")
    assert press.started == []
    assert "oscmix-desk-app: update: gone" in capsys.readouterr().err


def test_a_program_that_does_not_start_or_says_nothing_is_said(capsys):
    def start(number, note, folder):
        raise FileNotFoundError("systemd-run")
    unstarted = (False, "Nothing was changed: the update could not be started.")
    assert Press(start=start).shown(BY_REPOSITORY)[-1] == unstarted
    assert "systemd-run" in capsys.readouterr().err
    assert Press("exit 1").shown(BY_REPOSITORY)[-1] == unstarted


def test_a_second_press_while_it_runs_starts_nothing():
    press = Press("sleep 0.2")
    press.installer.install(RELEASE, BY_REPOSITORY)
    press.installer.install(RELEASE, BY_REPOSITORY)
    wait_for(lambda: press.installer.tick() and not press.installer.busy)
    assert len(press.started) == 1


def test_a_tick_takes_in_everything_that_was_told():
    installer = Press().installer
    assert installer.tick() is False
    installer._news.put((True, "a"))
    installer._news.put((False, "b"))
    assert installer.tick() is True
    assert (installer.busy, installer.words) == (False, "b")
    assert installer.tick() is False


@pytest.mark.parametrize("folder", [None, Path("/cache/files")])
def test_the_program_starts_outside_of_the_app(monkeypatch, folder):
    """In a scope of its own, and in a session of its own: neither the end
    of the app's unit nor of its terminal reaches it."""
    tools = short_directory()
    (tools / "systemd-run").write_text(
        "#!/bin/sh\necho \"$*\"\nps -o sid= -p $$\necho $$\n")
    (tools / "systemd-run").chmod(0o755)
    monkeypatch.setenv("PATH", "%s:%s" % (tools, os.environ["PATH"]))
    with installing.started(RELEASE, Path("/state/updated.json"), folder) as program:
        words, session, own = program.stdout.read().splitlines()
    path = str(Path(updaterun.__file__).resolve())
    assert words == " ".join([
        "--user --scope --quiet --collect -- /usr/bin/python3 -I", path, "0.13.0 --app",
        str(os.getpid()), "--note /state/updated.json",
        *(["--folder /cache/files"] if folder else [])])
    assert session.strip() == own

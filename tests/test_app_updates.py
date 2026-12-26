"""Whether a newer release is out: what is asked, what counts as an answer,
when a look is due, and how an installation gets a release. GitHub is a
server of the test's own here, or a function; no window is involved."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from control_peer import wait_for

from oscmix_desk_app import updates

PAGE = "https://github.com/relative23/oscmix-desk/releases/tag/"
MONDAY = 1_800_000_000.0
DAY = 86_400.0


@pytest.mark.parametrize(("text", "number"), [
    ("0.12.1", (0, 12, 1)), ("0.13.0.dev1", (0, 13, 0)), ("0.13.0~dev-1", (0, 13, 0)),
    ("1.0.12345", None), ("0.12", None), ("next", None)])
def test_a_version_is_read_down_to_its_three_numbers(text, number):
    assert updates.release(text) == number


def test_an_answer_is_this_project_s_own_page_of_a_release_and_nothing_else():
    assert updates.answered(PAGE + "v0.13.0") == (0, 13, 0)
    for other in ("", PAGE + "v0.13.0/", PAGE + "v0.13.0?x=1", PAGE + "0.13.0", PAGE + "v0.13",
                  PAGE + "v0.13.0-rc1", PAGE + "v0.13.0\nrm", PAGE + "v0.13.99999",
                  "http://github.com/relative23/oscmix-desk/releases/tag/v0.13.0",
                  "https://github.com/other/oscmix-desk/releases/tag/v0.13.0",
                  "https://example.org/?" + PAGE + "v0.13.0",
                  "https://github.com/relative23/oscmix-desk/releases"):
        with pytest.raises(ValueError, match="no release was named"):
            updates.answered(other)


@pytest.fixture
def github(monkeypatch):
    """A server in GitHub's place: what it was asked, and what it answers."""
    class Server(HTTPServer):
        status, location, seen = 302, PAGE + "v0.13.0", []

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.server.seen.append((self.command, self.path, dict(self.headers)))
            self.send_response(self.server.status)
            if self.server.location:
                self.send_header("Location", self.server.location)
            self.end_headers()

        do_GET = do_HEAD

        def log_message(self, *_args):
            """Nothing on the test's own output."""

    server = Server(("127.0.0.1", 0), Handler)
    server.seen = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(updates, "LATEST", "http://127.0.0.1:%d/latest" % server.server_port)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield server
    server.shutdown()
    server.server_close()


def test_one_question_is_asked_which_names_the_program_and_nothing_else(github):
    assert updates.LATEST != "https://github.com/relative23/oscmix-desk/releases/latest"
    assert updates.ask() == (0, 13, 0)
    [(method, path, headers)] = github.seen
    assert (method, path) == ("HEAD", "/latest")
    del headers["Host"]
    assert headers == {"User-Agent": "oscmix-desk-app", "Accept-Encoding": "identity",
                       "Connection": "close"}


@pytest.mark.parametrize(("status", "location"), [
    (302, "https://github.com/login"), (302, ""), (200, ""), (404, ""), (503, "")])
def test_any_other_answer_is_none_and_is_not_followed(github, status, location):
    github.status, github.location = status, location
    with pytest.raises(ValueError, match="no release was named"):
        updates.ask()
    assert len(github.seen) == 1


def test_the_question_goes_to_the_project_s_latest_release():
    assert updates.LATEST == "https://github.com/relative23/oscmix-desk/releases/latest"


# -- how it gets here -------------------------------------------------------

INSTALLED = "usr/lib/oscmix-desk/oscmix_desk_app"
STOP, START = "systemctl --user stop oscmix.service", "systemctl --user start oscmix.service"


@pytest.mark.parametrize(("there", "command"), [
    ("etc/apt/sources.list.d/oscmix-desk.sources",
     "sudo apt update && sudo apt install --only-upgrade oscmix-desk oscmix-desk-app"),
    ("etc/yum.repos.d/oscmix-desk.repo", "sudo dnf upgrade --refresh oscmix-desk oscmix-desk-app"),
    ("etc/zypp/repos.d/oscmix-desk.repo",
     "sudo zypper refresh && sudo zypper update oscmix-desk oscmix-desk-app")])
def test_a_package_gets_the_command_of_where_it_came_from(tmp_path, there, command):
    (tmp_path / there).parent.mkdir(parents=True)
    (tmp_path / there).touch()
    way = updates.way(tmp_path / INSTALLED, (0, 13, 0), tmp_path)
    assert (way.commands, way.tool) == ((STOP, command, START), updates.REPOSITORY)
    assert "lose this app" in way.words


@pytest.mark.parametrize(("record", "pacman"), [
    ('{"format": "arch"}', True), ('{"format": "deb"}', False), ("{}", False), ("[]", False),
    ("not JSON", False)])
def test_the_package_s_own_record_says_that_pacman_put_it_there(tmp_path, record, pacman):
    # Debian has a pacman too, and its folder says nothing of this package.
    (tmp_path / "var/lib/pacman/local").mkdir(parents=True)
    (tmp_path / "usr/share/oscmix-desk").mkdir(parents=True)
    (tmp_path / "usr/share/oscmix-desk/app-package.json").write_text(record)
    way = updates.way(tmp_path / INSTALLED, (0, 13, 0), tmp_path)
    assert way.tool == (updates.PACMAN if pacman else "")
    # Never "pacman -U" itself, which takes a file nobody signed.
    command = 'echo go | sudo /usr/lib/oscmix-desk/app-update 0.13.0 --folder "$PWD"'
    assert way.commands == ((STOP, command, START) if pacman else ())
    assert ("Files the project did not sign are refused." in way.words) is pacman
    # The other files of that page go through no check but the reader's own.
    assert way.check is not pacman


@pytest.mark.parametrize(("package", "there", "words", "check"), [
    (INSTALLED, "", "Take the new packages from the release's page", True),
    (INSTALLED, "run/ostree-booted", "rpm-ostree", True),
    ("nix/store/abc-oscmix-desk/lib/oscmix_desk_app", "", "Nix configuration", False),
    ("home/me/oscmix-desk/src/oscmix_desk_app", "etc/yum.repos.d/oscmix-desk.repo",
     "check out v0.13.0", False)])
def test_where_no_command_fits_the_words_say_what_to_do(tmp_path, package, there, words, check):
    # An image of Silverblue can hold the repository's file: dnf changes nothing there.
    (tmp_path / "etc/yum.repos.d").mkdir(parents=True)
    if there:
        (tmp_path / there).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / there).touch()
    if there == "run/ostree-booted":
        (tmp_path / "etc/yum.repos.d/oscmix-desk.repo").touch()
    way = updates.way(tmp_path / package, (0, 13, 0), tmp_path)
    assert (way.commands, way.tool, way.check) == ((), "", check)
    assert words in way.words
    # Who takes files by hand is told that they are to be checked.
    assert ("check that the project signed them" in way.words) is check


# -- when it looks ----------------------------------------------------------

class Scene:
    """A lookout with a clock and a GitHub of its own."""

    def __init__(self, note, running="0.12.1"):
        self.now, self.answer, self.asked, self.wanted = MONDAY, (0, 13, 0), 0, True
        self.note, self.running = note, running
        self.start()

    def start(self):
        self.lookout = updates.Lookout(self.running, self.note, lambda: self.wanted, self.ask,
                                       lambda: self.now)

    def ask(self):
        self.asked += 1
        if self.answer is None:
            raise OSError("no network")
        return self.answer

    def tick(self, seconds=0.0):
        """One tick later, and once more when an answer is there."""
        self.now += seconds
        told = self.lookout.tick()
        if self.lookout.asking:
            wait_for(lambda: not self.lookout._answers.empty(), timeout=10)
            assert self.lookout.tick() is True
        return told


@pytest.fixture
def scene(tmp_path):
    return Scene(tmp_path / "app" / "updates.json")


def test_a_start_looks_and_the_next_look_is_a_day_later(scene):
    assert scene.lookout.newer is None
    assert scene.tick() is True
    assert (scene.asked, scene.lookout.newer, scene.lookout.failed) == (1, (0, 13, 0), False)
    assert json.loads(scene.note.read_text()) == {
        "version": 1, "at": MONDAY, "latest": "0.13.0"}
    assert [path.name for path in scene.note.parent.iterdir()] == ["updates.json"]
    # Nothing new to draw, nothing asked.
    assert scene.tick(DAY - 60) is False
    # A start in between knows the release from the note.
    scene.start()
    assert scene.lookout.newer == (0, 13, 0)
    assert scene.tick(30) is False
    assert scene.asked == 1
    assert scene.tick(30) is True
    assert scene.asked == 2


@pytest.mark.parametrize(("running", "newer"), [
    ("0.12.9", (0, 13, 0)), ("0.13.0", None), ("0.13.0.dev1", None), ("0.13.1", None),
    ("1.0.0", None), ("0.9.0", (0, 13, 0)), ("unknown", None)])
def test_only_a_higher_release_is_newer(tmp_path, running, newer):
    scene = Scene(tmp_path / "updates.json", running)
    scene.tick()
    assert scene.lookout.newer == newer


def test_without_leave_nothing_is_asked_until_a_hand_does(scene):
    scene.wanted = False
    for _ in range(3):
        assert scene.tick(DAY) is False
    assert scene.asked == 0
    scene.lookout.ask_now()
    scene.tick()
    assert (scene.asked, scene.lookout.newer) == (1, (0, 13, 0))
    # The leave given later counts within seconds.
    scene.wanted = True
    scene.tick(2 * DAY)
    assert scene.asked == 2


def test_the_leave_is_not_asked_for_at_every_tick(scene):
    """It is read from the desk's file, and the window ticks many times a second."""
    asked = []
    lookout = updates.Lookout("0.12.1", scene.note, lambda: bool(asked.append(1)), scene.ask,
                              lambda: scene.now)
    for _ in range(50):
        lookout.tick()
        scene.now += 0.02
    assert len(asked) == 1


@pytest.mark.parametrize("fault", [ValueError("no release was named"), RuntimeError("anything")])
def test_a_fault_that_is_none_of_the_network_is_a_failed_look_too(scene, fault):
    def ask():
        raise fault
    scene.lookout = updates.Lookout("0.12.1", scene.note, lambda: True, ask, lambda: scene.now)
    scene.tick()
    assert (scene.lookout.asking, scene.lookout.failed) == (False, True)


def test_a_look_that_fails_keeps_what_was_known_and_is_tried_again_an_hour_later(scene):
    scene.tick()
    scene.answer = None
    scene.tick(DAY)
    assert (scene.asked, scene.lookout.failed, scene.lookout.newer) == (2, True, (0, 13, 0))
    assert json.loads(scene.note.read_text())["at"] == MONDAY
    assert scene.tick(3500) is False
    assert scene.asked == 2
    scene.answer = (0, 14, 0)
    scene.tick(200)
    assert (scene.asked, scene.lookout.failed, scene.lookout.newer) == (3, False, (0, 14, 0))


def test_one_question_is_out_at_a_time(tmp_path):
    held = threading.Event()
    asked = []

    def ask():
        asked.append(1)
        held.wait(10)
        return (0, 13, 0)

    lookout = updates.Lookout("0.12.1", tmp_path / "updates.json", lambda: True, ask, lambda: 0.0)
    lookout.ask_now()
    lookout.ask_now()
    lookout.tick()
    held.set()
    wait_for(lookout.tick, timeout=10)
    assert (len(asked), lookout.asking) == (1, False)


NOTED = {"version": 1, "at": MONDAY - 60, "latest": "0.13.0"}


@pytest.mark.parametrize("text", [
    "", "[]", "{}", *(json.dumps({**NOTED, **changed}) for changed in (
        {"version": 2}, {"at": "Monday"}, {"at": True}, {"at": 10 ** 400}, {"latest": "soon"},
        {"latest": 13}))])
def test_a_note_the_app_could_not_have_written_asks_anew(tmp_path, text):
    note = tmp_path / "updates.json"
    note.write_text(text)
    scene = Scene(note)
    assert scene.lookout.look is None
    scene.answer = (0, 12, 1)
    scene.tick()
    assert (scene.asked, scene.lookout.newer) == (1, None)


@pytest.mark.parametrize(("at", "asked"), [(MONDAY - 60, 0), (MONDAY + 60, 1)])
def test_a_note_of_a_minute_ago_counts_and_one_of_the_future_does_not(tmp_path, at, asked):
    note = tmp_path / "updates.json"
    note.write_text(json.dumps({**NOTED, "at": at}))
    scene = Scene(note)
    assert scene.lookout.newer == (0, 13, 0)
    scene.tick()
    assert scene.asked == asked


def test_a_folder_that_takes_no_note_is_no_fault(tmp_path):
    (tmp_path / "app").write_text("a file, where the folder should be")
    scene = Scene(tmp_path / "app" / "updates.json")
    scene.tick()
    assert scene.lookout.newer == (0, 13, 0)


def test_a_clock_that_was_set_back_does_not_stop_the_looks(scene):
    scene.answer = None
    scene.tick()
    scene.tick(-30 * DAY)
    assert scene.asked == 2

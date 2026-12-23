"""The desk window's operations as the board and its views give them: the
question before a switch and a reload, the operation off the window's
thread, and what it came to, in the service's words and with how it
stands. The service's operations are stood in for; their own run before
the built backend is in tests/backend_app.py. No window is involved."""

import threading
from dataclasses import replace

import pytest

from oscmix_desk.outcome import (
    APPLIED_MISMATCHED,
    APPLIED_UNVERIFIED,
    APPLIED_VERIFIED,
    REFUSED,
    WRITTEN_IN_PART,
    Outcome,
)
from oscmix_desk.process import RELOAD_DONE, RELOAD_FAILED, RELOAD_NOT_RUNNING
from oscmix_desk_app import demo, deskexample, deskops, deskview
from oscmix_desk_app.deskexample import ExampleDesks
from oscmix_desk_app.deskops import Done, Job, ServiceDesks
from oscmix_desk_app.deskstate import Found, Judged

APPLIED = "Applied 'live' and verified it at the device"


@pytest.mark.parametrize(("outcome", "words", "tone"), [
    (Outcome(APPLIED_VERIFIED, "live", read_back=True, persisted=True, durable=True),
     APPLIED, "ok"),
    # What this backend can never report is no fault of the switch.
    (Outcome(APPLIED_UNVERIFIED, "live", read_back=True, persisted=True, durable=True,
             unverified=("/mix/1/playback/1",), unverifiable=("/mix/1/playback/1",),
             unobserved=("/mix/1/playback/1",)),
     "Applied 'live'; 1 register(s) this backend cannot report: /mix/1/playback/1", "ok"),
    (Outcome(APPLIED_UNVERIFIED, "live", reason="timed out", unverified=("/input/1/gain",),
             persisted=True, durable=True),
     "Applied 'live'; not read back (timed out), so none of its 1 register(s) is confirmed",
     "wait"),
    (Outcome(APPLIED_VERIFIED, "live", read_back=True),
     APPLIED + "; not remembered; a reload restores the previous PIN values, and a new "
     "session restores the previous starting values", "wait"),
    (Outcome(APPLIED_VERIFIED, "live", read_back=True, persisted=True),
     APPLIED + "; remembered, but it may not survive a power cut", "wait"),
    (Outcome(APPLIED_VERIFIED, "live", read_back=True, persisted=True, durable=True,
             reload_failed=True),
     APPLIED + "; the running service refused the reload and may still use the previous desk",
     "wait"),
    (Outcome(APPLIED_MISMATCHED, "live", read_back=True, persisted=True, durable=True,
             unverified=("/input/1/gain",), mismatched=("/input/1/gain",)),
     "Applied 'live'; read-back mismatched for 1 register(s): /input/1/gain", "wait"),
    (Outcome(REFUSED, "live", reason="usb 2a39:3fd9 is not connected"),
     "Refused 'live', nothing written: usb 2a39:3fd9 is not connected", "bad"),
    (Outcome(WRITTEN_IN_PART, "live", reason="the line gave out",
             written=("/input/1/gain",), unwritten=("/input/2/gain",),
             unverified=("/input/1/gain", "/input/2/gain")),
     ("Wrote 1 of 2 register(s) of 'live' and then could not: the line gave out -- written: "
      "/input/1/gain; not written: /input/2/gain; the declared desk in effect has not "
      "changed; apply it explicitly or restart to restore its starting values"), "bad"),
])
def test_a_switch_s_outcome_is_the_command_line_s_line_and_how_it_stands(outcome, words, tone):
    assert deskops.outcome_done(outcome) == Done(words, tone)


def test_a_reload_s_three_answers():
    assert deskops.reload_done(RELOAD_DONE) == Done(
        "Reload requested. Check oscmix.service for the result.", "ok")
    assert deskops.reload_done(RELOAD_NOT_RUNNING) == Done(
        "oscmix.service is not running: there was nothing to reload", "wait")
    assert deskops.reload_done(RELOAD_FAILED) == Done(
        "The running service refused the reload and may still use its previous desk", "bad")


def test_the_service_s_operations_are_called_as_the_command_line_calls_them(
        tmp_path, monkeypatch):
    calls = []
    done = Outcome(APPLIED_VERIFIED, "x", read_back=True, persisted=True, durable=True)
    monkeypatch.setattr(deskops, "switch_profile",
                        lambda name, path: calls.append(("switch", name, path)) or done)
    monkeypatch.setattr(deskops, "restore_main", lambda path: calls.append(("main", path)) or done)
    monkeypatch.setattr(deskops, "reload_service", lambda: calls.append(("reload",)) or "failed")
    desks = ServiceDesks(lambda: tmp_path / "routing.conf")
    assert desks.use("live").tone == "ok"
    assert desks.use("routing.conf").tone == "ok"
    assert desks.reload().tone == "bad"
    assert calls == [("switch", "live", tmp_path / "routing.conf"),
                     ("main", tmp_path / "routing.conf"), ("reload",)]


def test_the_example_s_switch_changes_the_desk_in_effect_and_writes_nothing():
    desks = ExampleDesks()
    assert desks.names() == ["routing.conf", "late"]
    assert desks.current().name == "routing.conf"
    assert len(desks.named("late").config.routes) == 2
    assert desks.use("late") == Done(
        "Example: the profile late is the desk in effect now; nothing was written", "ok")
    assert desks.current().name == "late"
    assert desks.reload() == Done("Example: no service was asked; nothing was written", "wait")


def held():
    raise RuntimeError("the lock is held")


def test_an_operation_runs_off_the_caller_s_thread_and_a_fault_is_its_outcome():
    release = threading.Event()
    job = Job("busy", lambda: release.wait(5) and Done("done", "ok"))
    assert job.result is None
    release.set()
    job.wait(5)
    assert job.result == Done("done", "ok")
    failed = Job("busy", held)
    failed.wait(5)
    assert failed.result == Done("The operation failed: the lock is held", "bad")


SUM = (Judged("/output/1/volume", "mix matrix", "-30.0", "-10.0", "pin", True),
       Judged("/output/2/volume", "mix matrix", "-30.0", "-10.0", "remember", False),
       Judged("/mix/1/playback/1", "mix matrix", "0.0 C", "-", "never", True))


def test_the_questions_say_what_is_written_and_how_the_interface_holds_it_now():
    assert deskview.use_question("late", SUM) == (
        "Switch to the profile late? The service writes its 3 values and reads them back. "
        "Against the interface now: 2 differ · 1 not reported · 0 match.")
    assert deskview.use_question("routing.conf", SUM[:1]) == (
        "Switch to routing.conf? The service writes its value and reads it back. "
        "Against the interface now: 1 differ · 0 not reported · 0 match.")
    unread = tuple(replace(line, state="unread") for line in SUM)
    assert deskview.use_question("late", unread).endswith(
        "Against the interface now: 3 declared · the interface has not been read.")
    found = Found(object(), "late", "")
    assert deskview.reload_question(found, SUM) == (
        "Have oscmix.service read the profile late again? It writes again what the desk pins "
        "and keeps what REMEMBER keeps; 1 pinned values differ on the interface now.")
    assert deskview.reload_question(found, unread).endswith("; the interface has not been read.")
    assert deskview.reload_question(Found(None, "routing.conf", ""), ()) == (
        "Have oscmix.service read its desk again? It writes again what the desk pins.")


def test_the_window_lists_the_desks_and_shows_the_question_the_operation_or_its_outcome():
    assert deskview.desk_names(["routing.conf", "late"], "late") == [
        "routing.conf", "late · in effect"]
    assert deskview.acts(["routing.conf", "late"], "late", ("use", "late"), "Switch?", "", "",
                         "") == {
        "choice": 1, "chosen": "late", "question": "Switch?", "answer": "Switch to late",
        "busy": "", "done": "", "tone": "", "free": False}
    assert deskview.acts(["routing.conf"], "routing.conf", ("reload", "routing.conf"), "Reload?",
                         "", "", "")["answer"] == "Reload"
    assert deskview.acts(["routing.conf"], "gone", None, "", "writes…", "", "") == {
        "choice": -1, "chosen": "gone", "question": "", "answer": "", "busy": "writes…",
        "done": "", "tone": "", "free": False}
    assert deskview.acts([], "", None, "", "", "Applied", "ok")["free"] is True


class Desks:
    """Desks a test gives the board: every call is noted, and an operation
    ends when the test lets it."""

    def __init__(self, answer=None):
        self.calls, self.release = [], threading.Event()
        self.answer = answer or Done(APPLIED, "ok")
        self.desks = {"routing.conf": Found(deskexample.example().config,
                                            "routing.conf", ""),
                      "reload": Found(deskexample.example("late").config,
                                      "reload", ""),
                      "broken": Found(None, "broken", "", "The desk cannot be read: x")}

    def current(self):
        return self.desks["routing.conf"]

    def names(self):
        return list(self.desks)

    def named(self, name):
        return self.desks[name]

    def use(self, name):
        self.calls.append(("use", name))
        self.release.wait(5)
        return self.answer

    def reload(self):
        self.calls.append(("reload",))
        self.release.wait(5)
        return self.answer


def opened(desks):
    board = demo.demo_board()
    board.desks = desks
    board.open_window("desk")
    board.watch_desk(0.0)
    return board


def ended(board, desks):
    desks.release.set()
    board.desk_job.wait(5)
    return board.watch_desk(0.1)


def test_a_switch_is_asked_first_and_its_outcome_is_kept_and_said():
    desks = Desks()
    board = opened(desks)
    assert board.desk_choices() == ["routing.conf · in effect", "reload", "broken"]
    board.choose_desk(1)
    board.ask_desk("use")
    assert board.desk_asked == ("use", "reload")
    assert board.desk_question.startswith("Switch to the profile reload? ")
    assert board.desk_view()["answer"] == "Switch to reload"
    assert desks.calls == []
    board.answer_desk(True)
    assert board.desk_view()["busy"] == (
        "The service writes the profile reload and reads it back…")
    # A second operation waits for the first.
    board.ask_desk("reload")
    assert board.message == "The service is still at the last operation"
    assert ended(board, desks) is True
    assert desks.calls == [("use", "reload")]
    assert (board.desk_done, board.desk_job, board.desk_choice) == (
        Done(APPLIED, "ok"), None, "")
    assert board.message == APPLIED
    shown = board.desk_view()
    assert (shown["done"], shown["tone"], shown["free"], shown["chosen"]) == (
        APPLIED, "ok", True, "routing.conf")


def test_a_reload_is_asked_first_and_a_no_asks_nothing_of_the_service():
    desks = Desks(Done("oscmix.service is not running: there was nothing to reload", "wait"))
    board = opened(desks)
    board.ask_desk("reload")
    assert board.desk_asked == ("reload", "routing.conf")
    assert board.desk_question.startswith("Have oscmix.service read routing.conf again?")
    board.answer_desk(False)
    assert (board.desk_asked, board.desk_question, board.desk_job) == (None, "", None)
    board.ask_desk("reload")
    board.answer_desk(True)
    ended(board, desks)
    assert desks.calls == [("reload",)]
    assert board.desk_view()["tone"] == "wait"


def test_a_desk_that_cannot_be_read_is_said_and_not_asked():
    board = opened(Desks())
    board.choose_desk(2)
    board.ask_desk("use")
    assert (board.desk_asked, board.desk_question) == (None, "")
    assert board.message == "The desk cannot be read: x"


def test_no_desk_is_switched_while_the_app_stands_in_for_the_mix():
    desks = Desks()
    board = opened(desks)
    board.mixer.channel("input", 0).solo = True
    board.ask_desk("use")
    assert board.desk_asked is None
    assert board.message == "A desk is used with no solo and no key of the control room on"
    board.mixer.channel("input", 0).solo = False
    board.press_room("mutefx")
    board.ask_desk("reload")
    assert board.desk_asked is None
    board.press_room("mutefx")
    board.ask_desk("reload")
    assert board.desk_asked == ("reload", "routing.conf")


def test_an_operation_that_ends_while_the_window_is_shut_is_still_said():
    desks = Desks()
    board = opened(desks)
    board.ask_desk("use")
    board.answer_desk(True)
    board.close_window("desk")
    assert ended(board, desks) is True
    assert board.message == APPLIED

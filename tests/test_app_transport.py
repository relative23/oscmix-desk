"""The recorder's keys: what each lacks, what it asks before it acts, and
the command it sends; and how the example desk's recorder answers."""

import pytest

from oscmix_desk_app import transport
from oscmix_desk_app.transport import Order

OLD = "The running backend cannot command the recorder"
FIRST = "Stop the recorder first"


def medium(state, files=3, chosen=2, commands=1):
    """A recorder with three takes on its medium, as a backend that commands it says it."""
    known = {"/durec/status": (state, "a name"), "/durec/numfiles": (files,),
             "/durec/name 0": (0, "UCX_0005"), "/durec/length 0": (0, 222),
             "/durec/name 1": (1, "UCX_0006"), "/durec/length 1": (1, 665),
             "/durec/samplerate 1": (1, 48000),
             "/durec/name 2": (2, "UCX_0007"), "/durec/channels 2": (2, 8)}
    if chosen is not None:
        known["/durec/file"] = (chosen,)
    if commands is not None:
        known["/durec/commands"] = (commands,)
    return known


def lacking(known, line=""):
    return {key: transport.lacks(known, key, line) for key in transport.KEYS}


def test_a_stopped_recorder_takes_every_key_but_stop():
    assert lacking(medium(5)) == {
        "previous": "", "stop": "The recorder stands still", "play": "", "record": "",
        "next": "", "delete": ""}


def test_a_playing_and_a_paused_recorder_take_stop_and_play():
    for state in (10, 11):
        assert lacking(medium(state)) == {
            "previous": FIRST, "stop": "", "play": "", "record": FIRST, "next": FIRST,
            "delete": FIRST}


def test_a_recording_recorder_takes_only_stop():
    assert lacking(medium(6)) == {
        "previous": FIRST, "stop": "", "play": "Stop the recording first",
        "record": "The recorder is recording", "next": FIRST, "delete": FIRST}


@pytest.mark.parametrize(("state", "words"), [
    (0, "The recorder has no medium ready: No Media"),
    (1, "The recorder has no medium ready: Filesystem Error"),
    (2, "The recorder has no medium ready: Initializing"),
    (3, "The recorder has no medium ready: Reinitializing"),
    (7, "The recorder has no medium ready: status 7")])
def test_without_a_medium_no_key_does_anything(state, words):
    assert lacking(medium(state)) == dict.fromkeys(transport.KEYS, words)


def test_a_recorder_the_interface_has_not_reported_takes_no_key():
    unreported = "The interface has not reported its recorder"
    assert lacking({}) == dict.fromkeys(transport.KEYS, unreported)
    assert lacking({"/durec/commands": (1,), "/durec/numfiles": (3,)}) == dict.fromkeys(
        transport.KEYS, unreported)


def test_where_nothing_can_be_asked_of_the_interface_every_key_says_why():
    assert lacking(medium(5), "No interface") == dict.fromkeys(transport.KEYS, "No interface")
    assert lacking({}, "No interface") == dict.fromkeys(transport.KEYS, "No interface")


def test_a_record_needs_a_channel_that_is_marked_for_it():
    # The interface starts nothing where no channel is marked.
    unmarked = "No channel is marked for recording: mark one in the record view"
    assert {key: transport.lacks(medium(5), key, marked=False) for key in transport.KEYS} == {
        "previous": "", "stop": "The recorder stands still", "play": "", "record": unmarked,
        "next": "", "delete": ""}
    assert transport.lacks(medium(5, files=0, chosen=None), "record", marked=False) == unmarked
    # What stands in the key's way before that is said first.
    assert transport.lacks(medium(6), "record", marked=False) == "The recorder is recording"
    assert transport.lacks(medium(10), "record", marked=False) == FIRST
    assert transport.lacks(medium(0), "record", marked=False) == (
        "The recorder has no medium ready: No Media")
    assert transport.lacks(medium(5, commands=None), "record", marked=False) == OLD
    assert transport.lacks(medium(5), "record", "No interface", False) == "No interface"
    assert transport.view(medium(5), marked=False) == {
        "can_previous": True, "can_stop": False, "can_play": True, "can_record": False,
        "can_next": True, "can_delete": True, "pauses": False, "question": "", "answer": "",
        "answer_name": ""}


@pytest.mark.parametrize("commands", [None, 0, 2, "1"])
def test_a_backend_that_does_not_say_it_commands_takes_only_the_choice_of_a_file(commands):
    assert lacking(medium(5, commands=commands)) == {
        "previous": "", "stop": OLD, "play": OLD, "record": OLD, "next": "", "delete": OLD}
    assert lacking(medium(6, commands=commands)) == {
        "previous": FIRST, "stop": OLD, "play": OLD, "record": OLD, "next": FIRST, "delete": OLD}


def test_a_medium_without_files_can_only_record():
    assert lacking(medium(5, files=0, chosen=0)) == {
        "previous": "No other file to choose", "stop": "The recorder stands still",
        "play": "No file to play", "record": "", "next": "No other file to choose",
        "delete": "No file is chosen"}


def test_one_file_alone_has_no_other_to_choose():
    assert lacking(medium(5, files=1, chosen=0)) == {
        "previous": "No other file to choose", "stop": "The recorder stands still", "play": "",
        "record": "", "next": "No other file to choose", "delete": ""}


@pytest.mark.parametrize("chosen", [None, -1, 3, 4])
def test_delete_needs_a_chosen_file_of_the_list(chosen):
    lack = lacking(medium(5, chosen=chosen))
    assert lack["delete"] == "No file is chosen"
    # The interface plays the file it has chosen, whether it has said which or not.
    assert (lack["play"], lack["next"], lack["previous"]) == ("", "", "")


def test_a_list_whose_length_was_not_said_may_still_be_played():
    known = medium(5)
    del known["/durec/numfiles"]
    assert lacking(known) == {
        "previous": "No other file to choose", "stop": "The recorder stands still", "play": "",
        "record": "", "next": "No other file to choose", "delete": "No file is chosen"}


def test_ending_a_recording_and_deleting_a_file_are_asked_about_first():
    assert transport.question(medium(6), "stop") == (
        "Stop the recording?", "Stop", "Stop the recording")
    assert transport.question(medium(5), "delete") == (
        "Delete UCX_0007.wav from the medium?", "Delete", "Delete the file")
    assert transport.question(medium(5, chosen=0), "delete") == (
        "Delete UCX_0005.wav from the medium?", "Delete", "Delete the file")


@pytest.mark.parametrize(("state", "key"), [
    (10, "stop"), (11, "stop"), (5, "play"), (10, "play"), (11, "play"), (5, "record"),
    (5, "previous"), (5, "next")])
def test_every_other_command_goes_at_once(state, key):
    assert transport.question(medium(state), key) == ("", "", "")


def test_a_file_that_is_not_chosen_is_not_asked_about():
    assert transport.question(medium(5, chosen=None), "delete") == ("", "", "")
    assert transport.question(medium(5, chosen=3), "delete") == ("", "", "")


def test_a_file_the_interface_has_not_named_is_asked_about_by_its_number():
    known = medium(5, chosen=1)
    del known["/durec/name 1"]
    assert transport.question(known, "delete") == (
        "Delete File 2.wav from the medium?", "Delete", "Delete the file")
    assert transport.order(known, "delete") == Order(
        "/durec/delete", "i", (1,), "Asked the recorder to delete File 2")


def test_the_four_commands_go_out_as_the_backend_takes_them():
    assert transport.order(medium(5), "play") == Order(
        "/durec/play", "", (), "Asked the recorder to play")
    assert transport.order(medium(11), "play") == Order(
        "/durec/play", "", (), "Asked the recorder to play")
    # The interface has one command for play and pause.
    assert transport.order(medium(10), "play") == Order(
        "/durec/play", "", (), "Asked the recorder to pause")
    assert transport.order(medium(10), "stop") == Order(
        "/durec/stop", "", (), "Asked the recorder to stop")
    assert transport.order(medium(5), "record") == Order(
        "/durec/record", "", (), "Asked the recorder to record")
    assert transport.order(medium(5), "delete") == Order(
        "/durec/delete", "i", (2,), "Asked the recorder to delete UCX_0007")
    assert transport.order(medium(5, chosen=0), "delete") == Order(
        "/durec/delete", "i", (0,), "Asked the recorder to delete UCX_0005")


@pytest.mark.parametrize(("chosen", "key", "place", "name"), [
    (1, "next", 2, "UCX_0007"), (1, "previous", 0, "UCX_0005"),
    # Around the ends of the list.
    (2, "next", 0, "UCX_0005"), (0, "previous", 2, "UCX_0007"),
    # With none chosen, the first and the last.
    (None, "next", 0, "UCX_0005"), (None, "previous", 2, "UCX_0007"),
    (7, "next", 0, "UCX_0005"), (-1, "previous", 2, "UCX_0007")])
def test_the_file_before_and_the_file_after_are_chosen_by_their_place(chosen, key, place, name):
    assert transport.order(medium(5, chosen=chosen), key) == Order(
        "/durec/file", "i", (place,), "Asked the recorder for %s" % name)


def test_the_window_learns_which_keys_can_act_and_what_is_asked():
    assert transport.view(medium(5)) == {
        "can_previous": True, "can_stop": False, "can_play": True, "can_record": True,
        "can_next": True, "can_delete": True, "pauses": False, "question": "", "answer": "",
        "answer_name": ""}
    assert transport.view(medium(10)) == {
        "can_previous": False, "can_stop": True, "can_play": True, "can_record": False,
        "can_next": False, "can_delete": False, "pauses": True, "question": "", "answer": "",
        "answer_name": ""}
    assert transport.view(medium(6), asking="stop") == {
        "can_previous": False, "can_stop": True, "can_play": False, "can_record": False,
        "can_next": False, "can_delete": False, "pauses": False,
        "question": "Stop the recording?", "answer": "Stop",
        "answer_name": "Stop the recording"}
    assert transport.view(medium(5), "No interface", "delete") == {
        "can_previous": False, "can_stop": False, "can_play": False, "can_record": False,
        "can_next": False, "can_delete": False, "pauses": False,
        "question": "Delete UCX_0007.wav from the medium?", "answer": "Delete",
        "answer_name": "Delete the file"}
    # A question whose reason is gone is asked no longer.
    assert transport.view(medium(5), asking="stop")["question"] == ""


def after(known, key):
    return transport.answered(known, transport.order(known, key))


def test_the_example_s_recorder_plays_pauses_stops_and_records():
    stopped = {**medium(5), "/durec/position": (40,), "/durec/time": (12,)}
    playing = after(stopped, "play")
    assert playing == {**stopped, "/durec/status": (10, "Playing")}
    paused = after(playing, "play")
    assert paused == {**stopped, "/durec/status": (11, "Paused")}
    assert after(paused, "play") == playing
    assert after(playing, "stop") == {**stopped, "/durec/status": (5, "Stopped"),
                                      "/durec/position": (0,), "/durec/time": (0,)}
    assert after(stopped, "record") == {**stopped, "/durec/status": (6, "Recording"),
                                        "/durec/position": (0,), "/durec/time": (0,)}
    # What was known is left as it was.
    assert stopped["/durec/status"] == (5, "a name")


def test_the_example_s_recorder_chooses_a_file():
    assert after(medium(5), "next") == {**medium(5), "/durec/file": (0,)}
    assert after(medium(5), "previous") == {**medium(5), "/durec/file": (1,)}


def test_the_example_s_recorder_deletes_a_file_and_the_later_ones_move_up():
    assert after(medium(5, chosen=0), "delete") == {
        "/durec/status": (5, "a name"), "/durec/commands": (1,), "/durec/numfiles": (2,),
        "/durec/file": (0,),
        "/durec/name 0": (0, "UCX_0006"), "/durec/length 0": (0, 665),
        "/durec/samplerate 0": (0, 48000),
        "/durec/name 1": (1, "UCX_0007"), "/durec/channels 1": (1, 8)}
    # The last file gone, the one before it is chosen.
    assert after(medium(5), "delete") == {
        "/durec/status": (5, "a name"), "/durec/commands": (1,), "/durec/numfiles": (2,),
        "/durec/file": (1,),
        "/durec/name 0": (0, "UCX_0005"), "/durec/length 0": (0, 222),
        "/durec/name 1": (1, "UCX_0006"), "/durec/length 1": (1, 665),
        "/durec/samplerate 1": (1, 48000)}


def test_the_example_s_last_file_deleted_leaves_an_empty_list():
    known = {"/durec/status": (5, "Stopped"), "/durec/commands": (1,), "/durec/numfiles": (1,),
             "/durec/file": (0,), "/durec/name 0": (0, "ONLY"), "/durec/length 0": (0, 3)}
    assert after(known, "delete") == {
        "/durec/status": (5, "Stopped"), "/durec/commands": (1,), "/durec/numfiles": (0,),
        "/durec/file": (-1,)}

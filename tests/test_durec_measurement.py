"""What the recorder's commands of patch 0022 do on the device, held against the record of
2026-12-13.

The desktop app's recorder keys and its list of files were pressed before a UCX II with a
FAT32 medium and two inputs marked for recording. The record keeps what the app asked, the
register words the backend sent for it and what the interface said after each.
"""

import hashlib
import json

import pytest
from support import repo_file, shipped_manifest

NAME = ("tests", "data", "durec-commands-ucx2.json")
#: The registers of the interface's clock (hour and minute, then the date), of the
#: recorder's commands, of a delete and of the choice of a file.
CLOCK, DATE, COMMAND, DELETE, CHOICE = 0x3E08, 0x3E09, 0x3E9A, 0x3E9B, 0x3E9C


@pytest.fixture(scope="module")
def data():
    record = json.loads(repo_file(*NAME).read_text())
    assert record["running_backend"]["series_sha256"] == hashlib.sha256(
        shipped_manifest()).hexdigest()
    assert record["running_backend"]["matches_local_build"] is True
    assert record["hardware_used"] is True
    assert record["firmware"] == {"dsp_version": 36}
    return record


def said(step, path):
    return [args for name, args in step["said"] if name == path]


def test_each_of_the_nine_commands_ended_as_its_word(data):
    commands = [(step["asked"][0], step["asked"][1],
                 [word for word in step["wrote"] if word[0] not in (CLOCK, DATE)])
                for step in data["steps"]]
    assert commands == [
        ("/durec/record", [], [[COMMAND, 0x8122]]),
        ("/durec/stop", [], [[COMMAND, 0x8120]]),
        ("/durec/record", [], [[COMMAND, 0x8122]]),
        ("/durec/stop", [], [[COMMAND, 0x8120]]),
        ("/durec/file", [0], [[CHOICE, 0x8000]]),
        ("/durec/play", [], [[COMMAND, 0x8123]]),
        ("/durec/stop", [], [[COMMAND, 0x8121]]),
        ("/durec/delete", [0], [[DELETE, 0x8000]]),
        ("/durec/delete", [0], [[DELETE, 0x8000]]),
    ]


def test_a_record_sets_the_interface_s_clock_to_the_host_s_local_time_first(data):
    records = [step for step in data["steps"] if step["asked"][0] == "/durec/record"]
    assert len(records) == 2
    assert data["local_date"] == "2026-12-13"
    for step in records:
        hour, minute = (int(part) for part in step["local_time"].split(":"))
        assert step["wrote"][:2] == [[CLOCK, hour << 8 | minute], [DATE, 26 << 9 | 12 << 5 | 13]]
    # No other command touches the clock.
    assert sum(word[0] in (CLOCK, DATE) for step in data["steps"] for word in step["wrote"]) == 4


def test_the_interface_answers_each_command_with_the_state_it_asks_for(data):
    assert [said(step, "/durec/status") for step in data["steps"]] == [
        [[6, "Recording"]],
        [[5, "Stopped"]],
        [[6, "Recording"]],
        [[5, "Stopped"]],
        [],
        [[10, "Playing"]],
        [[5, "Stopped"]],
        [],
        [],
    ]
    # The first record of the run took the longest by far.
    assert data["steps"][0]["first_answer_ms"] == 907
    assert all(step["first_answer_ms"] < 500 for step in data["steps"][1:])
    # While it records the interface counts the seconds.
    assert data["ticks"]["time"][:7] == [0, 1, 2, 3, 4, 5, 6]


def test_a_recording_becomes_a_file_of_the_list_and_a_delete_takes_it_away(data):
    steps = data["steps"]
    assert [[args[0] for args in said(step, "/durec/numfiles")] for step in steps] == [
        [], [1], [], [2], [], [], [], [1, 2, 1], [0]]
    # Each take is named whole in the last of four reports, with the two marked inputs.
    assert said(steps[1], "/durec/name")[-1] == [0, "UFX01_00"]
    assert said(steps[3], "/durec/name")[-1] == [1, "UFX02_00"]
    assert said(steps[1], "/durec/channels") == [[0, 2]]
    assert said(steps[1], "/durec/samplerate") == [[0, 48000]]
    # The interface chooses the take it has just recorded, then the file a press asks for.
    assert said(steps[3], "/durec/file") == [[1]]
    assert steps[4]["said"] == [["/durec/file", [0]]]
    # After the delete of the first take the second is reported once more at its old place,
    # which makes the list two files long again, then at its new one.
    assert said(steps[7], "/durec/name")[-2:] == [[1, "UFX02_00"], [0, "UFX02_00"]]


def test_nothing_else_was_written_and_the_interface_was_left_as_it_was(data):
    assert data["marked_for_recording"]["words"] == [
        [0x0483, 1], [0x04C3, 1], [0x0483, 0], [0x04C3, 0]]
    # A refresh, and the backend's own write-back of the mix cells the interface reported.
    assert data["words_of_the_refresh"][0] == [0x3E04, 0x67CD]
    assert len(data["words_of_the_refresh"]) == 13
    assert sum(len(step["wrote"]) for step in data["steps"]) == 13
    assert data["register_words_in_all"] == 4 + 13 + 13
    assert data["medium"]["files_before"] == data["medium"]["files_after"] == 0
    assert data["restored"] is True
    assert data["final_read"] == {"paths": 2251, "differ": 0, "only_in_one": 0, "marks": [0, 0],
                                  "status": [5, "Stopped"], "numfiles": 0}

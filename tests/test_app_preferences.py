"""What the app keeps between two runs: the file, and what a board and
a desk get back from it. No session, no line and no window is involved.
"""

import json
from dataclasses import replace

import pytest
from app_session import NAME, dump
from support import short_directory

from oscmix_desk_app.board import Board
from oscmix_desk_app.preferences import Preferences, location, place
from oscmix_desk_app.reports import desk

OTHER = "Fireface UCX II (87654321)"
LOOK = {"show_rms": True, "two_rows": False, "record_view": False, "check_for_updates": True,
        "hold_seconds": 2.0}
#: Phones on 7/8, the second speakers on 3/4, SPDIF as the external
#: input, the second microphone for talkback.
ROOM = {"phones": 7, "speakerbout": 3, "extsource": 9, "talksource": 2,
        "extgain": -6.0, "talkdim": -20.0}


@pytest.fixture
def path():
    return short_directory() / "config" / "app" / "preferences.json"


def board():
    return Board(desk(dump()))


def written(path, look, rooms):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "view": look, "interfaces": rooms}))


def places(mixer):
    room = mixer.room
    return (room.phones, room.speakerbout, room.extsource, room.talksource,
            room.extgain, room.talkdim)


def test_the_file_is_in_the_users_configuration_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert location({"XDG_CONFIG_HOME": "/somewhere/config"}).as_posix() == (
        "/somewhere/config/oscmix-desk/app/preferences.json")
    home = (tmp_path / "home/.config/oscmix-desk/app/preferences.json").as_posix()
    assert location({}).as_posix() == home
    assert location({"XDG_CONFIG_HOME": "config"}).as_posix() == home
    assert location({"XDG_CONFIG_HOME": ""}).as_posix() == home


def test_nothing_is_written_until_something_is_set_and_then_what_was_set(path):
    kept, shown = Preferences(path), board()
    kept.apply_view(shown)
    kept.apply_room(shown.mixer, NAME)
    kept.keep(shown)
    kept.keep(shown, NAME)
    assert path.exists() is False
    shown.switch_option("rms")
    shown.pick_hold(3)
    kept.keep(shown)
    # The look was set; the interface's places stand beside it as they are.
    assert json.loads(path.read_text()) == {
        "version": 1,
        "view": {"show_rms": False, "two_rows": False, "record_view": False,
                 "check_for_updates": True,
                 "hold_seconds": 10.0},
        "interfaces": {NAME: {"phones": None, "speakerbout": None, "extsource": None,
                              "talksource": None, "extgain": 0.0, "talkdim": 0.0}}}
    shown.pick_phones(3)
    shown.assign_room("speakerbout", 1)
    shown.assign_room("extsource", 6)
    shown.assign_room("talksource", 1)
    shown.mixer.room = replace(shown.mixer.room, extgain=-6.0, talkdim=-20.0)
    kept.keep(shown, NAME)
    assert json.loads(path.read_text())["interfaces"] == {NAME: ROOM}
    assert sorted(found.name for found in path.parent.iterdir()) == ["preferences.json"]
    # The same again is no reason to write.
    path.unlink()
    kept.keep(shown, NAME)
    kept.keep(shown)
    assert path.exists() is False


def test_a_later_run_gets_back_what_was_kept(path):
    written(path, {"show_rms": False, "two_rows": True, "record_view": True,
                   "hold_seconds": 5.0}, {NAME: ROOM})
    kept, shown = Preferences(path), board()
    assert (shown.show_rms, shown.two_rows, shown.hold_seconds) == (True, False, 2.0)
    assert shown.record_view is False
    kept.apply_view(shown)
    assert (shown.show_rms, shown.two_rows, shown.hold_seconds) == (False, True, 5.0)
    assert shown.record_view is True
    assert places(shown.mixer) == (None, None, None, None, 0.0, 0.0)
    kept.apply_room(shown.mixer, NAME)
    assert places(shown.mixer) == (3, 1, 6, 1, -6.0, -20.0)
    # Another interface has places of its own: none so far.
    other = board()
    kept.apply_room(other.mixer, OTHER)
    assert places(other.mixer) == (None, None, None, None, 0.0, 0.0)
    # The four switches are never kept: nothing is on.
    room = shown.mixer.room
    assert (room.speakerb, room.extinput, room.mutefx, room.talkback) == (
        False, False, False, False)


def test_a_place_follows_its_channel_when_the_interface_links_another_way(path):
    written(path, LOOK, {NAME: ROOM})
    said = dump()
    # Outputs 1 and 2 stand alone now, and the two microphones are one pair.
    said.update({"/output/1/stereo": (0,), "/output/2/stereo": (0,),
                 "/input/1/stereo": (1,), "/input/2/stereo": (1,)})
    mixer = desk(said)
    Preferences(path).apply_room(mixer, NAME)
    # One strip more before the phones and the second speakers, one less
    # before SPDIF; no strip begins at the second microphone any more.
    assert places(mixer) == (4, 2, 5, None, -6.0, -20.0)


def test_a_value_the_app_could_not_have_written_is_passed_over(path):
    written(path, {"show_rms": "no", "two_rows": True, "hold_seconds": 3.0},
            {NAME: {"phones": "7", "speakerbout": True, "extsource": 9, "talksource": 2.0,
                    "extgain": 100.0, "talkdim": -20}})
    kept, shown = Preferences(path), board()
    kept.apply_view(shown)
    assert (shown.show_rms, shown.two_rows, shown.hold_seconds) == (True, True, 2.0)
    kept.apply_room(shown.mixer, NAME)
    assert places(shown.mixer) == (None, None, 6, None, 0.0, -20.0)
    for look, places_said in (([True], [7, 3]), ("all", "7"), (None, None),
                              ({"hold_seconds": True}, {"extgain": True}),
                              ({"hold_seconds": "5.0"}, {"talkdim": "-20"})):
        written(path, look, {NAME: places_said})
        kept, shown = Preferences(path), board()
        kept.apply_view(shown)
        kept.apply_room(shown.mixer, NAME)
        assert (shown.show_rms, shown.two_rows, shown.hold_seconds) == (True, False, 2.0)
        assert places(shown.mixer) == (None, None, None, None, 0.0, 0.0)


def test_a_place_kept_as_none_is_none():
    shown = board()
    shown.pick_phones(3)
    shown.assign_room("extsource", 6)
    place(shown.mixer, {"phones": None})
    # What the file does not name stays as it is.
    assert places(shown.mixer) == (None, None, 6, None, 0.0, 0.0)


def test_a_file_that_cannot_be_read_says_nothing_and_is_written_whole_again(path):
    path.parent.mkdir(parents=True)
    good = {"version": 1, "view": {**LOOK, "two_rows": True}, "interfaces": {}}
    for bad in ("", "{", "[]", json.dumps({**good, "version": 2}),
                json.dumps({"version": 1, "view": LOOK}),
                json.dumps({"version": 1, "interfaces": {}}),
                json.dumps({**good, "interfaces": []})):
        path.write_text(bad)
        kept, shown = Preferences(path), board()
        kept.apply_view(shown)
        assert shown.two_rows is False, bad
        shown.switch_option("two-rows")
        kept.keep(shown)
        assert json.loads(path.read_text()) == good, bad


def test_what_is_kept_for_other_interfaces_stays_in_the_file(path):
    theirs = {"phones": 1, "anything": "else"}
    written(path, LOOK, {OTHER: theirs})
    kept, shown = Preferences(path), board()
    kept.apply_view(shown)
    kept.apply_room(shown.mixer, NAME)
    shown.pick_phones(3)
    kept.keep(shown, NAME)
    said = json.loads(path.read_text())["interfaces"]
    assert said[OTHER] == theirs
    assert said[NAME]["phones"] == 7

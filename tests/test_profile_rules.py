"""Which desk a profile's name stands for, how two desks compare, and what a capture leaves behind.

test_profiles.py proves a switch and its outcomes, test_strict_config.py the strict refusal of a
switch. Here the same strictness holds for looking at desks, and a stored capture is held to the
interface it was taken from.
"""

import os
import tempfile

import pytest
from support import write_config

from oscmix_desk import profiles
from oscmix_desk.errors import ConfigError
from oscmix_desk.outcome import APPLIED_UNVERIFIED, REFUSED
from oscmix_desk.profiles import MAIN_DESK

ROUTE = "[route:main]\nplayback = 1/2\noutput = 1/2\n"
#: A section of some later version: a warning by default, a refusal in strict mode.
LATER = "[someday]\nvalue = 1\n"


@pytest.fixture
def desks(tmp_path):
    """routing.conf, and profiles written by ``desks(name=text)``; the main desk's path."""
    def write(main=ROUTE, **named):
        for name, text in named.items():
            write_config(tmp_path / "profiles" / (name + ".conf"), text)
        return write_config(tmp_path / "routing.conf", main)
    return write


@pytest.mark.parametrize("files", [{"main": ROUTE + LATER, "other": ROUTE},
                                   {"main": ROUTE, "other": ROUTE + LATER}],
                         ids=["main desk", "profile"])
def test_a_strict_comparison_refuses_what_a_strict_switch_would(desks, files):
    path = desks(**files)
    assert profiles.compare_desks(MAIN_DESK, "other", path) == []
    with pytest.raises(ConfigError, match="someday"):
        profiles.compare_desks(MAIN_DESK, "other", path, strict=True)


def test_the_strict_list_marks_a_profile_a_strict_switch_would_refuse(desks):
    path = desks(later=LATER + ROUTE, plain=ROUTE)
    assert [line for line in profiles.describe_profiles(path) if "BROKEN" in line] == []
    (broken,) = [line for line in profiles.describe_profiles(path, strict=True)
                 if "BROKEN" in line]
    assert broken.startswith("later ")


def test_a_strict_profile_is_refused_without_a_main_desk_too(desks, tmp_path):
    desks(later=LATER + ROUTE).unlink()
    main = tmp_path / "routing.conf"
    assert len(profiles.load_profile("later", main).routes) == 1
    with pytest.raises(ConfigError, match="someday"):
        profiles.load_profile("later", main, strict=True)


@pytest.mark.parametrize("with_main", [True, False])
def test_a_profile_cannot_say_how_the_session_keeps_the_desk(desks, tmp_path, with_main):
    """`[desk] enforce` is routing.conf's, whether there is one or not."""
    path = desks(watchful="[desk]\nenforce = watch\n" + ROUTE)
    if not with_main:
        path.unlink()
    with pytest.raises(ConfigError, match="enforce"):
        profiles.load_profile("watchful", tmp_path / "routing.conf")


def test_the_check_names_the_main_desk_s_fault_before_a_profile_s(desks):
    path = desks(ROUTE + LATER, broken="[route:x]\nplayback = 1\n")
    with pytest.raises(ConfigError) as refused:
        profiles.check_configurations(path)
    assert str(refused.value).startswith("%s: " % path)


def test_registers_are_compared_in_the_order_of_the_channels(desks):
    path = desks("[output:2]\nvolume = -1\n[output:10]\nvolume = -1\n",
                 other="[output:2]\nvolume = -2\n[output:10]\nvolume = -2\n")
    assert profiles.compare_desks(MAIN_DESK, "other", path) == [
        "/output/2/volume: -1.0 -> -2.0", "/output/10/volume: -1.0 -> -2.0"]


def test_a_base_s_route_is_held_more_loosely_than_the_desk_s_own(desks):
    """Both desks play 1/2 on output 1/2 at 0 dB; only one of them insists on it."""
    path = desks("[desk]\nbase = daw\n", other="[desk]\nbase = daw\n" + ROUTE)
    lines = profiles.compare_desks(MAIN_DESK, "other", path)
    assert "/mix/1/playback/1: 0.0 0 -> 0.0 0 (policy remember -> pin)" in lines


def test_a_restore_accepts_what_a_start_accepts(desks, recording_backend):
    """An ignored section of routing.conf is a warning, for the way back to it as well."""
    outcome = profiles.restore_main(desks(ROUTE + LATER), recording_backend, verify=False)
    assert outcome.state == APPLIED_UNVERIFIED
    assert recording_backend.sent


def test_a_restore_without_any_main_desk_names_the_file_it_looked_for(monkeypatch):
    monkeypatch.setattr(profiles, "discover_config_path", lambda: None)
    outcome = profiles.restore_main()
    assert (outcome.state, outcome.name) == (REFUSED, "routing.conf")


def test_a_capture_is_held_to_the_interface_of_its_own_desk(desks):
    """An 802 has an output 30, the UCX II of the defaults has none."""
    path = desks("[device]\nname = Fireface 802\n")
    captured = "[route:last]\nplayback = 1/2\noutput = 29/30\n"
    stored = profiles.save_capture("evening", captured, path)
    assert stored.read_text() == captured
    with pytest.raises(ConfigError, match="would not load"):
        profiles.save_capture("late", captured.replace("30", "32").replace("29", "31"), path)


def test_the_first_capture_makes_a_folder_no_one_else_may_write(desks, monkeypatch):
    """Whatever the umask of the shell it runs in. The unfinished file stands beside the
    profile, since a link cannot cross to another file system."""
    path = desks()
    monkeypatch.setattr(tempfile, "tempdir", str(path.parent / "nowhere"))
    before = os.umask(0)
    try:
        stored = profiles.save_capture("evening", ROUTE, path)
    finally:
        os.umask(before)
    assert stored.parent.stat().st_mode & 0o777 == 0o755
    assert [entry.name for entry in stored.parent.iterdir()] == ["evening.conf"]

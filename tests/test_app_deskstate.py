"""The desk against the interface: which desk is in effect, and how the
interface holds each register it declares. No window is involved."""

import os

import pytest

from oscmix_desk.config import load_config
from oscmix_desk.devices import device_for_name
from oscmix_desk.registers import register_at
from oscmix_desk_app import demo, deskexample, deskstate
from oscmix_desk_app.deskstate import DeskFiles, judge, shown

UCX2 = device_for_name("Fireface UCX II")

#: What an interface says of the example desk's registers, written out: the
#: two output pairs linked, the microphones not, the monitors 2 dB below
#: the desk, the vocal 3 dB lower on the phones, AutoSet on the vocal's
#: gain, hi-z on the guitar, the second pair of outputs at +4dBu.
SAID = {
    "/output/1/stereo": (1,), "/output/7/stereo": (1,), "/input/1/stereo": (0,),
    "/output/1/volume": (-12.0,), "/output/2/volume": (-12.0,),
    "/mix/7/input/1": (-3.0, 0),
    "/input/1/gain": (32.0,), "/input/1/autoset": (1,),
    "/input/3/hi-z": (1,), "/output/3/reflevel": (0,),
}


def desk(tmp_path, text):
    path = tmp_path / "routing.conf"
    path.write_text("[device]\nname = Fireface UCX II\n\n" + text)
    return load_config(path)


def lines(judged):
    return [(line.path, line.group, line.desk, line.device, line.state) for line in judged]


def test_every_register_of_the_example_desk_is_judged_in_the_order_an_apply_writes():
    judged = judge(deskexample.example().config, SAID)
    assert lines(judged) == [
        ("/playback/1/stereo", "links", "1", "-", "never"),
        ("/output/1/stereo", "links", "1", "1", "matches"),
        ("/output/7/stereo", "links", "1", "1", "matches"),
        ("/input/1/stereo", "links", "1", "0", "pin"),
        ("/mix/1/playback/1", "mix matrix", "0.0 C", "-", "never"),
        ("/output/1/volume", "mix matrix", "-10.0", "-12.0", "remember"),
        ("/output/2/volume", "mix matrix", "-10.0", "-12.0", "remember"),
        ("/mix/7/playback/1", "mix matrix", "-4.0 C", "-", "never"),
        ("/mix/7/input/1", "mix matrix", "-6.0 C", "-3.0 C", "pin"),
        ("/input/1/gain", "channel and global state", "40.0", "32.0", "autoset"),
        ("/input/3/hi-z", "channel and global state", "on", "on", "matches"),
        ("/output/3/reflevel", "channel and global state", "+13dBu", "+4dBu", "pin"),
    ]
    assert [line.pinned for line in judged] == [
        True, True, True, True, True, False, False, True, True, True, True, True]


def test_a_gain_differs_as_pinned_once_autoset_is_off():
    said = {**SAID, "/input/1/autoset": (0,)}
    gain = next(line for line in judge(deskexample.example().config, said)
                if line.path == "/input/1/gain")
    assert (gain.state, gain.pinned) == ("pin", True)


def test_of_what_is_never_reported_the_value_written_last_is_judged(tmp_path):
    config = desk(tmp_path, "[input:1]\nname = Vocal\n\n[input:3]\nname = Bass\n\n"
                            "[input:4]\nname = Keys\n\n[output:1]\nloopback = on\n\n"
                            "[output:3]\nreflevel = +4dBu\n")
    judged = judge(config, SAID, written={
        "/input/1/name": ("Guitar",), "/input/3/name": ("Bass",), "/output/1/loopback": (0,),
        # What the interface reports is judged by its report.
        "/output/3/reflevel": (2,)})
    assert [(line.path, line.desk, line.device, line.state) for line in judged] == [
        ("/input/1/name", "Vocal", "Guitar", "written"),
        ("/input/3/name", "Bass", "Bass", "never"),
        ("/input/4/name", "Keys", "-", "never"),
        ("/output/1/loopback", "on", "off", "written"),
        ("/output/3/reflevel", "+4dBu", "+4dBu", "matches")]


def test_a_register_the_interface_did_not_report_is_missing(tmp_path):
    said = {key: value for key, value in SAID.items() if key != "/input/3/hi-z"}
    hiz = next(line for line in judge(deskexample.example().config, said)
               if line.path == "/input/3/hi-z")
    assert (hiz.desk, hiz.device, hiz.state) == ("on", "-", "missing")


def test_a_volume_the_desk_pins_differs_as_pinned(tmp_path):
    config = desk(tmp_path, "[route:main]\nplayback = 1/2\noutput = 1/2\nlevel = 0.0\n"
                            "volume = -10.0\n\n[pin]\noutput.volume = pin\n")
    volume = next(line for line in judge(config, SAID) if line.path == "/output/1/volume")
    assert (volume.state, volume.pinned) == ("pin", True)


def test_before_a_read_nothing_is_known_of_the_interface():
    judged = judge(deskexample.example().config, SAID, read=False)
    assert {line.state for line in judged} == {"unread"}
    assert {line.device for line in judged} == {"-"}
    assert judged[4].desk == "0.0 C"


def test_a_desk_that_declares_nothing_has_no_line(tmp_path):
    assert judge(desk(tmp_path, ""), SAID) == ()


def test_the_example_desk_shows_every_kind_of_difference_against_the_example_interface():
    board = demo.demo_board()
    found = deskstate.counts(judge(deskexample.example().config, demo.demo_said(board)))
    assert found == {"matches": 3, "autoset": 1, "remember": 2, "pin": 3, "missing": 0,
                     "written": 0, "never": 3, "unread": 0}


@pytest.mark.parametrize(("path", "args", "words"), [
    ("/input/3/hi-z", (0,), "off"),
    ("/input/3/hi-z", (2,), "2"),
    ("/output/3/reflevel", (2,), "+19dBu"),
    ("/output/3/reflevel", (7,), "7"),
    ("/mix/1/input/3", (-12.5, -30), "-12.5 L30"),
    ("/mix/1/input/3", (float("-inf"), 100), "-inf R100"),
    ("/output/1/volume", (0.0,), "0.0"),
    ("/output/1/volume", (-3.25,), "-3.25"),
    ("/output/1/volume", None, "-"),
])
def test_a_value_is_shown_as_the_desk_writes_it(path, args, words):
    assert shown(args, register_at(UCX2, path)) == words


def found_in(tmp_path):
    return DeskFiles(lambda: tmp_path / "routing.conf").current


MAIN = "[device]\nname = Fireface UCX II\n\n[input:3]\nhi-z = true\n"
TRACKING = "[device]\nname = Fireface UCX II\n\n[input:3]\nhi-z = false\n"


def test_the_desk_in_effect_is_routing_conf_or_the_remembered_profile(tmp_path):
    current = found_in(tmp_path)
    (tmp_path / "routing.conf").write_text(MAIN)
    first = current()
    assert (first.name, first.where, first.note) == (
        "routing.conf", str(tmp_path / "routing.conf"), "")
    assert [line.desk for line in judge(first.config, {})] == ["on"]
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "tracking.conf").write_text(TRACKING)
    (tmp_path / "active-profile").write_text("tracking\n")
    second = current()
    assert (second.name, second.where, second.note) == (
        "tracking", str(tmp_path / "profiles" / "tracking.conf"), "")
    assert [line.desk for line in judge(second.config, {})] == ["off"]


def test_the_files_are_read_again_only_when_one_changed(tmp_path):
    current = found_in(tmp_path)
    (tmp_path / "routing.conf").write_text(MAIN)
    first = current()
    assert current() is first
    # Another size: the file is read again.
    (tmp_path / "routing.conf").write_text(MAIN + "\n")
    second = current()
    assert second is not first
    # The same size, written later.
    stat = os.stat(tmp_path / "routing.conf")
    os.utime(tmp_path / "routing.conf", ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    assert current() is not second


def test_a_remembered_profile_that_does_not_load_leaves_routing_conf_and_says_so(tmp_path):
    current = found_in(tmp_path)
    (tmp_path / "routing.conf").write_text(MAIN)
    (tmp_path / "active-profile").write_text("tracking\n")
    found = current()
    assert (found.name, found.note) == (
        "routing.conf",
        "The remembered profile tracking cannot be used; the service applies routing.conf")


def test_a_desk_that_cannot_be_read_says_why(tmp_path):
    current = found_in(tmp_path)
    (tmp_path / "routing.conf").write_text("[device]\nname = Fireface UCX II\n\n[input:3]\n"
                                           "hi-z = maybe\n")
    found = current()
    assert found.config is None
    assert found.note.startswith("The desk cannot be read: [input:3] hi-z")


def test_with_no_routing_conf_there_is_no_desk():
    found = DeskFiles(lambda: None).current()
    assert found.config is None
    assert found.note == (
        "There is no routing.conf yet: Create routing.conf in the window Desk files makes one")


def test_the_example_desk_is_no_file():
    found = deskexample.example()
    assert (found.name, found.where) == ("routing.conf", "Example desk (not a file)")
    assert found.config.device_name == "Fireface UCX II"


def test_the_desks_are_routing_conf_and_its_profiles_each_read_as_a_switch_reads_it(tmp_path):
    files = DeskFiles(lambda: tmp_path / "routing.conf")
    (tmp_path / "routing.conf").write_text(MAIN)
    assert files.names() == ["routing.conf"]
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "tracking.conf").write_text(TRACKING)
    (tmp_path / "profiles" / "broken.conf").write_text("[input:3]\nhi-z = maybe\n")
    assert files.names() == ["routing.conf", "broken", "tracking"]
    main, tracking = files.named("routing.conf"), files.named("tracking")
    assert (main.name, main.where, [line.desk for line in judge(main.config, {})]) == (
        "routing.conf", str(tmp_path / "routing.conf"), ["on"])
    assert (tracking.name, tracking.where, [line.desk for line in judge(tracking.config, {})]) == (
        "tracking", str(tmp_path / "profiles" / "tracking.conf"), ["off"])
    broken = files.named("broken")
    assert (broken.config, broken.where) == (None, str(tmp_path / "profiles" / "broken.conf"))
    assert broken.note.startswith("The desk cannot be read: [input:3] hi-z")
    assert DeskFiles(lambda: None).names() == []
    assert DeskFiles(lambda: None).named("tracking").note == (
        "There is no routing.conf yet: Create routing.conf in the window Desk files makes one")


def test_the_example_has_a_profile_too():
    late = deskexample.example("late")
    assert (late.name, late.where) == ("late", "Example desk (not a file)")
    assert [line.path for line in judge(late.config, {})][-2:] == [
        "/output/2/volume", "/mix/7/playback/1"]

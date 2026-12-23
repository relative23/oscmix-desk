"""One value of a desk file set to what the interface holds: the key's
value changes, every other byte stays, and nothing reaches the file that
does not load as the same desk holding that value."""

import os
import tempfile
from pathlib import Path

import pytest
from support import signed

from oscmix_desk import deskedit
from oscmix_desk.config import load_config
from oscmix_desk.deskedit import Place, save_live
from oscmix_desk.errors import ConfigError
from oscmix_desk.reconcile import desired

ROUTING = """\
# The desk of the studio.
[device]
name = Fireface UCX II

[route:main]
playback = 1/2
output = 1/2
level = 0.0
volume = -12.0

[input:1]
Gain = 40.0   ; the vocal

[input: 3]
hi-z: true

[output:3]
reflevel = +13dBu

[eq:input:3]
enabled = true
band1freq = 80   # low

[echo]
enabled = true
"""

LATE = """\
[route:main]
playback = 1/2
output = 1/2
level = -6.0

[input:1]
gain = 20.0
"""


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "late.conf").write_text(LATE)
    path = tmp_path / "routing.conf"
    path.write_text(ROUTING)
    return path


def _changed(before: str, after: str) -> list[tuple[str, str]]:
    """The lines that differ, as pairs; the count of lines is the same."""
    old, new = before.splitlines(keepends=True), after.splitlines(keepends=True)
    assert len(old) == len(new)
    return [(one, other) for one, other in zip(old, new, strict=True) if one != other]


@pytest.mark.parametrize(("path", "args", "place", "values", "line", "now"), [
    ("/input/1/gain", (30.0,), Place("input:1", "gain"), ("40.0", "30.0"),
     "Gain = 40.0   ; the vocal\n", "Gain = 30.0   ; the vocal\n"),
    ("/input/3/hi-z", (0,), Place("input:3", "hi-z"), ("true", "false"), "hi-z: true\n",
     "hi-z: false\n"),
    ("/output/3/reflevel", (0, "+4dBu"), Place("output:3", "reflevel"), ("+13dBu", "+4dBu"),
     "reflevel = +13dBu\n", "reflevel = +4dBu\n"),
    ("/output/3/reflevel", (2,), Place("output:3", "reflevel"), ("+13dBu", "+19dBu"),
     "reflevel = +13dBu\n", "reflevel = +19dBu\n"),
    ("/input/3/eq/band1freq", (120.0,), Place("eq:input:3", "band1freq"), ("80", "120"),
     "band1freq = 80   # low\n", "band1freq = 120   # low\n"),
    ("/input/3/eq", (0,), Place("eq:input:3", "enabled"), ("true", "false"),
     "enabled = true\n", "enabled = false\n"),
    ("/echo", (0,), Place("echo", "enabled"), ("true", "false"), "enabled = true\n",
     "enabled = false\n"),
])
def test_one_key_takes_the_reported_value(desk: Path, path: str, args: tuple, place: Place,
                                          values: tuple, line: str, now: str) -> None:
    saved = save_live(path, args, None, desk)
    assert (saved.file, saved.place, (saved.before, saved.after)) == (desk, place, values)
    assert _changed(ROUTING, desk.read_text()) == [(line, now)]
    assert sorted(os.listdir(desk.parent)) == ["profiles", "routing.conf"]


@pytest.mark.parametrize(("section", "path", "tags", "args", "before", "now"), [
    ("input:7", "/input/7/name", "s", ("Room 2",), "name = Room  ; ours", "Room 2"),
    ("output:7", "/output/7/loopback", "i", (1,), "loopback = false", "true"),
])
def test_a_value_the_interface_never_reports_is_saved_as_it_was_written_last(
        desk: Path, section: str, path: str, tags: str, args: tuple, before: str,
        now: str) -> None:
    text = "%s\n[%s]\n%s\n" % (ROUTING, section, before)
    desk.write_text(text)
    save_live(path, args, None, desk)
    option, _, value = before.partition(" = ")
    old = value.split("  ;")[0]
    assert desk.read_text() == text.replace(
        "[%s]\n%s = %s" % (section, option, old), "[%s]\n%s = %s" % (section, option, now))
    found = [entry for entry in desired(load_config(desk)) if entry.path == path]
    assert [(entry.tags, entry.args) for entry in found] == [(tags, args)]


def test_a_profile_is_written_and_routing_conf_is_not(desk: Path) -> None:
    saved = save_live("/input/1/gain", (25.0,), "late", desk)
    assert saved.file == desk.parent / "profiles" / "late.conf"
    assert (saved.before, saved.after) == ("20.0", "25.0")
    assert _changed(LATE, saved.file.read_text()) == [("gain = 20.0\n", "gain = 25.0\n")]
    assert desk.read_text() == ROUTING


def test_line_ends_mode_and_a_link_are_kept(desk: Path) -> None:
    real = desk.parent / "studio.conf"
    real.write_bytes(ROUTING.replace("\n", "\r\n").encode())
    real.chmod(0o640)
    desk.unlink()
    desk.symlink_to("studio.conf")
    save_live("/output/3/reflevel", (2, "+19dBu"), None, desk)
    assert desk.is_symlink()
    assert os.readlink(desk) == "studio.conf"
    assert real.read_bytes() == ROUTING.replace("\n", "\r\n").replace(
        "reflevel = +13dBu", "reflevel = +19dBu").encode()
    assert real.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize(("path", "args", "said"), [
    ("/mix/1/playback/1", (-3.0, 0),
     "/mix/1/playback/1 is made by the route main, not by a key of the file"),
    ("/output/1/volume", (-20.0,),
     "/output/1/volume is made by the route main, not by a key of the file"),
    ("/input/2/gain", (10.0,), "/input/2/gain is not declared by this desk"),
    ("/output/3/reflevel", (1, "+4dBu"),
     ("the interface's value of /output/3/reflevel cannot be written: enum name disagrees "
      "with its wire value")),
])
def test_what_no_key_declares_is_refused(desk: Path, path: str, args: tuple,
                                         said: str) -> None:
    with pytest.raises(ConfigError) as refused:
        save_live(path, args, None, desk)
    assert str(refused.value) == said
    assert desk.read_text() == ROUTING
    assert sorted(os.listdir(desk.parent)) == ["profiles", "routing.conf"]


def test_a_name_the_file_would_cut_and_a_muted_half_of_a_pair_are_refused(desk: Path) -> None:
    text = (ROUTING + "\n[input:7]\nname = Room\n\n[playback:7]\nmute = true\n"
                      "\n[playback:8]\nmute = true\n")
    desk.write_text(text)
    with pytest.raises(ConfigError, match="a # or ; after a space begins a comment in the file"):
        save_live("/input/7/name", ("Room #2",), None, desk)
    with pytest.raises(ConfigError, match="playback 7/8 mute values must agree"):
        save_live("/playback/7/mute", (0,), None, desk)
    assert desk.read_text() == text


def test_a_file_that_would_not_hold_the_value_after_the_edit_stays_as_it_is(
        desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = ROUTING + "\n[input:7]\nname = Room\n"
    desk.write_text(text)
    monkeypatch.setattr(deskedit, "edited", signed(
        deskedit.edited, body=lambda: (text.replace("Room", "Rooms"), "Room")))
    with pytest.raises(ConfigError):
        save_live("/input/7/name", ("Hall",), None, desk)
    assert desk.read_text() == text


def test_what_the_base_makes_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "routing.conf"
    path.write_text("[desk]\nbase = straight-playback\n\n[input:1]\ngain = 40.0\n")
    with pytest.raises(ConfigError) as refused:
        save_live("/mix/3/playback/3", (-3.0, 0), None, path)
    assert str(refused.value) == ("/mix/3/playback/3 is made by the desk's base ([desk] base = "
                                  "straight-playback), not by a key of the file")
    assert save_live("/input/1/gain", (30.0,), None, path).after == "30.0"


@pytest.mark.parametrize(("text", "path", "said"), [
    # A later route wins a register two routes write, as in the apply.
    (("[route:first]\nplayback = 1/2\noutput = 1/2\nlevel = 0.0\n\n"
      "[route:second]\nplayback = 1/2\noutput = 1/2\nlevel = -6.0\n"),
     "/mix/1/playback/1", "the route second"),
    # A route of the desk wins a link over the base's route of the same pair.
    ("[desk]\nbase = daw\n\n[route:mics]\ninput = 1/2\noutput = 3/4\nlevel = -3.0\n",
     "/output/3/stereo", "the route mics"),
])
def test_the_route_that_makes_a_value_is_named(tmp_path: Path, text: str, path: str,
                                               said: str) -> None:
    desk = tmp_path / "routing.conf"
    desk.write_text(text)
    with pytest.raises(ConfigError) as refused:
        save_live(path, (0,), None, desk)
    assert str(refused.value) == "%s is made by %s, not by a key of the file" % (path, said)


def test_a_file_that_changed_meanwhile_is_left_alone(desk: Path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    loaded = deskedit.load_config

    def load(path: Path) -> object:
        if path.name.startswith(".routing.conf-"):
            with open(desk, "a") as stream:
                stream.write("# a hand\n")
        return loaded(path)

    monkeypatch.setattr(deskedit, "load_config", load)
    with pytest.raises(ConfigError, match="changed while it was edited; nothing written"):
        save_live("/input/1/gain", (30.0,), None, desk)
    assert desk.read_text() == ROUTING + "# a hand\n"
    assert sorted(os.listdir(desk.parent)) == ["profiles", "routing.conf"]


@pytest.mark.parametrize(("fault", "said"), [
    (lambda text, place, value, edit=deskedit.edited: edit(text, place, "loud"),
     "nothing written: [input:1] gain: 'loud' is not a number"),
    (lambda text, place, value: (text.replace("40.0", "30.0").replace("+13dBu", "+4dBu"),
                                 "40.0"),
     "nothing written: the edit would change more of the desk than /input/1/gain"),
    (lambda text, place, value: (text, "40.0"),
     ("nothing written: the edited desk would not hold the interface's value of "
      "/input/1/gain")),
    # A key turned into a comment declares nothing: the desk would not hold the value.
    (lambda text, place, value: (text.replace("Gain = 40.0", "# Gain = 30.0"), "40.0"),
     ("nothing written: the edited desk would not hold the interface's value of "
      "/input/1/gain")),
])
def test_an_edit_that_is_not_the_one_asked_for_is_not_written(
        desk: Path, monkeypatch: pytest.MonkeyPatch, fault: object, said: str) -> None:
    monkeypatch.setattr(deskedit, "edited", fault)
    with pytest.raises(ConfigError) as refused:
        save_live("/input/1/gain", (30.0,), None, desk)
    assert str(refused.value).startswith(said)
    assert desk.read_text() == ROUTING
    assert sorted(os.listdir(desk.parent)) == ["profiles", "routing.conf"]


def test_a_key_outside_its_section_is_not_taken(tmp_path: Path) -> None:
    text = "[input:2]\ngain = 10.0\n\n[input:1]\n  # gain = 50.0\ngain = 40.0\n"
    assert deskedit.edited(text, Place("input:1", "gain"), "30.0") == (
        "[input:2]\ngain = 10.0\n\n[input:1]\n  # gain = 50.0\ngain = 30.0\n", "40.0")
    with pytest.raises(ConfigError, match=r"\[input:4\] gain was not found in the file"):
        deskedit.edited(text, Place("input:4", "gain"), "30.0")


def test_a_comment_mark_inside_a_value_is_part_of_it() -> None:
    # As the service's parser reads it: a mark begins a comment only after a space.
    assert deskedit.edited("[echo]\nnote = a#b ; c\n", Place("echo", "note"), "z") == (
        "[echo]\nnote = z ; c\n", "a#b")


def test_a_profile_that_would_not_load_as_a_profile_is_not_written(desk: Path) -> None:
    profile = desk.parent / "profiles" / "late.conf"
    profile.write_text("[device]\nusb-id = 1234:5678\n\n" + LATE)
    with pytest.raises(ConfigError, match="names another backend or interface"):
        save_live("/input/1/gain", (25.0,), "late", desk)
    assert profile.read_text() == "[device]\nusb-id = 1234:5678\n\n" + LATE


def test_a_continued_value_is_not_taken_for_a_key() -> None:
    text = "[echo]\nnote = one\n  gain = 3\ngain = 4\n"
    assert deskedit.edited(text, Place("echo", "gain"), "5") == (
        "[echo]\nnote = one\n  gain = 3\ngain = 5\n", "4")


def test_without_routing_conf_nothing_is_written(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read"):
        save_live("/input/1/gain", (30.0,), None, tmp_path / "routing.conf")


@pytest.mark.parametrize(("text", "after"), [
    # Indented throughout, the first line and a key right under its section included.
    ("  [input:1]\n  gain = 40.0\n", "  [input:1]\n  gain = 30.0\n"),
    ("[input:1]\n    gain = 40.0\n", "[input:1]\n    gain = 30.0\n"),
    # A comment at the start of a line is no key that the line under it could continue.
    ("[input:1]\n#the = vocal\n  gain = 40.0\n", "[input:1]\n#the = vocal\n  gain = 30.0\n"),
    # A comment needs a space before its mark, not after it.
    ("[input:1]\ngain = 40.0 ;vocal\n", "[input:1]\ngain = 30.0 ;vocal\n"),
])
def test_a_desk_written_another_way_keeps_its_way(tmp_path: Path, text: str, after: str) -> None:
    path = tmp_path / "routing.conf"
    path.write_text(text)
    assert save_live("/input/1/gain", (30.0,), None, path).before == "40.0"
    assert path.read_text() == after


def test_a_profile_with_a_section_of_a_later_version_can_still_be_edited(desk: Path) -> None:
    profile = desk.parent / "profiles" / "late.conf"
    profile.write_text(LATE + "\n[someday]\nvalue = 1\n")
    save_live("/input/1/gain", (25.0,), "late", desk)
    assert "gain = 25.0" in profile.read_text()


def test_an_edit_that_would_change_a_setting_without_a_channel_is_not_written(
        desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def too_much(text: str, _place: Place, _value: str) -> tuple[str, str]:
        head, tail = text.rsplit("enabled = true", 1)
        return head.replace("40.0", "30.0") + "enabled = false" + tail, "40.0"

    monkeypatch.setattr(deskedit, "edited", too_much)
    with pytest.raises(ConfigError, match="nothing written"):
        save_live("/input/1/gain", (30.0,), None, desk)
    assert desk.read_text() == ROUTING


def test_the_unfinished_file_stands_beside_the_desk(desk: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """A rename cannot cross to another file system, so the temporary folder is no place."""
    monkeypatch.setattr(tempfile, "tempdir", str(desk.parent / "nowhere"))
    save_live("/input/1/gain", (30.0,), None, desk)
    assert "Gain = 30.0   ; the vocal" in desk.read_text()


@pytest.mark.parametrize(("path", "args", "spelled"), [
    ("/input/1/gain", (30.100000381469727,), "gain = 30.1"),
    ("/output/3/volume", (-12.300000190734863,), "volume = -12.3"),
])
def test_a_reported_value_is_saved_in_the_step_the_register_has(
        tmp_path: Path, path: str, args: tuple, spelled: str) -> None:
    """The interface reports a Float32; the file spells it, and still holds what was reported."""
    desk = tmp_path / "routing.conf"
    desk.write_text("[input:1]\ngain = 40.0\n[output:3]\nvolume = -20.0\n")
    save_live(path, args, None, desk)
    assert spelled in desk.read_text().splitlines()

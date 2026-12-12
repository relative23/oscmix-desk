"""The desk's files edited as text: what an edit comes to, and its save."""

import os
import stat

import pytest

from oscmix_desk.deskfiles import changed, check_edit, desk_file, open_file, save_edit
from oscmix_desk.errors import ConfigError

MAIN = "[device]\nname = Fireface UCX II\nusb-id = 2a39:3fd9\n\n[output:3]\nvolume = -10.0\n"
BARE = "[device]\nname = Fireface UCX II\n"
LATE = "[output:3]\nvolume = -30.0\n"


@pytest.fixture
def desk(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text(MAIN)
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "late.conf").write_text(LATE)
    return path


def profile(desk, name, text):
    (desk.parent / "profiles" / ("%s.conf" % name)).write_text(text)


def test_an_edit_that_loads_names_every_desk_that_loads_with_it(desk):
    verdict = check_edit(None, MAIN.replace("-10.0", "-12.0"), desk)
    assert verdict.refusal == ""
    assert verdict.desks == ("routing.conf", "profiles/late.conf")
    assert (verdict.ignored, verdict.broken) == ("", ())
    assert desk.read_text() == MAIN, "a check writes nothing"


def test_an_edit_of_a_profile_is_held_against_that_profile_alone(desk):
    profile(desk, "other", LATE)
    assert check_edit("late", "[output:3]\nvolume = -31.0\n", desk).desks == (
        "profiles/late.conf",)


def test_an_edit_that_does_not_load_is_refused_with_the_service_s_reason(desk):
    verdict = check_edit(None, MAIN.replace("-10.0", "loud"), desk)
    assert verdict.refusal == "[output:3] volume: 'loud' is not a number in dB"
    assert verdict.desks == ()


def test_a_syntax_error_names_the_file_and_not_the_copy_that_was_checked(desk):
    verdict = check_edit(None, MAIN + "volume\n", desk)
    assert verdict.refusal.startswith("cannot read %s: " % desk)
    assert "oscmix-desk-check-" not in verdict.refusal


def test_a_part_the_service_would_ignore_is_refused_where_it_was_whole(desk):
    verdict = check_edit(None, MAIN + "\n[foo]\nx = 1\n", desk)
    assert verdict.refusal.startswith(
        "the service would ignore a part of routing.conf: unknown section [foo] -- ")


def test_a_part_ignored_before_is_named_and_stands(desk):
    desk.write_text(MAIN + "\n[foo]\nx = 1\n")
    verdict = check_edit(None, MAIN.replace("-10.0", "-12.0") + "\n[foo]\nx = 1\n", desk)
    assert verdict.refusal == ""
    assert verdict.ignored.startswith("unknown section [foo] -- ")


def test_an_edit_of_the_main_desk_that_breaks_a_profile_is_refused_naming_it(desk):
    desk.write_text(BARE)
    profile(desk, "stage", "[device]\nname = Fireface UCX II\n")
    verdict = check_edit(None, BARE.replace("UCX II", "802"), desk)
    assert verdict.refusal.startswith("profiles/late.conf would load only in part with it: "
                                      "[output:3]: no register model for 'Fireface 802'")
    (desk.parent / "profiles" / "late.conf").unlink()
    verdict = check_edit(None, BARE.replace("UCX II", "802"), desk)
    assert verdict.refusal == (
        "profiles/stage.conf would no longer load with it: profile 'stage' names another "
        "backend or interface than %s -- device name 'Fireface UCX II' (not 'Fireface 802'). "
        "A profile is the desk, not the machine: take [device] out of %s"
        % (desk, desk.parent / "profiles" / "stage.conf"))


def test_a_desk_broken_before_the_edit_is_named_and_not_refused(desk):
    profile(desk, "old", "[output:3]\nvolume = loud\n")
    verdict = check_edit(None, MAIN.replace("-10.0", "-12.0"), desk)
    assert verdict.refusal == ""
    assert verdict.desks == ("routing.conf", "profiles/late.conf")
    assert verdict.broken == (("profiles/old.conf: [output:3] volume: 'loud' is not a "
                               "number in dB"),)


def test_a_broken_file_is_saved_only_once_it_loads(desk):
    profile(desk, "old", "[output:3]\nvolume = loud\n")
    assert check_edit("old", "[output:3]\nvolume = louder\n", desk).refusal == (
        "[output:3] volume: 'louder' is not a number in dB")
    assert check_edit("old", "[output:3]\nvolume = -2.0\n", desk).desks == ("profiles/old.conf",)


def test_a_save_puts_the_text_in_the_file_s_place_and_keeps_its_mode(desk):
    os.chmod(desk, 0o640)
    opened = open_file(None, desk)
    assert opened.text == MAIN
    verdict = save_edit(None, opened, MAIN.replace("-10.0", "-12.0"), desk)
    assert verdict.desks == ("routing.conf", "profiles/late.conf")
    assert desk.read_text() == MAIN.replace("-10.0", "-12.0")
    assert stat.S_IMODE(desk.stat().st_mode) == 0o640
    assert sorted(p.name for p in desk.parent.iterdir()) == ["profiles", "routing.conf"]


def test_a_save_of_a_link_writes_the_file_it_names(desk, tmp_path):
    real = tmp_path / "kept.conf"
    real.write_text(LATE)
    link = desk.parent / "profiles" / "late.conf"
    link.unlink()
    link.symlink_to(real)
    save_edit("late", open_file("late", desk), "[output:3]\nvolume = -31.0\n", desk)
    assert link.is_symlink()
    assert real.read_text() == "[output:3]\nvolume = -31.0\n"


def test_dos_line_ends_are_hidden_while_edited_and_written_again(desk):
    desk.write_bytes(MAIN.replace("\n", "\r\n").encode())
    opened = open_file(None, desk)
    assert (opened.dos, opened.text) == (True, MAIN)
    save_edit(None, opened, MAIN.replace("-10.0", "-12.0"), desk)
    assert desk.read_bytes() == MAIN.replace("-10.0", "-12.0").replace("\n", "\r\n").encode()


def test_mixed_line_ends_are_left_as_they_are(desk):
    mixed = MAIN.replace("\n", "\r\n", 1)
    desk.write_bytes(mixed.encode())
    opened = open_file(None, desk)
    assert (opened.dos, opened.text) == (False, mixed)


def test_a_refused_save_leaves_the_file(desk):
    with pytest.raises(ConfigError, match=r"^nothing written: \[output:3\] volume: 'loud'"):
        save_edit(None, open_file(None, desk), MAIN.replace("-10.0", "loud"), desk)
    assert desk.read_text() == MAIN
    assert [p.name for p in desk.parent.iterdir() if p.name.startswith(".")] == []


def test_a_file_changed_since_it_was_opened_is_left_as_it_is(desk):
    opened = open_file(None, desk)
    desk.write_text(MAIN + "# by another hand\n")
    with pytest.raises(ConfigError, match="changed while it was edited; nothing written"):
        save_edit(None, opened, MAIN.replace("-10.0", "-12.0"), desk)
    assert desk.read_text() == MAIN + "# by another hand\n"


def test_an_opened_file_knows_when_the_disk_holds_another(desk):
    opened = open_file("late", desk)
    assert not changed(opened)
    profile(desk, "late", LATE + "# by another hand\n")
    assert changed(opened)
    (desk.parent / "profiles" / "late.conf").unlink()
    assert changed(opened)


def test_the_file_of_a_profile_and_of_the_main_desk(desk):
    assert desk_file(None, desk) == desk
    assert desk_file("late", desk) == desk.parent / "profiles" / "late.conf"
    with pytest.raises(ConfigError, match="is not a profile name"):
        desk_file("../x", desk)


def test_a_file_that_cannot_be_read_says_why(desk):
    (desk.parent / "profiles" / "late.conf").write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigError, match=r"cannot read .*late\.conf: .*codec can't decode"):
        open_file("late", desk)
    with pytest.raises(ConfigError, match=r"cannot read .*gone\.conf: No such file"):
        open_file("gone", desk)

"""The desk's folder: a first routing.conf, a profile renamed, a profile put away."""

import errno
import os
from pathlib import Path

import pytest

from oscmix_desk import deskfolder
from oscmix_desk.config import load_config
from oscmix_desk.deskfolder import create_main, remove_profile, rename_profile
from oscmix_desk.errors import ConfigError
from oscmix_desk.marker import Marked, active_profile, remember_active_profile
from oscmix_desk.paths import list_profiles

MAIN = "[device]\nname = Fireface UCX II\nusb-id = 2a39:3fd9\n"
LATE = "[output:1]\nvolume = -20.0\n"


@pytest.fixture
def main(tmp_path):
    (tmp_path / "profiles").mkdir()
    (tmp_path / "routing.conf").write_text(MAIN)
    (tmp_path / "profiles/late.conf").write_text(LATE)
    (tmp_path / "profiles/loud.conf").write_text("[output:1]\nvolume = -3.0\n")
    return tmp_path / "routing.conf"


def files(main: Path) -> list[str]:
    return sorted(entry.name for entry in (main.parent / "profiles").iterdir())


def test_a_profile_gets_another_name_and_keeps_its_text(main):
    assert rename_profile("late", "night", main) is False
    assert list_profiles(main) == ["loud", "night"]
    assert files(main) == ["loud.conf", "night.conf"]
    assert (main.parent / "profiles/night.conf").read_text() == LATE
    assert active_profile(main) is None


def test_the_profile_in_effect_stays_it_under_its_new_name(main):
    remember_active_profile("late", main)
    assert rename_profile("late", "night", main) is True
    assert active_profile(main) == "night"
    assert files(main) == ["loud.conf", "night.conf"]


def test_another_profile_in_effect_is_left_alone(main):
    remember_active_profile("loud", main)
    assert rename_profile("late", "night", main) is False
    assert active_profile(main) == "loud"


def test_no_file_is_replaced_by_a_rename(main):
    with pytest.raises(ConfigError, match="profile 'loud' already exists; choose another name"):
        rename_profile("late", "loud", main)
    assert files(main) == ["late.conf", "loud.conf"]
    assert (main.parent / "profiles/loud.conf").read_text() == "[output:1]\nvolume = -3.0\n"


def test_a_dangling_link_counts_as_a_file_in_the_way(main):
    (main.parent / "profiles/night.conf").symlink_to("nowhere")
    with pytest.raises(ConfigError, match="already exists"):
        rename_profile("late", "night", main)
    assert files(main) == ["late.conf", "loud.conf", "night.conf"]


@pytest.mark.parametrize("new", ["", "../out", "a b", ".hidden"])
def test_a_name_that_is_none_is_refused(main, new):
    with pytest.raises(ConfigError, match="is not a profile name"):
        rename_profile("late", new, main)
    assert files(main) == ["late.conf", "loud.conf"]


def test_a_name_that_cannot_be_remembered_leaves_the_old_one(main, monkeypatch):
    remember_active_profile("late", main)
    asked = []

    def unwritable(name: str, config_path: Path | None) -> Marked:
        # Both names stand while the remembered one changes.
        asked.append((name, files(main)))
        return Marked(False, False)

    monkeypatch.setattr(deskfolder, "remember_active_profile", unwritable)
    with pytest.raises(ConfigError, match="could not be remembered as 'night'; nothing renamed"):
        rename_profile("late", "night", main)
    assert asked == [("night", ["late.conf", "loud.conf", "night.conf"])]
    assert files(main) == ["late.conf", "loud.conf"]
    assert active_profile(main) == "late"


def test_a_removed_profile_stays_as_a_file_no_list_shows(main):
    kept = remove_profile("late", main)
    assert kept == main.parent / "profiles/late.conf.removed"
    assert kept.read_text() == LATE
    assert list_profiles(main) == ["loud"]


def test_a_second_and_third_removal_of_one_name_keep_every_file(main):
    names = []
    for text in ("one", "two", "three"):
        (main.parent / "profiles/late.conf").write_text("# %s\n" % text)
        names.append(remove_profile("late", main).name)
    assert names == ["late.conf.removed", "late.conf.removed-2", "late.conf.removed-3"]
    assert [(main.parent / "profiles" / name).read_text() for name in names] == [
        "# one\n", "# two\n", "# three\n"]


def test_the_profile_in_effect_is_not_removed(main):
    remember_active_profile("late", main)
    with pytest.raises(ConfigError, match="profile 'late' is the desk in effect; "
                                          "switch to another one first"):
        remove_profile("late", main)
    assert files(main) == ["late.conf", "loud.conf"]
    assert remove_profile("loud", main).name == "loud.conf.removed"


@pytest.mark.parametrize("change", [lambda main: remove_profile("none", main),
                                    lambda main: rename_profile("none", "night", main)])
def test_a_profile_that_is_not_there(main, change):
    with pytest.raises(ConfigError, match="there is no profile 'none'"):
        change(main)
    assert files(main) == ["late.conf", "loud.conf"]


def test_without_a_routing_conf_there_is_no_profile(monkeypatch):
    monkeypatch.setattr(deskfolder, "discover_config_path", lambda: None)
    with pytest.raises(ConfigError, match=r"^there is no routing\.conf$"):
        remove_profile("late")


def test_the_desk_the_service_uses_is_the_one_changed(main, monkeypatch):
    monkeypatch.setenv("OSCMIX_CONFIG", str(main))
    rename_profile("late", "night")
    remove_profile("loud")
    assert files(main) == ["loud.conf.removed", "night.conf"]


def test_a_profile_behind_a_link_moves_as_the_link(main):
    (main.parent / "elsewhere.conf").write_text(LATE)
    (main.parent / "profiles/late.conf").unlink()
    (main.parent / "profiles/late.conf").symlink_to("../elsewhere.conf")
    rename_profile("late", "night", main)
    assert os.readlink(main.parent / "profiles/night.conf") == "../elsewhere.conf"
    assert (main.parent / "elsewhere.conf").read_text() == LATE


def test_a_folder_that_may_not_be_written(main, monkeypatch):
    def refuse(*_args: object, **_named: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(deskfolder.os, "link", refuse)
    with pytest.raises(ConfigError, match=r"^cannot move .*late\.conf to night\.conf: "
                                          "Permission denied$"):
        rename_profile("late", "night", main)
    assert files(main) == ["late.conf", "loud.conf"]


def test_an_old_name_that_cannot_go_is_said(main, monkeypatch):
    def refuse(*_args: object, **_named: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(deskfolder.os, "unlink", refuse)
    with pytest.raises(ConfigError, match=r"late\.conf is there as late\.conf\.removed too: "
                                          "Permission denied$"):
        remove_profile("late", main)


def test_a_first_routing_conf_sets_nothing(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "config"), "OSCMIX_SYSTEM_CONFIG": "/nowhere"}
    made = create_main(env)
    assert made == tmp_path / "config/oscmix/routing.conf"
    assert [entry.name for entry in made.parent.iterdir()] == ["routing.conf"]
    assert made.stat().st_mode & 0o777 == 0o644
    desk = load_config(made, strict=True)
    assert (desk.device_name, desk.usb_id) == ("Fireface UCX II", "2a39:3fd9")
    assert (desk.routes, desk.channels, desk.globals) == ((), (), ())


def test_a_first_routing_conf_is_written_beside_its_place_and_only_then_named(
        tmp_path, monkeypatch):
    folder = tmp_path / "config/oscmix"
    folder.mkdir(parents=True)
    seen = []

    def look(source: str, target: Path) -> None:
        seen.append((Path(source).parent, Path(source).name.startswith(".routing.conf-"),
                     Path(source).read_text(), target.exists()))
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", look)
    with pytest.raises(ConfigError, match="No space left on device"):
        create_main({"XDG_CONFIG_HOME": str(tmp_path / "config"),
                     "OSCMIX_SYSTEM_CONFIG": "/nowhere"})
    assert seen == [(folder, True, deskfolder.FIRST, False)]
    assert list(folder.iterdir()) == []


def test_a_folder_that_takes_no_file_says_so(tmp_path):
    (tmp_path / "config").write_text("no folder")
    with pytest.raises(ConfigError, match=r"^cannot create .*routing\.conf: "):
        create_main({"XDG_CONFIG_HOME": str(tmp_path / "config"),
                     "OSCMIX_SYSTEM_CONFIG": "/nowhere"})


def test_a_first_routing_conf_goes_where_the_service_is_told_to_look(tmp_path):
    named = tmp_path / "desks/studio.conf"
    assert create_main({"OSCMIX_CONFIG": str(named), "HOME": str(tmp_path)}) == named
    assert load_config(named).routes == ()
    assert not (tmp_path / ".config").exists()


@pytest.mark.parametrize("which", ["own", "named", "system"])
def test_no_second_routing_conf_beside_one_that_is_found(tmp_path, which):
    there = tmp_path / ("home/.config/oscmix/routing.conf" if which == "own" else "it.conf")
    there.parent.mkdir(parents=True, exist_ok=True)
    there.write_text(MAIN)
    env = {"HOME": str(tmp_path / "home"), "OSCMIX_SYSTEM_CONFIG": "/nowhere"} | {
        "own": {}, "named": {"OSCMIX_CONFIG": str(there)},
        "system": {"OSCMIX_SYSTEM_CONFIG": str(there)}}[which]
    with pytest.raises(ConfigError, match=r"^there is a routing\.conf already: "):
        create_main(env)
    assert there.read_text() == MAIN
    assert [entry.name for entry in there.parent.iterdir() if entry.is_file()] == [there.name]


def test_a_first_routing_conf_replaces_no_file_that_came_meanwhile(tmp_path, monkeypatch):
    target = tmp_path / "routing.conf"
    monkeypatch.setattr(deskfolder, "desk_to_create", lambda _environ: target)
    target.write_text("# mine\n")
    with pytest.raises(ConfigError, match=r"^cannot create .*routing\.conf: File exists$"):
        create_main()
    assert target.read_text() == "# mine\n"
    assert [entry.name for entry in tmp_path.iterdir()] == ["routing.conf"]


def test_a_first_routing_conf_needs_a_home(monkeypatch):
    def nobody(_uid: int) -> None:
        raise KeyError

    monkeypatch.setattr("oscmix_desk.paths.pwd.getpwuid", nobody)
    with pytest.raises(ConfigError, match=r"^no home directory to create a routing\.conf in$"):
        create_main({"OSCMIX_SYSTEM_CONFIG": "/nowhere"})

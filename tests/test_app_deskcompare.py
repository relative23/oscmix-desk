"""Two desks against each other and the check of the desk's files, as the
desk's window shows them: the service's comparison and check, and the
board's pages. Nothing here reads an interface."""

import os

import pytest
from support import short_directory

from oscmix_desk import profiles
from oscmix_desk_app import demo, deskexample, deskkeys, deskops, deskpages, deskstate
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.deskstate import (
    ADDS,
    CHANGES,
    HOLDS,
    LEAVES,
    Checked,
    Compared,
    DeskFiles,
    compare,
)

ROUTING = """\
[device]
name = Fireface UCX II

[route:main]
playback = 1/2
output = 1/2
level = 0.0
volume = -12.0

[input:1]
gain = 30.0

[input:2]
gain = 20.0
"""

#: The main desk with the main route quieter, the first gain remembered at
#: the same value, the second left alone, and a reference level added.
QUIET = """\
[pin]
input.gain = remember

[route:main]
playback = 1/2
output = 1/2
level = -6.0
volume = -12.0

[input:1]
gain = 30.0

[output:3]
reflevel = +13dBu
"""


#: A profile whose matrix beneath the routes is straight playback: the base's
#: cells and links are REMEMBERed, whatever their family's policy.
BASED = """\
[desk]
base = straight-playback

[input:10]
mute = on

[input:9]
mute = on
"""


def desk_folder(**profiles_text):
    folder = short_directory()
    (folder / "routing.conf").write_text(ROUTING)
    (folder / "profiles").mkdir()
    for name, text in profiles_text.items():
        (folder / "profiles" / ("%s.conf" % name)).write_text(text)
    return folder


def test_two_desks_are_compared_line_by_line_in_the_apply_s_order():
    folder = desk_folder(quiet=QUIET)
    files = DeskFiles(lambda: folder / "routing.conf")
    main, quiet = files.named("routing.conf").config, files.named("quiet").config
    assert compare(main, quiet) == (
        Compared("/mix/1/playback/1", "mix matrix", "0.0 C", "-6.0 C", CHANGES),
        Compared("/input/1/gain", "channel and global state", "30.0", "30.0", HOLDS,
                 ("pin", "remember")),
        Compared("/input/2/gain", "channel and global state", "20.0", "-", LEAVES),
        Compared("/output/3/reflevel", "channel and global state", "-", "+13dBu", ADDS),
    )
    # The other way round, what one desk adds the other leaves.
    assert [(line.path, line.state, line.policies) for line in compare(quiet, main)] == [
        ("/mix/1/playback/1", CHANGES, None), ("/input/1/gain", HOLDS, ("remember", "pin")),
        ("/input/2/gain", ADDS, None), ("/output/3/reflevel", LEAVES, None)]
    assert compare(main, main) == ()


def test_the_comparison_holds_the_registers_the_service_s_own_comparison_lists():
    folder = desk_folder(quiet=QUIET, late=deskexample.EXAMPLE_PROFILE, based=BASED)
    files = DeskFiles(lambda: folder / "routing.conf")
    for first, second in (("routing.conf", "quiet"), ("quiet", "late"), ("late", "routing.conf"),
                          ("routing.conf", "based"), ("based", "quiet")):
        theirs = profiles.compare_desks(*(":main" if name == "routing.conf" else name
                                          for name in (first, second)),
                                        folder / "routing.conf")
        ours = sorted(compare(files.named(first).config, files.named(second).config),
                      key=lambda line: line.path)
        theirs = sorted(theirs, key=lambda line: line.split(": ", 1)[0])
        assert [line.path for line in ours] == [line.split(": ", 1)[0] for line in theirs]
        assert [line.policies is not None for line in ours] == [
            "(policy" in line for line in theirs]


def test_a_base_s_registers_are_held_as_remembered_and_channels_stand_in_their_order():
    folder = desk_folder(based=BASED)
    files = DeskFiles(lambda: folder / "routing.conf")
    compared = compare(files.named("routing.conf").config, files.named("based").config)
    assert len(compared) == 126
    assert compared[0] == Compared("/output/1/stereo", "links", "1", "1", HOLDS,
                                   ("pin", "remember"))
    assert [line.path for line in compared if line.path.startswith("/mix/1/")] == [
        "/mix/1/playback/%d" % channel for channel in range(1, 20, 2)]
    assert [line.path for line in compared[-4:]] == [
        "/input/1/gain", "/input/2/gain", "/input/9/mute", "/input/10/mute"]


def test_a_change_of_value_and_of_policy_says_both():
    folder = desk_folder(louder=QUIET.replace("gain = 30.0", "gain = 35.0"))
    files = DeskFiles(lambda: folder / "routing.conf")
    line = next(line for line in compare(files.named("routing.conf").config,
                                         files.named("louder").config)
                if line.path == "/input/1/gain")
    assert line == Compared("/input/1/gain", "channel and global state", "30.0", "35.0",
                            CHANGES, ("pin", "remember"))
    assert deskpages.compare_rows((line,))[1] == {
        "head": False, "title": "", "path": "/input/1/gain", "desk": "30.0", "device": "35.0",
        "state": CHANGES, "label": "Changes \u00b7 pin \u2192 remember",
        "effect": "A switch from the first desk to the second writes the second value; the "
                  "second remembers it: a hand's value stays until the next start."}


def test_each_line_of_the_comparison_says_what_a_switch_does_with_it():
    lines = (Compared("/input/2/gain", "channel and global state", "20.0", "-", LEAVES),
             Compared("/mix/1/playback/1", "mix matrix", "0.0 C", "-6.0 C", CHANGES),
             Compared("/input/1/gain", "channel and global state", "30.0", "30.0", HOLDS,
                      ("pin", "remember")),
             Compared("/output/3/reflevel", "channel and global state", "-", "+13dBu", ADDS))
    rows = deskpages.compare_rows(lines)
    assert [row["title"] if row["head"] else row["path"] for row in rows] == [
        "Mix matrix \u00b7 1", "/mix/1/playback/1", "Channel and global state \u00b7 3",
        "/input/2/gain", "/input/1/gain", "/output/3/reflevel"]
    assert [(row["label"], row["effect"]) for row in rows if not row["head"]] == [
        ("Changes", "A switch from the first desk to the second writes the second value."),
        ("Left as it is", ("The second desk leaves it alone: after a switch the first value "
                           "stays.")),
        ("pin \u2192 remember", ("Both desks set the same value; the second remembers it: a "
                                 "hand's value stays until the next start.")),
        ("Only the second sets it", ("Only the second desk sets it: a switch to it writes its "
                                     "value."))]


def test_the_comparison_names_its_desks_and_how_many_registers_differ():
    names = ["routing.conf", "quiet", "late"]
    line = Compared("/input/2/gain", "channel and global state", "20.0", "-", LEAVES)
    assert deskpages.compare_view(("routing.conf", "late"), names, (line, line), "") == {
        "first-desk": "routing.conf", "second-desk": "late", "first-choice": 0,
        "second-choice": 2, "head-desk": "routing.conf", "head-device": "late",
        "compare-sum": "2 differ; no device access", "empty": "", "empty-tone": ""}
    same = deskpages.compare_view(("quiet", "quiet"), names, (), "")
    assert (same["empty"], same["compare-sum"]) == (
        "The two desks set the same registers to the same values",
        "0 differ; no device access")
    broken = deskpages.compare_view(("routing.conf", "gone"), names, (), "cannot be read")
    assert (broken["second-choice"], broken["empty"], broken["empty-tone"],
            broken["compare-sum"]) == (-1, "cannot be read", "bad", "")


def test_the_check_lists_the_files_it_found_valid_by_their_names_beside_routing_conf():
    folder = desk_folder(quiet=QUIET, late=deskexample.EXAMPLE_PROFILE)
    files = DeskFiles(lambda: folder / "routing.conf")
    checked = files.check()
    assert checked == Checked(("routing.conf", "profiles/late.conf", "profiles/quiet.conf"))
    assert [row["path"] for row in deskpages.check_rows(checked)] == list(checked.files)
    assert deskpages.check_rows(checked)[0] == {
        "head": False, "title": "", "path": "routing.conf", "desk": "", "device": "",
        "state": "matches", "label": "Valid",
        "effect": "Strictly valid: the service loads it as it stands."}
    assert deskpages.check_view(checked) == {
        "check-sum": "Configuration check passed (3 files); no device access",
        "check-tone": "ok", "empty": "", "empty-tone": ""}
    assert deskpages.check_view(Checked(("routing.conf",)))["check-sum"] == (
        "Configuration check passed (1 file); no device access")


def test_the_check_refuses_a_broken_profile_and_a_remembered_profile_that_is_gone():
    folder = desk_folder(late=deskexample.EXAMPLE_PROFILE, broken="[output:5]\nvolume=loud\n")
    files = DeskFiles(lambda: folder / "routing.conf")
    assert files.check() == Checked((), "profiles/broken.conf: [output:5] volume: 'loud' is "
                                        "not a number in dB")
    assert deskpages.check_view(files.check()) == {
        "check-sum": "Configuration check refused", "check-tone": "bad",
        "empty": "profiles/broken.conf: [output:5] volume: 'loud' is not a number in dB",
        "empty-tone": "bad"}
    (folder / "profiles" / "broken.conf").unlink()
    (folder / "active-profile").write_text("gone\n")
    assert files.check().files == ()
    assert "gone" in files.check().refusal
    os.remove(folder / "active-profile")
    assert files.check() == Checked(("routing.conf", "profiles/late.conf"))
    assert DeskFiles(lambda: None).check() == Checked((), deskstate.NO_FILE)


def test_the_check_runs_again_only_when_a_file_changed(monkeypatch):
    folder = desk_folder(late=deskexample.EXAMPLE_PROFILE)
    files = DeskFiles(lambda: folder / "routing.conf")
    runs = []
    real = deskstate.check_configurations
    monkeypatch.setattr(deskstate, "check_configurations",
                        lambda path: runs.append(path) or real(path))
    files.check()
    files.check()
    assert len(runs) == 1
    (folder / "profiles" / "late.conf").write_text(deskexample.EXAMPLE_PROFILE + "\n")
    files.check()
    assert len(runs) == 2


def test_the_example_and_no_desk_have_a_check_too():
    assert deskexample.ExampleDesks().check() == Checked(("routing.conf", "profiles/late.conf"))
    assert deskops.ServiceDesks(lambda: None).check() == Checked((), deskstate.NO_FILE)
    assert deskkeys.NoDesks().check() == Checked((), deskkeys.NO_DESK)


def board_with_desks(folder):
    board = demo.demo_board()
    board.desks = deskops.ServiceDesks(lambda: folder / "routing.conf")
    board.open_window("desk")
    board.watch_desk(0.0)
    return board


def test_the_comparison_holds_the_desk_in_effect_against_the_chosen_one_or_the_next():
    board = board_with_desks(desk_folder(quiet=QUIET, late=deskexample.EXAMPLE_PROFILE))
    assert board.desk_names == ["routing.conf", "late", "quiet"]
    assert board.compared_desks() == ("routing.conf", "late")
    board.choose_desk(2)
    assert board.compared_desks() == ("routing.conf", "quiet")
    board.page_desk(1)
    assert [row["path"] for row in board.desk_lines() if not row["head"]] == [
        "/mix/1/playback/1", "/input/1/gain", "/input/2/gain", "/output/3/reflevel"]
    # A hand's choice of either side wins.
    board.compare_desk(0, 2)
    board.compare_desk(1, 0)
    assert board.compared_desks() == ("quiet", "routing.conf")
    assert board.desk_lines()[1]["state"] == CHANGES
    assert board.desk_lines()[4]["state"] == ADDS
    board.compare_desk(2, 0)
    board.compare_desk(1, 3)
    assert board.compared_desks() == ("quiet", "routing.conf")
    shown = board.desk_view()
    assert {key: shown[key] for key in ("page", "title", "head-desk", "head-device",
                                        "head-state", "count", "first-choice",
                                        "second-choice")} == {
        "page": 1, "title": "Two desks against each other", "head-desk": "quiet",
        "head-device": "routing.conf", "head-state": "On a switch", "count": 6,
        "first-choice": 2, "second-choice": 0}


def test_with_one_desk_alone_the_comparison_holds_it_against_itself():
    board = board_with_desks(desk_folder())
    assert board.compared_desks() == ("routing.conf", "routing.conf")
    board.page_desk(1)
    assert board.desk_view()["empty"] == "The two desks set the same registers to the same values"


def test_a_desk_that_cannot_be_read_is_said_in_the_comparison():
    board = board_with_desks(desk_folder(broken="[output:5]\nvolume=loud\n"))
    board.page_desk(1)
    assert board.compared_desks() == ("routing.conf", "broken")
    assert (board.compared, board.desk_view()["empty"], board.desk_view()["empty-tone"]) == (
        (), "The desk cannot be read: [output:5] volume: 'loud' is not a number in dB", "bad")
    board.compare_desk(0, 1)
    board.compare_desk(1, 0)
    assert board.desk_view()["empty"].startswith("The desk cannot be read: [output:5]")


def test_the_pages_keep_their_own_lines_and_the_filter_goes_back_to_the_interface():
    folder = desk_folder(quiet=QUIET)
    board = board_with_desks(folder)
    interface = board.desk_lines()
    assert board.desk_view()["title"] == "Every declared register"
    board.page_desk(2)
    assert [row["path"] for row in board.desk_lines()] == ["routing.conf",
                                                            "profiles/quiet.conf"]
    assert (board.desk_view()["check-sum"], board.desk_view()["head-path"]) == (
        "Configuration check passed (2 files); no device access", "File")
    # A file that breaks is seen at the next look.
    (folder / "profiles" / "quiet.conf").write_text("[output:5]\nvolume=loud\n")
    assert board.watch_desk(5.0) is True
    assert board.desk_view()["check-sum"] == "Configuration check refused"
    board.filter_desk(1)
    assert (board.desk_page, board.desk_view()["page"]) == ("interface", 0)
    assert board.desk_view()["head-desk"] == "Desk"
    board.filter_desk(0)
    assert board.desk_lines() == interface


def test_the_list_of_a_page_stops_at_its_own_end():
    folder = desk_folder(**{"p%02d" % number: ROUTING for number in range(20)})
    board = board_with_desks(folder)
    board.page_desk(2)
    assert board.desk_view()["count"] == 21
    board.move_desk(30)
    assert board.desk_first == 21 - 14
    assert board.desk_lines()[-1]["path"] == "profiles/p19.conf"
    board.page_desk(1)
    assert board.desk_first == 0


@pytest.mark.parametrize("which", [0, 1, 2, 3])
def test_the_desk_menu_opens_the_window_at_a_page(which):
    board = demo.demo_board()
    commands = Commands(board)
    desk = next(menu for menu in commands.menus() if menu["title"] == "Desk")
    lines = [item for item in desk["items"] if item["command"] == "desk-page"]
    assert [(item["label"], item["argument"]) for item in lines] == [
        ("Desk against the interface\u2026", 0), ("Compare two desks\u2026", 1),
        ("Check the desk's files\u2026", 2), ("Add to the desk\u2026", 3)]
    board.page_desk(3 - which)
    commands.run("desk-page", which)
    assert board.windows[-1] == "desk"
    assert board.desk_page == ["interface", "compare", "check", "add"][which]
